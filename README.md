# ChronoVault 🕑📁

ChronoVault is a lightweight, robust Python background file automation system designed for Windows. It continuously monitors a designated portal folder on your Desktop (`vault_portal`), safely detects when file and folder transfers are fully completed, and automatically organizes them directly into weekly storage folders on your destination drive (`D:\ChronoVault` with automatic `C:` fallback).

---

## ✨ Features

- **📂 Recursive Folder Transfers**: Drop entire nested directory structures into the portal; ChronoVault monitors their recursive size and moves them as a single cohesive unit once fully transferred.
- **⏱️ Double-Safety Stability Poller**: Avoids processing files/folders that are still in transit by monitoring size stability over time (default: 5 seconds) and verifying that no active write locks are held.
- **📅 Weekly Interval Sorting**: Automatically groups files and folders into chronological directories representing Monday-to-Sunday weekly ranges (e.g., `2026-05-25_to_2026-05-31`).
- **🔧 Date-Modified Organizing**: Uses the last modification timestamp (`st_mtime`) of files and folders to preserve historical chronological contexts.
- **🔄 No-Overwrite Renaming**: Resolves naming conflicts in target storage directories by automatically appending incremental numbered suffixes (e.g., `document_(1).pdf`).
- **💻 Smart Windows Desktop Resolving**: Automatically detects if you are using Microsoft OneDrive and places the `vault_portal` directly on your visible cloud-synced Desktop (`OneDrive\Desktop`).
- **🗃️ SQLite Database Log**: Records complete metadata (file names, sizes, SHA256 hashes, creation dates, processed dates) in `chronovault.db` for fast duplicate contents lookup.
- **🛑 Clean Background Mode**: Pure console daemon with optimized thread execution, clean logs, and graceful shutdown on `Ctrl+C`.

---

## ⚙️ Architecture

```
Watcher (Watchdog recursively monitoring portal)
  ↓
Staging Zone (Maps events to top-level folder units)
  ↓
Stability Checker (Verifies recursive size and handles locks)
  ↓
Move Queue (Multi-threaded workers)
  ↓
Target Drive (D:\ChronoVault or C:\ChronoVault_Storage fallback)
  ↓
Metadata Logger (Logs to local chronovault.db SQLite index)
```

---

## 🚀 Quick Start

### 1. Prerequisites
Ensure you have Python 3.8+ installed on your system. Install the required file-watcher package:
```bash
pip install watchdog
```

### 2. Configuration
You can edit the `config.json` file in the folder to adjust thresholds or set custom fallback directories:
```json
{
  "vault_portal_path": "",
  "destination_path": "D:\\ChronoVault",
  "fallback_destination_path": "C:\\ChronoVault_Storage",
  "stability_seconds": 5,
  "check_interval_seconds": 2,
  "max_workers": 3,
  "enable_db": true,
  "duplicate_action": "rename",
  "log_level": "INFO"
}
```
*Note: If `vault_portal_path` is left empty `""`, ChronoVault automatically places the portal directly on your physical/OneDrive Desktop.*

### 3. Running ChronoVault
Simply open a PowerShell or Command Prompt in the repository folder and run:
```powershell
python main.py
```

Press `Ctrl+C` inside the terminal window to safely stop background worker threads and exit the service.
