import os
import shutil
import time
import queue
import threading
import logging
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import utils
import database

logger = logging.getLogger("ChronoVault.Service")

class StagingZone:
    """Thread-safe staging zone for monitoring incoming files and folders."""
    def __init__(self):
        self._files = {}
        self._lock = threading.Lock()

    def add_or_update(self, filepath: Path, size: int):
        with self._lock:
            now = time.time()
            if filepath not in self._files:
                logger.debug(f"Staging item: {filepath} (initial size: {size} bytes)")
                self._files[filepath] = {
                    "last_size": size,
                    "last_changed_time": now
                }
            else:
                entry = self._files[filepath]
                if entry["last_size"] != size:
                    logger.debug(f"Item size updated: {filepath} -> {size} bytes")
                    entry["last_size"] = size
                    entry["last_changed_time"] = now

    def remove(self, filepath: Path):
        with self._lock:
            if filepath in self._files:
                del self._files[filepath]

    def get_snapshot(self):
        with self._lock:
            return dict(self._files)


class PortalHandler(FileSystemEventHandler):
    """Watchdog event handler for the vault_portal folder.
    Maps nested file events to their top-level parents directly inside the portal.
    """
    def __init__(self, staging_zone: StagingZone, portal_path: Path):
        super().__init__()
        self.staging_zone = staging_zone
        self.portal_path = portal_path

    def on_created(self, event):
        top_level = utils.get_top_level_item(Path(event.src_path), self.portal_path)
        if top_level == self.portal_path:
            return
        size = utils.get_path_size(top_level)
        self.staging_zone.add_or_update(top_level, size)

    def on_modified(self, event):
        top_level = utils.get_top_level_item(Path(event.src_path), self.portal_path)
        if top_level == self.portal_path:
            return
        size = utils.get_path_size(top_level)
        self.staging_zone.add_or_update(top_level, size)

    def on_moved(self, event):
        src_top = utils.get_top_level_item(Path(event.src_path), self.portal_path)
        dest_top = utils.get_top_level_item(Path(event.dest_path), self.portal_path)
        
        if src_top != self.portal_path:
            self.staging_zone.remove(src_top)
        
        if dest_top != self.portal_path:
            size = utils.get_path_size(dest_top)
            self.staging_zone.add_or_update(dest_top, size)


class ChronoVaultService:
    """The central orchestration service for ChronoVault."""
    def __init__(self, config: dict):
        self.config = config
        self.db_path = Path(os.environ.get("USERPROFILE", "C:\\")) / "ChronoVault_Storage" / "chronovault.db"
        self.staging_zone = StagingZone()
        self.transfer_queue = queue.Queue()
        self.stop_event = threading.Event()
        
        self.observer = None
        self.poller_thread = None
        self.worker_threads = []
        
        self.vault_portal_path = None
        self.destination_path = None

    def resolve_paths(self):
        """Resolves config paths, handles Fallbacks, and creates directories."""
        # 1. Resolve Watch/Portal path
        portal_config = self.config.get("vault_portal_path", "")
        if not portal_config:
            self.vault_portal_path = utils.get_desktop_path() / "vault_portal"
        else:
            self.vault_portal_path = Path(portal_config)

        # 2. Resolve Destination path and verify writability
        dest_config = Path(self.config.get("destination_path", "D:\\ChronoVault"))
        fallback_dest = Path(self.config.get("fallback_destination_path", "C:\\ChronoVault_Storage"))

        self.destination_path = dest_config
        try:
            self.destination_path.mkdir(parents=True, exist_ok=True)
            # Test writability by writing a temp file
            test_file = self.destination_path / ".write_test"
            test_file.touch()
            test_file.unlink()
            logger.info(f"Target destination is active and writable: {self.destination_path}")
        except Exception as e:
            logger.warning(f"Preferred storage path '{dest_config}' is unavailable or unwritable ({e}). Using fallback: '{fallback_dest}'")
            self.destination_path = fallback_dest
            self.destination_path.mkdir(parents=True, exist_ok=True)

        # 3. Create portal path
        self.vault_portal_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Monitoring portal folder: {self.vault_portal_path}")

        # 4. Set Database location based on the resolved destination path to keep it localized
        self.db_path = self.destination_path / "chronovault.db"
        if self.config.get("enable_db", True):
            database.init_db(self.db_path)

    def initial_scan(self):
        """Scans the portal directory on startup for any existing files and folders."""
        logger.info("Performing initial scan of vault_portal on startup...")
        try:
            for item in self.vault_portal_path.iterdir():
                # Add both top-level files and folders directly inside the portal
                size = utils.get_path_size(item)
                self.staging_zone.add_or_update(item, size)
            logger.info("Initial startup scan complete.")
        except Exception as e:
            logger.error(f"Error during initial startup scan: {e}")

    def start(self):
        """Starts all background monitoring and worker threads."""
        self.stop_event.clear()
        self.resolve_paths()
        
        # 1. Startup Scan
        self.initial_scan()

        # 2. Start Watchdog Observer
        event_handler = PortalHandler(self.staging_zone, self.vault_portal_path)
        self.observer = Observer()
        self.observer.schedule(event_handler, str(self.vault_portal_path), recursive=True) # Now recursive so we catch nested sub-files!
        self.observer.start()
        logger.info("Watchdog folder monitoring started recursively.")

        # 3. Start Size Stability Poller Thread
        self.poller_thread = threading.Thread(target=self.stability_poller, name="StabilityPoller", daemon=True)
        self.poller_thread.start()

        # 4. Start Move Workers ThreadPool
        num_workers = self.config.get("max_workers", 3)
        for i in range(num_workers):
            t = threading.Thread(target=self.move_worker, name=f"MoveWorker-{i+1}", daemon=True)
            t.start()
            self.worker_threads.append(t)
        logger.info(f"Started {num_workers} Move Worker threads.")

    def stop(self):
        """Signals threads to stop and joins them cleanly."""
        logger.info("Stopping ChronoVault service components...")
        self.stop_event.set()

        if self.observer:
            self.observer.stop()
            self.observer.join()
            logger.info("Watchdog observer stopped.")

        # Join poller
        if self.poller_thread:
            self.poller_thread.join(timeout=3)

        # Notify workers to wake up and exit
        for _ in self.worker_threads:
            self.transfer_queue.put(None)
            
        for t in self.worker_threads:
            t.join(timeout=3)
            
        self.worker_threads.clear()
        logger.info("All background service threads terminated.")

    def stability_poller(self):
        """Periodically evaluates staged items to see if their size has stabilized."""
        stability_seconds = self.config.get("stability_seconds", 5)
        check_interval = self.config.get("check_interval_seconds", 2)
        
        logger.info(f"Stability Poller started. Target stability: {stability_seconds}s, Check interval: {check_interval}s")
        
        while not self.stop_event.is_set():
            time.sleep(check_interval)
            
            snapshot = self.staging_zone.get_snapshot()
            now = time.time()
            
            for filepath, entry in snapshot.items():
                if self.stop_event.is_set():
                    break
                    
                if not filepath.exists():
                    self.staging_zone.remove(filepath)
                    continue
                
                try:
                    current_size = utils.get_path_size(filepath)
                except Exception:
                    continue
                    
                if current_size != entry["last_size"]:
                    self.staging_zone.add_or_update(filepath, current_size)
                else:
                    stable_duration = now - entry["last_changed_time"]
                    if stable_duration >= stability_seconds:
                        if not utils.is_path_locked(filepath):
                            logger.info(f"Item '{filepath.name}' is stable & unlocked (Size: {current_size} bytes). Queuing for transfer...")
                            self.transfer_queue.put(filepath)
                            self.staging_zone.remove(filepath)
                        else:
                            logger.debug(f"Item '{filepath.name}' is stable but currently locked. Postponing...")

    def move_worker(self):
        """Worker thread logic: Processes stable files/folders, renames duplicates, and moves them to storage."""
        enable_db = self.config.get("enable_db", True)
        
        while not self.stop_event.is_set():
            try:
                filepath = self.transfer_queue.get(timeout=1.0)
                if filepath is None:
                    break
            except queue.Empty:
                continue

            if not filepath.exists():
                self.transfer_queue.task_done()
                continue

            try:
                # 1. Determine type & metadata
                is_dir = filepath.is_dir()
                sha256 = ""
                category = "Folder" if is_dir else utils.get_category(filepath.name)
                
                if enable_db and not is_dir:
                    logger.debug(f"Computing SHA256 hash for {filepath.name}...")
                    sha256 = utils.compute_sha256(filepath)
                    
                    if database.hash_exists(self.db_path, sha256):
                        logger.info(f"Duplicate content detected via SHA256 hash for: {filepath.name}")

                # 2. Get Week Folder Name (YYYY-MM-DD_to_YYYY-MM-DD based on modification time)
                week_folder_name = utils.get_modified_week_str(filepath)
                target_dir = self.destination_path / week_folder_name
                target_dir.mkdir(parents=True, exist_ok=True)

                # 3. Determine unique file/folder path (handle naming duplicates)
                filename = filepath.name
                target_path = target_dir / filename
                
                if target_path.exists():
                    if is_dir:
                        name_part, ext = filename, ""
                    else:
                        name_part, ext = os.path.splitext(filename)
                        
                    counter = 1
                    while True:
                        new_name = f"{name_part}_({counter}){ext}"
                        target_path = target_dir / new_name
                        if not target_path.exists():
                            filename = new_name
                            break
                        counter += 1
                    logger.info(f"Naming conflict. Renaming to: {filename}")

                # 4. Perform Transfer
                file_size = utils.get_path_size(filepath)
                logger.info(f"Moving {category.lower()} '{filepath.name}' -> '{target_path}'...")
                
                shutil.move(str(filepath), str(target_path))
                
                # 5. Log to DB
                if enable_db:
                    database.add_processed_file(
                        self.db_path,
                        filename,
                        str(filepath),
                        str(target_path),
                        file_size,
                        sha256,
                        week_folder_name,
                        category
                    )
                
                logger.info(f"Successfully processed and organized: {filename}")
                
            except Exception as e:
                logger.error(f"Error processing item '{filepath}': {e}", exc_info=True)
                if filepath.exists():
                    logger.info(f"Re-staging item '{filepath}' for retry later.")
                    try:
                        self.staging_zone.add_or_update(filepath, utils.get_path_size(filepath))
                    except Exception:
                        pass
            finally:
                self.transfer_queue.task_done()
