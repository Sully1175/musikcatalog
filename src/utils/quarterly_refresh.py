import threading
import time
import sqlite3
from datetime import datetime, timedelta
from PyQt6.QtCore import QThread, pyqtSignal, QTimer
from src.utils.enrichment_manager import EnrichmentManager
from src.database.database_manager import DatabaseManager

class QuarterlyRefreshWorker(QThread):
    """Background worker for quarterly price refreshes"""
    refresh_started = pyqtSignal()
    refresh_completed = pyqtSignal(int)  # Number of items refreshed
    refresh_error = pyqtSignal(str)  # Error message
    
    def __init__(self, db_manager: DatabaseManager):
        super().__init__()
        self.db_manager = db_manager
        self.enrichment_manager = EnrichmentManager(db_manager)
        self.is_running = False
    
    def start_quarterly_refresh(self):
        """Start quarterly refresh process"""
        if not self.is_running:
            self.is_running = True
            self.start()
    
    def stop(self):
        """Stop the worker"""
        self.is_running = False
        self.wait()
    
    def run(self):
        """Main quarterly refresh logic"""
        try:
            self.refresh_started.emit()
            
            # Get collection items that need pricing refresh
            items_to_refresh = self._get_items_needing_refresh()
            
            if not items_to_refresh:
                self.refresh_completed.emit(0)
                return
            
            # Process each item
            refreshed_count = 0
            for item in items_to_refresh:
                if not self.is_running:
                    break
                
                release_mbid = item.get('release_mbid')
                if release_mbid:
                    # Check if it has pricing data and when it was last updated
                    if self._should_refresh_pricing(release_mbid):
                        self.enrichment_manager.refresh_pricing(release_mbid, item)
                        refreshed_count += 1
                    
                    # Small delay between items to respect rate limits
                    time.sleep(2)
            
            self.refresh_completed.emit(refreshed_count)
            
        except Exception as e:
            self.refresh_error.emit(f"Quarterly refresh error: {str(e)}")
        finally:
            self.is_running = False
    
    def _get_items_needing_refresh(self) -> list:
        """Get items from collection that need pricing refresh"""
        try:
            collection = self.db_manager.get_collection()
            return collection
        except Exception:
            return []
    
    def _should_refresh_pricing(self, release_mbid: str) -> bool:
        """Check if pricing data needs refresh (older than 3 months)"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT last_updated FROM discogs_data WHERE release_mbid = ?
                ''', (release_mbid,))
                row = cursor.fetchone()
                
                if not row or not row[0]:
                    # No pricing data, should refresh
                    return True
                
                # Check if last_updated is older than 3 months
                try:
                    last_updated = datetime.fromisoformat(row[0].replace('Z', '+00:00'))
                    three_months_ago = datetime.now() - timedelta(days=90)
                    return last_updated < three_months_ago
                except:
                    # Invalid date format, should refresh
                    return True
                    
        except Exception:
            # Error checking, should refresh
            return True

class QuarterlyRefreshManager:
    """Manager for quarterly price refresh scheduling"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.worker = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_and_start_refresh)
        
        # Check daily
        self.timer.start(24 * 60 * 60 * 1000)  # 24 hours in milliseconds
        
        # Also check on startup after a delay
        QTimer.singleShot(60 * 1000, self.check_and_start_refresh)  # 1 minute after startup
    
    def check_and_start_refresh(self):
        """Check if quarterly refresh is needed and start if so"""
        if self._should_run_quarterly_refresh():
            if not self.worker or not self.worker.isRunning():
                self.worker = QuarterlyRefreshWorker(self.db_manager)
                self.worker.refresh_completed.connect(self.on_refresh_completed)
                self.worker.refresh_error.connect(self.on_refresh_error)
                self.worker.start_quarterly_refresh()
    
    def _should_run_quarterly_refresh(self) -> bool:
        """Check if quarterly refresh should run based on last run time"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                
                # Create settings table if it doesn't exist
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS app_settings (
                        key TEXT PRIMARY KEY,
                        value TEXT,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Get last quarterly refresh date
                cursor.execute('''
                    SELECT value FROM app_settings WHERE key = 'last_quarterly_refresh'
                ''')
                row = cursor.fetchone()
                
                if not row or not row[0]:
                    # Never run before
                    return True
                
                try:
                    last_refresh = datetime.fromisoformat(row[0].replace('Z', '+00:00'))
                    three_months_ago = datetime.now() - timedelta(days=90)
                    return last_refresh < three_months_ago
                except:
                    # Invalid date format
                    return True
                    
        except Exception:
            # Error checking, run refresh to be safe
            return True
    
    def on_refresh_completed(self, count: int):
        """Handle quarterly refresh completion"""
        # Update last refresh date
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO app_settings (key, value, updated_at)
                    VALUES ('last_quarterly_refresh', ?, CURRENT_TIMESTAMP)
                ''', (datetime.now().isoformat(),))
                conn.commit()
        except Exception:
            pass
        
        print(f"Quarterly refresh completed. Refreshed {count} items.")
    
    def on_refresh_error(self, error: str):
        """Handle quarterly refresh errors"""
        print(f"Quarterly refresh error: {error}")
    
    def stop(self):
        """Stop the quarterly refresh manager"""
        self.timer.stop()
        if self.worker and self.worker.isRunning():
            self.worker.stop()