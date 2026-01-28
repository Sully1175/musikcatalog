import logging
import traceback
from datetime import datetime
from typing import Dict, Any, Optional
from PyQt6.QtCore import QObject, pyqtSignal

class ErrorLogger(QObject):
    """Centralized error logging and user notification system"""
    error_occurred = pyqtSignal(str, str)  # error_type, message
    background_error = pyqtSignal(str, str)  # component, error_message
    
    def __init__(self):
        super().__init__()
        self.setup_logging()
        
        # Log file location
        self.log_file = None
        try:
            import os
            log_dir = os.path.join(os.path.expanduser("~"), ".music_collection")
            os.makedirs(log_dir, exist_ok=True)
            self.log_file = os.path.join(log_dir, "app_errors.log")
        except Exception:
            pass
    
    def setup_logging(self):
        """Setup Python logging system"""
        logging.basicConfig(
            level=logging.ERROR,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.log_file) if self.log_file else logging.NullHandler(),
                logging.StreamHandler()  # Also print to console
            ]
        )
        
        self.logger = logging.getLogger('MusicCollection')
    
    def log_error(self, error_type: str, error_message: str, component: str = None):
        """Log an error and emit signal"""
        # Log to file
        self.logger.error(f"[{error_type}] {component}: {error_message}")
        
        # Emit signal for UI notification
        if component:
            self.background_error.emit(component, error_message)
        else:
            self.error_occurred.emit(error_type, error_message)
    
    def log_background_error(self, component: str, error_message: str, exception: Exception = None):
        """Log background errors with full traceback"""
        if exception:
            full_error = f"{error_message}\nTraceback: {traceback.format_exc()}"
        else:
            full_error = error_message
        
        self.log_error("BACKGROUND", full_error, component)
    
    def log_api_error(self, api_name: str, error_message: str, status_code: int = None):
        """Log API-related errors"""
        error_type = f"API_{api_name.upper()}"
        if status_code:
            error_message = f"HTTP {status_code}: {error_message}"
        
        self.log_error(error_type, error_message, "API")
    
    def log_database_error(self, operation: str, error_message: str):
        """Log database-related errors"""
        self.log_error("DATABASE", f"{operation}: {error_message}", "Database")
    
    def log_ui_error(self, widget_name: str, error_message: str):
        """Log UI-related errors"""
        self.log_error("UI", f"{widget_name}: {error_message}", "UI")

class ErrorRecoveryManager(QObject):
    """Manages error recovery and resilience"""
    recovery_suggested = pyqtSignal(str, str)  # suggestion_type, suggestion_message
    
    def __init__(self, error_logger: ErrorLogger):
        super().__init__()
        self.error_logger = error_logger
        self.error_counts = {}  # Track error frequency
        self.network_errors = 0
        self.max_network_errors = 5
    
    def handle_background_error(self, component: str, error_message: str):
        """Handle background errors with recovery suggestions"""
        # Increment error tracking
        error_key = f"{component}:{error_message}"
        self.error_counts[error_key] = self.error_counts.get(error_key, 0) + 1
        
        # Network error handling
        if "network" in error_message.lower() or "connection" in error_message.lower():
            self.network_errors += 1
            
            if self.network_errors >= self.max_network_errors:
                self.recovery_suggested.emit(
                    "NETWORK_ISSUE", 
                    "Multiple network errors detected. Please check your internet connection."
                )
                return
        
        # API rate limiting
        if "rate limit" in error_message.lower() or "429" in error_message:
            self.recovery_suggested.emit(
                "RATE_LIMIT",
                "API rate limit exceeded. Please wait before trying again."
            )
            return
        
        # Discogs token issues
        if "token" in error_message.lower() or "401" in error_message:
            self.recovery_suggested.emit(
                "TOKEN_ISSUE",
                "Discogs token problem. Please check your token in Settings → API Configuration."
            )
            return
        
        # Database corruption prevention
        if "database" in error_message.lower() and ("corrupt" in error_message.lower() or "locked" in error_message.lower()):
            self.recovery_suggested.emit(
                "DATABASE_ISSUE",
                "Database access problem. Please restart the application."
            )
            return
        
        # Frequent component errors
        if self.error_counts[error_key] > 3:
            self.recovery_suggested.emit(
                "REPEATED_ERROR",
                f"Repeated error in {component}. Consider restarting the application."
            )
    
    def reset_error_tracking(self):
        """Reset error tracking (call on successful operations)"""
        self.network_errors = 0
        self.error_counts.clear()

class DataIntegrityChecker:
    """Ensures data integrity and prevents corruption"""
    
    def __init__(self, db_manager):
        self.db_manager = db_manager
    
    def validate_release_data(self, release_data: Dict[str, Any]) -> bool:
        """Validate release data before database operations"""
        required_fields = ['release_mbid', 'artist_name', 'release_title']
        
        # Check required fields
        for field in required_fields:
            if not release_data.get(field):
                return False
        
        # Validate MBID format (basic UUID format check)
        mbid = release_data.get('release_mbid', '')
        if not self._is_valid_mbid(mbid):
            return False
        
        # Validate numeric fields
        rating = release_data.get('rating')
        if rating and (not isinstance(rating, int) or rating < 1 or rating > 5):
            return False
        
        return True
    
    def _is_valid_mbid(self, mbid: str) -> bool:
        """Basic MBID format validation"""
        if not mbid:
            return False
        
        # Basic UUID format check
        import re
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        return bool(re.match(uuid_pattern, mbid.lower()))
    
    def backup_before_critical_operation(self) -> bool:
        """Create backup before critical database operations"""
        try:
            import os
            import sqlite3
            import shutil
            
            backup_dir = os.path.join(os.path.expanduser("~"), ".music_collection", "backups")
            os.makedirs(backup_dir, exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = os.path.join(backup_dir, f"personal_backup_{timestamp}.db")
            
            # Create backup
            shutil.copy2(self.db_manager.personal_db_path, backup_path)
            
            # Keep only last 5 backups
            self._cleanup_old_backups(backup_dir, 5)
            
            return True
            
        except Exception:
            return False
    
    def _cleanup_old_backups(self, backup_dir: str, keep_count: int):
        """Remove old backups, keeping only the most recent ones"""
        try:
            import os
            import glob
            
            backup_files = glob.glob(os.path.join(backup_dir, "personal_backup_*.db"))
            backup_files.sort(key=os.path.getmtime, reverse=True)
            
            # Remove oldest backups
            for backup_file in backup_files[keep_count:]:
                try:
                    os.remove(backup_file)
                except Exception:
                    pass
                    
        except Exception:
            pass

class OfflineModeManager(QObject):
    """Manages offline mode capabilities"""
    mode_changed = pyqtSignal(bool)  # is_offline
    
    def __init__(self):
        super().__init__()
        self.is_offline = False
        self.last_network_check = None
        self.network_check_interval = 30000  # 30 seconds
        
    def check_network_status(self) -> bool:
        """Check if network is available"""
        try:
            import httpx
            response = httpx.get("https://httpbin.org/get", timeout=5.0)
            return response.status_code == 200
        except Exception:
            return False
    
    def update_offline_status(self):
        """Update offline status"""
        is_now_offline = not self.check_network_status()
        
        if is_now_offline != self.is_offline:
            self.is_offline = is_now_offline
            self.mode_changed.emit(is_now_offline)
        
        self.last_network_check = datetime.now()
    
    def should_check_network(self) -> bool:
        """Check if network status check is needed"""
        if not self.last_network_check:
            return True
        
        import time
        time_since_check = (datetime.now() - self.last_network_check).total_seconds()
        return time_since_check >= self.network_check_interval
    
    def handle_offline_export(self, file_path: str, collection_data: list):
        """Handle export in offline mode"""
        try:
            # Allow basic CSV export in offline mode
            import csv
            
            with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
                if collection_data:
                    writer = csv.DictWriter(csvfile, fieldnames=collection_data[0].keys())
                    writer.writeheader()
                    writer.writerows(collection_data)
            
            return True
            
        except Exception as e:
            return False