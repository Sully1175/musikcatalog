import os
import httpx
from PIL import Image
import io
from typing import Optional, Tuple
from urllib.parse import urlparse
import hashlib

class ArtworkManager:
    def __init__(self, cache_dir: str = None):
        if cache_dir is None:
            self.cache_dir = os.path.join(os.path.expanduser("~"), ".music_collection", "artwork")
        else:
            self.cache_dir = cache_dir
        
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # Standard artwork size
        self.target_size = (128, 128)
        self.quality = 75  # ~70-80% quality
        self.max_cache_size_mb = 100  # Maximum cache size
    
    def download_and_process_artwork(self, image_url: str, release_mbid: str) -> Optional[str]:
        """Download, resize, and cache artwork"""
        try:
            # Download image
            response = httpx.get(image_url, timeout=30.0, follow_redirects=True)
            response.raise_for_status()
            
            # Process image
            processed_path = self._process_image(response.content, release_mbid)
            
            if processed_path:
                return processed_path
            
            return None
            
        except Exception as e:
            print(f"Error downloading artwork: {e}")
            return None
    
    def _process_image(self, image_data: bytes, release_mbid: str) -> Optional[str]:
        """Process and save artwork image"""
        try:
            # Open image
            image = Image.open(io.BytesIO(image_data))
            
            # Convert to RGB if necessary
            if image.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', image.size, (255, 255, 255))
                if image.mode == 'P':
                    image = image.convert('RGBA')
                background.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
                image = background
            
            # Resize to target size
            image.thumbnail(self.target_size, Image.Resampling.LANCZOS)
            
            # Create square image if not already square
            if image.size[0] != image.size[1]:
                # Create square canvas
                square_size = max(image.size)
                square_image = Image.new('RGB', (square_size, square_size), (255, 255, 255))
                
                # Center the image
                offset = ((square_size - image.size[0]) // 2, (square_size - image.size[1]) // 2)
                square_image.paste(image, offset)
                image = square_image
            
            # Ensure final size is 128x128
            image = image.resize(self.target_size, Image.Resampling.LANCZOS)
            
            # Save as WebP with fallback to JPEG
            try:
                # Try WebP first
                webp_path = self._get_cache_path(release_mbid, 'webp')
                image.save(webp_path, 'WEBP', quality=self.quality, optimize=True)
                return webp_path
            except Exception:
                # Fallback to JPEG
                jpeg_path = self._get_cache_path(release_mbid, 'jpg')
                image.save(jpeg_path, 'JPEG', quality=self.quality, optimize=True)
                return jpeg_path
            
        except Exception as e:
            print(f"Error processing artwork: {e}")
            return None
    
    def _get_cache_path(self, release_mbid: str, format: str) -> str:
        """Get cache file path for artwork"""
        filename = f"{release_mbid}.{format}"
        return os.path.join(self.cache_dir, filename)
    
    def get_cached_artwork_path(self, release_mbid: str) -> Optional[str]:
        """Get cached artwork path if exists"""
        # Try WebP first
        webp_path = self._get_cache_path(release_mbid, 'webp')
        if os.path.exists(webp_path):
            return webp_path
        
        # Try JPEG fallback
        jpeg_path = self._get_cache_path(release_mbid, 'jpg')
        if os.path.exists(jpeg_path):
            return jpeg_path
        
        return None
    
    def get_artwork_info(self, release_mbid: str) -> Optional[dict]:
        """Get artwork information from cache"""
        path = self.get_cached_artwork_path(release_mbid)
        if path and os.path.exists(path):
            try:
                stat = os.stat(path)
                return {
                    'path': path,
                    'size': stat.st_size,
                    'format': 'webp' if path.endswith('.webp') else 'jpg',
                    'last_modified': stat.st_mtime
                }
            except Exception:
                pass
        
        return None
    
    def remove_artwork(self, release_mbid: str) -> bool:
        """Remove cached artwork"""
        removed = False
        
        # Remove WebP version
        webp_path = self._get_cache_path(release_mbid, 'webp')
        if os.path.exists(webp_path):
            try:
                os.remove(webp_path)
                removed = True
            except Exception:
                pass
        
        # Remove JPEG version
        jpeg_path = self._get_cache_path(release_mbid, 'jpg')
        if os.path.exists(jpeg_path):
            try:
                os.remove(jpeg_path)
                removed = True
            except Exception:
                pass
        
        return removed
    
    def get_cache_size_mb(self) -> float:
        """Get total cache size in MB"""
        total_size = 0
        try:
            for filename in os.listdir(self.cache_dir):
                filepath = os.path.join(self.cache_dir, filename)
                if os.path.isfile(filepath):
                    total_size += os.path.getsize(filepath)
        except Exception:
            pass
        
        return total_size / (1024 * 1024)  # Convert to MB
    
    def cleanup_unused_artwork(self, used_mbids: set) -> int:
        """Remove unused artwork files"""
        removed_count = 0
        
        try:
            for filename in os.listdir(self.cache_dir):
                filepath = os.path.join(self.cache_dir, filename)
                if os.path.isfile(filepath):
                    # Extract MBID from filename
                    mbid = os.path.splitext(filename)[0]
                    if mbid not in used_mbids:
                        try:
                            os.remove(filepath)
                            removed_count += 1
                        except Exception:
                            pass
        except Exception:
            pass
        
        return removed_count
    
    def cleanup_old_cache(self, max_age_days: int = 90) -> int:
        """Remove artwork files older than specified days"""
        import time
        removed_count = 0
        cutoff_time = time.time() - (max_age_days * 24 * 60 * 60)
        
        try:
            for filename in os.listdir(self.cache_dir):
                filepath = os.path.join(self.cache_dir, filename)
                if os.path.isfile(filepath):
                    try:
                        if os.path.getmtime(filepath) < cutoff_time:
                            os.remove(filepath)
                            removed_count += 1
                    except Exception:
                        pass
        except Exception:
            pass
        
        return removed_count
    
    def enforce_cache_limit(self) -> int:
        """Enforce maximum cache size limit"""
        cache_size = self.get_cache_size_mb()
        
        if cache_size <= self.max_cache_size_mb:
            return 0
        
        # Get all artwork files with their modification times
        files_info = []
        try:
            for filename in os.listdir(self.cache_dir):
                filepath = os.path.join(self.cache_dir, filename)
                if os.path.isfile(filepath):
                    try:
                        stat = os.stat(filepath)
                        files_info.append((filepath, stat.st_mtime, stat.st_size))
                    except Exception:
                        continue
        except Exception:
            return 0
        
        # Sort by modification time (oldest first)
        files_info.sort(key=lambda x: x[1])
        
        # Remove oldest files until under limit
        removed_count = 0
        target_size = self.max_cache_size_mb * 0.9  # Target 90% of max
        current_size = cache_size
        
        for filepath, mtime, size in files_info:
            if current_size <= target_size:
                break
            
            try:
                os.remove(filepath)
                current_size -= size / (1024 * 1024)
                removed_count += 1
            except Exception:
                continue
        
        return removed_count
    
    def get_placeholder_path(self) -> str:
        """Get path to placeholder artwork"""
        # For now, return None - placeholder will be handled in UI
        return None