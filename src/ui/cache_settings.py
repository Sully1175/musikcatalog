import os
from typing import Dict, Any
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QSlider, QGroupBox, QProgressBar,
                             QMessageBox, QSpinBox)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from src.utils.artwork_manager import ArtworkManager
from src.settings.token_manager import TokenManager

class CacheCleanupWorker(QThread):
    progress_updated = pyqtSignal(int, str)
    cleanup_completed = pyqtSignal(int, int, int)  # unused_files, space_freed_mb, total_files
    
    def __init__(self, artwork_manager: ArtworkManager, db_manager):
        super().__init__()
        self.artwork_manager = artwork_manager
        self.db_manager = db_manager
        self.is_running = False
    
    def run(self):
        """Run cache cleanup"""
        self.is_running = True
        
        try:
            self.progress_updated.emit(10, "Getting collection MBIDs...")
            
            # Get all MBIDs in collection
            collection = self.db_manager.get_collection()
            used_mbids = set()
            for item in collection:
                mbid = item.get('release_mbid')
                if mbid:
                    used_mbids.add(mbid)
            
            self.progress_updated.emit(30, "Removing unused artwork files...")
            
            # Remove unused artwork
            unused_count = self.artwork_manager.cleanup_unused_artwork(used_mbids)
            
            self.progress_updated.emit(60, "Checking cache size...")
            
            # Get initial cache info
            cache_size_before = self.artwork_manager.get_cache_size_mb()
            
            self.progress_updated.emit(70, "Enforcing cache size limit...")
            
            # Enforce cache limit
            size_removed = self.artwork_manager.enforce_cache_limit()
            
            self.progress_updated.emit(90, "Counting total files...")
            
            # Count total files
            total_files = 0
            cache_dir = self.artwork_manager.cache_dir
            if os.path.exists(cache_dir):
                for filename in os.listdir(cache_dir):
                    if os.path.isfile(os.path.join(cache_dir, filename)):
                        total_files += 1
            
            # Calculate space freed
            cache_size_after = self.artwork_manager.get_cache_size_mb()
            space_freed = cache_size_before - cache_size_after
            
            self.progress_updated.emit(100, "Cleanup completed")
            self.cleanup_completed.emit(unused_count, int(space_freed), total_files)
            
        except Exception as e:
            print(f"Cache cleanup error: {e}")
        finally:
            self.is_running = False
    
    def stop(self):
        """Stop cleanup process"""
        self.is_running = False

class CacheSettingsWidget(QWidget):
    settings_changed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.artwork_manager = ArtworkManager()
        self.token_manager = TokenManager()
        self.db_manager = None
        self.cleanup_worker = None
        self.init_ui()
        self.update_cache_info()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Cache Information
        info_group = QGroupBox("Cache Information")
        info_layout = QVBoxLayout(info_group)
        
        # Cache size display
        size_layout = QHBoxLayout()
        size_layout.addWidget(QLabel("Current Cache Size:"))
        self.cache_size_label = QLabel("Calculating...")
        size_layout.addWidget(self.cache_size_label)
        size_layout.addStretch()
        info_layout.addLayout(size_layout)
        
        # File count display
        files_layout = QHBoxLayout()
        files_layout.addWidget(QLabel("Total Files:"))
        self.file_count_label = QLabel("Calculating...")
        files_layout.addWidget(self.file_count_label)
        files_layout.addStretch()
        info_layout.addLayout(files_layout)
        
        layout.addWidget(info_group)
        
        # Cache Settings
        settings_group = QGroupBox("Cache Settings")
        settings_layout = QVBoxLayout(settings_group)
        
        # Artwork quality
        quality_layout = QHBoxLayout()
        quality_layout.addWidget(QLabel("Artwork Quality:"))
        self.quality_slider = QSlider(Qt.Orientation.Horizontal)
        self.quality_slider.setRange(50, 100)
        self.quality_slider.setValue(75)
        self.quality_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.quality_slider.setTickInterval(10)
        self.quality_slider.valueChanged.connect(self.on_quality_changed)
        quality_layout.addWidget(self.quality_slider)
        self.quality_label = QLabel("75%")
        quality_layout.addWidget(self.quality_label)
        settings_layout.addLayout(quality_layout)
        
        # Max cache size
        max_size_layout = QHBoxLayout()
        max_size_layout.addWidget(QLabel("Max Cache Size (MB):"))
        self.max_size_spinbox = QSpinBox()
        self.max_size_spinbox.setRange(10, 1000)
        self.max_size_spinbox.setValue(100)
        self.max_size_spinbox.setSuffix(" MB")
        self.max_size_spinbox.valueChanged.connect(self.on_max_size_changed)
        max_size_layout.addWidget(self.max_size_spinbox)
        max_size_layout.addStretch()
        settings_layout.addLayout(max_size_layout)
        
        layout.addWidget(settings_group)
        
        # Cache Actions
        actions_group = QGroupBox("Cache Actions")
        actions_layout = QVBoxLayout(actions_group)
        
        # Manual cleanup button
        self.cleanup_button = QPushButton("Clean Up Cache")
        self.cleanup_button.clicked.connect(self.start_cleanup)
        actions_layout.addWidget(self.cleanup_button)
        
        # Progress bar (hidden initially)
        self.cleanup_progress = QProgressBar()
        self.cleanup_progress.setVisible(False)
        actions_layout.addWidget(self.cleanup_progress)
        
        # Status label
        self.cleanup_status = QLabel("")
        self.cleanup_status.setWordWrap(True)
        actions_layout.addWidget(self.cleanup_status)
        
        layout.addWidget(actions_group)
        
        # Discogs Token Status
        token_group = QGroupBox("Discogs Token Status")
        token_layout = QVBoxLayout(token_group)
        
        # Token status display
        token_status_layout = QHBoxLayout()
        token_status_layout.addWidget(QLabel("Token Status:"))
        self.token_status_label = QLabel("Checking...")
        token_status_layout.addWidget(self.token_status_label)
        token_status_layout.addStretch()
        token_layout.addLayout(token_status_layout)
        
        # Token masked display
        token_display_layout = QHBoxLayout()
        token_display_layout.addWidget(QLabel("Current Token:"))
        self.token_display_label = QLabel("Not configured")
        token_display_layout.addWidget(self.token_display_label)
        token_display_layout.addStretch()
        token_layout.addLayout(token_display_layout)
        
        layout.addWidget(token_group)
        
        # Apply dark theme
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #555555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QSlider::groove:horizontal {
                background-color: #404040;
                height: 6px;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background-color: #4a90e2;
                width: 18px;
                height: 18px;
                border-radius: 9px;
                margin: -6px 0;
            }
            QSpinBox {
                background-color: #404040;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 4px;
            }
            QProgressBar {
                background-color: #404040;
                border: 1px solid #555555;
                border-radius: 3px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #4a90e2;
                border-radius: 2px;
            }
            QLabel {
                color: #ffffff;
            }
            QPushButton {
                background-color: #4a90e2;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5ba0f2;
            }
            QPushButton:pressed {
                background-color: #3a80d2;
            }
            QPushButton:disabled {
                background-color: #666666;
                color: #999999;
            }
        """)
    
    def set_database_manager(self, db_manager):
        """Set database manager reference"""
        self.db_manager = db_manager
    
    def update_cache_info(self):
        """Update cache information display"""
        try:
            # Get cache size
            cache_size_mb = self.artwork_manager.get_cache_size_mb()
            self.cache_size_label.setText(f"{cache_size_mb:.1f} MB")
            
            # Get file count
            file_count = 0
            cache_dir = self.artwork_manager.cache_dir
            if os.path.exists(cache_dir):
                for filename in os.listdir(cache_dir):
                    if os.path.isfile(os.path.join(cache_dir, filename)):
                        file_count += 1
            self.file_count_label.setText(str(file_count))
            
            # Update max size spinbox
            self.max_size_spinbox.setValue(int(self.artwork_manager.max_cache_size_mb))
            
        except Exception as e:
            print(f"Error updating cache info: {e}")
    
    def update_token_status(self):
        """Update Discogs token status"""
        try:
            if self.token_manager.is_token_available():
                masked_token = self.token_manager.get_masked_token()
                self.token_status_label.setText("Configured ✅")
                self.token_status_label.setStyleSheet("color: #4caf50;")
                self.token_display_label.setText(masked_token or "Available")
            else:
                self.token_status_label.setText("Not configured ❌")
                self.token_status_label.setStyleSheet("color: #f44336;")
                self.token_display_label.setText("Not configured")
        except Exception as e:
            print(f"Error updating token status: {e}")
    
    def on_quality_changed(self, value):
        """Handle quality slider change"""
        self.quality_label.setText(f"{value}%")
        self.artwork_manager.quality = value
        self.settings_changed.emit()
    
    def on_max_size_changed(self, value):
        """Handle max cache size change"""
        self.artwork_manager.max_cache_size_mb = value
        self.settings_changed.emit()
    
    def start_cleanup(self):
        """Start cache cleanup process"""
        if not self.db_manager:
            QMessageBox.warning(self, "Error", "Database manager not available")
            return
        
        # Update UI
        self.cleanup_button.setEnabled(False)
        self.cleanup_progress.setVisible(True)
        self.cleanup_progress.setValue(0)
        self.cleanup_status.setText("Starting cleanup...")
        
        # Start cleanup worker
        self.cleanup_worker = CacheCleanupWorker(self.artwork_manager, self.db_manager)
        
        self.cleanup_worker.progress_updated.connect(self.on_cleanup_progress)
        self.cleanup_worker.cleanup_completed.connect(self.on_cleanup_completed)
        self.cleanup_worker.start()
    
    def on_cleanup_progress(self, progress: int, message: str):
        """Handle cleanup progress"""
        self.cleanup_progress.setValue(progress)
        self.cleanup_status.setText(message)
    
    def on_cleanup_completed(self, unused_files: int, space_freed: int, total_files: int):
        """Handle cleanup completion"""
        # Update UI
        self.cleanup_button.setEnabled(True)
        self.cleanup_progress.setVisible(False)
        
        # Show results
        result_message = f"Cleanup completed:\n"
        result_message += f"• Removed {unused_files} unused files\n"
        result_message += f"• Freed {space_freed:.1f} MB of space\n"
        result_message += f"• {total_files} files remaining"
        
        QMessageBox.information(self, "Cleanup Complete", result_message)
        
        # Update cache info
        self.update_cache_info()
        
        # Reset status
        self.cleanup_status.setText("")
        
        # Cleanup worker
        if self.cleanup_worker:
            self.cleanup_worker.deleteLater()
            self.cleanup_worker = None