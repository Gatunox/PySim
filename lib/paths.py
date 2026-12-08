"""Where PySim keeps its files: in its own folder, whatever folder it is started from."""
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = str(APP_DIR / "data" / "config.json")
LOG_FILE = str(APP_DIR / "pysim.log")
LOGS_DIR = str(APP_DIR / "logs")  # transaction logs, one folder per sequence
