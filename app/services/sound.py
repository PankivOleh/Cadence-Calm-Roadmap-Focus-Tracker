"""Gentle non-jarring completion chime for timer sessions."""

from __future__ import annotations

import sys


def play_gentle_chime(enabled: bool = True, kind: str = "focus") -> None:
    """Play a soft OS notification sound without blocking the UI thread."""
    if not enabled:
        return
    try:
        if sys.platform == "win32":
            import winsound

            sound_flag = winsound.MB_ICONASTERISK if kind == "break" else winsound.MB_OK
            winsound.MessageBeep(sound_flag)
    except Exception:
        pass
