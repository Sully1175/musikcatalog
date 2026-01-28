import time
import sqlite3
import threading
from typing import Dict, Any, Optional, Callable
from datetime import datetime, timedelta
from PyQt6.QtCore import QThread, pyqtSignal, QObject

from src.settings.token_manager import TokenManager
from src.api.discogs_client import DiscogsClient
from src.utils.artwork_manager import ArtworkManager
from src.utils.error_handling import ErrorLogger, ErrorRecoveryManager, DataIntegrityChecker

class RetryTask:
    def __init__(self, task_type: str, release_mbid: str, data: Dict[str, Any], 
                 max_retries: int = 5, retry_delays: list = None):
        self.task_type = task_type  # 'pricing', 'artwork'
        self.release_mbid = release_mbid
        self.data = data
        self.max_retries = max_retries
        self.retry_count = 0
        self.next_retry_time = None
        self.last_error = None
        
        # Default retry delays: 1min, 5min, 15min, 1hr, 6hr
        self.retry_delays = retry_delays or [60, 300, 900, 3600, 21600]
        
        if self.retry_count < len(self.retry_delays):
            delay_seconds = self.retry_delays[self.retry_count]
            self.next_retry_time = datetime.now() + timedelta(seconds=delay_seconds)
    
    def should_retry(self) -> bool:
        """Check if task should be retried"""
        return self.retry_count < self.max_retries
    
    def increment_retry(self, error_message: str = None):
        """Increment retry count and schedule next retry"""
        self.retry_count += 1
        self.last_error = error_message
        
        if self.should_retry():
            delay_seconds = self.retry_delays[self.retry_count - 1]
            self.next_retry_time = datetime.now() + timedelta(seconds=delay_seconds)
        else:
            self.next_retry_time = None
    
    def is_ready_for_retry(self) -> bool:
        """Check if task is ready for retry"""
        if not self.next_retry_time:
            return False
        return datetime.now() >= self.next_retry_time

class EnrichmentWorker(QThread):
    task_completed = pyqtSignal(str, str, dict)  # release_mbid, task_type, result
    task_failed = pyqtSignal(str, str, str)  # release_mbid, task_type, error
    progress_updated = pyqtSignal(str, str)  # message, release_mbid
    
    def __init__(self):
        super().__init__()
        self.token_manager = TokenManager()
        self.artwork_manager = ArtworkManager()
        self.current_tasks = []
        self.is_running = False
        self.db_path = None
    
    def set_database_path(self, db_path: str):
        """Set database path for operations"""
        self.db_path = db_path
    
    def add_task(self, task: RetryTask):
        """Add a task to the queue"""
        self.current_tasks.append(task)
        if not self.is_running:
            self.start()
    
    def stop(self):
        """Stop the worker"""
        self.is_running = False
        self.wait()
    
    def run(self):
        """Main worker loop"""
        self.is_running = True
        
        while self.is_running:
            tasks_to_process = []
            tasks_to_retry = []
            
            # Separate tasks ready for processing and those needing retry
            for task in self.current_tasks:
                if task.is_ready_for_retry():
                    tasks_to_process.append(task)
                elif task.should_retry():
                    tasks_to_retry.append(task)
            
            # Process ready tasks
            for task in tasks_to_process:
                try:
                    self.progress_updated.emit(f"Processing {task.task_type}", task.release_mbid)
                    result = self._process_task(task)
                    
                    if result:
                        self.task_completed.emit(task.release_mbid, task.task_type, result)
                        self.current_tasks.remove(task)
                    else:
                        # Task failed, schedule retry
                        task.increment_retry("Processing failed")
                        if task.should_retry():
                            tasks_to_retry.append(task)
                        else:
                            # Max retries reached
                            self.task_failed.emit(task.release_mbid, task.task_type, 
                                               f"Max retries reached. Last error: {task.last_error}")
                            self.current_tasks.remove(task)
                
                except Exception as e:
                    # Exception occurred
                    task.increment_retry(str(e))
                    if task.should_retry():
                        tasks_to_retry.append(task)
                    else:
                        self.task_failed.emit(task.release_mbid, task.task_type, 
                                           f"Max retries reached. Last error: {str(e)}")
                        self.current_tasks.remove(task)
            
            # Keep tasks that need retry
            self.current_tasks = tasks_to_retry
            
            # Sleep before next iteration
            self.msleep(1000)  # Check every second
    
    def _process_task(self, task: RetryTask) -> Optional[Dict[str, Any]]:
        """Process a single enrichment task"""
        token = self.token_manager.get_discogs_token()
        if not token:
            raise Exception("No Discogs token available")
        
        discogs_client = DiscogsClient(token)
        
        if task.task_type == 'pricing':
            return self._process_pricing_task(discogs_client, task)
        elif task.task_type == 'artwork':
            return self._process_artwork_task(discogs_client, task)
        else:
            raise Exception(f"Unknown task type: {task.task_type}")
    
    def _process_pricing_task(self, discogs_client: DiscogsClient, task: RetryTask) -> Optional[Dict[str, Any]]:
        """Process pricing enrichment task"""
        try:
            # Get release data from task
            release_data = task.data
            artist = release_data.get('artist_name', '')
            title = release_data.get('release_title', '')
            year = release_data.get('release_year', '')
            
            # Find matching Discogs release
            discogs_id = discogs_client.find_discogs_release(artist, title, year)
            if not discogs_id:
                raise Exception("No matching Discogs release found")
            
            # Get pricing data
            pricing_data = discogs_client.extract_pricing_data(discogs_id)
            if not pricing_data:
                raise Exception("No pricing data available")
            
            # Add timestamp
            pricing_data['last_updated'] = datetime.now().isoformat()
            
            # Save to database
            if self.db_path:
                self._save_pricing_data(task.release_mbid, pricing_data)
            
            return pricing_data
            
        except Exception as e:
            raise Exception(f"Pricing task failed: {str(e)}")
    
    def _process_artwork_task(self, discogs_client: DiscogsClient, task: RetryTask) -> Optional[Dict[str, Any]]:
        """Process artwork enrichment task"""
        try:
            # Get release data from task
            release_data = task.data
            artist = release_data.get('artist_name', '')
            title = release_data.get('release_title', '')
            year = release_data.get('release_year', '')
            
            # Find matching Discogs release
            discogs_id = discogs_client.find_discogs_release(artist, title, year)
            if not discogs_id:
                raise Exception("No matching Discogs release found")
            
            # Get primary image URL
            image_url = discogs_client.get_primary_image(discogs_id)
            if not image_url:
                raise Exception("No artwork available")
            
            # Download and process artwork
            artwork_path = self.artwork_manager.download_and_process_artwork(image_url, task.release_mbid)
            if not artwork_path:
                raise Exception("Failed to download artwork")
            
            # Get artwork info
            artwork_info = self.artwork_manager.get_artwork_info(task.release_mbid)
            if not artwork_info:
                raise Exception("Failed to process artwork info")
            
            # Add timestamp
            artwork_info['last_updated'] = datetime.now().isoformat()
            
            # Save to database
            if self.db_path:
                self._save_artwork_data(task.release_mbid, artwork_info)
            
            return artwork_info
            
        except Exception as e:
            raise Exception(f"Artwork task failed: {str(e)}")
    
    def _save_pricing_data(self, release_mbid: str, pricing_data: Dict[str, Any]):
        """Save pricing data to database"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO discogs_data 
                    (release_mbid, discogs_id, low_price, median_price, high_price, currency, last_updated)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    release_mbid,
                    pricing_data.get('discogs_id'),
                    pricing_data.get('low_price'),
                    pricing_data.get('median_price'),
                    pricing_data.get('high_price'),
                    pricing_data.get('currency'),
                    pricing_data.get('last_updated')
                ))
                conn.commit()
        except Exception as e:
            raise Exception(f"Failed to save pricing data: {str(e)}")
    
    def _save_artwork_data(self, release_mbid: str, artwork_info: Dict[str, Any]):
        """Save artwork data to database"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO artwork_cache 
                    (release_mbid, image_path, image_size, format, added_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (
                    release_mbid,
                    artwork_info.get('path'),
                    artwork_info.get('size'),
                    artwork_info.get('format'),
                    artwork_info.get('last_updated')
                ))
                conn.commit()
        except Exception as e:
            raise Exception(f"Failed to save artwork data: {str(e)}")

class EnrichmentManager(QObject):
    """High-level enrichment manager"""
    enrichment_completed = pyqtSignal(str, str, dict)  # release_mbid, task_type, result
    enrichment_failed = pyqtSignal(str, str, str)  # release_mbid, task_type, error
    progress_updated = pyqtSignal(str)  # message
    
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.worker = EnrichmentWorker()
        self.token_manager = TokenManager()
        
        # Connect worker signals
        self.worker.task_completed.connect(self._on_task_completed)
        self.worker.task_failed.connect(self._on_task_failed)
        self.worker.progress_updated.connect(self._on_progress_updated)
        
        # Set database path
        self.worker.set_database_path(db_manager.personal_db_path)
        
        # Start worker
        self.worker.start()
    
    def enrich_new_release(self, release_data: Dict[str, Any]):
        """Enrich a newly added release"""
        release_mbid = release_data.get('release_mbid')
        if not release_mbid:
            return
        
        # Check if token is available
        if not self.token_manager.is_token_available():
            self.progress_updated.emit("Discogs token not configured - skipping enrichment")
            return
        
        # Add pricing task
        pricing_task = RetryTask('pricing', release_mbid, release_data)
        self.worker.add_task(pricing_task)
        
        # Add artwork task
        artwork_task = RetryTask('artwork', release_mbid, release_data)
        self.worker.add_task(artwork_task)
    
    def refresh_pricing(self, release_mbid: str, release_data: Dict[str, Any]):
        """Refresh pricing for existing release"""
        if not self.token_manager.is_token_available():
            return
        
        pricing_task = RetryTask('pricing', release_mbid, release_data, max_retries=3)
        self.worker.add_task(pricing_task)
    
    def retry_failed_tasks(self):
        """Retry all failed tasks"""
        # This would require tracking failed tasks separately
        pass
    
    def _on_task_completed(self, release_mbid: str, task_type: str, result: Dict[str, Any]):
        """Handle task completion"""
        self.enrichment_completed.emit(release_mbid, task_type, result)
    
    def _on_task_failed(self, release_mbid: str, task_type: str, error: str):
        """Handle task failure"""
        self.enrichment_failed.emit(release_mbid, task_type, error)
    
    def _on_progress_updated(self, message: str, release_mbid: str):
        """Handle progress updates"""
        self.progress_updated.emit(message)
    
    def cleanup(self):
        """Cleanup resources"""
        self.worker.stop()