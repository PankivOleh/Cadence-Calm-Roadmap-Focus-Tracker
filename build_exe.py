"""Build lean standalone Cadence.exe using PyInstaller + pywebview."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICON_PATH = ROOT / "assets" / "app_icon.ico"
WEB_DIR = ROOT / "app" / "web"


def build_exe() -> int:
    if not ICON_PATH.exists():
        print(f"Warning: icon not found at {ICON_PATH}", file=sys.stderr)
    if not WEB_DIR.exists():
        print(f"Error: web UI directory missing at {WEB_DIR}", file=sys.stderr)
        return 1

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "Cadence",
        "--add-data",
        f"{WEB_DIR};app/web",
        "--hidden-import",
        "clr",
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--exclude-module",
        "PySide6",
        "--exclude-module",
        "shiboken6",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "unittest",
        "--exclude-module",
        "doctest",
        "--exclude-module",
        "pydoc",
        "--exclude-module",
        "webview.platforms.android",
        "--exclude-module",
        "webview.platforms.cocoa",
        "--exclude-module",
        "webview.platforms.gtk",
        "--exclude-module",
        "webview.platforms.qt",
        "--exclude-module",
        "webview.platforms.cef",
        "--exclude-module",
        "webview.platforms.mshtml",
    ]
    if ICON_PATH.exists():
        cmd.extend(["--icon", str(ICON_PATH), "--add-data", f"{ICON_PATH};assets"])

    cmd.append(str(ROOT / "main.py"))

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(ROOT), check=False)
    return int(result.returncode)


if __name__ == "__main__":
    raise SystemExit(build_exe())
