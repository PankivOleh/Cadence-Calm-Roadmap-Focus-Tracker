"""SQLite persistence layer for BackendDevRoadMap."""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from app.config import (
    DONE_STATUSES,
    STATUS_IN_PROGRESS,
    STATUS_NOT_STARTED,
    STATUS_ORDER,
    STATUS_VERIFIED,
)
from app.data.roadmap_seed import ROADMAP_SEED
from app.services.schedule import (
    DAY_ROLE_RECOVERY,
    DEFAULT_WEEKLY_SCHEDULE,
    get_day_role,
    normalize_schedule,
)

DEFAULT_ROADMAP_ID = 1
DEFAULT_ROADMAP_SLUG = "python_backend_ml"
DEFAULT_ROADMAP_NAME = "Python Backend / FastAPI → ML"
DEFAULT_ROADMAP_SUBTITLE = "Підготовка до першої роботи + місток у ML"
ROADMAP_SEED_VERSION = "2026.1"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_assets (
    key TEXT PRIMARY KEY,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roadmaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    roadmap_id INTEGER NOT NULL DEFAULT 1 REFERENCES roadmaps(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    is_job_ready_stage INTEGER NOT NULL DEFAULT 0,
    badge TEXT NOT NULL DEFAULT '',
    UNIQUE(roadmap_id, code)
);

CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stage_id INTEGER NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started'
        CHECK(status IN ('not_started', 'in_progress', 'completed', 'verified')),
    is_mini_project INTEGER NOT NULL DEFAULT 0,
    is_bonus INTEGER NOT NULL DEFAULT 0,
    is_custom INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    links TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS study_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_date TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    mode TEXT NOT NULL,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    win_note TEXT NOT NULL DEFAULT '',
    next_step_note TEXT NOT NULL DEFAULT '',
    is_recovery_mode INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS wins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    win_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    text TEXT NOT NULL,
    session_id INTEGER REFERENCES study_sessions(id) ON DELETE SET NULL,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    duration_minutes INTEGER NOT NULL DEFAULT 0,
    mode TEXT NOT NULL DEFAULT 'manual'
);

CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_topics_stage_id ON topics(stage_id);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON study_sessions(session_date);
CREATE INDEX IF NOT EXISTS idx_wins_date ON wins(win_date);
CREATE INDEX IF NOT EXISTS idx_activity_date ON activity_log(activity_date);
"""


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """Thread-safe SQLite repository for all application data."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.execute("PRAGMA journal_mode = WAL;")
        self._conn.execute("PRAGMA synchronous = NORMAL;")
        self._conn.execute("PRAGMA temp_store = MEMORY;")
        self._conn.execute("PRAGMA cache_size = -16000;")
        self._conn.execute("PRAGMA mmap_size = 67108864;")
        self.initialize()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def initialize(self) -> None:
        """Create schema, run lossless migrations, and idempotently seed defaults."""
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._migrate_schema()
            with self._conn:
                self._ensure_default_roadmap()
                self._seed_defaults()
                self._seed_roadmap()

    def _migrate_schema(self) -> None:
        """Safely upgrade legacy single-roadmap DBs without losing any progress."""
        cols = [str(r["name"]) for r in self._conn.execute("PRAGMA table_info(stages)").fetchall()]
        if "roadmap_id" not in cols:
            self._conn.execute("PRAGMA foreign_keys = OFF;")
            try:
                with self._conn:
                    self._ensure_default_roadmap()
                    self._conn.execute(
                        """
                        CREATE TABLE stages_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            roadmap_id INTEGER NOT NULL DEFAULT 1 REFERENCES roadmaps(id) ON DELETE CASCADE,
                            code TEXT NOT NULL,
                            title TEXT NOT NULL,
                            sort_order INTEGER NOT NULL,
                            is_job_ready_stage INTEGER NOT NULL DEFAULT 0,
                            badge TEXT NOT NULL DEFAULT '',
                            UNIQUE(roadmap_id, code)
                        )
                        """
                    )
                    self._conn.execute(
                        """
                        INSERT INTO stages_new(id, roadmap_id, code, title, sort_order, is_job_ready_stage, badge)
                        SELECT id, ?, code, title, sort_order, is_job_ready_stage, badge FROM stages
                        """,
                        (DEFAULT_ROADMAP_ID,),
                    )
                    self._conn.execute("DROP TABLE stages;")
                    self._conn.execute("ALTER TABLE stages_new RENAME TO stages;")
            finally:
                self._conn.execute("PRAGMA foreign_keys = ON;")

        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_stages_roadmap_id ON stages(roadmap_id);"
        )

    def _ensure_default_roadmap(self) -> int:
        row = self._conn.execute(
            "SELECT id FROM roadmaps WHERE slug = ?",
            (DEFAULT_ROADMAP_SLUG,),
        ).fetchone()
        if row:
            return int(row["id"])
        self._conn.execute(
            """
            INSERT OR IGNORE INTO roadmaps(id, slug, name, subtitle, is_default, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (
                DEFAULT_ROADMAP_ID,
                DEFAULT_ROADMAP_SLUG,
                DEFAULT_ROADMAP_NAME,
                DEFAULT_ROADMAP_SUBTITLE,
                _now_iso(),
            ),
        )
        row = self._conn.execute(
            "SELECT id FROM roadmaps WHERE slug = ?",
            (DEFAULT_ROADMAP_SLUG,),
        ).fetchone()
        return int(row["id"])

    def _seed_defaults(self) -> None:
        import json

        default_stations = [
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
        defaults = {
            "theme": "warm-obsidian",
            "sound_enabled": "1",
            "sound_preset": "chime",
            "sound_volume": "70",
            "ui_accent": "default",
            "ui_density": "comfortable",
            "ui_font_scale": "md",
            "ui_radius": "soft",
            "ui_ambient_glow": "1",
            "ui_glass_mode": "standard",
            "bg_wallpaper_file": "",
            "bg_wallpaper_dim": "48",
            "bg_wallpaper_blur": "4",
            "roadmap_view_mode": "list",
            "music_stations": json.dumps(default_stations, ensure_ascii=False),
            "music_last_url": "",
            "daily_min_minutes": "20",
            "daily_target_minutes": "50",
            "weekly_schedule": json.dumps(list(DEFAULT_WEEKLY_SCHEDULE)),
            "app_start_date": date.today().isoformat(),
            "current_next_step": "",
            "active_roadmap_id": str(DEFAULT_ROADMAP_ID),
        }
        self._conn.executemany(
            "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
            list(defaults.items()),
        )

    def _seed_roadmap(self) -> None:
        roadmap_id = self._ensure_default_roadmap()
        ver_row = self._conn.execute(
            "SELECT value FROM settings WHERE key = 'roadmap_seed_version'"
        ).fetchone()
        if ver_row and str(ver_row["value"]) == ROADMAP_SEED_VERSION:
            has_stages = self._conn.execute(
                "SELECT 1 FROM stages WHERE roadmap_id = ? LIMIT 1",
                (roadmap_id,),
            ).fetchone()
            if has_stages:
                return

        now = _now_iso()
        for stage_idx, stage in enumerate(ROADMAP_SEED):
            self._conn.execute(
                """
                INSERT OR IGNORE INTO stages(
                    roadmap_id, code, title, sort_order, is_job_ready_stage, badge
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    roadmap_id,
                    stage.code,
                    stage.title,
                    stage_idx,
                    1 if stage.is_job_ready_stage else 0,
                    stage.badge,
                ),
            )
            row = self._conn.execute(
                "SELECT id FROM stages WHERE roadmap_id = ? AND code = ?",
                (roadmap_id, stage.code),
            ).fetchone()
            stage_id = int(row["id"])

            for topic_idx, topic in enumerate(stage.topics):
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO topics(
                        stage_id, slug, title, status,
                        is_mini_project, is_bonus, is_custom,
                        notes, links, sort_order, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, '', '', ?, ?)
                    """,
                    (
                        stage_id,
                        topic.slug,
                        topic.title,
                        STATUS_NOT_STARTED,
                        1 if topic.is_mini_project else 0,
                        1 if topic.is_bonus else 0,
                        topic_idx,
                        now,
                    ),
                )

        self._conn.execute(
            """
            INSERT INTO settings(key, value) VALUES ('roadmap_seed_version', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (ROADMAP_SEED_VERSION,),
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key = ?",
            (key,),
        ).fetchone()
        return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    def get_all_settings(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM settings ORDER BY key").fetchall()
        return {str(r["key"]): str(r["value"]) for r in rows}

    # ------------------------------------------------------------------
    # Binary User Assets (e.g., custom background wallpaper stored in DB)
    # ------------------------------------------------------------------
    def set_asset(self, key: str, mime: str, data: bytes) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO user_assets(key, mime, data, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    mime = excluded.mime,
                    data = excluded.data,
                    updated_at = excluded.updated_at
                """,
                (str(key), str(mime), sqlite3.Binary(data), _now_iso()),
            )

    def get_asset(self, key: str) -> Optional[dict[str, Any]]:
        row = self._conn.execute(
            "SELECT key, mime, data, updated_at FROM user_assets WHERE key = ?",
            (str(key),),
        ).fetchone()
        if not row:
            return None
        return {
            "key": str(row["key"]),
            "mime": str(row["mime"]),
            "data": bytes(row["data"]),
            "updated_at": str(row["updated_at"]),
        }

    def has_asset(self, key: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM user_assets WHERE key = ? LIMIT 1",
            (str(key),),
        ).fetchone()
        return row is not None

    def delete_asset(self, key: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM user_assets WHERE key = ?", (str(key),))

    # ------------------------------------------------------------------
    # Roadmaps
    # ------------------------------------------------------------------
    def get_roadmaps(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT r.*,
                   COUNT(t.id) AS total_topics,
                   SUM(CASE WHEN t.status IN ('completed', 'verified') THEN 1 ELSE 0 END) AS done_topics
            FROM roadmaps r
            LEFT JOIN stages s ON s.roadmap_id = r.id
            LEFT JOIN topics t ON t.stage_id = s.id
            GROUP BY r.id
            ORDER BY r.is_default DESC, r.id ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            total = int(r["total_topics"] or 0)
            done = int(r["done_topics"] or 0)
            out.append(
                {
                    "id": int(r["id"]),
                    "slug": str(r["slug"]),
                    "name": str(r["name"]),
                    "subtitle": str(r["subtitle"]),
                    "is_default": bool(r["is_default"]),
                    "created_at": str(r["created_at"]),
                    "total": total,
                    "done": done,
                    "percent": round((done / total) * 100) if total else 0,
                }
            )
        return out

    def get_active_roadmap_id(self) -> int:
        raw = self.get_setting("active_roadmap_id", str(DEFAULT_ROADMAP_ID))
        try:
            rid = int(raw)
        except ValueError:
            rid = DEFAULT_ROADMAP_ID
        exists = self._conn.execute("SELECT id FROM roadmaps WHERE id = ?", (rid,)).fetchone()
        if exists:
            return int(exists["id"])
        fallback = self._conn.execute(
            "SELECT id FROM roadmaps ORDER BY is_default DESC, id ASC LIMIT 1"
        ).fetchone()
        return int(fallback["id"]) if fallback else DEFAULT_ROADMAP_ID

    def set_active_roadmap_id(self, roadmap_id: int) -> int:
        row = self._conn.execute("SELECT id FROM roadmaps WHERE id = ?", (int(roadmap_id),)).fetchone()
        if not row:
            raise ValueError("Обрану дорожню карту не знайдено.")
        self.set_setting("active_roadmap_id", str(int(row["id"])))
        return int(row["id"])

    def create_roadmap(
        self,
        name: str,
        subtitle: str,
        stages_data: list[dict[str, Any]],
    ) -> int:
        clean_name = str(name or "").strip()
        if not clean_name:
            raise ValueError("Назва дорожньої карти не може бути порожньою.")
        if not stages_data:
            raise ValueError("Дорожня карта має містити хоча б один етап.")

        now = _now_iso()
        slug = f"rm_{uuid.uuid4().hex[:10]}"
        with self._conn:
            r_cur = self._conn.execute(
                """
                INSERT INTO roadmaps(slug, name, subtitle, is_default, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (slug, clean_name[:120], str(subtitle or "").strip()[:180], now),
            )
            roadmap_id = int(r_cur.lastrowid)

            for s_idx, stage in enumerate(stages_data):
                s_code = str(stage.get("code") or s_idx).strip()[:24]
                # Guarantee uniqueness within roadmap
                exists_code = self._conn.execute(
                    "SELECT 1 FROM stages WHERE roadmap_id = ? AND code = ?",
                    (roadmap_id, s_code),
                ).fetchone()
                if exists_code:
                    s_code = f"{s_idx}_{uuid.uuid4().hex[:4]}"
                s_title = str(stage.get("title") or f"Етап {s_idx + 1}").strip()[:180]
                is_jr = 1 if stage.get("is_job_ready_stage") else 0
                badge = str(stage.get("badge") or "").strip()[:40]

                s_cur = self._conn.execute(
                    """
                    INSERT INTO stages(roadmap_id, code, title, sort_order, is_job_ready_stage, badge)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (roadmap_id, s_code, s_title, s_idx, is_jr, badge),
                )
                stage_id = int(s_cur.lastrowid)

                for t_idx, topic in enumerate(stage.get("topics") or []):
                    t_title = str(topic.get("title") or "").strip()[:240]
                    if not t_title:
                        continue
                    t_status = str(topic.get("status") or STATUS_NOT_STARTED)
                    if t_status not in STATUS_ORDER:
                        t_status = STATUS_NOT_STARTED
                    t_slug = f"rm{roadmap_id}_{s_idx}_{t_idx}_{uuid.uuid4().hex[:6]}"
                    self._conn.execute(
                        """
                        INSERT INTO topics(
                            stage_id, slug, title, status,
                            is_mini_project, is_bonus, is_custom,
                            notes, links, sort_order, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                        """,
                        (
                            stage_id,
                            t_slug,
                            t_title,
                            t_status,
                            1 if topic.get("is_mini_project") else 0,
                            1 if topic.get("is_bonus") else 0,
                            str(topic.get("notes") or ""),
                            str(topic.get("links") or ""),
                            t_idx,
                            now,
                        ),
                    )
            return roadmap_id

    def delete_roadmap(self, roadmap_id: int) -> bool:
        rid = int(roadmap_id)
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM roadmaps WHERE id = ? AND is_default = 0",
                (rid,),
            )
            deleted = cur.rowcount > 0
            if deleted and self.get_setting("active_roadmap_id", "") == str(rid):
                fallback = self._ensure_default_roadmap()
                self._conn.execute(
                    """
                    INSERT INTO settings(key, value) VALUES ('active_roadmap_id', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (str(fallback),),
                )
            return deleted

    # ------------------------------------------------------------------
    # Stages & Topics
    # ------------------------------------------------------------------
    def get_stages_with_topics(self, roadmap_id: Optional[int] = None) -> list[dict[str, Any]]:
        rid = int(roadmap_id) if roadmap_id is not None else self.get_active_roadmap_id()
        stages_rows = self._conn.execute(
            "SELECT * FROM stages WHERE roadmap_id = ? ORDER BY sort_order, id",
            (rid,),
        ).fetchall()
        topics_rows = self._conn.execute(
            """
            SELECT t.* FROM topics t
            JOIN stages s ON s.id = t.stage_id
            WHERE s.roadmap_id = ?
            ORDER BY t.stage_id, t.sort_order, t.id
            """,
            (rid,),
        ).fetchall()

        topics_by_stage: dict[int, list[dict[str, Any]]] = {}
        for row in topics_rows:
            item = dict(row)
            item["is_mini_project"] = bool(item["is_mini_project"])
            item["is_bonus"] = bool(item["is_bonus"])
            item["is_custom"] = bool(item["is_custom"])
            topics_by_stage.setdefault(int(item["stage_id"]), []).append(item)

        result: list[dict[str, Any]] = []
        for s_row in stages_rows:
            stage = dict(s_row)
            stage["is_job_ready_stage"] = bool(stage["is_job_ready_stage"])
            stage["topics"] = topics_by_stage.get(int(stage["id"]), [])
            result.append(stage)
        return result

    def get_all_topics(self, roadmap_id: Optional[int] = None) -> list[dict[str, Any]]:
        rid = int(roadmap_id) if roadmap_id is not None else self.get_active_roadmap_id()
        rows = self._conn.execute(
            """
            SELECT t.*, s.code AS stage_code, s.title AS stage_title,
                   s.is_job_ready_stage, s.sort_order AS stage_sort_order
            FROM topics t
            JOIN stages s ON s.id = t.stage_id
            WHERE s.roadmap_id = ?
            ORDER BY s.sort_order, t.sort_order, t.id
            """,
            (rid,),
        ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["is_mini_project"] = bool(item["is_mini_project"])
            item["is_bonus"] = bool(item["is_bonus"])
            item["is_custom"] = bool(item["is_custom"])
            item["is_job_ready_stage"] = bool(item["is_job_ready_stage"])
            items.append(item)
        return items

    def get_topic(self, topic_id: int) -> Optional[dict[str, Any]]:
        row = self._conn.execute(
            """
            SELECT t.*, s.code AS stage_code, s.title AS stage_title,
                   s.is_job_ready_stage, s.badge AS stage_badge
            FROM topics t
            JOIN stages s ON s.id = t.stage_id
            WHERE t.id = ?
            """,
            (topic_id,),
        ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["is_mini_project"] = bool(item["is_mini_project"])
        item["is_bonus"] = bool(item["is_bonus"])
        item["is_custom"] = bool(item["is_custom"])
        item["is_job_ready_stage"] = bool(item["is_job_ready_stage"])
        return item

    def update_topic_status(
        self,
        topic_id: int,
        status: str,
        activity_date: Optional[str] = None,
    ) -> None:
        if status not in STATUS_ORDER:
            raise ValueError(f"Unsupported status: {status}")
        today_iso = activity_date or date.today().isoformat()
        with self._conn:
            prev_row = self._conn.execute(
                "SELECT status FROM topics WHERE id = ?",
                (topic_id,),
            ).fetchone()
            prev_status = str(prev_row["status"]) if prev_row else STATUS_NOT_STARTED

            now = _now_iso()
            self._conn.execute(
                "UPDATE topics SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, topic_id),
            )
            if status in DONE_STATUSES and prev_status not in DONE_STATUSES:
                self._conn.execute(
                    """
                    INSERT INTO activity_log(activity_date, kind, topic_id, created_at)
                    VALUES (?, 'topic_done', ?, ?)
                    """,
                    (today_iso, topic_id, now),
                )
            elif status not in DONE_STATUSES and prev_status in DONE_STATUSES:
                self._conn.execute(
                    """
                    DELETE FROM activity_log
                    WHERE activity_date = ? AND kind = 'topic_done' AND topic_id = ?
                    """,
                    (today_iso, topic_id),
                )

    def update_topic_notes(self, topic_id: int, notes: str, links: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE topics SET notes = ?, links = ?, updated_at = ? WHERE id = ?",
                (notes, links, _now_iso(), topic_id),
            )

    def add_custom_topic(
        self,
        stage_id: int,
        title: str,
        is_mini_project: bool = False,
    ) -> int:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Назва теми не може бути порожньою.")
        row = self._conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order FROM topics WHERE stage_id = ?",
            (stage_id,),
        ).fetchone()
        next_order = int(row["next_order"])
        slug = f"custom_{uuid.uuid4().hex[:12]}"
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO topics(
                    stage_id, slug, title, status,
                    is_mini_project, is_bonus, is_custom,
                    notes, links, sort_order, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 0, 1, '', '', ?, ?)
                """,
                (
                    stage_id,
                    slug,
                    clean_title,
                    STATUS_NOT_STARTED,
                    1 if is_mini_project else 0,
                    next_order,
                    _now_iso(),
                ),
            )
            return int(cur.lastrowid)

    def delete_custom_topic(self, topic_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM topics WHERE id = ? AND is_custom = 1",
                (topic_id,),
            )
            return cur.rowcount > 0

    def get_progress_stats(self, roadmap_id: Optional[int] = None) -> dict[str, dict[str, int]]:
        rid = int(roadmap_id) if roadmap_id is not None else self.get_active_roadmap_id()
        rows = self._conn.execute(
            """
            SELECT t.status, t.is_mini_project, s.is_job_ready_stage
            FROM topics t
            JOIN stages s ON s.id = t.stage_id
            WHERE s.roadmap_id = ?
            """,
            (rid,),
        ).fetchall()

        def _empty_bucket() -> dict[str, int]:
            return {
                "done": 0,
                "verified": 0,
                "in_progress": 0,
                "total": 0,
                "percent": 0,
                "mini_projects_done": 0,
                "mini_projects_total": 0,
            }

        job_ready = _empty_bucket()
        overall = _empty_bucket()

        for row in rows:
            status = str(row["status"])
            is_mini = bool(row["is_mini_project"])
            is_jr = bool(row["is_job_ready_stage"])

            buckets = (overall, job_ready) if is_jr else (overall,)
            for b in buckets:
                b["total"] += 1
                if status in DONE_STATUSES:
                    b["done"] += 1
                if status == STATUS_VERIFIED:
                    b["verified"] += 1
                if status == STATUS_IN_PROGRESS:
                    b["in_progress"] += 1
                if is_mini:
                    b["mini_projects_total"] += 1
                    if status in DONE_STATUSES:
                        b["mini_projects_done"] += 1

        for b in (job_ready, overall):
            b["percent"] = round((b["done"] / b["total"]) * 100) if b["total"] else 0

        return {"job_ready": job_ready, "overall": overall}

    # ------------------------------------------------------------------
    # Sessions & Wins
    # ------------------------------------------------------------------
    def record_session(
        self,
        session_date: str,
        started_at: str,
        ended_at: str,
        duration_minutes: int,
        mode: str,
        topic_id: Optional[int] = None,
        win_note: str = "",
        next_step_note: str = "",
        is_recovery_mode: bool = False,
    ) -> int:
        clean_win = win_note.strip()
        clean_next = next_step_note.strip()
        minutes = max(0, int(duration_minutes))

        with self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO study_sessions(
                    session_date, started_at, ended_at, duration_minutes,
                    mode, topic_id, win_note, next_step_note, is_recovery_mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_date,
                    started_at,
                    ended_at,
                    minutes,
                    mode,
                    topic_id,
                    clean_win,
                    clean_next,
                    1 if is_recovery_mode else 0,
                ),
            )
            session_id = int(cur.lastrowid)

            if clean_win:
                self._conn.execute(
                    """
                    INSERT INTO wins(
                        win_date, created_at, text, session_id,
                        topic_id, duration_minutes, mode
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_date,
                        ended_at or _now_iso(),
                        clean_win,
                        session_id,
                        topic_id,
                        minutes,
                        mode,
                    ),
                )

            if clean_next:
                self._conn.execute(
                    """
                    INSERT INTO settings(key, value) VALUES ('current_next_step', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (clean_next,),
                )

        return session_id

    def add_manual_win(
        self,
        win_date: str,
        text: str,
        duration_minutes: int = 0,
        topic_id: Optional[int] = None,
        mode: str = "manual",
    ) -> int:
        clean_text = text.strip()
        if not clean_text:
            raise ValueError("Текст перемоги не може бути порожнім.")
        minutes = max(0, int(duration_minutes))
        now = _now_iso()

        with self._conn:
            session_id: Optional[int] = None
            if minutes > 0:
                schedule = normalize_schedule(self.get_setting("weekly_schedule", ""))
                is_rec = 1 if get_day_role(date.fromisoformat(win_date), schedule=schedule) == DAY_ROLE_RECOVERY else 0
                s_cur = self._conn.execute(
                    """
                    INSERT INTO study_sessions(
                        session_date, started_at, ended_at, duration_minutes,
                        mode, topic_id, win_note, next_step_note, is_recovery_mode
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, '', ?)
                    """,
                    (
                        win_date,
                        now,
                        now,
                        minutes,
                        mode,
                        topic_id,
                        clean_text,
                        is_rec,
                    ),
                )
                session_id = int(s_cur.lastrowid)

            w_cur = self._conn.execute(
                """
                INSERT INTO wins(
                    win_date, created_at, text, session_id,
                    topic_id, duration_minutes, mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (win_date, now, clean_text, session_id, topic_id, minutes, mode),
            )
            return int(w_cur.lastrowid)

    def update_win(self, win_id: int, text: str) -> None:
        clean_text = text.strip()
        if not clean_text:
            raise ValueError("Текст перемоги не може бути порожнім.")
        with self._conn:
            self._conn.execute(
                "UPDATE wins SET text = ? WHERE id = ?",
                (clean_text, win_id),
            )
            row = self._conn.execute(
                "SELECT session_id FROM wins WHERE id = ?",
                (win_id,),
            ).fetchone()
            if row and row["session_id"] is not None:
                self._conn.execute(
                    "UPDATE study_sessions SET win_note = ? WHERE id = ?",
                    (clean_text, int(row["session_id"])),
                )

    def delete_win(self, win_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM wins WHERE id = ?", (win_id,))

    def get_wins(
        self,
        limit: int = 200,
        date_filter: Optional[str] = None,
        search_query: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if date_filter:
            clauses.append("w.win_date = ?")
            params.append(date_filter)
        if search_query and search_query.strip():
            clauses.append("(LOWER(w.text) LIKE ? OR LOWER(COALESCE(t.title, '')) LIKE ?)")
            needle = f"%{search_query.strip().lower()}%"
            params.extend([needle, needle])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = self._conn.execute(
            f"""
            SELECT w.*, t.title AS topic_title
            FROM wins w
            LEFT JOIN topics t ON t.id = w.topic_id
            {where_sql}
            ORDER BY w.win_date DESC, w.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def count_wins(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS cnt FROM wins").fetchone()
        return int(row["cnt"]) if row else 0

    def get_daily_minutes_map(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict[str, int]:
        clauses: list[str] = []
        params: list[Any] = []
        if start_date:
            clauses.append("session_date >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("session_date <= ?")
            params.append(end_date)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"""
            SELECT session_date, SUM(duration_minutes) AS total_min
            FROM study_sessions
            {where_sql}
            GROUP BY session_date
            """,
            params,
        ).fetchall()
        return {str(r["session_date"]): int(r["total_min"] or 0) for r in rows}

    def get_first_session_date(self) -> Optional[str]:
        row = self._conn.execute(
            "SELECT MIN(session_date) AS first_date FROM study_sessions"
        ).fetchone()
        if row and row["first_date"]:
            return str(row["first_date"])
        return None

    def get_all_sessions(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM study_sessions ORDER BY session_date, id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_daily_activity_map(self) -> dict[str, dict[str, int]]:
        """Aggregate daily credit sources: timer minutes, small wins, and completed topics."""
        result: dict[str, dict[str, int]] = {}

        def _ensure(iso: str) -> dict[str, int]:
            if iso not in result:
                result[iso] = {"minutes": 0, "wins": 0, "topics": 0}
            return result[iso]

        for r in self._conn.execute(
            "SELECT session_date, SUM(duration_minutes) AS total_min FROM study_sessions GROUP BY session_date"
        ).fetchall():
            _ensure(str(r["session_date"]))["minutes"] = int(r["total_min"] or 0)

        for r in self._conn.execute(
            "SELECT win_date, COUNT(*) AS cnt FROM wins GROUP BY win_date"
        ).fetchall():
            _ensure(str(r["win_date"]))["wins"] = int(r["cnt"] or 0)

        for r in self._conn.execute(
            "SELECT activity_date, COUNT(*) AS cnt FROM activity_log WHERE kind = 'topic_done' GROUP BY activity_date"
        ).fetchall():
            _ensure(str(r["activity_date"]))["topics"] = int(r["cnt"] or 0)

        return result

    def get_all_roadmaps_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM roadmaps ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def get_all_activity_log_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM activity_log ORDER BY activity_date, id").fetchall()
        return [dict(r) for r in rows]

    def get_all_stages_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM stages ORDER BY roadmap_id, sort_order, id").fetchall()
        return [dict(r) for r in rows]

    def get_all_topics_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM topics ORDER BY stage_id, sort_order, id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all_wins_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM wins ORDER BY win_date, id").fetchall()
        return [dict(r) for r in rows]
