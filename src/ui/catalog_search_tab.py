from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, 
                             QPushButton, QTableWidget, QTableWidgetItem, 
                             QHeaderView, QMessageBox, QLabel, QComboBox,
                             QCheckBox, QProgressDialog, QApplication)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QTimer
from typing import List, Dict, Any

from src.api.musicbrainz_client import MusicBrainzClient
from src.database.database_manager import DatabaseManager
from src.utils.enrichment_manager import EnrichmentManager

class MusicBrainzSearchThread(QThread):
    results_ready = pyqtSignal(list)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, client, search_query: str, search_type: str):
        super().__init__()
        self.client = client
        self.search_query = search_query
        self.search_type = search_type
    
    def run(self):
        try:
            results = self.client.search(self.search_query, self.search_type)
            self.results_ready.emit(results)
        except Exception as e:
            self.error_occurred.emit(str(e))

class CatalogSearchTab(QWidget):
    def __init__(self, db_manager: DatabaseManager):
        super().__init__()
        self.db_manager = db_manager
        self.musicbrainz_client = MusicBrainzClient()
        self.enrichment_manager = EnrichmentManager(db_manager)
        self.current_results = []
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Search section
        search_layout = QHBoxLayout()
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by artist or release title...")
        self.search_input.returnPressed.connect(self.perform_search)
        
        self.search_type_combo = QComboBox()
        self.search_type_combo.addItems(["Releases", "Release Groups"])
        
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.perform_search)
        
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.search_type_combo)
        search_layout.addWidget(self.search_button)
        layout.addLayout(search_layout)
        
        # Bulk actions section
        bulk_layout = QHBoxLayout()
        
        self.select_all_checkbox = QCheckBox("Select All")
        self.select_all_checkbox.stateChanged.connect(self.toggle_select_all)
        
        self.add_selected_button = QPushButton("Add Selected to Collection")
        self.add_selected_button.clicked.connect(self.add_selected_to_collection)
        self.add_selected_button.setEnabled(False)
        
        bulk_layout.addWidget(self.select_all_checkbox)
        bulk_layout.addWidget(self.add_selected_button)
        bulk_layout.addStretch()
        
        layout.addLayout(bulk_layout)
        
        # Status label
        self.status_label = QLabel("Enter a search query to begin")
        layout.addWidget(self.status_label)
        
        # Results table
        self.results_table = QTableWidget()
        self.results_table.setColumnCount(6)
        self.results_table.setHorizontalHeaderLabels(["Select", "Artist", "Release", "Year", "Type", "Action"])
        
        # Configure table
        header = self.results_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        layout.addWidget(self.results_table)
        
        # Initialize empty table
        self.results_table.setRowCount(0)
        
        # Track selected items
        self.selected_items = set()
    
    def perform_search(self):
        """Perform MusicBrainz search"""
        search_query = self.search_input.text().strip()
        if not search_query:
            return
        
        search_type = "release" if self.search_type_combo.currentText() == "Releases" else "release-group"
        
        # Check cache first
        cached_results = self.db_manager.get_cached_results(search_query, search_type)
        if cached_results:
            self.display_results(cached_results, from_cache=True)
            return
        
        # Perform API search
        self.search_button.setEnabled(False)
        self.search_button.setText("Searching...")
        self.status_label.setText("Searching MusicBrainz...")
        
        self.search_thread = MusicBrainzSearchThread(self.musicbrainz_client, search_query, search_type)
        self.search_thread.results_ready.connect(self.on_search_results)
        self.search_thread.error_occurred.connect(self.on_search_error)
        self.search_thread.finished.connect(self.on_search_finished)
        self.search_thread.start()
    
    def on_search_results(self, results: List[Dict[str, Any]]):
        """Handle search results"""
        self.current_results = results
        
        # Cache results
        search_query = self.search_input.text().strip()
        search_type = "release" if self.search_type_combo.currentText() == "Releases" else "release-group"
        self.db_manager.cache_search_results(search_query, search_type, results)
        
        # Display results
        self.display_results(results, from_cache=False)
    
    def on_search_error(self, error_message: str):
        """Handle search error"""
        self.status_label.setText(f"Error: {error_message}")
        QMessageBox.warning(self, "Search Error", f"Failed to search MusicBrainz: {error_message}")
    
    def on_search_finished(self):
        """Reset search button"""
        self.search_button.setEnabled(True)
        self.search_button.setText("Search")
    
    def display_results(self, results: List[Dict[str, Any]], from_cache: bool = False):
        """Display search results in table"""
        self.results_table.setRowCount(len(results))
        self.selected_items.clear()
        
        if from_cache:
            self.status_label.setText(f"Showing {len(results)} cached results")
        else:
            self.status_label.setText(f"Found {len(results)} results")
        
        for row, result in enumerate(results):
            release_mbid = result.get('release_mbid')
            
            # Select checkbox
            checkbox = QCheckBox()
            checkbox.stateChanged.connect(lambda state, mbid=release_mbid: self.on_item_selection_changed(mbid, state))
            
            # Disable checkbox if already in collection
            if release_mbid and self.db_manager.is_in_collection(release_mbid):
                checkbox.setEnabled(False)
            self.results_table.setCellWidget(row, 0, checkbox)
            
            # Artist
            self.results_table.setItem(row, 1, QTableWidgetItem(result.get('artist_name', '')))
            
            # Release
            self.results_table.setItem(row, 2, QTableWidgetItem(result.get('release_title', '')))
            
            # Year
            self.results_table.setItem(row, 3, QTableWidgetItem(result.get('release_year', '')))
            
            # Type
            result_type = result.get('result_type', 'release')
            display_type = "Release Group" if result_type == "release-group" else "Release"
            self.results_table.setItem(row, 4, QTableWidgetItem(display_type))
            
            # Action button
            if release_mbid and self.db_manager.is_in_collection(release_mbid):
                # Already in collection
                action_widget = QLabel("In Collection")
                action_widget.setStyleSheet("color: green; font-weight: bold;")
                action_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.results_table.setCellWidget(row, 5, action_widget)
            else:
                # Add to collection button
                add_button = QPushButton("Add to Collection")
                add_button.clicked.connect(lambda checked, r=result: self.add_to_collection(r))
                self.results_table.setCellWidget(row, 5, add_button)
        
        # Update bulk add button state
        self.add_selected_button.setEnabled(len(self.selected_items) > 0)
        self.select_all_checkbox.setChecked(False)
    
    def add_to_collection(self, release_data: Dict[str, Any]):
        """Add release to personal collection"""
        release_mbid = release_data.get('release_mbid')
        if not release_mbid:
            QMessageBox.warning(self, "Error", "Invalid release data")
            return
        
        if self.db_manager.is_in_collection(release_mbid):
            QMessageBox.information(self, "Already in Collection", "This release is already in your collection")
            return
        
        success = self.db_manager.add_to_collection(release_data)
        if success:
            QMessageBox.information(self, "Added to Collection", 
                                   f"'{release_data.get('release_title')}' has been added to your collection")
            
            # Start enrichment process
            self.enrichment_manager.enrich_new_release(release_data)
            
            # Refresh display to show updated status
            self.display_results(self.current_results)
        else:
            QMessageBox.warning(self, "Error", "Failed to add release to collection")
    
    def toggle_select_all(self, state):
        """Toggle selection for all items"""
        is_checked = state == Qt.CheckState.Checked.value
        self.selected_items.clear()
        
        for row in range(self.results_table.rowCount()):
            checkbox = self.results_table.cellWidget(row, 0)
            if checkbox and checkbox.isEnabled():
                checkbox.blockSignals(True)
                checkbox.setChecked(is_checked)
                checkbox.blockSignals(False)
                
                if is_checked:
                    # Get release_mbid from the data
                    release_item = self.get_result_item_for_row(row)
                    if release_item and release_item.get('release_mbid'):
                        self.selected_items.add(release_item['release_mbid'])
        
        self.add_selected_button.setEnabled(is_checked and len(self.selected_items) > 0)
    
    def get_result_item_for_row(self, row):
        """Get the result data for a specific row"""
        if row < len(self.current_results):
            return self.current_results[row]
        return None
    
    def on_item_selection_changed(self, release_mbid, state):
        """Handle individual item selection changes"""
        if state == Qt.CheckState.Checked.value:
            self.selected_items.add(release_mbid)
        else:
            self.selected_items.discard(release_mbid)
        
        self.add_selected_button.setEnabled(len(self.selected_items) > 0)
        
        # Update select all checkbox state
        all_enabled = 0
        all_checked = 0
        
        for row in range(self.results_table.rowCount()):
            checkbox = self.results_table.cellWidget(row, 0)
            if checkbox and checkbox.isEnabled():
                all_enabled += 1
                if checkbox.isChecked():
                    all_checked += 1
        
        if all_enabled == 0:
            self.select_all_checkbox.blockSignals(True)
            self.select_all_checkbox.setChecked(False)
            self.select_all_checkbox.blockSignals(False)
        else:
            self.select_all_checkbox.blockSignals(True)
            self.select_all_checkbox.setChecked(all_checked == all_enabled)
            self.select_all_checkbox.blockSignals(False)
    
    def add_selected_to_collection(self):
        """Add all selected items to collection"""
        if not self.selected_items:
            return
        
        # Get selected items data
        selected_items_data = []
        for item in self.current_results:
            if item.get('release_mbid') in self.selected_items:
                selected_items_data.append(item)
        
        if not selected_items_data:
            return
        
        # Confirmation dialog
        reply = QMessageBox.question(
            self, 
            "Confirm Bulk Add",
            f"Add {len(selected_items_data)} items to your collection?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply != QMessageBox.StandardButton.Yes:
            return
        
        # Create progress dialog
        progress = QProgressDialog(
            f"Adding {len(selected_items_data)} items to collection...",
            "Cancel",
            0,
            len(selected_items_data),
            self
        )
        progress.setWindowTitle("Adding Items")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.show()
        
        # Process items
        successful_adds = []
        failed_adds = []
        
        for i, item in enumerate(selected_items_data):
            if progress.wasCanceled():
                break
                
            progress.setValue(i)
            QApplication.processEvents()
            
            if self.db_manager.add_to_collection(item):
                successful_adds.append(item)
                # Start enrichment for successful adds
                self.enrichment_manager.enrich_new_release(item)
            else:
                failed_adds.append(item)
        
        progress.setValue(len(selected_items_data))
        
        # Show results
        if successful_adds:
            QMessageBox.information(
                self, 
                "Bulk Add Complete",
                f"Successfully added {len(successful_adds)} items to your collection."
            )
        
        if failed_adds:
            QMessageBox.warning(
                self,
                "Some Items Failed",
                f"Failed to add {len(failed_adds)} items to your collection."
            )
        
        # Clear selection and refresh display
        self.selected_items.clear()
        self.display_results(self.current_results)