import httpx
import json
import time
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import quote

class DiscogsClient:
    def __init__(self, token: str = None):
        self.base_url = "https://api.discogs.com"
        self.token = token
        self.headers = {
            "User-Agent": "PersonalMusicCollection/1.0.0",
            "Authorization": f"Discogs token={token}" if token else None
        }
        # Rate limiting: 60 requests per minute for authenticated requests
        self.rate_limit = 60
        self.rate_window = 60  # seconds
        self.last_request_time = 0
        self.request_times = []
    
    def _enforce_rate_limit(self):
        """Enforce Discogs API rate limits"""
        current_time = time.time()
        
        # Clean old request times
        self.request_times = [t for t in self.request_times if current_time - t < self.rate_window]
        
        # Check if we're at the limit
        if len(self.request_times) >= self.rate_limit:
            sleep_time = self.rate_window - (current_time - min(self.request_times))
            if sleep_time > 0:
                time.sleep(sleep_time)
        
        # Add current request time
        self.request_times.append(current_time)
    
    def search_release(self, artist: str, title: str) -> Optional[List[Dict[str, Any]]]:
        """Search for a release on Discogs"""
        if not self.token:
            return None
        
        self._enforce_rate_limit()
        
        try:
            query = f"{artist} {title}"
            encoded_query = quote(query)
            url = f"{self.base_url}/database/search?q={encoded_query}&type=release&per_page=10"
            
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            data = response.json()
            return data.get('results', [])
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                raise Exception("Invalid Discogs token")
            elif e.response.status_code == 429:
                raise Exception("Rate limit exceeded")
            else:
                raise Exception(f"Discogs API error: {e.response.status_code}")
        except Exception as e:
            raise Exception(f"Discogs search error: {str(e)}")
    
    def get_release_details(self, discogs_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed release information including pricing"""
        if not self.token:
            return None
        
        self._enforce_rate_limit()
        
        try:
            url = f"{self.base_url}/releases/{discogs_id}"
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            return response.json()
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                raise Exception("Invalid Discogs token")
            elif e.response.status_code == 404:
                raise Exception("Release not found")
            elif e.response.status_code == 429:
                raise Exception("Rate limit exceeded")
            else:
                raise Exception(f"Discogs API error: {e.response.status_code}")
        except Exception as e:
            raise Exception(f"Discogs release details error: {str(e)}")
    
    def get_marketplace_stats(self, discogs_id: int) -> Optional[Dict[str, Any]]:
        """Get marketplace price statistics for a release"""
        if not self.token:
            return None
        
        self._enforce_rate_limit()
        
        try:
            url = f"{self.base_url}/marketplace/stats/{discogs_id}"
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            return response.json()
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                raise Exception("Invalid Discogs token")
            elif e.response.status_code == 404:
                # No marketplace data available
                return None
            elif e.response.status_code == 429:
                raise Exception("Rate limit exceeded")
            else:
                raise Exception(f"Discogs marketplace stats error: {e.response.status_code}")
        except Exception as e:
            raise Exception(f"Discogs marketplace stats error: {str(e)}")
    
    def get_primary_image(self, discogs_id: int) -> Optional[str]:
        """Get the primary image URL for a release"""
        if not self.token:
            return None
        
        try:
            # Get release details which include images
            release_details = self.get_release_details(discogs_id)
            if not release_details:
                return None
            
            images = release_details.get('images', [])
            if not images:
                return None
            
            # Find the primary image (first one)
            for image in images:
                if image.get('type') == 'primary':
                    return image.get('uri', '')
            
            # Fallback to first image if no primary found
            if images:
                return images[0].get('uri', '')
            
            return None
            
        except Exception as e:
            print(f"Error getting primary image: {e}")
            return None
    
    def extract_pricing_data(self, discogs_id: int) -> Optional[Dict[str, Any]]:
        """Extract pricing data for a release"""
        try:
            # Get marketplace stats
            stats = self.get_marketplace_stats(discogs_id)
            if not stats:
                return None
            
            # Extract price information
            pricing_data = {
                'discogs_id': discogs_id,
                'low_price': None,
                'median_price': None,
                'high_price': None,
                'currency': 'USD'
            }
            
            # Get price from stats
            if 'median_price' in stats:
                pricing_data['median_price'] = float(stats['median_price'])
            
            if 'lowest_price' in stats:
                pricing_data['low_price'] = float(stats['lowest_price'])
            
            if 'highest_price' in stats:
                pricing_data['high_price'] = float(stats['highest_price'])
            
            # Get currency from stats if available
            if 'currency' in stats:
                pricing_data['currency'] = stats['currency']
            
            return pricing_data
            
        except Exception as e:
            print(f"Error extracting pricing data: {e}")
            return None
    
    def find_discogs_release(self, artist: str, title: str, year: str = None) -> Optional[int]:
        """Find the best matching Discogs release ID"""
        try:
            results = self.search_release(artist, title)
            if not results:
                return None
            
            # Score each result to find the best match
            best_score = 0
            best_id = None
            
            for result in results:
                score = 0
                
                # Artist match
                result_artist = result.get('artist', '').lower()
                if artist.lower() in result_artist:
                    score += 3
                
                # Title match
                result_title = result.get('title', '').lower()
                if title.lower() in result_title:
                    score += 3
                
                # Year match
                if year and result.get('year'):
                    if str(year) == str(result.get('year')):
                        score += 2
                
                # Prefer exact matches
                if result_artist == artist.lower():
                    score += 2
                if result_title == title.lower():
                    score += 2
                
                if score > best_score:
                    best_score = score
                    best_id = result.get('id')
            
            return best_id
            
        except Exception as e:
            print(f"Error finding Discogs release: {e}")
            return None
    
    def validate_token(self) -> bool:
        """Validate the Discogs token"""
        if not self.token:
            return False
        
        try:
            self._enforce_rate_limit()
            url = f"{self.base_url}/database/search?q=test&per_page=1"
            response = httpx.get(url, headers=self.headers, timeout=10.0)
            return response.status_code == 200
        except Exception:
            return False