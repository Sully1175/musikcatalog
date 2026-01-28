import sqlite3
import os
from typing import Optional, List, Dict, Any

class DatabaseManager:
    def __init__(self):
        self.data_dir = os.path.join(os.path.expanduser("~"), ".music_collection")
        os.makedirs(self.data_dir, exist_ok=True)
        
        self.personal_db_path = os.path.join(self.data_dir, "personal.db")
        self.catalog_db_path = os.path.join(self.data_dir, "catalog.db")
        
        self.init_databases()
    
    def init_databases(self):
        """Initialize both databases with required schemas"""
        self.init_personal_db()
        self.init_catalog_db()
    
    def init_personal_db(self):
        """Initialize personal collection database with Phase 1 schema"""
        with sqlite3.connect(self.personal_db_path) as conn:
            cursor = conn.cursor()
            
            # Core Collection table (Phase 1 + Notes Update)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS personal_collection (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    release_mbid TEXT UNIQUE,
                    release_group_mbid TEXT,
                    artist_name TEXT,
                    release_title TEXT,
                    release_year TEXT,
                    format TEXT,
                    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
                    notes TEXT,
                    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_enriched DATETIME
                )
            ''')
            
            # Add notes column if it doesn't exist (for existing databases)
            cursor.execute('''
                ALTER TABLE personal_collection ADD COLUMN notes TEXT
            ''')
            
            # Discogs Pricing table (Phase 1 placeholder)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS discogs_data (
                    release_mbid TEXT PRIMARY KEY,
                    discogs_id INTEGER,
                    low_price REAL,
                    median_price REAL,
                    high_price REAL,
                    currency TEXT,
                    last_updated DATETIME,
                    retry_count INTEGER DEFAULT 0
                )
            ''')
            
            # Artwork Cache table (Phase 1 placeholder)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS artwork_cache (
                    release_mbid TEXT PRIMARY KEY,
                    image_path TEXT,
                    image_size INTEGER,
                    format TEXT,
                    added_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Release Labels table (Phase 1 placeholder)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS release_labels (
                    release_mbid TEXT,
                    label_name TEXT,
                    label_mbid TEXT,
                    PRIMARY KEY (release_mbid, label_mbid)
                )
            ''')
            
            # Release Personnel table (Phase 1 placeholder)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS release_personnel (
                    release_mbid TEXT,
                    person_name TEXT,
                    person_mbid TEXT,
                    role TEXT,
                    PRIMARY KEY (release_mbid, person_mbid, role)
                )
            ''')
            
            conn.commit()
    
    def init_catalog_db(self):
        """Initialize catalog search results database with Phase 1 schema"""
        with sqlite3.connect(self.catalog_db_path) as conn:
            cursor = conn.cursor()
            
            # Cached search results (Phase 1)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS search_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    search_query TEXT,
                    result_type TEXT,
                    release_mbid TEXT,
                    release_group_mbid TEXT,
                    artist_name TEXT,
                    release_title TEXT,
                    release_year TEXT,
                    cached_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
    
    # Personal Collection methods
    def add_to_collection(self, release_data: Dict[str, Any]) -> bool:
        """Add a release to personal collection"""
        try:
            with sqlite3.connect(self.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO personal_collection 
                    (release_mbid, release_group_mbid, artist_name, release_title, release_year, format, rating, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    release_data.get('release_mbid'),
                    release_data.get('release_group_mbid'),
                    release_data.get('artist_name'),
                    release_data.get('release_title'),
                    release_data.get('release_year'),
                    release_data.get('format'),
                    release_data.get('rating'),
                    release_data.get('notes')
                ))
                conn.commit()
                return True
        except sqlite3.Error as e:
            print(f"Error adding to collection: {e}")
            return False
    
    def get_collection(self) -> List[Dict[str, Any]]:
        """Get all items in personal collection"""
        try:
            with sqlite3.connect(self.personal_db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM personal_collection ORDER BY added_at DESC')
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"Error getting collection: {e}")
            return []
    
    def is_in_collection(self, release_mbid: str) -> bool:
        """Check if a release is already in collection"""
        try:
            with sqlite3.connect(self.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT 1 FROM personal_collection WHERE release_mbid = ?', (release_mbid,))
                return cursor.fetchone() is not None
        except sqlite3.Error:
            return False
    
    # Catalog search methods
    def cache_search_results(self, search_query: str, search_type: str, results: List[Dict[str, Any]]):
        """Cache MusicBrainz search results"""
        try:
            with sqlite3.connect(self.catalog_db_path) as conn:
                cursor = conn.cursor()
                # Clear old results for this query and type
                cursor.execute('DELETE FROM search_results WHERE search_query = ? AND result_type = ?', 
                             (search_query, search_type))
                
                # Insert new results
                for result in results:
                    cursor.execute('''
                        INSERT INTO search_results 
                        (search_query, result_type, release_mbid, release_group_mbid, 
                         artist_name, release_title, release_year)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        search_query,
                        result.get('result_type'),
                        result.get('release_mbid'),
                        result.get('release_group_mbid'),
                        result.get('artist_name'),
                        result.get('release_title'),
                        result.get('release_year')
                    ))
                conn.commit()
        except sqlite3.Error as e:
            print(f"Error caching search results: {e}")
    
    def get_cached_results(self, search_query: str, search_type: str) -> List[Dict[str, Any]]:
        """Get cached search results for a query and type"""
        try:
            with sqlite3.connect(self.catalog_db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT DISTINCT release_mbid, release_group_mbid, artist_name, release_title, release_year, result_type
                    FROM search_results 
                    WHERE search_query = ? AND result_type = ?
                    ORDER BY release_year DESC
                ''', (search_query, search_type))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"Error getting cached results: {e}")
            return []
    
    def update_release_notes(self, release_mbid: str, notes: str) -> bool:
        """Update notes for a specific release"""
        try:
            with sqlite3.connect(self.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE personal_collection 
                    SET notes = ? 
                    WHERE release_mbid = ?
                ''', (notes, release_mbid))
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.Error as e:
            print(f"Error updating notes: {e}")
            return False
    
    def get_release_notes(self, release_mbid: str) -> Optional[str]:
        """Get notes for a specific release"""
        try:
            with sqlite3.connect(self.personal_db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT notes FROM personal_collection WHERE release_mbid = ?
                ''', (release_mbid,))
                row = cursor.fetchone()
                return row[0] if row and row[0] else None
        except sqlite3.Error:
            return None
    
    def get_connection(self, db_type: str = "personal") -> sqlite3.Connection:
        """Get database connection for advanced operations"""
        if db_type == "personal":
            return sqlite3.connect(self.personal_db_path)
        elif db_type == "catalog":
            return sqlite3.connect(self.catalog_db_path)
        else:
            raise ValueError("db_type must be 'personal' or 'catalog'")