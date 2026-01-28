import csv
import json
import os
import sqlite3
from datetime import datetime
from typing import List, Dict, Any, Optional
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QComboBox, QCheckBox, QFileDialog,
                             QMessageBox, QProgressBar, QTextEdit, QGroupBox)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from src.database.database_manager import DatabaseManager
from src.settings.token_manager import TokenManager
from src.utils.artwork_manager import ArtworkManager

class ExportWorker(QThread):
    progress_updated = pyqtSignal(int, str)  # progress, message
    export_completed = pyqtSignal(str)  # file path
    export_failed = pyqtSignal(str)  # error message
    
    def __init__(self, db_manager: DatabaseManager, export_format: str, 
                 include_artwork: bool, file_path: str):
        super().__init__()
        self.db_manager = db_manager
        self.export_format = export_format
        self.include_artwork = include_artwork
        self.file_path = file_path
    
    def run(self):
        try:
            if self.export_format == 'csv':
                self._export_csv()
            elif self.export_format == 'json':
                self._export_json()
            
            self.export_completed.emit(self.file_path)
            
        except Exception as e:
            self.export_failed.emit(f"Export failed: {str(e)}")
    
    def _export_csv(self):
        """Export collection to CSV format"""
        self.progress_updated.emit(10, "Loading collection data...")
        
        # Get collection with all metadata
        collection_data = self._get_full_collection_data()
        
        self.progress_updated.emit(30, "Preparing CSV structure...")
        
        # Define CSV headers
        headers = [
            'release_mbid', 'release_group_mbid', 'artist_name', 'release_title',
            'release_year', 'format', 'rating', 'notes', 'added_at', 'last_enriched',
            'discogs_id', 'low_price', 'median_price', 'high_price', 'currency',
            'price_last_updated', 'artwork_path', 'artwork_format', 'artwork_size'
        ]
        
        self.progress_updated.emit(50, "Writing CSV file...")
        
        with open(self.file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=headers)
            writer.writeheader()
            
            for i, item in enumerate(collection_data):
                writer.writerow(item)
                progress = 50 + (i * 40 // len(collection_data))
                self.progress_updated.emit(progress, f"Writing item {i+1}/{len(collection_data)}")
        
        self.progress_updated.emit(100, "CSV export completed")
    
    def _export_json(self):
        """Export collection to JSON format"""
        self.progress_updated.emit(10, "Loading collection data...")
        
        # Get collection with all metadata
        collection_data = self._get_full_collection_data()
        
        self.progress_updated.emit(30, "Preparing JSON structure...")
        
        # Create export structure
        export_data = {
            'export_info': {
                'version': '3.0',
                'export_date': datetime.now().isoformat(),
                'total_items': len(collection_data),
                'format': 'json',
                'includes_artwork': self.include_artwork
            },
            'collection': collection_data,
            'settings': self._get_export_settings(),
            'statistics': self._get_collection_statistics(collection_data)
        }
        
        self.progress_updated.emit(50, "Writing JSON file...")
        
        with open(self.file_path, 'w', encoding='utf-8') as jsonfile:
            json.dump(export_data, jsonfile, indent=2, ensure_ascii=False)
        
        self.progress_updated.emit(100, "JSON export completed")
    
    def _get_full_collection_data(self) -> List[Dict[str, Any]]:
        """Get collection data with all metadata"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                # Get collection with pricing and artwork data
                cursor.execute('''
                    SELECT 
                        pc.*,
                        dd.discogs_id, dd.low_price, dd.median_price, dd.high_price, 
                        dd.currency, dd.last_updated as price_last_updated,
                        ac.image_path as artwork_path, ac.format as artwork_format, 
                        ac.image_size as artwork_size
                    FROM personal_collection pc
                    LEFT JOIN discogs_data dd ON pc.release_mbid = dd.release_mbid
                    LEFT JOIN artwork_cache ac ON pc.release_mbid = ac.release_mbid
                    ORDER BY pc.added_at DESC
                ''')
                
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
                
        except Exception as e:
            raise Exception(f"Error loading collection data: {str(e)}")
    
    def _get_export_settings(self) -> Dict[str, Any]:
        """Get app settings for export"""
        settings = {}
        
        try:
            # Get token status
            token_manager = TokenManager()
            settings['discogs_token_configured'] = token_manager.is_token_available()
            
            # Get cache settings
            artwork_manager = ArtworkManager()
            settings['cache_size_mb'] = artwork_manager.get_cache_size_mb()
            settings['max_cache_size_mb'] = artwork_manager.max_cache_size_mb
            
        except Exception:
            pass
        
        return settings
    
    def _get_collection_statistics(self, collection_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate collection statistics"""
        stats = {
            'total_items': len(collection_data),
            'formats': {},
            'rating_distribution': {},
            'items_with_pricing': 0,
            'items_with_artwork': 0,
            'items_with_notes': 0
        }
        
        for item in collection_data:
            # Format distribution
            format_str = item.get('format', 'Unknown')
            stats['formats'][format_str] = stats['formats'].get(format_str, 0) + 1
            
            # Rating distribution
            rating = item.get('rating')
            if rating:
                rating_key = f"{rating}/5"
                stats['rating_distribution'][rating_key] = stats['rating_distribution'].get(rating_key, 0) + 1
            
            # Pricing availability
            if item.get('median_price'):
                stats['items_with_pricing'] += 1
            
            # Artwork availability
            if item.get('artwork_path'):
                stats['items_with_artwork'] += 1
            
            # Notes availability
            if item.get('notes'):
                stats['items_with_notes'] += 1
        
        return stats

class ImportWorker(QThread):
    progress_updated = pyqtSignal(int, str)  # progress, message
    import_completed = pyqtSignal(int)  # number of items imported
    import_failed = pyqtSignal(str)  # error message
    
    def __init__(self, db_manager: DatabaseManager, file_path: str):
        super().__init__()
        self.db_manager = db_manager
        self.file_path = file_path
    
    def run(self):
        try:
            if self.file_path.endswith('.json'):
                imported_count = self._import_json()
            elif self.file_path.endswith('.csv'):
                imported_count = self._import_csv()
            else:
                raise Exception("Unsupported file format")
            
            self.import_completed.emit(imported_count)
            
        except Exception as e:
            self.import_failed.emit(f"Import failed: {str(e)}")
    
    def _import_json(self) -> int:
        """Import collection from JSON file"""
        self.progress_updated.emit(10, "Reading JSON file...")
        
        with open(self.file_path, 'r', encoding='utf-8') as jsonfile:
            data = json.load(jsonfile)
        
        collection_data = data.get('collection', [])
        
        self.progress_updated.emit(30, f"Preparing to import {len(collection_data)} items...")
        
        imported_count = 0
        for i, item in enumerate(collection_data):
            if self._import_item(item):
                imported_count += 1
            
            progress = 30 + (i * 60 // len(collection_data))
            self.progress_updated.emit(progress, f"Importing item {i+1}/{len(collection_data)}")
        
        self.progress_updated.emit(100, f"Import completed: {imported_count} items")
        return imported_count
    
    def _import_csv(self) -> int:
        """Import collection from CSV file"""
        self.progress_updated.emit(10, "Reading CSV file...")
        
        imported_count = 0
        with open(self.file_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            rows = list(reader)
            
            self.progress_updated.emit(30, f"Preparing to import {len(rows)} items...")
            
            for i, row in enumerate(rows):
                if self._import_item(row):
                    imported_count += 1
                
                progress = 30 + (i * 60 // len(rows))
                self.progress_updated.emit(progress, f"Importing item {i+1}/{len(rows)}")
        
        self.progress_updated.emit(100, f"Import completed: {imported_count} items")
        return imported_count
    
    def _import_item(self, item_data: Dict[str, Any]) -> bool:
        """Import a single collection item"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                
                # Check if item already exists
                release_mbid = item_data.get('release_mbid')
                if release_mbid:
                    cursor.execute('SELECT 1 FROM personal_collection WHERE release_mbid = ?', (release_mbid,))
                    if cursor.fetchone():
                        return False  # Skip existing items
                
                # Insert personal collection data
                cursor.execute('''
                    INSERT OR REPLACE INTO personal_collection (
                        release_mbid, release_group_mbid, artist_name, release_title,
                        release_year, format, rating, notes, added_at, last_enriched
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    item_data.get('release_mbid'),
                    item_data.get('release_group_mbid'),
                    item_data.get('artist_name'),
                    item_data.get('release_title'),
                    item_data.get('release_year'),
                    item_data.get('format'),
                    item_data.get('rating'),
                    item_data.get('notes'),
                    item_data.get('added_at') or datetime.now().isoformat(),
                    item_data.get('last_enriched')
                ))
                
                # Insert pricing data if available
                if item_data.get('discogs_id'):
                    cursor.execute('''
                        INSERT OR REPLACE INTO discogs_data (
                            release_mbid, discogs_id, low_price, median_price, high_price,
                            currency, last_updated
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        release_mbid,
                        item_data.get('discogs_id'),
                        item_data.get('low_price'),
                        item_data.get('median_price'),
                        item_data.get('high_price'),
                        item_data.get('currency'),
                        item_data.get('price_last_updated')
                    ))
                
                # Insert artwork data if available
                if item_data.get('artwork_path'):
                    cursor.execute('''
                        INSERT OR REPLACE INTO artwork_cache (
                            release_mbid, image_path, image_size, format, added_at
                        ) VALUES (?, ?, ?, ?, ?)
                    ''', (
                        release_mbid,
                        item_data.get('artwork_path'),
                        item_data.get('artwork_size'),
                        item_data.get('artwork_format'),
                        datetime.now().isoformat()
                    ))
                
                conn.commit()
                return True
                
        except Exception as e:
            print(f"Error importing item: {e}")
            return False

class ExportImportDialog(QDialog):
    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.export_worker = None
        self.import_worker = None
        self.init_ui()
    
    def init_ui(self):
        self.setWindowTitle("Export / Backup Collection")
        self.setModal(True)
        self.resize(500, 400)
        
        layout = QVBoxLayout(self)
        
        # Export section
        export_group = QGroupBox("Export Collection")
        export_layout = QVBoxLayout(export_group)
        
        # Format selection
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["CSV", "JSON"])
        format_layout.addWidget(self.format_combo)
        format_layout.addStretch()
        export_layout.addLayout(format_layout)
        
        # Options
        self.include_artwork_checkbox = QCheckBox("Include artwork references")
        self.include_artwork_checkbox.setChecked(True)
        export_layout.addWidget(self.include_artwork_checkbox)
        
        # Export button
        self.export_button = QPushButton("Export Collection")
        self.export_button.clicked.connect(self.start_export)
        export_layout.addWidget(self.export_button)
        
        layout.addWidget(export_group)
        
        # Import section
        import_group = QGroupBox("Import Collection")
        import_layout = QVBoxLayout(import_group)
        
        # Import button
        self.import_button = QPushButton("Import from File")
        self.import_button.clicked.connect(self.start_import)
        import_layout.addWidget(self.import_button)
        
        # Import warning
        warning_label = QLabel("Note: Import will skip items that already exist in your collection.")
        warning_label.setStyleSheet("color: #ff9800; font-style: italic;")
        warning_label.setWordWrap(True)
        import_layout.addWidget(warning_label)
        
        layout.addWidget(import_group)
        
        # Progress section
        progress_group = QGroupBox("Progress")
        progress_layout = QVBoxLayout(progress_group)
        
        self.progress_bar = QProgressBar()
        progress_layout.addWidget(self.progress_bar)
        
        self.progress_label = QLabel("Ready")
        progress_layout.addWidget(self.progress_label)
        
        layout.addWidget(progress_group)
        
        # Apply dark theme
        self.setStyleSheet("""
            QDialog {
                background-color: #2b2b2b;
                color: #ffffff;
            }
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
            QComboBox {
                background-color: #404040;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 4px;
            }
            QCheckBox {
                color: #ffffff;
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
        """)
    
    def start_export(self):
        """Start export process"""
        # Get file path
        format_ext = self.format_combo.currentText().lower()
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export Collection as {self.format_combo.currentText()}",
            f"music_collection_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{format_ext}",
            f"{self.format_combo.currentText()} files (*.{format_ext})"
        )
        
        if not file_path:
            return
        
        # Disable controls
        self.export_button.setEnabled(False)
        self.import_button.setEnabled(False)
        
        # Start export worker
        self.export_worker = ExportWorker(
            self.db_manager,
            self.format_combo.currentText().lower(),
            self.include_artwork_checkbox.isChecked(),
            file_path
        )
        
        self.export_worker.progress_updated.connect(self.on_progress_updated)
        self.export_worker.export_completed.connect(self.on_export_completed)
        self.export_worker.export_failed.connect(self.on_export_failed)
        self.export_worker.start()
    
    def start_import(self):
        """Start import process"""
        # Get file path
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Collection",
            "",
            "Supported files (*.csv *.json);;CSV files (*.csv);;JSON files (*.json)"
        )
        
        if not file_path:
            return
        
        # Disable controls
        self.export_button.setEnabled(False)
        self.import_button.setEnabled(False)
        
        # Start import worker
        self.import_worker = ImportWorker(self.db_manager, file_path)
        
        self.import_worker.progress_updated.connect(self.on_progress_updated)
        self.import_worker.import_completed.connect(self.on_import_completed)
        self.import_worker.import_failed.connect(self.on_import_failed)
        self.import_worker.start()
    
    def on_progress_updated(self, progress: int, message: str):
        """Handle progress updates"""
        self.progress_bar.setValue(progress)
        self.progress_label.setText(message)
    
    def on_export_completed(self, file_path: str):
        """Handle export completion"""
        QMessageBox.information(self, "Export Complete", 
                             f"Collection exported successfully to:\n{file_path}")
        self.reset_controls()
    
    def on_export_failed(self, error_message: str):
        """Handle export failure"""
        QMessageBox.critical(self, "Export Failed", error_message)
        self.reset_controls()
    
    def on_import_completed(self, imported_count: int):
        """Handle import completion"""
        QMessageBox.information(self, "Import Complete", 
                             f"Successfully imported {imported_count} items to your collection.")
        self.reset_controls()
        # Emit signal to refresh collection display
        self.parent().refresh_collection()
    
    def on_import_failed(self, error_message: str):
        """Handle import failure"""
        QMessageBox.critical(self, "Import Failed", error_message)
        self.reset_controls()
    
    def reset_controls(self):
        """Reset controls after operation"""
        self.export_button.setEnabled(True)
        self.import_button.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Ready")
        
        if self.export_worker:
            self.export_worker.deleteLater()
            self.export_worker = None
        
        if self.import_worker:
            self.import_worker.deleteLater()
            self.import_worker = None