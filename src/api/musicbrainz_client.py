import httpx
import json
from typing import List, Dict, Any, Optional
from urllib.parse import quote

class MusicBrainzClient:
    def __init__(self):
        self.base_url = "https://musicbrainz.org/ws/2"
        self.headers = {
            "User-Agent": "PersonalMusicCollection/1.0.0 ( gary@example.com )"
        }
    
    def search(self, query: str, search_type: str = "release") -> List[Dict[str, Any]]:
        """
        Search MusicBrainz for releases or release groups
        
        Args:
            query: Search query string
            search_type: 'release' or 'release-group'
            
        Returns:
            List of search results with standardized format
        """
        if search_type not in ["release", "release-group"]:
            raise ValueError("search_type must be 'release' or 'release-group'")
        
        # Build the search URL
        encoded_query = quote(query)
        url = f"{self.base_url}/{search_type}/?query={encoded_query}&fmt=json&limit=25"
        
        try:
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            data = response.json()
            results = []
            
            for item in data.get(search_type + 's', []):
                result = self._parse_search_result(item, search_type)
                if result:
                    results.append(result)
            
            return results
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                raise Exception("Rate limit exceeded. Please try again later.")
            else:
                raise Exception(f"MusicBrainz API error: {e.response.status_code}")
        except httpx.RequestError as e:
            raise Exception(f"Network error: {str(e)}")
        except json.JSONDecodeError:
            raise Exception("Invalid response from MusicBrainz")
    
    def _parse_search_result(self, item: Dict[str, Any], search_type: str) -> Optional[Dict[str, Any]]:
        """Parse a MusicBrainz search result into standardized format"""
        try:
            result = {
                'result_type': search_type,
                'release_mbid': item.get('id', ''),
                'release_group_mbid': '',
                'artist_name': '',
                'release_title': item.get('title', ''),
                'release_year': '',
                'format': ''
            }
            
            # Get artist credit
            artist_credit = item.get('artist-credit', [])
            if artist_credit:
                artist_names = []
                for credit in artist_credit:
                    if isinstance(credit, dict) and 'artist' in credit:
                        artist_names.append(credit['artist'].get('name', ''))
                    elif isinstance(credit, str):
                        artist_names.append(credit)
                result['artist_name'] = ', '.join(artist_names)
            
            # Get release year
            if search_type == 'release':
                # For releases, look in date field
                date_str = item.get('date', '')
                if date_str:
                    result['release_year'] = date_str.split('-')[0]
            else:
                # For release groups, look in first release's date
                first_release_date = item.get('first-release-date', '')
                if first_release_date:
                    result['release_year'] = first_release_date.split('-')[0]
            
            # Get release group info for releases
            if search_type == 'release':
                release_group = item.get('release-group', {})
                if release_group:
                    result['release_group_mbid'] = release_group.get('id', '')
            
            # Set display format with enhanced mapping
            if search_type == 'release-group':
                result['format'] = 'Release Group'
            else:
                # Enhanced format mapping for vinyl and other formats
                release_format = item.get('title', '')  # MusicBrainz doesn't always provide format in search
                result['format'] = self._map_format_from_title(release_format, artist_names=result.get('artist_name', ''))
            
            return result
    
    def _map_format_from_title(self, title: str, artist_names: str = '') -> str:
        """Map format information from release title or use defaults"""
        title_lower = title.lower()
        
        # Vinyl format detection
        if any(indicator in title_lower for indicator in ['12"', '12 inch', '12in']):
            return '12" Vinyl'
        elif any(indicator in title_lower for indicator in ['10"', '10 inch', '10in']):
            return '10" Vinyl'
        elif any(indicator in title_lower for indicator in ['7"', '7 inch', '7in']):
            return '7" Single'
        elif any(indicator in title_lower for indicator in ['lp', 'album', 'vinyl', 'record']):
            return 'LP'
        elif 'ep' in title_lower:
            return 'EP'
        
        # CD format detection
        elif any(indicator in title_lower for indicator in ['cd', 'compact disc']):
            return 'CD'
        
        # Digital format detection
        elif any(indicator in title_lower for indicator in ['digital', 'mp3', 'download', 'stream']):
            return 'Digital'
        
        # Cassette format detection
        elif 'cassette' in title_lower or 'tape' in title_lower:
            return 'Cassette'
        
        # Default
        return 'Album'
    
    def get_detailed_format_info(self, release_mbid: str) -> str:
        """Get detailed format information from MusicBrainz release details"""
        try:
            details = self.get_release_details(release_mbid)
            if not details:
                return None
            
            # Extract format from release group or media information
            media = details.get('media', [])
            if media:
                formats = []
                for medium in media:
                    format_str = medium.get('format', '')
                    if format_str:
                        # Clean up format string
                        format_str = format_str.replace('(', '').replace(')', '')
                        format_str = format_str.replace('"', '"')
                        
                        # Add track count if available
                        track_count = len(medium.get('tracks', []))
                        if track_count > 0:
                            format_str = f"{format_str} ({track_count} tracks)"
                        
                        formats.append(format_str)
                
                return ', '.join(formats) if formats else None
            
            return None
            
        except Exception as e:
            print(f"Error getting detailed format info: {e}")
            return None
            
        except Exception as e:
            print(f"Error parsing MusicBrainz result: {e}")
            return None
    
    def get_release_details(self, release_mbid: str) -> Optional[Dict[str, Any]]:
        """Get detailed information for a specific release"""
        try:
            url = f"{self.base_url}/release/{release_mbid}?fmt=json&inc=artist-credits+labels+recordings"
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            return response.json()
            
        except Exception as e:
            print(f"Error getting release details: {e}")
            return None
    
    def get_release_group_details(self, release_group_mbid: str) -> Optional[Dict[str, Any]]:
        """Get detailed information for a specific release group"""
        try:
            url = f"{self.base_url}/release-group/{release_group_mbid}?fmt=json&inc=artist-credits+releases"
            response = httpx.get(url, headers=self.headers, timeout=30.0)
            response.raise_for_status()
            
            return response.json()
            
        except Exception as e:
            print(f"Error getting release group details: {e}")
            return None