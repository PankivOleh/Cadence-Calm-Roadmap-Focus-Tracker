"""Unit tests for SQLite persistence, seeding, progress stats, and backups."""

from pathlib import Path

from app.config import (
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_NOT_STARTED,
    STATUS_VERIFIED,
)
from app.storage.backup import export_json, export_markdown, import_json
from app.storage.database import Database


def test_seed_is_idempotent_and_job_ready_covers_stages_0_to_3(tmp_path: Path):
    db_path = tmp_path / "tracker.db"
    db = Database(db_path)

    stages = db.get_stages_with_topics()
    assert [s["code"] for s in stages] == ["0", "0.5", "1", "2", "3", "4", "5", "6"]

    stage3 = next(s for s in stages if s["code"] == "3")
    assert stage3["badge"] == "MIN. JOB READY"
    assert stage3["is_job_ready_stage"] is True

    stage4 = next(s for s in stages if s["code"] == "4")
    assert stage4["is_job_ready_stage"] is False

    stats_before = db.get_progress_stats()
    assert stats_before["job_ready"]["total"] > 0
    assert stats_before["overall"]["total"] > stats_before["job_ready"]["total"]
    assert stats_before["job_ready"]["mini_projects_total"] == 3

    # Re-initialize should not duplicate rows
    db.initialize()
    stats_after = db.get_progress_stats()
    assert stats_after == stats_before
    db.close()


def test_topics_notes_custom_and_sessions(tmp_path: Path):
    db = Database(tmp_path / "tracker.db")
    stages = db.get_stages_with_topics()
    stage0_id = stages[0]["id"]
    first_topic_id = stages[0]["topics"][0]["id"]
    stage4_topic_id = next(s for s in stages if s["code"] == "4")["topics"][0]["id"]

    # Status updates affect Job Ready vs Overall properly
    db.update_topic_status(first_topic_id, STATUS_VERIFIED)
    db.update_topic_status(stage4_topic_id, STATUS_IN_PROGRESS)
    stats = db.get_progress_stats()
    assert stats["job_ready"]["done"] == 1
    assert stats["job_ready"]["verified"] == 1
    assert stats["overall"]["done"] == 1
    assert stats["overall"]["in_progress"] == 1

    # Notes and links
    db.update_topic_notes(first_topic_id, "Короткий конспект", "https://docs.python.org/3/")
    topic = db.get_topic(first_topic_id)
    assert topic is not None
    assert topic["notes"] == "Короткий конспект"
    assert "docs.python.org" in topic["links"]

    # Custom topic add/delete
    custom_id = db.add_custom_topic(stage0_id, "Власна тема для практики", is_mini_project=True)
    assert db.get_topic(custom_id) is not None
    assert db.delete_custom_topic(custom_id) is True
    assert db.get_topic(custom_id) is None
    # Built-in topic cannot be deleted via delete_custom_topic
    assert db.delete_custom_topic(first_topic_id) is False

    # Record session creates win + updates current_next_step + updates daily minutes
    sess_id = db.record_session(
        session_date="2026-12-18",
        started_at="2026-12-18T18:00:00",
        ended_at="2026-12-18T18:25:00",
        duration_minutes=25,
        mode="pomodoro_25_5",
        topic_id=first_topic_id,
        win_note="Закрив тему типів даних",
        next_step_note="Почати умови та цикли",
    )
    assert sess_id > 0
    assert db.get_setting("current_next_step") == "Почати умови та цикли"
    assert db.get_daily_minutes_map()["2026-12-18"] == 25
    wins = db.get_wins()
    assert len(wins) == 1
    assert wins[0]["text"] == "Закрив тему типів даних"

    # Manual win with minutes also updates daily minutes map
    db.add_manual_win("2026-12-18", "Ще 15 хв повторення", duration_minutes=15)
    assert db.get_daily_minutes_map()["2026-12-18"] == 40
    assert db.count_wins() == 2

    db.close()


def test_json_and_markdown_backup_round_trip(tmp_path: Path):
    src_db = Database(tmp_path / "src.db")
    stages = src_db.get_stages_with_topics()
    t0_id = stages[0]["topics"][0]["id"]
    src_db.update_topic_status(t0_id, STATUS_COMPLETED)
    src_db.update_topic_notes(t0_id, "Мої тестові нотатки", "https://fastapi.tiangolo.com")
    src_db.record_session(
        session_date="2026-12-18",
        started_at="2026-12-18T19:00:00",
        ended_at="2026-12-18T19:20:00",
        duration_minutes=20,
        mode="min_20",
        topic_id=t0_id,
        win_note="Перша сесія",
        next_step_note="Наступний крок",
    )

    json_file = tmp_path / "backup.json"
    md_file = tmp_path / "report.md"
    export_json(src_db, json_file)
    export_markdown(src_db, md_file)
    src_db.close()

    # Markdown checks
    md_text = md_file.read_text(encoding="utf-8")
    assert "Min. Job Ready" in md_text
    assert "Наступний крок" in md_text
    assert "Перша сесія" in md_text
    assert "Мої тестові нотатки" in md_text
    assert "https://fastapi.tiangolo.com" in md_text

    # Restore into a fresh DB
    dst_db_path = tmp_path / "dst.db"
    dst_db = Database(dst_db_path)
    summary = import_json(dst_db, json_file)
    assert summary["sessions"] == 1
    assert summary["wins"] == 1
    assert summary["backup_file"] != ""
    assert Path(summary["backup_file"]).exists()

    restored_topic = dst_db.get_topic(t0_id)
    assert restored_topic is not None
    assert restored_topic["status"] == STATUS_COMPLETED
    assert restored_topic["notes"] == "Мої тестові нотатки"
    assert dst_db.get_setting("current_next_step") == "Наступний крок"
    assert dst_db.get_daily_minutes_map()["2026-12-18"] == 20
    assert dst_db.get_topic(stages[0]["topics"][1]["id"])["status"] == STATUS_NOT_STARTED
    dst_db.close()
