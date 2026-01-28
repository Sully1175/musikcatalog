import os
import sqlite3
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, 
                             QTableWidgetItem, QHeaderView, QLabel, QMessageBox,
                             QPushButton, QToolButton, QMenu, QFrame, QSplitter,
                             QTextEdit, QScrollArea, QDialog, QPlainTextEdit,
                             QDialogButtonBox, QComboBox, QToolTip)
from PyQt6.QtCore import Qt, pyqtSignal, QSize
from PyQt6.QtGui import QPixmap, QIcon, QPainter, QFont
from typing import List, Dict, Any, Optional

from src.database.database_manager import DatabaseManager
from src.utils.artwork_manager import ArtworkManager
from src.settings.token_manager import TokenManager
from src.utils.enrichment_manager import EnrichmentManager
from src.utils.quarterly_refresh import QuarterlyRefreshManager


class NotesEditorDialog(QDialog):
    """Dialog for editing release notes"""
    notes_saved = pyqtSignal(str)  # release_mbid
    
    def __init__(self, release_mbid: str, current_notes: str, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.release_mbid = release_mbid
        self.db_manager = db_manager
        self.init_ui(current_notes)
    
    def init_ui(self, current_notes: str):
        self.setWindowTitle("Edit Notes")
        self.setModal(True)
        self.resize(400, 300)
        
        layout = QVBoxLayout(self)
        
        # Notes editor
        self.notes_editor = QPlainTextEdit()
        self.notes_editor.setPlainText(current_notes or "")
        self.notes_editor.setPlaceholderText("Enter your notes about this release...")
        layout.addWidget(self.notes_editor)
        
        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.save_notes)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # Apply dark theme
        self.setStyleSheet("""
            QDialog {
                background-color: #2b2b2b;
                color: #ffffff;
            }
            QPlainTextEdit {
                background-color: #1e1e1e;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px;
                font-family: monospace;
            }
            QPushButton {
                background-color: #4a90e2;
                color: white;
                border: none;
                padding: 5px 15px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #5ba0f2;
            }
            QPushButton:pressed {
                background-color: #3a80d2;
            }
        """)
        
        # Focus on editor
        self.notes_editor.setFocus()
    
    def save_notes(self):
        """Save notes to database"""
        notes = self.notes_editor.toPlainText().strip()
        
        if self.db_manager.update_release_notes(self.release_mbid, notes):
            self.notes_saved.emit(self.release_mbid)
            self.accept()
        else:
            QMessageBox.warning(self, "Error", "Failed to save notes")
    
    def get_notes(self) -> str:
        """Get current notes text"""
        return self.notes_editor.toPlainText().strip()

class MyCollectionTab(QWidget):
    def __init__(self, db_manager: DatabaseManager):
        super().__init__()
        self.db_manager = db_manager
        self.artwork_manager = ArtworkManager()
        self.token_manager = TokenManager()
        self.enrichment_manager = EnrichmentManager(db_manager)
        self.quarterly_refresh = QuarterlyRefreshManager(db_manager)
        self.current_collection = []
        self.all_collection = []  # Store unfiltered collection
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header with controls
        header_layout = QHBoxLayout()
        self.collection_label = QLabel("My Music Collection")
        self.collection_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        header_layout.addWidget(self.collection_label)
        
        # View toggle button
        self.view_toggle_button = QPushButton("Grid View")
        self.view_toggle_button.clicked.connect(self.toggle_view)
        self.view_toggle_button.setMaximumWidth(100)
        header_layout.addWidget(self.view_toggle_button)
        
        # Refresh button
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh_collection)
        self.refresh_button.setMaximumWidth(80)
        header_layout.addWidget(self.refresh_button)
        
        # Manual refresh pricing button
        self.refresh_pricing_button = QPushButton("Refresh Prices")
        self.refresh_pricing_button.clicked.connect(self.refresh_all_pricing)
        self.refresh_pricing_button.setMaximumWidth(120)
        header_layout.addWidget(self.refresh_pricing_button)
        
        # Format filter dropdown
        self.format_filter = QComboBox()
        self.format_filter.addItem("All Formats")
        self.format_filter.addItems(["Vinyl", "CD", "Digital", "Cassette"])
        self.format_filter.currentTextChanged.connect(self.filter_by_format)
        header_layout.addWidget(self.format_filter)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        # Main content area with splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Collection display (table or grid)
        self.collection_frame = QFrame()
        self.collection_layout = QVBoxLayout(self.collection_frame)
        
        # Table view (default)
        self.collection_table = QTableWidget()
        self.collection_table.setColumnCount(9)
        self.collection_table.setHorizontalHeaderLabels(["", "Artist", "Release", "Year", "Format", "Rating", "Prices", "Notes", "Last Updated"])
        
        # Configure table
        header = self.collection_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)  # Artwork
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents)
        
        self.collection_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.collection_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.collection_table.setRowHeight(0, 128)  # Height for artwork
        
        self.collection_layout.addWidget(self.collection_table)
        
        # Grid view (hidden initially)
        self.grid_widget = QWidget()
        self.grid_layout = QVBoxLayout(self.grid_widget)
        self.grid_scroll = QScrollArea()
        self.grid_content = QWidget()
        self.grid_content_layout = QVBoxLayout(self.grid_content)
        self.grid_scroll.setWidget(self.grid_content)
        self.grid_scroll.setWidgetResizable(True)
        self.grid_layout.addWidget(self.grid_scroll)
        self.grid_widget.hide()
        
        self.splitter.addWidget(self.collection_frame)
        self.splitter.addWidget(self.grid_widget)
        
        # Analytics panel (right side)
        self.suggestions_frame = QFrame()
        self.suggestions_frame.setMaximumWidth(300)
        self.suggestions_frame.setMinimumWidth(250)
        self.suggestions_layout = QVBoxLayout(self.suggestions_frame)
        
        suggestions_label = QLabel("Smart Suggestions")
        suggestions_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        self.suggestions_layout.addWidget(suggestions_label)
        
        # Analytics widget placeholder - will be replaced
        self.suggestions_text = QTextEdit()
        self.suggestions_text.setReadOnly(True)
        self.suggestions_text.setMaximumHeight(200)
        self.suggestions_text.setStyleSheet("background-color: #2b2b2b; color: #ffffff; border: 1px solid #555;")
        self.suggestions_layout.addWidget(self.suggestions_text)
        
        self.suggestions_layout.addStretch()
        
        self.splitter.addWidget(self.suggestions_frame)
        self.splitter.setSizes([600, 300])
        
        layout.addWidget(self.splitter)
        
        # Status label
        self.status_label = QLabel("Your collection is empty. Add items from the Catalog Search tab.")
        self.status_label.setStyleSheet("color: #888888;")
        layout.addWidget(self.status_label)
        
        # Apply dark theme
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: #ffffff;
            }
            QTableWidget {
                background-color: #2b2b2b;
                alternate-background-color: #333333;
                gridline-color: #555555;
                selection-background-color: #4a90e2;
            }
            QTableWidget::item {
                padding: 5px;
                border-bottom: 1px solid #555555;
            }
            QTableWidget::item:selected {
                background-color: #4a90e2;
            }
            QHeaderView::section {
                background-color: #404040;
                color: #ffffff;
                padding: 5px;
                border: 1px solid #555555;
            }
            QPushButton {
                background-color: #4a90e2;
                color: white;
                border: none;
                padding: 5px 10px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #5ba0f2;
            }
            QPushButton:pressed {
                background-color: #3a80d2;
            }
        """)
        
        # Connect table selection
        self.collection_table.itemSelectionChanged.connect(self.on_selection_changed)
        
        # Setup tooltips for better UX
        self.setup_tooltips()
        
        # Initialize empty table
        self.collection_table.setRowCount(0)
        self.current_view = 'table'
    
    def refresh_collection(self):
        """Refresh the collection display"""
        # Cleanup unused artwork
        self.cleanup_cache()
        
        collection = self.db_manager.get_collection()
        self.all_collection = collection  # Store unfiltered collection
        self.apply_format_filter()  # Apply current filter
    
    def filter_by_format(self, format_filter: str):
        """Filter collection by format"""
        self.apply_format_filter()
    
    def apply_format_filter(self):
        """Apply the current format filter"""
        format_filter = self.format_filter.currentText()
        
        if format_filter == "All Formats":
            filtered_collection = self.all_collection
        else:
            filtered_collection = []
            for item in self.all_collection:
                item_format = item.get('format', '')
                
                if format_filter == "Vinyl" and self._is_vinyl_format(item_format):
                    filtered_collection.append(item)
                elif format_filter == "CD" and self._is_cd_format(item_format):
                    filtered_collection.append(item)
                elif format_filter == "Digital" and self._is_digital_format(item_format):
                    filtered_collection.append(item)
                elif format_filter == "Cassette" and 'cassette' in item_format.lower():
                    filtered_collection.append(item)
        
        self.current_collection = filtered_collection
        self.display_collection(filtered_collection)
    
    def refresh_all_pricing(self):
        """Refresh pricing for all items in collection"""
        if not self.token_manager.is_token_available():
            QMessageBox.warning(self, "Token Required", 
                             "Discogs token is required for price refresh. Configure it in Settings → API Configuration.")
            return
        
        reply = QMessageBox.question(
            self, "Confirm Price Refresh",
            "Refresh pricing data for all items in your collection? This may take several minutes.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            for item in self.current_collection:
                release_mbid = item.get('release_mbid')
                if release_mbid:
                    self.enrichment_manager.refresh_pricing(release_mbid, item)
            
            QMessageBox.information(self, "Price Refresh Started", 
                                   "Price refresh has been started. Updates will appear as they complete.")
    
    def cleanup_cache(self):
        """Cleanup unused artwork files"""
        try:
            # Get all MBIDs in collection
            used_mbids = set()
            for item in self.current_collection:
                mbid = item.get('release_mbid')
                if mbid:
                    used_mbids.add(mbid)
            
            # Remove unused artwork
            removed_count = self.artwork_manager.cleanup_unused_artwork(used_mbids)
            
            # Enforce cache limit
            cache_removed = self.artwork_manager.enforce_cache_limit()
            
            if removed_count > 0 or cache_removed > 0:
                self.status_label.setText(f"Cache cleaned: {removed_count} unused files, {cache_removed} size limit files")
            
        except Exception as e:
            print(f"Cache cleanup error: {e}")
    
    def display_collection(self, collection: List[Dict[str, Any]]):
        """Display collection items in table"""
        self.current_collection = collection
        self.collection_table.setRowCount(len(collection))
        
        if not collection:
            self.status_label.setText("Your collection is empty. Add items from the Catalog Search tab.")
        else:
            self.status_label.setText(f"Showing {len(collection)} items in your collection")
        
        for row, item in enumerate(collection):
            release_mbid = item.get('release_mbid', '')
            
            # Artwork (column 0) - Lazy loading
            artwork_widget = self._create_artwork_widget_lazy(release_mbid, item)
            self.collection_table.setCellWidget(row, 0, artwork_widget)
            
            # Artist (column 1)
            self.collection_table.setItem(row, 1, QTableWidgetItem(item.get('artist_name', '')))
            
            # Release (column 2)
            self.collection_table.setItem(row, 2, QTableWidgetItem(item.get('release_title', '')))
            
            # Year (column 3)
            self.collection_table.setItem(row, 3, QTableWidgetItem(item.get('release_year', '')))
            
            # Format (column 4)
            format_widget = self._create_format_widget(item.get('format', ''))
            self.collection_table.setCellWidget(row, 4, format_widget)
            
            # Rating (column 5)
            rating_widget = self._create_rating_widget(item.get('rating'))
            self.collection_table.setCellWidget(row, 5, rating_widget)
            
            # Prices (column 6)
            prices_widget = self._create_prices_widget(release_mbid)
            self.collection_table.setCellWidget(row, 6, prices_widget)
            
            # Notes (column 7)
            notes_widget = self._create_notes_widget(release_mbid, item.get('notes', ''))
            self.collection_table.setCellWidget(row, 7, notes_widget)
            
            # Last Updated (column 8)
            last_updated = self._get_last_updated(release_mbid)
            self.collection_table.setItem(row, 8, QTableWidgetItem(last_updated))
        
        # Set row heights
        for row in range(len(collection)):
            self.collection_table.setRowHeight(row, 128)
    
    def _create_artwork_widget(self, release_mbid: str, item: Dict[str, Any]) -> QWidget:
        """Create artwork display widget"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        
        # Try to get cached artwork
        artwork_path = self.artwork_manager.get_cached_artwork_path(release_mbid)
        
        if artwork_path and os.path.exists(artwork_path):
            # Display actual artwork
            pixmap = QPixmap(artwork_path)
            if not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(120, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                artwork_label = QLabel()
                artwork_label.setPixmap(scaled_pixmap)
                artwork_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                layout.addWidget(artwork_label)
            else:
                layout.addWidget(self._create_placeholder_label())
        else:
            # Show placeholder
            layout.addWidget(self._create_placeholder_label())
        
        return widget
    
    def _create_placeholder_label(self) -> QLabel:
        """Create placeholder artwork label"""
        label = QLabel()
        label.setFixedSize(120, 120)
        label.setStyleSheet("""
            QLabel {
                background-color: #404040;
                border: 2px dashed #666666;
                border-radius: 5px;
                color: #888888;
            }
        """)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setText("🎵")
        label.setStyleSheet("""
            QLabel {
                background-color: #404040;
                border: 2px dashed #666666;
                border-radius: 5px;
                color: #888888;
                font-size: 24px;
            }
        """)
        return label
    
    def _create_rating_widget(self, rating: Optional[int]) -> QWidget:
        """Create rating display widget"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        if rating and 1 <= rating <= 5:
            stars = "★" * rating + "☆" * (5 - rating)
            rating_label = QLabel(stars)
            rating_label.setStyleSheet("color: #ffd700; font-size: 14px;")
            layout.addWidget(rating_label)
        else:
            rating_label = QLabel("Not rated")
            rating_label.setStyleSheet("color: #888888; font-style: italic;")
            layout.addWidget(rating_label)
        
        return widget
    
    def _create_format_widget(self, format_str: str) -> QWidget:
        """Create format display widget with icon"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        
        # Format icon
        icon_label = QLabel()
        icon_label.setFixedSize(16, 16)
        
        if self._is_vinyl_format(format_str):
            icon_label.setText("🎵")
            icon_label.setStyleSheet("color: #8b4513; font-size: 12px;")
        elif self._is_cd_format(format_str):
            icon_label.setText("💿")
            icon_label.setStyleSheet("color: #c0c0c0; font-size: 12px;")
        elif self._is_digital_format(format_str):
            icon_label.setText("📱")
            icon_label.setStyleSheet("color: #4a90e2; font-size: 12px;")
        else:
            icon_label.setText("📀")
            icon_label.setStyleSheet("color: #888888; font-size: 12px;")
        
        layout.addWidget(icon_label)
        
        # Format text
        format_label = QLabel(format_str or "Unknown")
        format_label.setStyleSheet("color: #ffffff;")
        layout.addWidget(format_label)
        
        layout.addStretch()
        
        return widget
    
    def _create_notes_widget(self, release_mbid: str, notes: str) -> QWidget:
        """Create notes display widget with editor"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        
        # Notes preview (first 50 characters)
        preview_text = notes[:50] + "..." if len(notes) > 50 else notes
        preview_label = QLabel(preview_text or "Click to add notes")
        preview_label.setStyleSheet("color: #888888; font-size: 11px; font-style: italic;")
        preview_label.setWordWrap(True)
        preview_label.setMaximumWidth(150)
        layout.addWidget(preview_label)
        
        # Edit button
        edit_button = QPushButton("📝")
        edit_button.setFixedSize(20, 20)
        edit_button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #4a90e2;
                font-size: 12px;
            }
            QPushButton:hover {
                color: #5ba0f2;
            }
        """)
        edit_button.clicked.connect(lambda: self._open_notes_editor(release_mbid, notes))
        layout.addWidget(edit_button)
        
        return widget
    
    def _create_artwork_widget_lazy(self, release_mbid: str, item: Dict[str, Any]) -> QWidget:
        """Create artwork display widget with lazy loading"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        
        # Start with placeholder
        placeholder_label = self._create_placeholder_label()
        layout.addWidget(placeholder_label)
        
        # Schedule lazy loading
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(100, lambda: self._load_artwork_lazy(release_mbid, placeholder_label, item))
        
        return widget
    
    def _load_artwork_lazy(self, release_mbid: str, placeholder_label: QLabel, item: Dict[str, Any]):
        """Load artwork in background"""
        try:
            artwork_path = self.artwork_manager.get_cached_artwork_path(release_mbid)
            
            if artwork_path and os.path.exists(artwork_path):
                # Load pixmap in background
                from PyQt6.QtCore import QThread, pyqtSignal
                from PyQt6.QtGui import QPixmap
                
                class ArtworkLoader(QThread):
                    loaded = pyqtSignal(QPixmap)
                    
                    def run(self):
                        pixmap = QPixmap(artwork_path)
                        if not pixmap.isNull():
                            # Scale to 120x120
                            scaled = pixmap.scaled(120, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                            self.loaded.emit(scaled)
                        else:
                            self.loaded.emit(None)
                
                def on_artwork_loaded(pixmap):
                    if pixmap:
                        artwork_label.setPixmap(pixmap)
                        artwork_label.setStyleSheet("")  # Remove placeholder styling
                
                loader = ArtworkLoader()
                loader.loaded.connect(on_artwork_loaded)
                loader.start()
                
        except Exception as e:
            print(f"Error loading artwork: {e}")
    
    def _is_vinyl_format(self, format_str: str) -> bool:
        """Check if format is vinyl"""
        if not format_str:
            return False
        vinyl_formats = ["vinyl", "lp", "12\"", "10\"", "7\"", "record", "gramophone"]
        return any(vinyl_type in format_str.lower() for vinyl_type in vinyl_formats)
    
    def _is_cd_format(self, format_str: str) -> bool:
        """Check if format is CD"""
        if not format_str:
            return False
        cd_formats = ["cd", "compact disc", "cd-r", "cdr"]
        return any(cd_type in format_str.lower() for cd_type in cd_formats)
    
    def _is_digital_format(self, format_str: str) -> bool:
        """Check if format is digital"""
        if not format_str:
            return False
        digital_formats = ["digital", "mp3", "flac", "wav", "streaming", "download"]
        return any(digital_type in format_str.lower() for digital_type in digital_formats)
    
    def _open_notes_editor(self, release_mbid: str, current_notes: str):
        """Open notes editor dialog"""
        dialog = NotesEditorDialog(release_mbid, current_notes, self.db_manager, self)
        
        # Connect to update the table when notes are saved
        dialog.notes_saved.connect(lambda mbid: self.refresh_collection())
        
        dialog.exec()
    
    def show_delayed_tooltip(self):
        """Show delayed tooltip for performance optimization"""
        if self.pending_tooltip_item:
            row = self.pending_tooltip_item.row()
            if row < len(self.current_collection):
                item = self.current_collection[row]
                tooltip_text = self._generate_enhanced_tooltip(item)
                QToolTip.showText(self.pending_tooltip_item.globalPos(), tooltip_text)
    
    def _create_prices_widget(self, release_mbid: str) -> QWidget:
        """Create prices display widget"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        
        # Get pricing data from database
        pricing_data = self._get_pricing_data(release_mbid)
        
        if pricing_data:
            low_price = pricing_data.get('low_price')
            median_price = pricing_data.get('median_price')
            high_price = pricing_data.get('high_price')
            currency = pricing_data.get('currency', 'USD')
            
            if median_price:
                price_text = f"Median: {currency} {median_price:.2f}"
                price_label = QLabel(price_text)
                price_label.setStyleSheet("color: #4a90e2; font-weight: bold;")
                layout.addWidget(price_label)
                
                if low_price and high_price:
                    range_text = f"Range: {currency} {low_price:.2f} - {high_price:.2f}"
                    range_label = QLabel(range_text)
                    range_label.setStyleSheet("color: #888888; font-size: 11px;")
                    layout.addWidget(range_label)
            else:
                no_price_label = QLabel("No pricing data")
                no_price_label.setStyleSheet("color: #888888; font-style: italic;")
                layout.addWidget(no_price_label)
        else:
            if self.token_manager.is_token_available():
                no_price_label = QLabel("Loading prices...")
                no_price_label.setStyleSheet("color: #888888; font-style: italic;")
            else:
                no_price_label = QLabel("Token required")
                no_price_label.setStyleSheet("color: #ff6b6b; font-style: italic;")
            layout.addWidget(no_price_label)
        
        return widget
    
    def _get_pricing_data(self, release_mbid: str) -> Optional[Dict[str, Any]]:
        """Get pricing data from database"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT discogs_id, low_price, median_price, high_price, currency, last_updated
                    FROM discogs_data WHERE release_mbid = ?
                ''', (release_mbid,))
                row = cursor.fetchone()
                if row:
                    return {
                        'discogs_id': row[0],
                        'low_price': row[1],
                        'median_price': row[2],
                        'high_price': row[3],
                        'currency': row[4],
                        'last_updated': row[5]
                    }
        except Exception:
            pass
        return None
    
    def _get_last_updated(self, release_mbid: str) -> str:
        """Get last updated timestamp"""
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT MAX(
                        COALESCE((SELECT last_updated FROM discogs_data WHERE release_mbid = ?), ''),
                        COALESCE((SELECT added_at FROM artwork_cache WHERE release_mbid = ?), ''),
                        added_at
                    ) FROM personal_collection WHERE release_mbid = ?
                ''', (release_mbid, release_mbid, release_mbid))
                row = cursor.fetchone()
                if row and row[0]:
                    # Format date
                    try:
                        from datetime import datetime
                        dt = datetime.fromisoformat(row[0].replace('Z', '+00:00'))
                        return dt.strftime('%Y-%m-%d')
                    except:
                        return row[0].split(' ')[0]
        except Exception:
            pass
        return 'Unknown'
    
    def toggle_view(self):
        """Toggle between table and grid view"""
        if self.current_view == 'table':
            # Switch to grid view
            self.collection_frame.hide()
            self.grid_widget.show()
            self.view_toggle_button.setText("Table View")
            self.current_view = 'grid'
            self.display_grid_view()
        else:
            # Switch to table view
            self.grid_widget.hide()
            self.collection_frame.show()
            self.view_toggle_button.setText("Grid View")
            self.current_view = 'table'
    
    def display_grid_view(self):
        """Display collection in grid view"""
        # Clear existing grid content
        for i in reversed(range(self.grid_content_layout.count())):
            child = self.grid_content_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        
        # Create grid items
        for item in self.current_collection:
            grid_item = self._create_grid_item(item)
            self.grid_content_layout.addWidget(grid_item)
        
        self.grid_content_layout.addStretch()
    
    def _create_grid_item(self, item: Dict[str, Any]) -> QWidget:
        """Create a grid item for collection display"""
        widget = QFrame()
        widget.setFixedSize(200, 250)
        widget.setStyleSheet("""
            QFrame {
                background-color: #2b2b2b;
                border: 1px solid #555555;
                border-radius: 5px;
                margin: 5px;
            }
            QFrame:hover {
                border-color: #4a90e2;
                background-color: #333333;
            }
        """)
        
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Artwork
        release_mbid = item.get('release_mbid', '')
        artwork_widget = self._create_artwork_widget(release_mbid, item)
        layout.addWidget(artwork_widget)
        
        # Title
        title_label = QLabel(item.get('release_title', ''))
        title_label.setWordWrap(True)
        title_label.setStyleSheet("font-weight: bold; color: #ffffff;")
        layout.addWidget(title_label)
        
        # Artist
        artist_label = QLabel(item.get('artist_name', ''))
        artist_label.setWordWrap(True)
        artist_label.setStyleSheet("color: #cccccc; font-size: 12px;")
        layout.addWidget(artist_label)
        
        # Year and format
        year = item.get('release_year', '')
        format_text = item.get('format', '')
        info_text = f"{year} • {format_text}" if year and format_text else year or format_text
        if info_text:
            info_label = QLabel(info_text)
            info_label.setStyleSheet("color: #888888; font-size: 11px;")
            layout.addWidget(info_label)
        
        layout.addStretch()
        
        return widget
    
    def on_selection_changed(self):
        """Handle table selection changes"""
        selected_items = self.collection_table.selectedItems()
        if selected_items:
            row = selected_items[0].row()
            if row < len(self.current_collection):
                item = self.current_collection[row]
                self.update_suggestions(item)
    
    def update_suggestions(self, item: Dict[str, Any]):
        """Update analytics for selected item"""
        # Load detailed analytics including suggestions for this item
        from src.ui.collection_insights import CollectionInsightsWidget
        
        if not hasattr(self, 'insights_widget'):
            self.insights_widget = CollectionInsightsWidget(self.db_manager, self)
        
        # Show analytics with item-specific insights
        self.insights_widget.display_item_insights(item) if hasattr(self.insights_widget, 'display_item_insights') else None
        
        # Replace suggestions text with analytics
        if self.suggestions_text:
            self.suggestions_layout.replaceWidget(self.suggestions_text, self.insights_widget)
            self.insights_widget.show()
            self.suggestions_text.hide()
        else:
            self.suggestions_layout.addWidget(self.insights_widget)
    
    def _generate_enhanced_tooltip(self, item: Dict[str, Any]) -> str:
        """Generate enhanced tooltip content"""
        lines = [f"<b>{item.get('release_title', 'Unknown')}</b>"]
        lines.append(f"Artist: {item.get('artist_name', 'Unknown')}")
        
        if item.get('release_year'):
            lines.append(f"Year: {item.get('release_year')}")
        
        if item.get('format'):
            lines.append(f"Format: {item.get('format')}")
        
        # Notes preview
        notes = item.get('notes', '')
        if notes:
            preview = notes[:100] + "..." if len(notes) > 100 else notes
            lines.append(f"Notes: {preview}")
        
        # Pricing info
        pricing_data = self._get_pricing_data(item.get('release_mbid', ''))
        if pricing_data and pricing_data.get('median_price'):
            lines.append(f"Median Price: {pricing_data.get('currency', 'USD')} {pricing_data.get('median_price'):.2f}")
            
            if pricing_data.get('low_price') and pricing_data.get('high_price'):
                lines.append(f"Price Range: {pricing_data.get('currency', 'USD')} {pricing_data.get('low_price'):.2f} - {pricing_data.get('high_price'):.2f}")
        
        return "<br>".join(lines)
    
    def _generate_suggestions(self, item: Dict[str, Any]) -> List[str]:
        """Generate smart suggestions based on labels and personnel"""
        suggestions = []
        
        try:
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                release_mbid = item.get('release_mbid', '')
                
                # Same label suggestions
                cursor.execute('''
                    SELECT DISTINCT pc.artist_name, pc.release_title
                    FROM personal_collection pc
                    JOIN release_labels rl ON pc.release_mbid = rl.release_mbid
                    WHERE rl.label_name IN (
                        SELECT label_name FROM release_labels WHERE release_mbid = ?
                    ) AND pc.release_mbid != ?
                    LIMIT 3
                ''', (release_mbid, release_mbid))
                
                for row in cursor.fetchall():
                    suggestions.append(f"{row[0]} - {row[1]} (Same label)")
                
                # Shared personnel suggestions
                cursor.execute('''
                    SELECT DISTINCT pc.artist_name, pc.release_title
                    FROM personal_collection pc
                    JOIN release_personnel rp ON pc.release_mbid = rp.release_mbid
                    WHERE rp.person_name IN (
                        SELECT person_name FROM release_personnel WHERE release_mbid = ?
                    ) AND pc.release_mbid != ?
                    LIMIT 3
                ''', (release_mbid, release_mbid))
                
                for row in cursor.fetchall():
                    suggestions.append(f"{row[0]} - {row[1]} (Shared personnel)")
        
        except Exception:
            pass
        
        return suggestions