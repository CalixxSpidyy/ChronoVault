import os
import sys
import json
import time
import logging
from pathlib import Path

import service

# Configure basic logging to console and a log file
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("chronovault.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("ChronoVault.Main")

# Global instances
vault_service = None

def load_config() -> dict:
    """Loads config.json from the current directory."""
    config_path = Path(__file__).parent / "config.json"
    default_config = {
        "vault_portal_path": "",
        "destination_path": "D:\\ChronoVault",
        "fallback_destination_path": "C:\\ChronoVault_Storage",
        "stability_seconds": 5,
        "check_interval_seconds": 2,
        "max_workers": 3,
        "enable_db": True,
        "duplicate_action": "rename",
        "log_level": "INFO"
    }
    
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                logger.info("Loaded custom configuration from config.json")
                return config
        except Exception as e:
            logger.error(f"Failed to read config.json ({e}). Using default settings.")
    else:
        logger.info("No config.json found. Creating default one.")
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(default_config, f, indent=2)
        except Exception as e:
            logger.error(f"Could not create default config.json: {e}")
            
    return default_config


def main():
    global vault_service
    logger.info("=== Starting ChronoVault Background Automation ===")
    
    # 1. Load config
    config = load_config()
    
    # Adjust logging level from config
    log_level_str = config.get("log_level", "INFO").upper()
    log_level = getattr(logging, log_level_str, logging.INFO)
    logging.getLogger().setLevel(log_level)

    # 2. Instantiate and start service
    vault_service = service.ChronoVaultService(config)
    
    try:
        vault_service.start()
    except Exception as e:
        logger.critical(f"Failed to start ChronoVault Service: {e}", exc_info=True)
        sys.exit(1)

    logger.info("ChronoVault is running. Press Ctrl+C to terminate cleanly.")
    try:
        # Simple loop to keep main thread alive and let workers run
        while not vault_service.stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Ctrl+C detected. Shutting down ChronoVault cleanly...")
        vault_service.stop()
            
    logger.info("=== ChronoVault Shutdown Successfully ===")


if __name__ == "__main__":
    main()
