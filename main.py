import sys
import os
from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget, QWidget, QVBoxLayout, QMenuBar
from PyQt6.QtCore import Qt, QShortcut
from PyQt6.QtGui import QIcon, QKeySequence

from src.ui.catalog_search_tab import CatalogSearchTab
from src.ui.my_collection_tab import MyCollectionTab
from src.database.database_manager import DatabaseManager
from src.settings.settings_dialog import SettingsDialog

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db_manager = DatabaseManager()
        self.init_ui()
        
    def init_ui(self):
        self.setWindowTitle("Personal Music Collection")
        self.setGeometry(100, 100, 1200, 800)
        
        # Create menu bar
        self.create_menu_bar()
        
        # Create central widget with tabs
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        
        # Create tab widget
        self.tab_widget = QTabWidget()
        
        # Create tabs
        self.catalog_search_tab = CatalogSearchTab(self.db_manager)
        self.my_collection_tab = MyCollectionTab(self.db_manager)
        
        # Add tabs to widget
        self.tab_widget.addTab(self.catalog_search_tab, "Catalog Search")
        self.tab_widget.addTab(self.my_collection_tab, "My Music Collection")
        
        layout.addWidget(self.tab_widget)
        
        # Connect tab change events
        self.tab_widget.currentChanged.connect(self.on_tab_changed)
        
        # Setup keyboard shortcuts
        self.setup_shortcuts()
        
    def create_menu_bar(self):
        """Create application menu bar"""
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu('File')
        
        # Settings menu
        settings_menu = menubar.addMenu('Settings')
        api_config_action = settings_menu.addAction('API Configuration')
        api_config_action.triggered.connect(self.show_settings_dialog)
        
        # Help menu
        help_menu = menubar.addMenu('Help')
        about_action = help_menu.addAction('About')
        about_action.triggered.connect(self.show_about)
        
    def show_settings_dialog(self):
        """Show settings dialog for API configuration"""
        dialog = SettingsDialog(self.db_manager, self)
        dialog.exec()
        
    def show_about(self):
        """Show about dialog"""
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.about(self, "About", 
                         "Personal Music Collection\n\n"
                         "A desktop application for managing your personal music collection.\n"
                         "Phase 1 Implementation")
        
    def on_tab_changed(self, index):
        """Handle tab change events"""
        if index == 1:  # My Collection tab
            self.my_collection_tab.refresh_collection()

def main():
    app = QApplication(sys.argv)
    
    # Set application properties
    app.setApplicationName("Personal Music Collection")
    app.setOrganizationName("Personal Collection")
    
    # Create and show main window
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()