"""Unit tests for burnout-proof schedule, streak, and Never-Miss-Twice logic."""

from datetime import date

import pytest

from app.services.schedule import (
    DAY_ROLE_RECOVERY,
    DAY_ROLE_STUDY,
    DAY_ROLE_WORK_REST,
    DEFAULT_WEEKLY_SCHEDULE,
    check_never_miss_twice,
    compute_streaks,
    format_weekdays_compact,
    get_day_cell_status,
    get_day_role,
    get_week_days,
    normalize_schedule,
    previous_study_day,
    summarize_schedule,
)


def test_day_roles_match_real_schedule():
    # Week of 2026-12-14 (Mon) .. 2026-12-20 (Sun)
    mon = date(2026, 12, 14)
    tue = date(2026, 12, 15)
    wed = date(2026, 12, 16)
    thu = date(2026, 12, 17)
    fri = date(2026, 12, 18)
    sat = date(2026, 12, 19)
    sun = date(2026, 12, 20)

    assert get_day_role(mon) == DAY_ROLE_RECOVERY
    assert get_day_role(tue) == DAY_ROLE_STUDY
    assert get_day_role(wed) == DAY_ROLE_STUDY
    assert get_day_role(thu) == DAY_ROLE_STUDY
    assert get_day_role(fri) == DAY_ROLE_STUDY
    assert get_day_role(sat) == DAY_ROLE_WORK_REST
    assert get_day_role(sun) == DAY_ROLE_WORK_REST


def test_previous_study_day_skips_weekend_and_monday():
    # Tuesday 2026-12-15 -> Friday 2026-12-11
    assert previous_study_day(date(2026, 12, 15)) == date(2026, 12, 11)
    # Monday 2026-12-14 -> Friday 2026-12-11
    assert previous_study_day(date(2026, 12, 14)) == date(2026, 12, 11)
    # Sunday 2026-12-20 -> Friday 2026-12-18
    assert previous_study_day(date(2026, 12, 20)) == date(2026, 12, 18)
    # Wednesday 2026-12-16 -> Tuesday 2026-12-15
    assert previous_study_day(date(2026, 12, 16)) == date(2026, 12, 15)


def test_streak_survives_weekend_shifts_and_monday_recovery():
    daily = {
        "2026-12-08": 25,  # Tue
        "2026-12-09": 50,  # Wed
        "2026-12-10": 20,  # Thu
        "2026-12-11": 45,  # Fri
        # Sat, Sun, Mon = 0 min
    }
    # On Saturday (work shift)
    sat_info = compute_streaks(date(2026, 12, 12), daily, min_minutes=20)
    assert sat_info.current_streak == 4
    assert sat_info.best_streak == 4

    # On Monday (recovery day, 0 min)
    mon_info = compute_streaks(date(2026, 12, 14), daily, min_minutes=20)
    assert mon_info.current_streak == 4

    # Tuesday morning before studying: streak stays intact at 4
    tue_morning = compute_streaks(date(2026, 12, 15), daily, min_minutes=20)
    assert tue_morning.current_streak == 4
    assert not tue_morning.today_completed

    # After 20-min minimum on Tuesday -> streak becomes 5
    daily["2026-12-15"] = 20
    tue_done = compute_streaks(date(2026, 12, 15), daily, min_minutes=20)
    assert tue_done.current_streak == 5
    assert tue_done.best_streak == 5
    assert tue_done.today_completed


def test_monday_light_review_status():
    mon = date(2026, 12, 14)
    start = date(2026, 12, 1)

    rest_cell = get_day_cell_status(mon, mon, {}, start)
    assert rest_cell.status == "recovery_rest"

    light_cell = get_day_cell_status(mon, mon, {"2026-12-14": 15}, start)
    assert light_cell.status == "recovery_light"
    assert light_cell.minutes == 15

    sat = date(2026, 12, 19)
    work_cell = get_day_cell_status(sat, sat, {}, start)
    assert work_cell.status == "work_rest"
    assert "серія захищена" in work_cell.sublabel


def test_never_miss_twice_rules():
    # Day 1 -> no false alarm
    tue = date(2026, 12, 15)
    assert not check_never_miss_twice(tue, {}, app_start_date=tue).show_reminder

    # Never fires on Sat, Sun, Mon even if Friday was missed
    start = date(2026, 12, 1)
    assert not check_never_miss_twice(date(2026, 12, 12), {}, start).show_reminder  # Sat
    assert not check_never_miss_twice(date(2026, 12, 13), {}, start).show_reminder  # Sun
    assert not check_never_miss_twice(date(2026, 12, 14), {}, start).show_reminder  # Mon

    # Fires on Wednesday if Tuesday missed
    wed = date(2026, 12, 16)
    daily = {"2026-12-11": 30}  # Prev Friday done, Tuesday missed
    nmt = check_never_miss_twice(wed, daily, start)
    assert nmt.show_reminder
    assert nmt.missed_count == 1
    assert "Не пропускай двічі" in nmt.message

    # Disappears once Wednesday reaches 20 min
    daily["2026-12-16"] = 20
    assert not check_never_miss_twice(wed, daily, start).show_reminder

    # Fires on Tuesday if previous Friday was missed (across Sat/Sun/Mon)
    daily_fri_missed = {"2026-12-10": 45}  # Thu done, Fri missed
    nmt_tue = check_never_miss_twice(tue, daily_fri_missed, start)
    assert nmt_tue.show_reminder
    assert nmt_tue.missed_count == 1
    assert nmt_tue.last_missed_date == date(2026, 12, 11)

    # 2+ consecutive missed study days -> soft reset message
    nmt_two = check_never_miss_twice(wed, {}, start)
    assert nmt_two.show_reminder
    assert nmt_two.missed_count == 2
    assert "перезапустити серію" in nmt_two.message


def test_get_week_days_returns_mon_to_sun():
    days = get_week_days(date(2026, 12, 18))  # Friday
    assert len(days) == 7
    assert days[0].weekday() == 0  # Mon
    assert days[-1].weekday() == 6  # Sun
    assert days[0] == date(2026, 12, 14)
    assert days[-1] == date(2026, 12, 20)


def test_day_credited_by_win_or_roadmap_checkmark():
    start = date(2026, 12, 1)
    tue = date(2026, 12, 15)
    wed = date(2026, 12, 16)
    mon = date(2026, 12, 14)

    activity = {
        "2026-12-15": {"minutes": 0, "wins": 1, "topics": 0},   # Tuesday: win only
        "2026-12-16": {"minutes": 0, "wins": 0, "topics": 2},   # Wednesday: checkmarks only
        "2026-12-14": {"minutes": 0, "wins": 0, "topics": 1},   # Monday: bonus checkmark
    }
    streak = compute_streaks(wed, {}, min_minutes=20, daily_activity=activity)
    assert streak.current_streak == 2
    assert streak.best_streak == 2
    assert streak.today_completed is True

    # Never-miss-twice does NOT trigger on Thu because Wed was credited by checkmarks
    thu = date(2026, 12, 17)
    assert not check_never_miss_twice(thu, {}, start, daily_activity=activity).show_reminder

    # Day cell statuses show readable Ukrainian labels
    tue_cell = get_day_cell_status(tue, wed, {}, start, daily_activity=activity)
    assert tue_cell.status == "done_min"
    assert tue_cell.label == "День зараховано"
    assert "перемога" in tue_cell.sublabel

    wed_cell = get_day_cell_status(wed, wed, {}, start, daily_activity=activity)
    assert wed_cell.status == "done_min"
    assert "2 теми" in wed_cell.sublabel

    mon_cell = get_day_cell_status(mon, wed, {}, start, daily_activity=activity)
    assert mon_cell.status == "recovery_light"
    assert "бонус" in mon_cell.sublabel


def test_normalize_schedule_validation_and_fallback():
    # Strict mode rejects empty, wrong length, invalid role, or 0 study days
    with pytest.raises(ValueError):
        normalize_schedule([], strict=True)
    with pytest.raises(ValueError):
        normalize_schedule(["study"] * 6, strict=True)
    with pytest.raises(ValueError):
        normalize_schedule(["invalid"] + ["study"] * 6, strict=True)
    with pytest.raises(ValueError, match="хоча б один навчальний день"):
        normalize_schedule(["work_rest"] * 7, strict=True)

    # Non-strict mode safely falls back to default
    assert normalize_schedule("not-json") == DEFAULT_WEEKLY_SCHEDULE
    assert normalize_schedule(["work_rest"] * 7) == DEFAULT_WEEKLY_SCHEDULE
    assert normalize_schedule(None) == DEFAULT_WEEKLY_SCHEDULE


def test_custom_schedule_roles_streaks_and_nmt():
    # Mon/Wed/Fri study, Tue/Thu recovery, Sat/Sun study (5 study days/week)
    custom = [
        DAY_ROLE_STUDY,     # Mon (0)
        DAY_ROLE_RECOVERY,  # Tue (1)
        DAY_ROLE_STUDY,     # Wed (2)
        DAY_ROLE_RECOVERY,  # Thu (3)
        DAY_ROLE_STUDY,     # Fri (4)
        DAY_ROLE_STUDY,     # Sat (5)
        DAY_ROLE_STUDY,     # Sun (6)
    ]
    mon = date(2026, 12, 14)
    tue = date(2026, 12, 15)
    wed = date(2026, 12, 16)
    sat = date(2026, 12, 19)
    start = date(2026, 12, 1)

    assert get_day_role(mon, custom) == DAY_ROLE_STUDY
    assert get_day_role(tue, custom) == DAY_ROLE_RECOVERY
    assert get_day_role(sat, custom) == DAY_ROLE_STUDY
    assert previous_study_day(wed, custom) == mon

    # Tuesday (recovery) does not break streak or fire NMT
    daily = {"2026-12-14": 30}
    streak_tue = compute_streaks(tue, daily, min_minutes=30, schedule=custom)
    assert streak_tue.current_streak == 1
    assert not check_never_miss_twice(tue, daily, start, min_minutes=30, schedule=custom).show_reminder

    # Single missed study day (Sun done, Mon missed) -> Wed reminds with custom min_minutes=30
    nmt_one = check_never_miss_twice(wed, {"2026-12-13": 30}, start, min_minutes=30, schedule=custom)
    assert nmt_one.show_reminder
    assert nmt_one.missed_count == 1
    assert "30-хвилинний" in nmt_one.message

    # 2+ consecutive missed study days -> soft reset message also uses custom min_minutes=30
    nmt_two = check_never_miss_twice(wed, {}, start, min_minutes=30, schedule=custom)
    assert nmt_two.show_reminder
    assert nmt_two.missed_count == 2
    assert "30-хвилинного" in nmt_two.message


def test_format_weekdays_compact_and_summary():
    assert format_weekdays_compact([1, 2, 3, 4]) == "Вт–Пт"
    assert format_weekdays_compact([5, 6]) == "Сб–Нд"
    assert format_weekdays_compact([0, 2, 4]) == "Пн, Ср, Пт"

    default_sum = summarize_schedule(DEFAULT_WEEKLY_SCHEDULE, min_minutes=20, target_minutes=50)
    assert default_sum["study_days_per_week"] == 4
    assert default_sum["study_compact"] == "Вт–Пт"
    assert default_sum["is_default"] is True
    assert "20 хв" in default_sum["kpi_week_hint"]

    custom_5_2 = ["study", "study", "study", "study", "study", "work_rest", "work_rest"]
    c_sum = summarize_schedule(custom_5_2, min_minutes=30, target_minutes=60)
    assert c_sum["study_days_per_week"] == 5
    assert c_sum["study_compact"] == "Пн–Пт"
    assert c_sum["work_rest_compact"] == "Сб–Нд"
    assert c_sum["is_default"] is False
    assert "30 хв" in c_sum["kpi_week_hint"]
    assert "60 хв" in c_sum["rhythm_footnote"]
