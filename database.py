import sqlite3
import logging
import datetime
from pathlib import Path

logger = logging.getLogger("ChronoVault.Database")

def init_db(db_path: Path):
    """Initializes the SQLite database and creates the processed_files table if it doesn't exist."""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create the table for logging processed files
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS processed_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                original_path TEXT NOT NULL,
                destination_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                sha256 TEXT,
                creation_time TEXT,
                processed_time TEXT NOT NULL,
                category TEXT
            )
        """)
        
        # Create index on SHA256 for fast duplicate checking
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_sha256 ON processed_files (sha256)
        """)
        
        conn.commit()
        conn.close()
        logger.info(f"Database initialized successfully at {db_path}")
    except Exception as e:
        logger.error(f"Failed to initialize database at {db_path}: {e}")
        raise

def add_processed_file(db_path: Path, filename: str, original_path: str, destination_path: str, file_size: int, sha256: str, creation_time: str, category: str) -> bool:
    """Inserts a new record into the processed_files database."""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        processed_time = datetime.datetime.now().isoformat()
        
        cursor.execute("""
            INSERT INTO processed_files (
                filename, original_path, destination_path, file_size, sha256, creation_time, processed_time, category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (filename, original_path, destination_path, file_size, sha256, creation_time, processed_time, category))
        
        conn.commit()
        conn.close()
        logger.debug(f"Logged file metadata to DB: {filename}")
        return True
    except Exception as e:
        logger.error(f"Failed to log file metadata to DB for {filename}: {e}")
        return False

def hash_exists(db_path: Path, sha256: str) -> bool:
    """Checks if a file with the same SHA256 has already been processed."""
    if not sha256:
        return False
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT id FROM processed_files WHERE sha256 = ? LIMIT 1", (sha256,))
        result = cursor.fetchone()
        
        conn.close()
        return result is not None
    except Exception as e:
        logger.error(f"Error checking hash existence in DB: {e}")
        return False

def get_db_stats(db_path: Path) -> dict:
    """Returns database statistics like total files and total bytes moved."""
    stats = {"total_files": 0, "total_size_bytes": 0}
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*), SUM(file_size) FROM processed_files")
        result = cursor.fetchone()
        if result:
            stats["total_files"] = result[0] or 0
            stats["total_size_bytes"] = result[1] or 0
            
        conn.close()
    except Exception as e:
        logger.error(f"Error fetching DB stats: {e}")
    return stats
