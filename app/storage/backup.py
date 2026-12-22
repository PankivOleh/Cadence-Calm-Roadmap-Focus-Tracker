"""JSON and Markdown export/import helpers."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import (
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_LABELS,
    STATUS_NOT_STARTED,
    STATUS_VERIFIED,
)
from app.storage.database import Database

BACKUP_FORMAT_VERSION = 1
REQUIRED_KEYS = {"settings", "stages", "topics", "study_sessions", "wins"}


def export_json(db: Database, target_path: Path | str) -> Path:
    """Export full database snapshot into a human-readable UTF-8 JSON file."""
    path = Path(target_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "format_version": 2,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "settings": db.get_all_settings(),
        "roadmaps": db.get_all_roadmaps_raw(),
        "stages": db.get_all_stages_raw(),
        "topics": db.get_all_topics_raw(),
        "study_sessions": db.get_all_sessions(),
        "wins": db.get_all_wins_raw(),
        "activity_log": db.get_all_activity_log_raw(),
    }
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def import_json(db: Database, source_path: Path | str) -> dict[str, int]:
    """Validate and atomically restore a JSON backup, creating a .bak copy first."""
    path = Path(source_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Невірний формат файлу бекапу (очікується JSON-об’єкт).")
    missing = REQUIRED_KEYS - set(raw.keys())
    if missing:
        raise ValueError(f"У файлі бекапу бракує розділів: {', '.join(sorted(missing))}.")

    for key in ("stages", "topics", "study_sessions", "wins"):
        if not isinstance(raw[key], list):
            raise ValueError(f"Розділ '{key}' у бекапі має бути списком.")
    if not isinstance(raw["settings"], dict):
        raise ValueError("Розділ 'settings' у бекапі має бути об’єктом.")

    backup_copy: Path | None = None
    if db.db_path.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_copy = db.db_path.with_suffix(f".{ts}.bak")
        shutil.copy2(db.db_path, backup_copy)

    conn = db.connection
    with db.lock, conn:
        conn.execute("DELETE FROM activity_log;")
        conn.execute("DELETE FROM wins;")
        conn.execute("DELETE FROM study_sessions;")
        conn.execute("DELETE FROM topics;")
        conn.execute("DELETE FROM stages;")
        conn.execute("DELETE FROM roadmaps;")
        conn.execute("DELETE FROM settings;")

        conn.executemany(
            "INSERT INTO settings(key, value) VALUES (?, ?)",
            [(str(k), str(v)) for k, v in raw["settings"].items()],
        )

        roadmaps_raw = raw.get("roadmaps")
        if isinstance(roadmaps_raw, list) and roadmaps_raw:
            for r in roadmaps_raw:
                conn.execute(
                    """
                    INSERT INTO roadmaps(id, slug, name, subtitle, is_default, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(r["id"]),
                        str(r["slug"]),
                        str(r["name"]),
                        str(r.get("subtitle", "")),
                        1 if r.get("is_default") else 0,
                        str(r.get("created_at", datetime.now().isoformat(timespec="seconds"))),
                    ),
                )
        else:
            conn.execute(
                """
                INSERT INTO roadmaps(id, slug, name, subtitle, is_default, created_at)
                VALUES (1, 'python_backend_ml', 'Python Backend / FastAPI → ML',
                        'Підготовка до першої роботи + місток у ML', 1, ?)
                """,
                (datetime.now().isoformat(timespec="seconds"),),
            )

        for s in raw["stages"]:
            conn.execute(
                """
                INSERT INTO stages(id, roadmap_id, code, title, sort_order, is_job_ready_stage, badge)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(s["id"]),
                    int(s.get("roadmap_id", 1)),
                    str(s["code"]),
                    str(s["title"]),
                    int(s.get("sort_order", 0)),
                    1 if s.get("is_job_ready_stage") else 0,
                    str(s.get("badge", "")),
                ),
            )

        for t in raw["topics"]:
            status = str(t.get("status", STATUS_NOT_STARTED))
            if status not in STATUS_LABELS:
                status = STATUS_NOT_STARTED
            conn.execute(
                """
                INSERT INTO topics(
                    id, stage_id, slug, title, status,
                    is_mini_project, is_bonus, is_custom,
                    notes, links, sort_order, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(t["id"]),
                    int(t["stage_id"]),
                    str(t["slug"]),
                    str(t["title"]),
                    status,
                    1 if t.get("is_mini_project") else 0,
                    1 if t.get("is_bonus") else 0,
                    1 if t.get("is_custom") else 0,
                    str(t.get("notes", "")),
                    str(t.get("links", "")),
                    int(t.get("sort_order", 0)),
                    str(t.get("updated_at", datetime.now().isoformat(timespec="seconds"))),
                ),
            )

        for sess in raw["study_sessions"]:
            conn.execute(
                """
                INSERT INTO study_sessions(
                    id, session_date, started_at, ended_at, duration_minutes,
                    mode, topic_id, win_note, next_step_note, is_recovery_mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(sess["id"]),
                    str(sess["session_date"]),
                    str(sess.get("started_at", "")),
                    str(sess.get("ended_at", "")),
                    int(sess.get("duration_minutes", 0)),
                    str(sess.get("mode", "min_20")),
                    int(sess["topic_id"]) if sess.get("topic_id") is not None else None,
                    str(sess.get("win_note", "")),
                    str(sess.get("next_step_note", "")),
                    1 if sess.get("is_recovery_mode") else 0,
                ),
            )

        for w in raw["wins"]:
            conn.execute(
                """
                INSERT INTO wins(
                    id, win_date, created_at, text, session_id,
                    topic_id, duration_minutes, mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(w["id"]),
                    str(w["win_date"]),
                    str(w.get("created_at", "")),
                    str(w["text"]),
                    int(w["session_id"]) if w.get("session_id") is not None else None,
                    int(w["topic_id"]) if w.get("topic_id") is not None else None,
                    int(w.get("duration_minutes", 0)),
                    str(w.get("mode", "manual")),
                ),
            )

        for a in raw.get("activity_log", []) or []:
            conn.execute(
                """
                INSERT INTO activity_log(id, activity_date, kind, topic_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    int(a["id"]),
                    str(a["activity_date"]),
                    str(a.get("kind", "topic_done")),
                    int(a["topic_id"]) if a.get("topic_id") is not None else None,
                    str(a.get("created_at", datetime.now().isoformat(timespec="seconds"))),
                ),
            )

    return {
        "stages": len(raw["stages"]),
        "topics": len(raw["topics"]),
        "sessions": len(raw["study_sessions"]),
        "wins": len(raw["wins"]),
        "backup_file": str(backup_copy) if backup_copy else "",
    }


def _status_marker(status: str) -> str:
    if status == STATUS_VERIFIED:
        return "[★]"
    if status == STATUS_COMPLETED:
        return "[x]"
    if status == STATUS_IN_PROGRESS:
        return "[~]"
    return "[ ]"


def export_markdown(db: Database, target_path: Path | str) -> Path:
    """Export roadmap progress, notes, and small wins log to UTF-8 Markdown."""
    path = Path(target_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    stats = db.get_progress_stats()
    jr = stats["job_ready"]
    ov = stats["overall"]
    next_step = db.get_setting("current_next_step", "").strip()
    stages = db.get_stages_with_topics()
    wins = db.get_wins(limit=1000)

    lines: list[str] = [
        "# BackendDevRoadMap — Експорт прогресу",
        "",
        f"_Дата експорту: {datetime.now().strftime('%Y-%m-%d %H:%M')}_",
        "",
        "## Загальний прогрес",
        f"- **Min. Job Ready (Етапи 0–3):** {jr['percent']}% ({jr['done']}/{jr['total']} тем, "
        f"перевірено на практиці: {jr['verified']}, мініпроєкти: {jr['mini_projects_done']}/{jr['mini_projects_total']})",
        f"- **Уся дорожня карта (Етапи 0–6):** {ov['percent']}% ({ov['done']}/{ov['total']} тем, "
        f"перевірено на практиці: {ov['verified']}, мініпроєкти: {ov['mini_projects_done']}/{ov['mini_projects_total']})",
        "",
    ]

    if next_step:
        lines.extend(
            [
                "## Перший крок на сьогодні",
                f"> {next_step}",
                "",
            ]
        )

    lines.append("## Дорожня карта")
    lines.append("")
    lines.append("Позначки: `[ ]` Не почато · `[~]` В процесі · `[x]` Пройдено · `[★]` Перевірено на практиці")
    lines.append("")

    for stage in stages:
        badge = f" `[{stage['badge']}]`" if stage["badge"] else ""
        lines.append(f"### {stage['title']}{badge}")
        lines.append("")
        for topic in stage["topics"]:
            marker = _status_marker(topic["status"])
            tags: list[str] = []
            if topic["is_mini_project"]:
                tags.append("Мініпроєкт")
            if topic["is_bonus"]:
                tags.append("Додатково")
            if topic["is_custom"]:
                tags.append("Власна")
            tag_suffix = f" *({' · '.join(tags)})*" if tags else ""
            lines.append(f"- {marker} **{topic['title']}**{tag_suffix}")
            notes = topic["notes"].strip()
            if notes:
                for note_line in notes.splitlines():
                    lines.append(f"  - Нотатка: {note_line}")
            links = [ln.strip() for ln in topic["links"].splitlines() if ln.strip()]
            if links:
                lines.append(f"  - Посилання: {', '.join(links)}")
        lines.append("")

    lines.append("## Журнал маленьких перемог")
    lines.append("")
    if not wins:
        lines.append("_Записів ще немає._")
    else:
        for w in wins:
            dur = f" ({w['duration_minutes']} хв)" if w["duration_minutes"] else ""
            topic_part = f" — _{w['topic_title']}_" if w.get("topic_title") else ""
            lines.append(f"- **{w['win_date']}**{dur}: {w['text']}{topic_part}")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
