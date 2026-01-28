from typing import Dict, Any, List
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QGroupBox, QScrollArea)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from collections import Counter

class AnalyticsWorker(QThread):
    analytics_ready = pyqtSignal(dict)
    analytics_failed = pyqtSignal(str)
    
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
    
    def run(self):
        """Calculate collection analytics"""
        try:
            analytics = self._calculate_analytics()
            self.analytics_ready.emit(analytics)
        except Exception as e:
            self.analytics_failed.emit(f"Analytics calculation failed: {str(e)}")
    
    def _calculate_analytics(self) -> Dict[str, Any]:
        """Calculate comprehensive collection analytics"""
        try:
            import sqlite3
            with sqlite3.connect(self.db_manager.personal_db_path) as conn:
                cursor = conn.cursor()
                
                # Basic stats
                cursor.execute("SELECT COUNT(*) FROM personal_collection")
                total_items = cursor.fetchone()[0]
                
                if total_items == 0:
                    return self._empty_analytics()
                
                # Format distribution
                cursor.execute("""
                    SELECT format, COUNT(*) as count 
                    FROM personal_collection 
                    WHERE format IS NOT NULL AND format != ''
                    GROUP BY format
                    ORDER BY count DESC
                """)
                format_rows = cursor.fetchall()
                format_dist = dict(format_rows)
                
                # Label distribution
                cursor.execute("""
                    SELECT rl.label_name, COUNT(*) as count
                    FROM personal_collection pc
                    JOIN release_labels rl ON pc.release_mbid = rl.release_mbid
                    GROUP BY rl.label_name
                    ORDER BY count DESC
                    LIMIT 10
                """)
                label_rows = cursor.fetchall()
                label_dist = dict(label_rows)
                
                # Personnel distribution
                cursor.execute("""
                    SELECT rp.person_name, COUNT(*) as count
                    FROM personal_collection pc
                    JOIN release_personnel rp ON pc.release_mbid = rp.release_mbid
                    GROUP BY rp.person_name
                    ORDER BY count DESC
                    LIMIT 10
                """)
                personnel_rows = cursor.fetchall()
                personnel_dist = dict(personnel_rows)
                
                # Rating distribution
                cursor.execute("""
                    SELECT rating, COUNT(*) as count
                    FROM personal_collection
                    WHERE rating IS NOT NULL
                    GROUP BY rating
                    ORDER BY rating
                """)
                rating_rows = cursor.fetchall()
                rating_dist = dict(rating_rows)
                
                # Year distribution
                cursor.execute("""
                    SELECT release_year, COUNT(*) as count
                    FROM personal_collection
                    WHERE release_year IS NOT NULL AND release_year != ''
                    GROUP BY release_year
                    ORDER BY release_year DESC
                    LIMIT 20
                """)
                year_rows = cursor.fetchall()
                year_dist = dict(year_rows)
                
                # Pricing coverage
                cursor.execute("""
                    SELECT COUNT(*) FROM personal_collection pc
                    LEFT JOIN discogs_data dd ON pc.release_mbid = dd.release_mbid
                    WHERE dd.discogs_id IS NOT NULL
                """)
                items_with_pricing = cursor.fetchone()[0]
                
                cursor.execute("""
                    SELECT COUNT(*) FROM personal_collection pc
                    LEFT JOIN artwork_cache ac ON pc.release_mbid = ac.release_mbid
                    WHERE ac.image_path IS NOT NULL
                """)
                items_with_artwork = cursor.fetchone()[0]
                
                # Notes coverage
                cursor.execute("""
                    SELECT COUNT(*) FROM personal_collection
                    WHERE notes IS NOT NULL AND notes != ''
                """)
                items_with_notes = cursor.fetchone()[0]
                
                # Collection value (median prices)
                cursor.execute("""
                    SELECT SUM(dd.median_price)
                    FROM personal_collection pc
                    JOIN discogs_data dd ON pc.release_mbid = dd.release_mbid
                    WHERE dd.median_price IS NOT NULL
                """)
                total_value_row = cursor.fetchone()
                total_value = total_value_row[0] if total_value_row[0] else 0
                
                return {
                    'total_items': total_items,
                    'format_distribution': format_dist,
                    'top_labels': label_dist,
                    'top_personnel': personnel_dist,
                    'rating_distribution': rating_dist,
                    'year_distribution': year_dist,
                    'coverage': {
                        'pricing_percent': (items_with_pricing / total_items * 100) if total_items > 0 else 0,
                        'artwork_percent': (items_with_artwork / total_items * 100) if total_items > 0 else 0,
                        'notes_percent': (items_with_notes / total_items * 100) if total_items > 0 else 0
                    },
                    'collection_value': total_value,
                    'items_with_pricing': items_with_pricing,
                    'items_with_artwork': items_with_artwork,
                    'items_with_notes': items_with_notes
                }
                
        except Exception as e:
            raise Exception(f"Error calculating analytics: {str(e)}")
    
    def _empty_analytics(self) -> Dict[str, Any]:
        """Return analytics for empty collection"""
        return {
            'total_items': 0,
            'format_distribution': {},
            'top_labels': {},
            'top_personnel': {},
            'rating_distribution': {},
            'year_distribution': {},
            'coverage': {
                'pricing_percent': 0,
                'artwork_percent': 0,
                'notes_percent': 0
            },
            'collection_value': 0,
            'items_with_pricing': 0,
            'items_with_artwork': 0,
            'items_with_notes': 0
        }

class CollectionInsightsWidget(QWidget):
    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.analytics_data = None
        self.analytics_worker = None
        self.init_ui()
        self.load_analytics()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Collection Insights")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        layout.addWidget(title)
        
        # Scrollable content
        scroll_area = QScrollArea()
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        # Analytics container
        self.analytics_container = QWidget()
        self.analytics_layout = QVBoxLayout(self.analytics_container)
        self.analytics_layout.addWidget(QLabel("Loading analytics..."))
        scroll_layout.addWidget(self.analytics_container)
        
        scroll_area.setWidget(scroll_content)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # Refresh button
        refresh_button = QPushButton("Refresh Analytics")
        refresh_button.clicked.connect(self.refresh_analytics)
        layout.addWidget(refresh_button)
        
        # Apply dark theme
        self.setStyleSheet("""
            QWidget {
                background-color: #2b2b2b;
                color: #ffffff;
            }
            QScrollArea {
                background-color: #2b2b2b;
                border: 1px solid #555555;
                border-radius: 5px;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #555555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #333333;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #4a90e2;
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
            QLabel {
                color: #ffffff;
            }
        """)
    
    def load_analytics(self):
        """Load analytics data"""
        self.analytics_worker = AnalyticsWorker(self.db_manager)
        self.analytics_worker.analytics_ready.connect(self.display_analytics)
        self.analytics_worker.analytics_failed.connect(self.on_analytics_failed)
        self.analytics_worker.start()
    
    def refresh_analytics(self):
        """Refresh analytics data"""
        if self.analytics_worker and self.analytics_worker.isRunning():
            return
        
        self.analytics_layout.addWidget(QLabel("Refreshing analytics..."))
        self.load_analytics()
    
    def display_analytics(self, analytics: Dict[str, Any]):
        """Display analytics data"""
        self.analytics_data = analytics
        
        # Clear existing content
        for i in reversed(range(self.analytics_layout.count())):
            child = self.analytics_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        
        # Overview section
        overview_group = self._create_overview_group(analytics)
        self.analytics_layout.addWidget(overview_group)
        
        # Format distribution
        if analytics['format_distribution']:
            format_group = self._create_format_group(analytics['format_distribution'])
            self.analytics_layout.addWidget(format_group)
        
        # Top labels
        if analytics['top_labels']:
            labels_group = self._create_labels_group(analytics['top_labels'])
            self.analytics_layout.addWidget(labels_group)
        
        # Top personnel
        if analytics['top_personnel']:
            personnel_group = self._create_personnel_group(analytics['top_personnel'])
            self.analytics_layout.addWidget(personnel_group)
        
        # Coverage metrics
        coverage_group = self._create_coverage_group(analytics['coverage'])
        self.analytics_layout.addWidget(coverage_group)
        
        self.analytics_layout.addStretch()
    
    def on_analytics_failed(self, error_message: str):
        """Handle analytics failure"""
        # Clear existing content
        for i in reversed(range(self.analytics_layout.count())):
            child = self.analytics_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        
        error_label = QLabel(f"Error loading analytics: {error_message}")
        error_label.setStyleSheet("color: #ff6b6b; font-style: italic;")
        self.analytics_layout.addWidget(error_label)
    
    def _create_overview_group(self, analytics: Dict[str, Any]) -> QGroupBox:
        """Create overview statistics group"""
        group = QGroupBox("Collection Overview")
        layout = QVBoxLayout(group)
        
        # Total items
        total_label = QLabel(f"Total Items: {analytics['total_items']}")
        total_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(total_label)
        
        # Collection value
        if analytics['collection_value'] > 0:
            value_label = QLabel(f"Estimated Collection Value: ${analytics['collection_value']:.2f}")
            value_label.setStyleSheet("color: #4caf50; font-weight: bold;")
            layout.addWidget(value_label)
        
        return group
    
    def _create_format_group(self, format_dist: Dict[str, int]) -> QGroupBox:
        """Create format distribution group"""
        group = QGroupBox("Format Distribution")
        layout = QVBoxLayout(group)
        
        for format_name, count in list(format_dist.items())[:10]:
            # Create bar representation
            percentage = (count / sum(format_dist.values()) * 100)
            format_label = QLabel(f"{format_name}: {count} ({percentage:.1f}%)")
            layout.addWidget(format_label)
        
        return group
    
    def _create_labels_group(self, labels: Dict[str, int]) -> QGroupBox:
        """Create top labels group"""
        group = QGroupBox("Top Record Labels")
        layout = QVBoxLayout(group)
        
        for label, count in list(labels.items())[:10]:
            label_item = QLabel(f"{label}: {count} items")
            layout.addWidget(label_item)
        
        return group
    
    def _create_personnel_group(self, personnel: Dict[str, int]) -> QGroupBox:
        """Create top personnel group"""
        group = QGroupBox("Most Frequent Personnel")
        layout = QVBoxLayout(group)
        
        for person, count in list(personnel.items())[:10]:
            person_item = QLabel(f"{person}: {count} appearances")
            layout.addWidget(person_item)
        
        return group
    
    def _create_coverage_group(self, coverage: Dict[str, float]) -> QGroupBox:
        """Create coverage metrics group"""
        group = QGroupBox("Data Coverage")
        layout = QVBoxLayout(group)
        
        pricing_label = QLabel(f"Pricing Data: {coverage['pricing_percent']:.1f}%")
        pricing_label.setStyleSheet(f"color: {'#4caf50' if coverage['pricing_percent'] > 50 else '#ff9800'};")
        layout.addWidget(pricing_label)
        
        artwork_label = QLabel(f"Artwork: {coverage['artwork_percent']:.1f}%")
        artwork_label.setStyleSheet(f"color: {'#4caf50' if coverage['artwork_percent'] > 50 else '#ff9800'};")
        layout.addWidget(artwork_label)
        
        notes_label = QLabel(f"Notes: {coverage['notes_percent']:.1f}%")
        notes_label.setStyleSheet(f"color: {'#4caf50' if coverage['notes_percent'] > 50 else '#ff9800'};")
        layout.addWidget(notes_label)
        
        return group