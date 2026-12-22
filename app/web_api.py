"""Python <-> JavaScript bridge exposed to the pywebview desktop UI."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import shutil
import sys
import uuid
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from app.config import (
    STATUS_LABELS,
    STATUS_ORDER,
    TIMER_PRESETS,
    UK_WEEKDAYS_SHORT,
)
from app.services.schedule import (
    DAY_ROLE_RECOVERY,
    DAY_ROLE_STUDY,
    DEFAULT_WEEKLY_SCHEDULE,
    SCHEDULE_PRESETS,
    check_never_miss_twice,
    compute_streaks,
    format_short_date,
    format_ukrainian_date,
    format_week_range,
    get_day_cell_status,
    get_day_role,
    get_week_days,
    normalize_schedule,
    summarize_schedule,
)
from app.services.sound import play_gentle_chime
from app.storage.backup import export_json, export_markdown, import_json
from app.storage.database import Database
from app.storage.roadmap_import import ROADMAP_TEMPLATE_MD, parse_roadmap_file


def _save_dialog_type() -> Any:
    import webview

    fd = getattr(webview, "FileDialog", None)
    if fd is not None and hasattr(fd, "SAVE"):
        return fd.SAVE
    return webview.SAVE_DIALOG


def _open_dialog_type() -> Any:
    import webview

    fd = getattr(webview, "FileDialog", None)
    if fd is not None and hasattr(fd, "OPEN"):
        return fd.OPEN
    return webview.OPEN_DIALOG


VALID_THEMES = (
    "warm-obsidian",
    "warm-paper",
    "nordic-forest",
    "deep-space",
    "midnight-ocean",
    "kyoto-zen",
)
LEGACY_THEME_MAP: dict[str, str] = {
    "dark": "warm-obsidian",
    "system": "warm-obsidian",
    "light": "warm-paper",
}

VALID_ACCENTS = (
    "default",
    "sage",
    "teal",
    "stellar",
    "terracotta",
    "sakura",
    "lavender",
)
LEGACY_ACCENT_MAP: dict[str, str] = {
    "indigo": "stellar",
    "emerald": "sage",
    "amber": "terracotta",
    "rose": "sakura",
    "violet": "lavender",
}


def normalize_theme(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in VALID_THEMES:
        return val
    return LEGACY_THEME_MAP.get(val, "warm-obsidian")


def normalize_accent(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in VALID_ACCENTS:
        return val
    return LEGACY_ACCENT_MAP.get(val, "default")
VALID_DENSITIES = ("compact", "comfortable", "spacious")
VALID_FONT_SCALES = ("sm", "md", "lg")
VALID_RADII = ("sharp", "soft", "round")
VALID_SOUND_PRESETS = ("chime", "singing_bowl", "digital_soft", "system")
VALID_GLASS_MODES = ("standard", "liquid")
VALID_ROADMAP_VIEW_MODES = ("list", "map")
ALLOWED_WALLPAPER_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif")
MAX_WALLPAPER_BYTES = 12 * 1024 * 1024
WALLPAPER_ASSET_KEY = "wallpaper"

DEFAULT_MUSIC_STATIONS: list[dict[str, str]] = [
    {
        "id": "preset_lofi_girl",
        "name": "Lofi Girl (YouTube)",
        "url": "https://www.youtube.com/watch?v=jfKfPfyJRdk",
    },
    {
        "id": "preset_synthwave",
        "name": "Synthwave Radio (YouTube)",
        "url": "https://www.youtube.com/watch?v=4xDzrJKXOOY",
    },
    {
        "id": "preset_groove_salad",
        "name": "SomaFM Groove Salad",
        "url": "https://ice1.somafm.com/groovesalad-128-mp3",
    },
    {
        "id": "preset_drone_zone",
        "name": "SomaFM Drone Zone",
        "url": "https://ice1.somafm.com/dronezone-128-mp3",
    },
]


def _extract_dialog_path(result: Any) -> Optional[str]:
    if not result:
        return None
    if isinstance(result, (list, tuple)):
        return str(result[0]) if result else None
    return str(result)


class DesktopAPI:
    """Public JSON-serializable RPC methods called from `window.pywebview.api`."""

    def __init__(self, db: Database, smoke_mode: bool = False) -> None:
        # Prefix internal attributes with `_` so pywebview never introspects them.
        self._db = db
        self._window: Any = None
        self._smoke_mode = smoke_mode
        self._smoke_result: tuple[bool, str] = (False, "smoke test did not finish")

    def _attach_window(self, window: Any) -> None:
        self._window = window

    def _parse_start_date(self, fallback: date, raw_settings: Optional[dict[str, str]] = None) -> date:
        raw = (
            raw_settings.get("app_start_date", fallback.isoformat())
            if raw_settings is not None
            else self._db.get_setting("app_start_date", fallback.isoformat())
        )
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return fallback

    def _build_week_payload(
        self,
        week_offset: int = 0,
        *,
        settings: Optional[dict[str, Any]] = None,
        daily_activity: Optional[dict[str, dict[str, int]]] = None,
        app_start: Optional[date] = None,
    ) -> dict[str, Any]:
        today = date.today()
        if settings is None or app_start is None:
            raw_settings = self._db.get_all_settings()
            if settings is None:
                settings = self._read_settings_payload(raw_settings)
            if app_start is None:
                app_start = self._parse_start_date(today, raw_settings)
        if daily_activity is None:
            daily_activity = self._db.get_daily_activity_map()

        min_minutes = int(settings["daily_min_minutes"])
        target_minutes = int(settings["daily_target_minutes"])
        schedule = settings["weekly_schedule"]
        daily_minutes = {k: int(v.get("minutes", 0)) for k, v in daily_activity.items()}

        ref = today + timedelta(weeks=int(week_offset))
        week_days = get_week_days(ref)
        done_count = 0
        study_days_total = 0
        days_out: list[dict[str, Any]] = []
        for d in week_days:
            iso = d.isoformat()
            info = get_day_cell_status(
                d=d,
                today=today,
                daily_minutes=daily_minutes,
                app_start_date=app_start,
                min_minutes=min_minutes,
                target_minutes=target_minutes,
                daily_activity=daily_activity,
                schedule=schedule,
            )
            entry = daily_activity.get(iso, {})
            credited = info.status in ("done_target", "done_min", "recovery_light")
            if info.role == DAY_ROLE_STUDY:
                study_days_total += 1
                if credited:
                    done_count += 1
            days_out.append(
                {
                    "iso": iso,
                    "weekday_short": UK_WEEKDAYS_SHORT[d.weekday()],
                    "short_date": format_short_date(d),
                    "full_date": format_ukrainian_date(d),
                    "role": info.role,
                    "status": info.status,
                    "label": info.label,
                    "sublabel": info.sublabel,
                    "minutes": info.minutes,
                    "wins": int(entry.get("wins", 0)),
                    "topics": int(entry.get("topics", 0)),
                    "credited": credited,
                    "is_today": info.is_today,
                }
            )
        return {
            "week_offset": int(week_offset),
            "range_label": format_week_range(week_days),
            "done_count": done_count,
            "study_days_total": study_days_total,
            "days": days_out,
        }

    def _read_music_stations(self, raw_settings: Optional[dict[str, str]] = None) -> list[dict[str, str]]:
        raw = (
            raw_settings.get("music_stations", "")
            if raw_settings is not None
            else self._db.get_setting("music_stations", "")
        )
        if not raw:
            return [dict(item) for item in DEFAULT_MUSIC_STATIONS]
        try:
            parsed = json.loads(raw)
        except Exception:
            return [dict(item) for item in DEFAULT_MUSIC_STATIONS]
        if not isinstance(parsed, list):
            return [dict(item) for item in DEFAULT_MUSIC_STATIONS]
        return self._sanitize_stations(parsed)

    @staticmethod
    def _sanitize_stations(stations: Any) -> list[dict[str, str]]:
        cleaned: list[dict[str, str]] = []
        if not isinstance(stations, list):
            return cleaned
        for item in stations[:30]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            name = str(item.get("name") or "").strip()[:60] or url[:40]
            sid = str(item.get("id") or f"st_{uuid.uuid4().hex[:8]}").strip()[:40]
            cleaned.append({"id": sid, "name": name, "url": url[:500]})
        return cleaned

    def _read_settings_payload(self, raw_settings: Optional[dict[str, str]] = None) -> dict[str, Any]:
        raw = raw_settings if raw_settings is not None else self._db.get_all_settings()

        theme = normalize_theme(raw.get("theme", "warm-obsidian"))
        ui_accent = normalize_accent(raw.get("ui_accent", "default"))
        ui_density = raw.get("ui_density", "comfortable")
        if ui_density not in VALID_DENSITIES:
            ui_density = "comfortable"
        ui_font_scale = raw.get("ui_font_scale", "md")
        if ui_font_scale not in VALID_FONT_SCALES:
            ui_font_scale = "md"
        ui_radius = raw.get("ui_radius", "soft")
        if ui_radius not in VALID_RADII:
            ui_radius = "soft"
        sound_preset = raw.get("sound_preset", "chime")
        if sound_preset not in VALID_SOUND_PRESETS:
            sound_preset = "chime"
        try:
            sound_volume = int(raw.get("sound_volume", "70"))
        except ValueError:
            sound_volume = 70
        sound_volume = max(0, min(100, sound_volume))

        try:
            daily_min = int(raw.get("daily_min_minutes", "20"))
        except ValueError:
            daily_min = 20
        daily_min = max(5, min(180, daily_min))

        try:
            daily_target = int(raw.get("daily_target_minutes", "50"))
        except ValueError:
            daily_target = 50
        daily_target = max(daily_min, min(300, max(10, daily_target)))

        weekly_schedule = list(normalize_schedule(raw.get("weekly_schedule")))

        ui_glass_mode = str(raw.get("ui_glass_mode", "standard")).strip().lower()
        if ui_glass_mode not in VALID_GLASS_MODES:
            ui_glass_mode = "standard"

        roadmap_view_mode = str(raw.get("roadmap_view_mode", "list")).strip().lower()
        if roadmap_view_mode not in VALID_ROADMAP_VIEW_MODES:
            roadmap_view_mode = "list"

        self._migrate_legacy_wallpaper_file(raw)
        wp_exists = self._db.has_asset(WALLPAPER_ASSET_KEY)

        try:
            wp_dim = int(raw.get("bg_wallpaper_dim", "48"))
        except ValueError:
            wp_dim = 48
        wp_dim = max(0, min(85, wp_dim))

        try:
            wp_blur = int(raw.get("bg_wallpaper_blur", "4"))
        except ValueError:
            wp_blur = 4
        wp_blur = max(0, min(24, wp_blur))

        return {
            "theme": theme,
            "sound_enabled": raw.get("sound_enabled", "1") == "1",
            "sound_preset": sound_preset,
            "sound_volume": sound_volume,
            "ui_accent": ui_accent,
            "ui_density": ui_density,
            "ui_font_scale": ui_font_scale,
            "ui_radius": ui_radius,
            "ui_ambient_glow": raw.get("ui_ambient_glow", "1") == "1",
            "ui_glass_mode": ui_glass_mode,
            "roadmap_view_mode": roadmap_view_mode,
            "has_wallpaper": wp_exists,
            "bg_wallpaper_dim": wp_dim,
            "bg_wallpaper_blur": wp_blur,
            "music_stations": self._read_music_stations(raw),
            "music_last_url": raw.get("music_last_url", ""),
            "daily_min_minutes": daily_min,
            "daily_target_minutes": daily_target,
            "weekly_schedule": weekly_schedule,
            "db_path": str(self._db.db_path),
        }

    def _wallpaper_dir(self) -> Path:
        return self._db.db_path.parent / "wallpapers"

    def _migrate_legacy_wallpaper_file(self, raw_settings: Optional[dict[str, str]] = None) -> None:
        """One-time migration of legacy loose wallpaper files into SQLite BLOB storage."""
        if self._db.has_asset(WALLPAPER_ASSET_KEY):
            return
        wp_file = (
            raw_settings.get("bg_wallpaper_file", "")
            if raw_settings is not None
            else self._db.get_setting("bg_wallpaper_file", "")
        ).strip()
        if not wp_file:
            return
        legacy_path = self._wallpaper_dir() / Path(wp_file).name
        if not legacy_path.is_file():
            self._db.set_setting("bg_wallpaper_file", "")
            return
        try:
            data = legacy_path.read_bytes()
            mime, _ = mimetypes.guess_type(legacy_path.name)
            if not mime or not mime.startswith("image/"):
                mime = "image/png"
            self._db.set_asset(WALLPAPER_ASSET_KEY, mime, data)
            self._db.set_setting("bg_wallpaper_file", "")
            legacy_path.unlink(missing_ok=True)
            if self._wallpaper_dir().exists() and not any(self._wallpaper_dir().iterdir()):
                self._wallpaper_dir().rmdir()
        except OSError:
            pass

    @staticmethod
    def _encode_bytes_data_url(mime: str, data: bytes) -> str:
        safe_mime = mime if mime and mime.startswith("image/") else "image/png"
        encoded = base64.b64encode(data).decode("ascii")
        return f"data:{safe_mime};base64,{encoded}"

    def _build_activity_snapshot(
        self, raw_settings: Optional[dict[str, str]] = None
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        raw = raw_settings if raw_settings is not None else self._db.get_all_settings()
        settings = self._read_settings_payload(raw)
        schedule = settings["weekly_schedule"]
        min_minutes = int(settings["daily_min_minutes"])
        target_minutes = int(settings["daily_target_minutes"])
        summary = summarize_schedule(schedule, min_minutes=min_minutes, target_minutes=target_minutes)

        today = date.today()
        today_iso = today.isoformat()
        day_role = get_day_role(today, schedule=schedule)
        app_start = self._parse_start_date(today, raw)
        daily_activity = self._db.get_daily_activity_map()
        daily_minutes = {k: int(v.get("minutes", 0)) for k, v in daily_activity.items()}
        today_act = daily_activity.get(today_iso, {"minutes": 0, "wins": 0, "topics": 0})

        streak = compute_streaks(
            today,
            daily_minutes,
            min_minutes=min_minutes,
            daily_activity=daily_activity,
            schedule=schedule,
        )
        nmt = check_never_miss_twice(
            today,
            daily_minutes,
            app_start,
            min_minutes=min_minutes,
            daily_activity=daily_activity,
            schedule=schedule,
        )
        today_credited = streak.today_completed or (
            day_role == DAY_ROLE_RECOVERY
            and (
                today_act["minutes"] > 0
                or today_act["wins"] > 0
                or today_act["topics"] > 0
            )
        )
        week_dict = self._build_week_payload(
            0,
            settings=settings,
            daily_activity=daily_activity,
            app_start=app_start,
        )
        today_dict = {
            "iso": today_iso,
            "formatted": format_ukrainian_date(today),
            "role": day_role,
            "role_label": summary["role_labels"][day_role],
            "minutes": streak.today_minutes,
            "wins_count": int(today_act["wins"]),
            "topics_count": int(today_act["topics"]),
            "credited": today_credited,
        }
        streak_dict = {
            "current": streak.current_streak,
            "best": streak.best_streak,
            "today_completed": streak.today_completed,
            "today_minutes": streak.today_minutes,
        }
        nmt_dict = {
            "show": nmt.show_reminder,
            "missed_count": nmt.missed_count,
            "last_missed_date": nmt.last_missed_date.isoformat() if nmt.last_missed_date else None,
            "title": nmt.title,
            "message": nmt.message,
        }
        return settings, summary, today_dict, streak_dict, nmt_dict, week_dict

    # ------------------------------------------------------------------
    # State snapshot & queries
    # ------------------------------------------------------------------
    def get_bootstrap(self) -> dict[str, Any]:
        with self._db.lock:
            raw = self._db.get_all_settings()
            settings, summary, today_dict, streak_dict, nmt_dict, week_dict = (
                self._build_activity_snapshot(raw)
            )
            active_roadmap_id = self._db.get_active_roadmap_id()
            roadmaps = self._db.get_roadmaps()

            return {
                "today": today_dict,
                "streak": streak_dict,
                "never_miss_twice": nmt_dict,
                "current_next_step": raw.get("current_next_step", ""),
                "settings": settings,
                "schedule_summary": summary,
                "schedule_presets": [dict(p) for p in SCHEDULE_PRESETS],
                "active_roadmap_id": active_roadmap_id,
                "roadmaps": roadmaps,
                "progress": self._db.get_progress_stats(active_roadmap_id),
                "stages": self._db.get_stages_with_topics(active_roadmap_id),
                "week": week_dict,
                "wins": self._db.get_wins(limit=300),
                "wins_count": self._db.count_wins(),
                "presets": [
                    {
                        "key": p.key,
                        "label": p.label,
                        "short_label": p.short_label,
                        "focus_minutes": p.focus_minutes,
                        "break_minutes": p.break_minutes,
                        "description": p.description,
                        "is_recovery": p.is_recovery,
                    }
                    for p in TIMER_PRESETS
                ],
                "status_order": list(STATUS_ORDER),
                "status_labels": dict(STATUS_LABELS),
            }

    def get_week_view(self, week_offset: int = 0) -> dict[str, Any]:
        with self._db.lock:
            return self._build_week_payload(int(week_offset))

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def set_theme(self, theme: str) -> dict[str, Any]:
        clean = normalize_theme(theme)
        with self._db.lock:
            self._db.set_setting("theme", clean)
        return {"ok": True, "theme": clean}

    def set_sound_enabled(self, enabled: bool) -> dict[str, Any]:
        val = bool(enabled)
        with self._db.lock:
            self._db.set_setting("sound_enabled", "1" if val else "0")
        return {"ok": True, "sound_enabled": val}

    def set_next_step(self, text: str) -> dict[str, Any]:
        clean = str(text or "").strip()
        with self._db.lock:
            self._db.set_setting("current_next_step", clean)
        return {"ok": True, "current_next_step": clean}

    def update_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(prefs, dict):
            return {"ok": False, "error": "Невірний формат налаштувань."}
        with self._db.lock:
            if "theme" in prefs and (
                str(prefs["theme"]) in VALID_THEMES or str(prefs["theme"]) in LEGACY_THEME_MAP
            ):
                self._db.set_setting("theme", normalize_theme(prefs["theme"]))
            if "ui_accent" in prefs and (
                str(prefs["ui_accent"]) in VALID_ACCENTS or str(prefs["ui_accent"]) in LEGACY_ACCENT_MAP
            ):
                self._db.set_setting("ui_accent", normalize_accent(prefs["ui_accent"]))
            if "ui_density" in prefs and str(prefs["ui_density"]) in VALID_DENSITIES:
                self._db.set_setting("ui_density", str(prefs["ui_density"]))
            if "ui_font_scale" in prefs and str(prefs["ui_font_scale"]) in VALID_FONT_SCALES:
                self._db.set_setting("ui_font_scale", str(prefs["ui_font_scale"]))
            if "ui_radius" in prefs and str(prefs["ui_radius"]) in VALID_RADII:
                self._db.set_setting("ui_radius", str(prefs["ui_radius"]))
            if "ui_ambient_glow" in prefs:
                self._db.set_setting("ui_ambient_glow", "1" if prefs["ui_ambient_glow"] else "0")
            if "ui_glass_mode" in prefs and str(prefs["ui_glass_mode"]) in VALID_GLASS_MODES:
                self._db.set_setting("ui_glass_mode", str(prefs["ui_glass_mode"]))
            if "roadmap_view_mode" in prefs and str(prefs["roadmap_view_mode"]) in VALID_ROADMAP_VIEW_MODES:
                self._db.set_setting("roadmap_view_mode", str(prefs["roadmap_view_mode"]))
            if "bg_wallpaper_dim" in prefs:
                try:
                    dim = int(prefs["bg_wallpaper_dim"])
                except (TypeError, ValueError):
                    dim = 48
                self._db.set_setting("bg_wallpaper_dim", str(max(0, min(85, dim))))
            if "bg_wallpaper_blur" in prefs:
                try:
                    blur = int(prefs["bg_wallpaper_blur"])
                except (TypeError, ValueError):
                    blur = 4
                self._db.set_setting("bg_wallpaper_blur", str(max(0, min(24, blur))))
            if "sound_enabled" in prefs:
                self._db.set_setting("sound_enabled", "1" if prefs["sound_enabled"] else "0")
            if "sound_preset" in prefs and str(prefs["sound_preset"]) in VALID_SOUND_PRESETS:
                self._db.set_setting("sound_preset", str(prefs["sound_preset"]))
            if "sound_volume" in prefs:
                try:
                    vol = int(prefs["sound_volume"])
                except (TypeError, ValueError):
                    vol = 70
                self._db.set_setting("sound_volume", str(max(0, min(100, vol))))
            return {"ok": True, "settings": self._read_settings_payload()}

    def reset_ui_preferences(self) -> dict[str, Any]:
        with self._db.lock:
            self._db.set_setting("ui_accent", "default")
            self._db.set_setting("ui_density", "comfortable")
            self._db.set_setting("ui_font_scale", "md")
            self._db.set_setting("ui_radius", "soft")
            self._db.set_setting("ui_ambient_glow", "1")
            self._db.set_setting("ui_glass_mode", "standard")
            self._db.set_setting("roadmap_view_mode", "list")
            self._db.set_setting("bg_wallpaper_dim", "48")
            self._db.set_setting("bg_wallpaper_blur", "4")
            return {"ok": True, "settings": self._read_settings_payload()}

    # ------------------------------------------------------------------
    # Custom Background Wallpaper (stored strictly in SQLite user_assets)
    # ------------------------------------------------------------------
    def get_wallpaper(self) -> dict[str, Any]:
        with self._db.lock:
            self._migrate_legacy_wallpaper_file()
            asset = self._db.get_asset(WALLPAPER_ASSET_KEY)
            if not asset:
                return {"ok": True, "has_wallpaper": False, "data_url": ""}
            return {
                "ok": True,
                "has_wallpaper": True,
                "data_url": self._encode_bytes_data_url(asset["mime"], asset["data"]),
            }

    def set_wallpaper_from_path(self, file_path: str, auto_glass: bool = True) -> dict[str, Any]:
        src = Path(str(file_path or "").strip())
        if not src.is_file():
            return {"ok": False, "error": "Файл зображення не знайдено."}
        ext = src.suffix.lower()
        if ext not in ALLOWED_WALLPAPER_EXTS:
            return {"ok": False, "error": "Підтримуються лише PNG, JPG, WEBP, AVIF або GIF."}
        if src.stat().st_size > MAX_WALLPAPER_BYTES:
            return {"ok": False, "error": "Розмір зображення перевищує 12 МБ."}

        raw_bytes = src.read_bytes()
        mime, _ = mimetypes.guess_type(src.name)
        if not mime or not mime.startswith("image/"):
            mime = "image/png"

        with self._db.lock:
            self._db.set_asset(WALLPAPER_ASSET_KEY, mime, raw_bytes)
            self._db.set_setting("bg_wallpaper_file", "")
            if auto_glass and self._db.get_setting("ui_glass_mode", "standard") == "standard":
                self._db.set_setting("ui_glass_mode", "liquid")
            settings = self._read_settings_payload()
        return {
            "ok": True,
            "filename": src.name,
            "data_url": self._encode_bytes_data_url(mime, raw_bytes),
            "settings": settings,
        }

    def pick_wallpaper_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "cancelled": False, "error": "Вікно ще не ініціалізовано."}
        try:
            result = self._window.create_file_dialog(
                _open_dialog_type(),
                allow_multiple=False,
                file_types=("Images (*.png;*.jpg;*.jpeg;*.webp;*.avif;*.gif)",),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            res = self.set_wallpaper_from_path(chosen, auto_glass=True)
            res["cancelled"] = False
            return res
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    def clear_wallpaper(self) -> dict[str, Any]:
        with self._db.lock:
            self._db.delete_asset(WALLPAPER_ASSET_KEY)
            self._db.set_setting("bg_wallpaper_file", "")
            return {"ok": True, "settings": self._read_settings_payload()}

    def update_schedule(
        self,
        weekly_schedule: list[str],
        daily_min_minutes: int,
        daily_target_minutes: int,
    ) -> dict[str, Any]:
        try:
            norm = normalize_schedule(weekly_schedule, strict=True)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            min_m = int(daily_min_minutes)
        except (TypeError, ValueError):
            min_m = 20
        min_m = max(5, min(180, min_m))
        try:
            target_m = int(daily_target_minutes)
        except (TypeError, ValueError):
            target_m = 50
        target_m = max(min_m, min(300, max(10, target_m)))

        with self._db.lock:
            self._db.set_setting("weekly_schedule", json.dumps(list(norm)))
            self._db.set_setting("daily_min_minutes", str(min_m))
            self._db.set_setting("daily_target_minutes", str(target_m))
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def reset_schedule(self) -> dict[str, Any]:
        with self._db.lock:
            self._db.set_setting("weekly_schedule", json.dumps(list(DEFAULT_WEEKLY_SCHEDULE)))
            self._db.set_setting("daily_min_minutes", "20")
            self._db.set_setting("daily_target_minutes", "50")
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def save_music_stations(
        self,
        stations: list[dict[str, Any]],
        last_url: Optional[str] = None,
    ) -> dict[str, Any]:
        cleaned = self._sanitize_stations(stations)
        with self._db.lock:
            self._db.set_setting("music_stations", json.dumps(cleaned, ensure_ascii=False))
            if last_url is not None:
                clean_url = str(last_url).strip()
                if clean_url == "" or clean_url.startswith(("http://", "https://")):
                    self._db.set_setting("music_last_url", clean_url[:500])
        return {"ok": True, "stations": cleaned}

    # ------------------------------------------------------------------
    # Multi-Roadmap Management
    # ------------------------------------------------------------------
    def switch_roadmap(self, roadmap_id: int) -> dict[str, Any]:
        with self._db.lock:
            self._db.set_active_roadmap_id(int(roadmap_id))
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def delete_roadmap(self, roadmap_id: int) -> dict[str, Any]:
        with self._db.lock:
            deleted = self._db.delete_roadmap(int(roadmap_id))
            if not deleted:
                return {"ok": False, "error": "Вбудовану дорожню карту видалити не можна."}
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def import_roadmap_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "cancelled": False, "error": "Вікно ще не ініціалізовано."}
        try:
            result = self._window.create_file_dialog(
                _open_dialog_type(),
                allow_multiple=False,
                file_types=(
                    "Roadmap Files (*.md;*.txt;*.json)",
                    "Markdown (*.md;*.txt)",
                    "JSON (*.json)",
                ),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            parsed = parse_roadmap_file(Path(chosen))
            with self._db.lock:
                new_id = self._db.create_roadmap(
                    name=parsed["name"],
                    subtitle=parsed["subtitle"],
                    stages_data=parsed["stages"],
                )
                self._db.set_active_roadmap_id(new_id)
                topics_count = sum(len(s["topics"]) for s in parsed["stages"])
                return {
                    "ok": True,
                    "cancelled": False,
                    "roadmap_id": new_id,
                    "name": parsed["name"],
                    "topics_count": topics_count,
                    "bootstrap": self.get_bootstrap(),
                }
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    def export_roadmap_template_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "cancelled": False, "error": "Вікно ще не ініціалізовано."}
        try:
            result = self._window.create_file_dialog(
                _save_dialog_type(),
                save_filename="my_roadmap_template.md",
                file_types=("Markdown (*.md)", "Text (*.txt)"),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            out = Path(chosen)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(ROADMAP_TEMPLATE_MD, encoding="utf-8")
            return {"ok": True, "cancelled": False, "path": str(out)}
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Topics & Roadmap
    # ------------------------------------------------------------------
    def update_topic_status(self, topic_id: int, status: str) -> dict[str, Any]:
        with self._db.lock:
            self._db.update_topic_status(int(topic_id), str(status))
            _settings, _summary, today_dict, streak_dict, nmt_dict, week_dict = (
                self._build_activity_snapshot()
            )
            active_roadmap_id = self._db.get_active_roadmap_id()
            return {
                "ok": True,
                "topic_id": int(topic_id),
                "status": str(status),
                "today": today_dict,
                "streak": streak_dict,
                "never_miss_twice": nmt_dict,
                "week": week_dict,
                "progress": self._db.get_progress_stats(active_roadmap_id),
                "roadmaps": self._db.get_roadmaps(),
            }

    def update_topic_notes(self, topic_id: int, notes: str, links: str) -> dict[str, Any]:
        with self._db.lock:
            self._db.update_topic_notes(int(topic_id), str(notes or ""), str(links or ""))
        return {"ok": True}

    def add_custom_topic(
        self,
        stage_id: int,
        title: str,
        is_mini_project: bool = False,
    ) -> dict[str, Any]:
        with self._db.lock:
            new_id = self._db.add_custom_topic(
                int(stage_id),
                str(title or ""),
                is_mini_project=bool(is_mini_project),
            )
            active_roadmap_id = self._db.get_active_roadmap_id()
            return {
                "ok": True,
                "topic_id": new_id,
                "progress": self._db.get_progress_stats(active_roadmap_id),
                "stages": self._db.get_stages_with_topics(active_roadmap_id),
                "roadmaps": self._db.get_roadmaps(),
            }

    def delete_custom_topic(self, topic_id: int) -> dict[str, Any]:
        with self._db.lock:
            deleted = self._db.delete_custom_topic(int(topic_id))
            active_roadmap_id = self._db.get_active_roadmap_id()
            return {
                "ok": deleted,
                "progress": self._db.get_progress_stats(active_roadmap_id),
                "stages": self._db.get_stages_with_topics(active_roadmap_id),
                "roadmaps": self._db.get_roadmaps(),
            }

    # ------------------------------------------------------------------
    # Sessions & Small Wins
    # ------------------------------------------------------------------
    def record_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now().isoformat(timespec="seconds")
        session_date = str(payload.get("session_date") or date.today().isoformat())
        started_at = str(payload.get("started_at") or now_iso)
        ended_at = str(payload.get("ended_at") or now_iso)
        duration_minutes = max(1, int(payload.get("duration_minutes") or 1))
        mode = str(payload.get("mode") or "min_20")
        raw_topic_id = payload.get("topic_id")
        topic_id = int(raw_topic_id) if raw_topic_id not in (None, "", "null") else None
        win_note = str(payload.get("win_note") or "")
        next_step_note = str(payload.get("next_step_note") or "")
        is_recovery_mode = bool(payload.get("is_recovery_mode", False))

        with self._db.lock:
            session_id = self._db.record_session(
                session_date=session_date,
                started_at=started_at,
                ended_at=ended_at,
                duration_minutes=duration_minutes,
                mode=mode,
                topic_id=topic_id,
                win_note=win_note,
                next_step_note=next_step_note,
                is_recovery_mode=is_recovery_mode,
            )

            new_status = payload.get("new_topic_status")
            if topic_id is not None and new_status in STATUS_ORDER:
                self._db.update_topic_status(topic_id, str(new_status))

            return {
                "ok": True,
                "session_id": session_id,
                "bootstrap": self.get_bootstrap(),
            }

    def play_chime(self, kind: str = "focus") -> dict[str, Any]:
        with self._db.lock:
            enabled = self._db.get_setting("sound_enabled", "1") == "1"
        play_gentle_chime(enabled, kind=str(kind or "focus"))
        return {"ok": True}

    def add_manual_win(
        self,
        win_date: str,
        text: str,
        duration_minutes: int = 0,
        topic_id: Any = None,
    ) -> dict[str, Any]:
        tid = int(topic_id) if topic_id not in (None, "", "null") else None
        clean_date = str(win_date or date.today().isoformat())
        with self._db.lock:
            self._db.add_manual_win(
                win_date=clean_date,
                text=str(text or ""),
                duration_minutes=max(0, int(duration_minutes or 0)),
                topic_id=tid,
            )
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def update_win(self, win_id: int, text: str) -> dict[str, Any]:
        with self._db.lock:
            self._db.update_win(int(win_id), str(text or ""))
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    def delete_win(self, win_id: int) -> dict[str, Any]:
        with self._db.lock:
            self._db.delete_win(int(win_id))
            return {"ok": True, "bootstrap": self.get_bootstrap()}

    # ------------------------------------------------------------------
    # OS Integration & Backups
    # ------------------------------------------------------------------
    def open_external_url(self, url: str) -> dict[str, Any]:
        clean = str(url or "").strip()
        if not clean:
            return {"ok": False, "error": "Порожнє посилання."}
        if not clean.startswith(("http://", "https://")):
            clean = f"https://{clean}"
        try:
            webbrowser.open(clean)
            return {"ok": True, "url": clean}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_data_folder(self) -> dict[str, Any]:
        folder = self._db.db_path.parent
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                webbrowser.open(folder.as_uri())
            return {"ok": True, "path": str(folder)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def export_json_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "error": "Вікно ще не ініціалізовано."}
        default_name = f"roadmap_backup_{date.today().isoformat()}.json"
        try:
            result = self._window.create_file_dialog(
                _save_dialog_type(),
                save_filename=default_name,
                file_types=("JSON Files (*.json)",),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            saved = export_json(self._db, Path(chosen))
            return {"ok": True, "cancelled": False, "path": str(saved)}
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    def import_json_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "error": "Вікно ще не ініціалізовано."}
        try:
            result = self._window.create_file_dialog(
                _open_dialog_type(),
                allow_multiple=False,
                file_types=("JSON Files (*.json)",),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            summary = import_json(self._db, Path(chosen))
            return {
                "ok": True,
                "cancelled": False,
                "summary": summary,
                "bootstrap": self.get_bootstrap(),
            }
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    def export_markdown_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "error": "Вікно ще не ініціалізовано."}
        default_name = f"roadmap_progress_{date.today().isoformat()}.md"
        try:
            result = self._window.create_file_dialog(
                _save_dialog_type(),
                save_filename=default_name,
                file_types=("Markdown Files (*.md)",),
            )
            chosen = _extract_dialog_path(result)
            if not chosen:
                return {"ok": False, "cancelled": True}
            saved = export_markdown(self._db, Path(chosen))
            return {"ok": True, "cancelled": False, "path": str(saved)}
        except Exception as exc:
            return {"ok": False, "cancelled": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Smoke test callback
    # ------------------------------------------------------------------
    def finish_smoke_test(self, passed: bool, details: str = "") -> None:
        self._smoke_result = (bool(passed), str(details or ""))
        if self._smoke_mode and self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass
