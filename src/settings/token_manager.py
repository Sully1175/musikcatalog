import json
import os
import keyring
from typing import Optional, Dict, Any
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64

class TokenManager:
    def __init__(self):
        self.service_name = "personal_music_collection"
        self.data_dir = os.path.join(os.path.expanduser("~"), ".music_collection")
        os.makedirs(self.data_dir, exist_ok=True)
        self.settings_file = os.path.join(self.data_dir, "settings.json")
        self._encryption_key = None
    
    def _get_encryption_key(self) -> bytes:
        """Generate or retrieve encryption key for fallback storage"""
        if self._encryption_key:
            return self._encryption_key
        
        # Try to load existing key
        key_file = os.path.join(self.data_dir, ".key")
        if os.path.exists(key_file):
            with open(key_file, 'rb') as f:
                self._encryption_key = f.read()
        else:
            # Generate new key
            self._encryption_key = Fernet.generate_key()
            with open(key_file, 'wb') as f:
                f.write(self._encryption_key)
        
        return self._encryption_key
    
    def _encrypt_token(self, token: str) -> str:
        """Encrypt token for local storage"""
        key = self._get_encryption_key()
        f = Fernet(key)
        encrypted = f.encrypt(token.encode())
        return base64.b64encode(encrypted).decode()
    
    def _decrypt_token(self, encrypted_token: str) -> str:
        """Decrypt token from local storage"""
        try:
            key = self._get_encryption_key()
            f = Fernet(key)
            encrypted = base64.b64decode(encrypted_token.encode())
            decrypted = f.decrypt(encrypted)
            return decrypted.decode()
        except Exception:
            raise ValueError("Failed to decrypt token")
    
    def store_discogs_token(self, token: str) -> bool:
        """Store Discogs token securely"""
        try:
            # Try system keyring first
            keyring.set_password(self.service_name, "discogs_token", token)
            
            # Also store in encrypted settings as backup
            self._store_in_settings("discogs_token", token)
            
            return True
        except Exception as e:
            print(f"Error storing token in keyring: {e}")
            # Fallback to encrypted settings only
            try:
                self._store_in_settings("discogs_token", token)
                return True
            except Exception as e2:
                print(f"Error storing token in settings: {e2}")
                return False
    
    def get_discogs_token(self) -> Optional[str]:
        """Retrieve Discogs token securely"""
        try:
            # Try system keyring first
            token = keyring.get_password(self.service_name, "discogs_token")
            if token:
                return token
            
            # Fallback to encrypted settings
            return self._get_from_settings("discogs_token")
            
        except Exception as e:
            print(f"Error retrieving token from keyring: {e}")
            # Try encrypted settings as fallback
            try:
                return self._get_from_settings("discogs_token")
            except Exception as e2:
                print(f"Error retrieving token from settings: {e2}")
                return None
    
    def validate_discogs_token(self, token: str) -> bool:
        """Validate Discogs token by making a test API call"""
        try:
            import httpx
            
            # Make a simple test call to Discogs API
            headers = {"Authorization": f"Discogs token={token}"}
            response = httpx.get("https://api.discogs.com/database/search?q=test&per_page=1", 
                                headers=headers, timeout=10.0)
            
            # If we get a successful response, token is valid
            return response.status_code == 200
            
        except Exception as e:
            print(f"Token validation error: {e}")
            return False
    
    def get_masked_token(self) -> Optional[str]:
        """Get masked version of token for display (show last 4 chars)"""
        token = self.get_discogs_token()
        if not token:
            return None
        
        if len(token) <= 4:
            return "*" * len(token)
        
        return "*" * (len(token) - 4) + token[-4:]
    
    def clear_discogs_token(self) -> bool:
        """Clear stored Discogs token"""
        try:
            # Clear from keyring
            keyring.delete_password(self.service_name, "discogs_token")
        except Exception:
            pass  # Token might not be in keyring
        
        try:
            # Clear from settings
            self._clear_from_settings("discogs_token")
            return True
        except Exception as e:
            print(f"Error clearing token from settings: {e}")
            return False
    
    def _store_in_settings(self, key: str, value: str):
        """Store encrypted value in settings file"""
        settings = self._load_settings()
        encrypted_value = self._encrypt_token(value)
        settings[key] = encrypted_value
        self._save_settings(settings)
    
    def _get_from_settings(self, key: str) -> Optional[str]:
        """Get and decrypt value from settings file"""
        settings = self._load_settings()
        encrypted_value = settings.get(key)
        if encrypted_value:
            return self._decrypt_token(encrypted_value)
        return None
    
    def _clear_from_settings(self, key: str):
        """Clear value from settings file"""
        settings = self._load_settings()
        if key in settings:
            del settings[key]
            self._save_settings(settings)
    
    def _load_settings(self) -> Dict[str, Any]:
        """Load settings from file"""
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading settings: {e}")
        return {}
    
    def _save_settings(self, settings: Dict[str, Any]):
        """Save settings to file"""
        try:
            with open(self.settings_file, 'w') as f:
                json.dump(settings, f, indent=2)
        except Exception as e:
            print(f"Error saving settings: {e}")
    
    def is_token_available(self) -> bool:
        """Check if Discogs token is available"""
        return self.get_discogs_token() is not None