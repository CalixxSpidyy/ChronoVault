import os
import sys
import time
import hashlib
import datetime
import logging
from pathlib import Path

logger = logging.getLogger("ChronoVault.Utils")

def get_desktop_path() -> Path:
    """Returns the user's Desktop directory path on Windows, with automatic OneDrive detection."""
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        profile_path = Path(user_profile)
        # 1. Try OneDrive Desktop first
        onedrive_desktop = profile_path / "OneDrive" / "Desktop"
        if onedrive_desktop.exists():
            return onedrive_desktop
            
        # 2. Try standard Windows Desktop
        desktop = profile_path / "Desktop"
        if desktop.exists():
            return desktop
            
    # Fallback to home directory
    return Path(os.path.expanduser("~/Desktop"))

def get_top_level_item(path: Path, portal_path: Path) -> Path:
    """Resolves any nested file path to its parent item directly under the portal directory."""
    try:
        relative = path.relative_to(portal_path)
        parts = relative.parts
        if parts:
            return portal_path / parts[0]
    except Exception:
        pass
    return path

def get_path_size(path: Path) -> int:
    """Returns the size of a file, or the recursive size of all files inside a directory."""
    if not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except Exception:
            return 0
    elif path.is_dir():
        total = 0
        try:
            for item in path.rglob("*"):
                if item.is_file():
                    try:
                        total += item.stat().st_size
                    except Exception:
                        pass
        except Exception:
            pass
        return total
    return 0

def get_modified_week_str(path: Path) -> str:
    """Calculates the date-modified week of a path, returning a YYYY-MM-DD_to_YYYY-MM-DD string."""
    try:
        stat = path.stat()
        mtime = stat.st_mtime
        date_obj = datetime.datetime.fromtimestamp(mtime)
        
        # Calculate Monday (weekday 0) and Sunday (weekday 6)
        monday = date_obj - datetime.timedelta(days=date_obj.weekday())
        sunday = monday + datetime.timedelta(days=6)
        
        return f"{monday.strftime('%Y-%m-%d')}_to_{sunday.strftime('%Y-%m-%d')}"
    except Exception as e:
        logger.error(f"Error calculating modified week for {path}: {e}")
        # Fallback to current week
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        sunday = monday + datetime.timedelta(days=6)
        return f"{monday.strftime('%Y-%m-%d')}_to_{sunday.strftime('%Y-%m-%d')}"

def compute_sha256(filepath: Path) -> str:
    """Computes the SHA256 checksum of a file in chunks to prevent memory issues with large files."""
    if not filepath.is_file():
        return "DIRECTORY"
    sha256_hash = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            # Read in 64KB chunks
            for byte_block in iter(lambda: f.read(65536), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except Exception as e:
        logger.error(f"Error computing SHA256 hash for {filepath}: {e}")
        return ""

def is_path_locked(path: Path) -> bool:
    """Checks if a file or directory is locked on Windows.
    For files: tries to open in append mode.
    For folders: tries to temporarily rename the folder.
    """
    if not path.exists():
        return False
    if path.is_file():
        try:
            with open(path, "ab") as f:
                pass
            return False
        except (OSError, PermissionError):
            return True
    elif path.is_dir():
        # Temporarily rename the folder to test if any files inside are open/locked
        temp_name = path.with_name(path.name + f".cv_lock_test_{int(time.time())}")
        try:
            path.rename(temp_name)
            temp_name.rename(path)
            return False
        except (OSError, PermissionError):
            return True
    return False

def get_category(filename: str) -> str:
    """Determines the category of a file based on its extension."""
    ext = os.path.splitext(filename)[1].lower()
    
    categories = {
        "Movies": [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg", ".mpeg"],
        "PDFs": [".pdf"],
        "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp", ".svg", ".ico"],
        "Archives": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".cab"],
        "Audio": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"],
        "Documents": [".docx", ".xlsx", ".pptx", ".doc", ".xls", ".ppt", ".txt", ".rtf", ".csv", ".odt", ".epub"]
    }
    
    for category, extensions in categories.items():
        if ext in extensions:
            return category
            
    return "Others"
