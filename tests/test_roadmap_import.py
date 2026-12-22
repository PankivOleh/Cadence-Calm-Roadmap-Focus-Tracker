"""Tests for custom roadmap file parsing, legacy DB migration, and multi-roadmap CRUD."""

import json
import sqlite3
from pathlib import Path

import pytest

from app.storage.database import Database
from app.storage.roadmap_import import ROADMAP_TEMPLATE_MD, parse_roadmap_file


def test_parse_markdown_roadmap_and_template(tmp_path: Path):
    tpl = tmp_path / "template.md"
    tpl.write_text(ROADMAP_TEMPLATE_MD, encoding="utf-8")
    parsed = parse_roadmap_file(tpl)

    assert parsed["name"] == "Моя дорожня карта навчання"
    assert parsed["subtitle"] != ""
    assert len(parsed["stages"]) == 3
    assert parsed["stages"][0]["is_job_ready_stage"] is True
    assert parsed["stages"][1]["is_job_ready_stage"] is True
    assert parsed["stages"][1]["badge"] == "MIN. JOB READY"
    assert parsed["stages"][2]["is_job_ready_stage"] is False

    # Sub-bullet note & link attached to topic 0
    t0 = parsed["stages"][0]["topics"][0]
    assert "вкладені нотатки" in t0["notes"]
    assert "developer.mozilla.org" in t0["links"]

    # Mini-project, bonus, pre-checked statuses
    assert parsed["stages"][0]["topics"][1]["status"] == "in_progress"
    assert parsed["stages"][0]["topics"][2]["status"] == "completed"
    assert parsed["stages"][0]["topics"][3]["is_mini_project"] is True
    assert parsed["stages"][1]["topics"][1]["is_bonus"] is True
    assert parsed["stages"][1]["topics"][2]["status"] == "verified"


def test_parse_json_roadmap_and_empty_validation(tmp_path: Path):
    jf = tmp_path / "custom.json"
    jf.write_text(
        json.dumps(
            {
                "name": "React Roadmap",
                "subtitle": "Frontend basics",
                "stages": [
                    {
                        "title": "Stage 1 [MIN. JOB READY]",
                        "topics": ["JSX", {"title": "Hooks", "is_mini_project": True}],
                    },
                    {"title": "Stage 2", "topics": ["Next.js"]},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    parsed = parse_roadmap_file(jf)
    assert parsed["name"] == "React Roadmap"
    assert parsed["stages"][0]["is_job_ready_stage"] is True
    assert parsed["stages"][0]["badge"] == "MIN. JOB READY"
    assert parsed["stages"][1]["is_job_ready_stage"] is False
    assert parsed["stages"][0]["topics"][1]["is_mini_project"] is True

    empty_file = tmp_path / "empty.md"
    empty_file.write_text("   \n", encoding="utf-8")
    with pytest.raises(ValueError):
        parse_roadmap_file(empty_file)


def test_legacy_single_roadmap_db_migrates_without_data_loss(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE stages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            sort_order INTEGER NOT NULL,
            is_job_ready_stage INTEGER NOT NULL DEFAULT 0,
            badge TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stage_id INTEGER NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
            slug TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'not_started',
            is_mini_project INTEGER NOT NULL DEFAULT 0,
            is_bonus INTEGER NOT NULL DEFAULT 0,
            is_custom INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '',
            links TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE study_sessions (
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
        CREATE TABLE wins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            win_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            text TEXT NOT NULL,
            session_id INTEGER REFERENCES study_sessions(id) ON DELETE SET NULL,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            duration_minutes INTEGER NOT NULL DEFAULT 0,
            mode TEXT NOT NULL DEFAULT 'manual'
        );
        INSERT INTO settings(key, value) VALUES ('current_next_step', 'Мій збережений крок');
        INSERT INTO stages(id, code, title, sort_order, is_job_ready_stage, badge)
            VALUES (1, '0', 'Етап 0. Фундамент Python та інженерні основи', 0, 1, '');
        INSERT INTO topics(id, stage_id, slug, title, status, notes, links, sort_order, updated_at)
            VALUES (1, 1, 's0_data_types', 'Типи даних (int, float, str, bool, None)', 'verified', 'Збережена нотатка', 'https://python.org', 0, '2026-12-18T12:00:00');
        INSERT INTO wins(win_date, created_at, text, topic_id, duration_minutes, mode)
            VALUES ('2026-12-18', '2026-12-18T12:00:00', 'Збережена перемога', 1, 25, 'pomodoro_25_5');
        """
    )
    conn.commit()
    conn.close()

    # Open with new Database class -> triggers automatic migration
    db = Database(db_path)
    fk_issues = db.connection.execute("PRAGMA foreign_key_check;").fetchall()
    assert fk_issues == []

    # Existing progress & notes preserved verbatim
    assert db.get_setting("current_next_step") == "Мій збережений крок"
    topic = db.get_topic(1)
    assert topic is not None
    assert topic["status"] == "verified"
    assert topic["notes"] == "Збережена нотатка"
    assert db.count_wins() == 1

    # Can now add a second independent roadmap without touching the first
    rm2_id = db.create_roadmap(
        "English B2",
        "Speaking practice",
        [{"code": "1", "title": "Basics", "is_job_ready_stage": True, "topics": [{"title": "Tenses"}]}],
    )
    assert len(db.get_roadmaps()) == 2
    assert db.get_progress_stats(rm2_id)["overall"]["total"] == 1
    assert db.get_progress_stats(1)["overall"]["done"] == 1

    # Default roadmap cannot be deleted, custom roadmap can
    assert db.delete_roadmap(1) is False
    db.set_active_roadmap_id(rm2_id)
    assert db.delete_roadmap(rm2_id) is True
    assert db.get_active_roadmap_id() == 1
    db.close()
