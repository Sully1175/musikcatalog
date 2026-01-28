from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QMessageBox, QFormLayout,
                             QGroupBox, QTextEdit, QTabWidget)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont

from src.settings.token_manager import TokenManager
from src.ui.cache_settings import CacheSettingsWidget
from src.utils.export_import import ExportImportDialog

class SettingsDialog(QDialog):
    token_updated = pyqtSignal()
    
    def __init__(self, db_manager=None, parent=None):
        super().__init__(parent)
        self.token_manager = TokenManager()
        self.db_manager = db_manager
        self.init_ui()
        self.load_current_token()
    
    def init_ui(self):
        self.setWindowTitle("API Configuration")
        self.setModal(True)
        self.resize(500, 300)
        
        layout = QVBoxLayout(self)
        
        # Create tab widget
        self.tab_widget = QTabWidget()
        
        # API Configuration Tab
        api_tab = QWidget()
        api_layout = QVBoxLayout(api_tab)
        
        # Discogs API Configuration
        discogs_group = QGroupBox("Discogs API")
        discogs_layout = QFormLayout(discogs_group)
        
        # Token input
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_input.setPlaceholderText("Enter your Discogs personal access token")
        discogs_layout.addRow("Personal Access Token:", self.token_input)
        
        # Current token display
        self.current_token_label = QLabel("No token configured")
        self.current_token_label.setStyleSheet("color: gray; font-style: italic;")
        discogs_layout.addRow("Current Token:", self.current_token_label)
        
        # Token info
        token_info = QTextEdit()
        token_info.setReadOnly(True)
        token_info.setMaximumHeight(80)
        token_info.setPlainText(
            "Get your Discogs personal access token from:\n"
            "https://www.discogs.com/settings/developers\n"
            "Create a new app and copy the personal access token."
        )
        discogs_layout.addRow(token_info)
        
        layout.addWidget(discogs_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.test_button = QPushButton("Test Token")
        self.test_button.clicked.connect(self.test_token)
        
        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_token)
        self.save_button.setEnabled(False)
        
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear_token)
        
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addWidget(self.test_button)
        button_layout.addStretch()
        button_layout.addWidget(self.save_button)
        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.cancel_button)
        
        api_layout.addLayout(button_layout)
        api_tab.setLayout(api_layout)
        self.tab_widget.addTab(api_tab, "API Configuration")
        
        # Cache & Storage Tab
        cache_tab = QWidget()
        cache_layout = QVBoxLayout(cache_tab)
        
        self.cache_settings = CacheSettingsWidget(self)
        cache_layout.addWidget(self.cache_settings)
        
        self.tab_widget.addTab(cache_tab, "Cache & Storage")
        
        # Export/Import Tab
        export_tab = QWidget()
        export_layout = QVBoxLayout(export_tab)
        
        self.export_import_dialog = ExportImportDialog(self.db_manager, self)
        export_layout.addWidget(self.export_import_dialog)
        
        self.tab_widget.addTab(export_tab, "Export/Import")
        
        layout.addWidget(self.tab_widget)
        
# Connect settings changed signal
        if hasattr(self.cache_settings, 'settings_changed'):
            self.cache_settings.settings_changed.connect(self.on_settings_changed)
        
        # Connect signals
        self.token_input.textChanged.connect(self.on_token_changed)
    
    def load_current_token(self):
        """Load and display current token"""
        masked_token = self.token_manager.get_masked_token()
        if masked_token:
            self.current_token_label.setText(masked_token)
            self.current_token_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.current_token_label.setText("No token configured")
            self.current_token_label.setStyleSheet("color: gray; font-style: italic;")
    
    def on_token_changed(self):
        """Handle token input changes"""
        token = self.token_input.text().strip()
        self.save_button.setEnabled(bool(token))
    
    def test_token(self):
        """Test the Discogs token"""
        token = self.token_input.text().strip()
        if not token:
            QMessageBox.warning(self, "Warning", "Please enter a token to test")
            return
        
        self.test_button.setEnabled(False)
        self.test_button.setText("Testing...")
        
        # Test token in background thread
        from PyQt6.QtCore import QThread
        
        class TokenTestThread(QThread):
            def __init__(self, token_manager, token):
                super().__init__()
                self.token_manager = token_manager
                self.token = token
                self.result = None
            
            def run(self):
                self.result = self.token_manager.validate_discogs_token(self.token)
        
        self.test_thread = TokenTestThread(self.token_manager, token)
        self.test_thread.finished.connect(self.on_token_tested)
        self.test_thread.start()
    
    def on_token_tested(self):
        """Handle token test result"""
        self.test_button.setEnabled(True)
        self.test_button.setText("Test Token")
        
        if self.test_thread.result:
            QMessageBox.information(self, "Success", "Token is valid and working!")
        else:
            QMessageBox.warning(self, "Error", "Token validation failed. Please check your token.")
    
    def save_token(self):
        """Save the Discogs token"""
        token = self.token_input.text().strip()
        if not token:
            QMessageBox.warning(self, "Warning", "Please enter a token to save")
            return
        
        # Validate token before saving
        if not self.token_manager.validate_discogs_token(token):
            QMessageBox.warning(self, "Error", "Token validation failed. Please check your token.")
            return
        
        # Save token
        if self.token_manager.store_discogs_token(token):
            QMessageBox.information(self, "Success", "Token saved successfully!")
            self.load_current_token()
            self.token_updated.emit()
            self.accept()
        else:
            QMessageBox.critical(self, "Error", "Failed to save token")
    
    def clear_token(self):
        """Clear the stored Discogs token"""
        reply = QMessageBox.question(self, "Confirm", 
                                     "Are you sure you want to clear the stored Discogs token?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply == QMessageBox.StandardButton.Yes:
            if self.token_manager.clear_discogs_token():
                QMessageBox.information(self, "Success", "Token cleared successfully!")
                self.load_current_token()
                self.token_input.clear()
                self.token_updated.emit()
            else:
                QMessageBox.critical(self, "Error", "Failed to clear token")