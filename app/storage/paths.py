"""Data directory, database path, and bundled resource resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app.config import APP_NAME

DB_FILENAME = "roadmap_tracker.db"


def get_data_dir() -> Path:
    """Return persistent user data directory shared by dev runs and frozen EXE."""
    env_dir = os.environ.get("ROADMAP_DATA_DIR")
    if env_dir:
        data_dir = Path(env_dir).expanduser().resolve()
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            data_dir = Path(local_app_data) / APP_NAME
        else:
            data_dir = Path.home() / "AppData" / "Local" / APP_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_db_path() -> Path:
    """Return SQLite DB path, respecting ROADMAP_DB_PATH override when set."""
    env_db = os.environ.get("ROADMAP_DB_PATH")
    if env_db:
        db_path = Path(env_db).expanduser().resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return db_path
    return get_data_dir() / DB_FILENAME


def get_resource_path(relative_path: str) -> Path:
    """Resolve bundled asset path in both development and PyInstaller frozen mode."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base_dir = Path(meipass)
    else:
        base_dir = Path(__file__).resolve().parents[2]
    return base_dir / relative_path
