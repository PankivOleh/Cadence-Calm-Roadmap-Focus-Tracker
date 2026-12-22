"""Unit tests for the pywebview DesktopAPI bridge."""

from pathlib import Path

from app.storage.database import Database
from app.web_api import DesktopAPI


def test_bootstrap_and_week_view(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)

    boot = api.get_bootstrap()
    assert len(boot["stages"]) == 8
    assert boot["progress"]["job_ready"]["total"] > 0
    assert boot["progress"]["overall"]["total"] > boot["progress"]["job_ready"]["total"]
    assert len(boot["week"]["days"]) == 7
    assert len(boot["presets"]) == 4
    assert boot["settings"]["db_path"].endswith("api.db")

    prev_week = api.get_week_view(-1)
    assert prev_week["week_offset"] == -1
    assert len(prev_week["days"]) == 7
    db.close()


def test_topics_notes_settings_and_custom_crud(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)

    boot = api.get_bootstrap()
    stage0 = boot["stages"][0]
    topic0 = stage0["topics"][0]

    assert api.set_theme("light")["theme"] == "warm-paper"
    assert api.set_theme("nordic-forest")["theme"] == "nordic-forest"
    assert api.set_theme("deep-space")["theme"] == "deep-space"
    assert api.set_theme("midnight-ocean")["theme"] == "midnight-ocean"
    assert api.set_theme("kyoto-zen")["theme"] == "kyoto-zen"
    assert api.set_theme("dark")["theme"] == "warm-obsidian"
    assert api.set_sound_enabled(False)["sound_enabled"] is False
    assert api.set_next_step("Відкрити main.py")["current_next_step"] == "Відкрити main.py"

    st_res = api.update_topic_status(topic0["id"], "verified")
    assert st_res["ok"] is True
    assert st_res["progress"]["job_ready"]["verified"] == 1

    notes_res = api.update_topic_notes(topic0["id"], "Тест нотаток", "https://fastapi.tiangolo.com")
    assert notes_res["ok"] is True
    saved = db.get_topic(topic0["id"])
    assert saved is not None and saved["notes"] == "Тест нотаток"

    add_res = api.add_custom_topic(stage0["id"], "Власна API тема", is_mini_project=True)
    assert add_res["ok"] is True
    new_id = add_res["topic_id"]
    assert db.get_topic(new_id) is not None

    del_res = api.delete_custom_topic(new_id)
    assert del_res["ok"] is True
    assert db.get_topic(new_id) is None
    db.close()


def test_record_session_and_wins_crud(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)
    topic_id = api.get_bootstrap()["stages"][0]["topics"][0]["id"]

    res = api.record_session(
        {
            "session_date": "2026-12-18",
            "duration_minutes": 25,
            "mode": "pomodoro_25_5",
            "topic_id": topic_id,
            "win_note": "Закрив базову тему",
            "next_step_note": "Перейти до циклів",
            "new_topic_status": "completed",
        }
    )
    assert res["ok"] is True
    assert res["bootstrap"]["wins_count"] == 1
    assert res["bootstrap"]["current_next_step"] == "Перейти до циклів"
    assert res["bootstrap"]["progress"]["job_ready"]["done"] == 1

    win_id = res["bootstrap"]["wins"][0]["id"]
    upd = api.update_win(win_id, "Оновлена перемога")
    assert upd["bootstrap"]["wins"][0]["text"] == "Оновлена перемога"

    man = api.add_manual_win("2026-12-18", "Ще 15 хв", duration_minutes=15, topic_id=topic_id)
    assert man["bootstrap"]["wins_count"] == 2

    dele = api.delete_win(win_id)
    assert dele["bootstrap"]["wins_count"] == 1
    db.close()


def test_preferences_reset_and_music_stations(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)

    boot = api.get_bootstrap()
    settings = boot["settings"]
    assert settings["theme"] == "warm-obsidian"
    assert settings["ui_accent"] == "default"
    assert settings["ui_density"] == "comfortable"
    assert settings["ui_font_scale"] == "md"
    assert settings["ui_radius"] == "soft"
    assert settings["ui_ambient_glow"] is True
    assert settings["sound_preset"] == "chime"
    assert settings["sound_volume"] == 70
    assert len(settings["music_stations"]) == 4

    # Update valid preferences + ensure legacy accents map cleanly & invalid values are ignored
    res = api.update_preferences(
        {
            "ui_accent": "indigo",
            "ui_density": "compact",
            "ui_font_scale": "lg",
            "ui_radius": "round",
            "ui_ambient_glow": False,
            "sound_preset": "singing_bowl",
            "sound_volume": 150,
            "theme": "invalid_theme",
        }
    )
    assert res["ok"] is True
    s = res["settings"]
    assert s["ui_accent"] == "stellar"
    assert s["ui_density"] == "compact"
    assert s["ui_font_scale"] == "lg"
    assert s["ui_radius"] == "round"
    assert s["ui_ambient_glow"] is False
    assert s["sound_preset"] == "singing_bowl"
    assert s["sound_volume"] == 100
    assert s["theme"] == "warm-obsidian"

    # Direct mineral accent override + theme preset
    res2 = api.update_preferences({"theme": "kyoto-zen", "ui_accent": "sakura"})
    assert res2["settings"]["theme"] == "kyoto-zen"
    assert res2["settings"]["ui_accent"] == "sakura"

    # Reset UI customization only (sound and theme preset stay intact)
    reset_res = api.reset_ui_preferences()
    rs = reset_res["settings"]
    assert rs["ui_accent"] == "default"
    assert rs["ui_density"] == "comfortable"
    assert rs["ui_font_scale"] == "md"
    assert rs["ui_radius"] == "soft"
    assert rs["ui_ambient_glow"] is True
    assert rs["sound_preset"] == "singing_bowl"

    # Save music stations strips invalid URLs
    st_res = api.save_music_stations(
        [
            {"id": "s1", "name": "My YouTube", "url": "https://www.youtube.com/watch?v=jfKfPfyJRdk"},
            {"id": "bad", "name": "Evil JS", "url": "javascript:alert(1)"},
        ],
        last_url="https://www.youtube.com/watch?v=jfKfPfyJRdk",
    )
    assert st_res["ok"] is True
    assert len(st_res["stations"]) == 1
    assert st_res["stations"][0]["name"] == "My YouTube"
    assert api.get_bootstrap()["settings"]["music_last_url"] == "https://www.youtube.com/watch?v=jfKfPfyJRdk"
    db.close()


def test_topic_checkmark_credits_today_and_undo_reverts(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)
    boot0 = api.get_bootstrap()
    topic_id = boot0["stages"][0]["topics"][0]["id"]

    # Checking a topic returns a lean delta payload (no full stages/wins dump)
    checked = api.update_topic_status(topic_id, "completed")
    assert checked["ok"] is True
    assert "stages" not in checked
    assert "wins" not in checked
    assert "bootstrap" not in checked
    assert checked["today"]["topics_count"] == 1
    assert checked["today"]["credited"] is True
    if boot0["today"]["role"] == "study":
        assert checked["streak"]["current"] == 1

    # Unchecking on the same day removes today's topic_done credit cleanly
    unchecked = api.update_topic_status(topic_id, "not_started")
    assert unchecked["today"]["topics_count"] == 0
    assert unchecked["today"]["credited"] is False
    db.close()


def test_custom_schedule_update_validation_and_reset(tmp_path: Path):
    db = Database(tmp_path / "api.db")
    api = DesktopAPI(db)

    # Reject schedule with zero study days
    bad = api.update_schedule(["work_rest"] * 7, 20, 50)
    assert bad["ok"] is False
    assert "хоча б один навчальний день" in bad["error"]

    # Classic 5/2 schedule with custom min/target clamping
    classic_5_2 = ["study", "study", "study", "study", "study", "work_rest", "work_rest"]
    res = api.update_schedule(classic_5_2, 30, 10)  # target < min gets clamped to min
    assert res["ok"] is True
    boot = res["bootstrap"]
    assert boot["settings"]["weekly_schedule"] == classic_5_2
    assert boot["settings"]["daily_min_minutes"] == 30
    assert boot["settings"]["daily_target_minutes"] == 30
    assert boot["week"]["study_days_total"] == 5
    assert boot["schedule_summary"]["study_compact"] == "Пн–Пт"
    assert boot["schedule_summary"]["study_days_per_week"] == 5

    # Reset restores default burnout-proof rhythm (Tue-Fri study, Mon recovery, Sat-Sun shifts)
    reset_res = api.reset_schedule()
    assert reset_res["ok"] is True
    r_boot = reset_res["bootstrap"]
    assert r_boot["week"]["study_days_total"] == 4
    assert r_boot["schedule_summary"]["study_compact"] == "Вт–Пт"
    assert r_boot["settings"]["daily_min_minutes"] == 20
    assert r_boot["settings"]["daily_target_minutes"] == 50
    db.close()


def test_wallpaper_and_liquid_glass_persistence(tmp_path: Path):
    db = Database(tmp_path / "wp.db")
    api = DesktopAPI(db)

    # Defaults
    s0 = api.get_bootstrap()["settings"]
    assert s0["ui_glass_mode"] == "standard"
    assert s0["has_wallpaper"] is False
    assert s0["bg_wallpaper_dim"] == 48
    assert s0["bg_wallpaper_blur"] == 4
    assert api.get_wallpaper()["has_wallpaper"] is False

    # Reject unsupported file extension
    bad_file = tmp_path / "notes.txt"
    bad_file.write_text("hello", encoding="utf-8")
    bad_res = api.set_wallpaper_from_path(str(bad_file))
    assert bad_res["ok"] is False

    # Valid tiny 1x1 PNG activates wallpaper & auto-enables Liquid Glass
    import base64
    tiny_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    img_path = tmp_path / "bg.png"
    img_path.write_bytes(tiny_png)

    ok_res = api.set_wallpaper_from_path(str(img_path), auto_glass=True)
    assert ok_res["ok"] is True
    assert ok_res["data_url"].startswith("data:image/png;base64,")
    assert ok_res["settings"]["has_wallpaper"] is True
    assert ok_res["settings"]["ui_glass_mode"] == "liquid"
    # Stored strictly inside SQLite BLOB — no loose wallpapers directory on disk
    assert not (tmp_path / "wallpapers").exists()
    assert db.has_asset("wallpaper") is True

    # Fetch persisted wallpaper from SQLite
    fetched = api.get_wallpaper()
    assert fetched["has_wallpaper"] is True
    assert fetched["data_url"] == ok_res["data_url"]

    # Update & clamp dim/blur preferences + roadmap view mode persisted in SQLite
    pref_res = api.update_preferences(
        {"bg_wallpaper_dim": 120, "bg_wallpaper_blur": -5, "roadmap_view_mode": "map"}
    )
    assert pref_res["settings"]["bg_wallpaper_dim"] == 85
    assert pref_res["settings"]["bg_wallpaper_blur"] == 0
    assert pref_res["settings"]["roadmap_view_mode"] == "map"

    # Reset restores UI preferences (including roadmap_view_mode)
    rst = api.reset_ui_preferences()
    assert rst["settings"]["roadmap_view_mode"] == "list"
    assert rst["settings"]["ui_glass_mode"] == "standard"

    # Clear deletes BLOB cleanly from SQLite
    clr = api.clear_wallpaper()
    assert clr["ok"] is True
    assert clr["settings"]["has_wallpaper"] is False
    assert db.has_asset("wallpaper") is False
    assert api.get_wallpaper()["has_wallpaper"] is False
    db.close()
