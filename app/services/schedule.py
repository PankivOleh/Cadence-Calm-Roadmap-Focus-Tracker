"""Customizable burnout-proof schedule, streak, and 'Never Miss Twice' logic.

Default weekly rhythm:
- Monday (0): Recovery day after 14h weekend shifts (optional light review <= 20 min).
- Tuesday-Friday (1-4): 4 core study days (minimum 20 min, target 45-60 min).
- Saturday-Sunday (5-6): 14h work shifts -> 0 min code, streak protected.
Any user can customize all 7 weekdays and daily minute goals.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Optional, Sequence

from app.config import UK_MONTHS_GENITIVE, UK_MONTHS_SHORT, UK_WEEKDAYS_FULL, UK_WEEKDAYS_SHORT

DAY_ROLE_STUDY = "study"
DAY_ROLE_RECOVERY = "recovery"
DAY_ROLE_WORK_REST = "work_rest"

VALID_DAY_ROLES: tuple[str, ...] = (
    DAY_ROLE_STUDY,
    DAY_ROLE_RECOVERY,
    DAY_ROLE_WORK_REST,
)

DEFAULT_WEEKLY_SCHEDULE: tuple[str, ...] = (
    DAY_ROLE_RECOVERY,   # Mon (0)
    DAY_ROLE_STUDY,      # Tue (1)
    DAY_ROLE_STUDY,      # Wed (2)
    DAY_ROLE_STUDY,      # Thu (3)
    DAY_ROLE_STUDY,      # Fri (4)
    DAY_ROLE_WORK_REST,  # Sat (5)
    DAY_ROLE_WORK_REST,  # Sun (6)
)

SCHEDULE_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "key": "shifts_weekend",
        "label": "Зміни Сб–Нд + Пн відн.",
        "schedule": [
            DAY_ROLE_RECOVERY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_WORK_REST,
            DAY_ROLE_WORK_REST,
        ],
    },
    {
        "key": "classic_5_2",
        "label": "Класичний 5/2 (Пн–Пт)",
        "schedule": [
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_WORK_REST,
            DAY_ROLE_WORK_REST,
        ],
    },
    {
        "key": "six_one",
        "label": "6/1 (Сб відн., Нд вих.)",
        "schedule": [
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_STUDY,
            DAY_ROLE_RECOVERY,
            DAY_ROLE_WORK_REST,
        ],
    },
    {
        "key": "alternate_4",
        "label": "Через день (4 навч. дні)",
        "schedule": [
            DAY_ROLE_STUDY,
            DAY_ROLE_RECOVERY,
            DAY_ROLE_STUDY,
            DAY_ROLE_RECOVERY,
            DAY_ROLE_STUDY,
            DAY_ROLE_WORK_REST,
            DAY_ROLE_STUDY,
        ],
    },
)

DAY_ROLE_LABELS: dict[str, str] = {
    DAY_ROLE_STUDY: "Навчальний день · Вт–Пт",
    DAY_ROLE_RECOVERY: "День відновлення · Пн",
    DAY_ROLE_WORK_REST: "Робочі зміни · Сб–Нд",
}

STUDY_WEEKDAYS = frozenset({1, 2, 3, 4})  # Tue, Wed, Thu, Fri
RECOVERY_WEEKDAY = 0  # Mon
WORK_REST_WEEKDAYS = frozenset({5, 6})  # Sat, Sun


def normalize_schedule(raw: Any, *, strict: bool = False) -> tuple[str, ...]:
    """Validate and normalize a 7-day schedule indexed 0=Mon..6=Sun."""
    if raw is None or raw == "":
        if strict:
            raise ValueError("Графік не може бути порожнім.")
        return DEFAULT_WEEKLY_SCHEDULE

    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except Exception as exc:
            if strict:
                raise ValueError("Невірний формат тижневого графіка.") from exc
            return DEFAULT_WEEKLY_SCHEDULE

    if not isinstance(data, (list, tuple)) or len(data) != 7:
        if strict:
            raise ValueError("Графік має містити рівно 7 днів (Пн–Нд).")
        return DEFAULT_WEEKLY_SCHEDULE

    roles = tuple(str(item).strip() for item in data)
    if any(r not in VALID_DAY_ROLES for r in roles):
        if strict:
            raise ValueError("Невідомий тип дня у тижневому графіку.")
        return DEFAULT_WEEKLY_SCHEDULE

    if DAY_ROLE_STUDY not in roles:
        if strict:
            raise ValueError("У графіку має бути хоча б один навчальний день.")
        return DEFAULT_WEEKLY_SCHEDULE

    return roles


def format_weekdays_compact(weekdays: Sequence[int]) -> str:
    """Format weekday indices (0=Mon..6=Sun) compactly, e.g. 'Вт–Пт', 'Пн, Ср, Пт'."""
    uniq = sorted({int(d) for d in weekdays if 0 <= int(d) <= 6})
    if not uniq:
        return ""
    ranges: list[tuple[int, int]] = []
    start = prev = uniq[0]
    for wd in uniq[1:]:
        if wd == prev + 1:
            prev = wd
        else:
            ranges.append((start, prev))
            start = prev = wd
    ranges.append((start, prev))

    parts: list[str] = []
    for a, b in ranges:
        if a == b:
            parts.append(UK_WEEKDAYS_SHORT[a])
        elif b == a + 1:
            parts.append(f"{UK_WEEKDAYS_SHORT[a]}–{UK_WEEKDAYS_SHORT[b]}")
        else:
            parts.append(f"{UK_WEEKDAYS_SHORT[a]}–{UK_WEEKDAYS_SHORT[b]}")
    return ", ".join(parts)


def summarize_schedule(
    schedule: Optional[Sequence[str]] = None,
    min_minutes: int = 20,
    target_minutes: int = 50,
) -> dict[str, Any]:
    """Build dynamic Ukrainian labels and metadata for a weekly schedule."""
    norm = normalize_schedule(schedule)
    is_default = norm == DEFAULT_WEEKLY_SCHEDULE

    study_days = [i for i, r in enumerate(norm) if r == DAY_ROLE_STUDY]
    recovery_days = [i for i, r in enumerate(norm) if r == DAY_ROLE_RECOVERY]
    work_rest_days = [i for i, r in enumerate(norm) if r == DAY_ROLE_WORK_REST]
    protected_days = sorted(recovery_days + work_rest_days)

    study_compact = format_weekdays_compact(study_days)
    recovery_compact = format_weekdays_compact(recovery_days)
    work_rest_compact = format_weekdays_compact(work_rest_days)
    protected_compact = format_weekdays_compact(protected_days)

    work_label_base = "Робочі зміни" if is_default else "Робота / Відпочинок"
    role_labels = {
        DAY_ROLE_STUDY: f"Навчальний день · {study_compact}" if study_compact else "Навчальний день",
        DAY_ROLE_RECOVERY: (
            f"День відновлення · {recovery_compact}" if recovery_compact else "День відновлення"
        ),
        DAY_ROLE_WORK_REST: (
            f"{work_label_base} · {work_rest_compact}" if work_rest_compact else work_label_base
        ),
    }

    sidebar_rows: list[dict[str, str]] = []
    if study_compact:
        sidebar_rows.append({"tone": "accent", "text": f"{study_compact} · мін. {min_minutes} хв"})
    if recovery_compact:
        sidebar_rows.append({"tone": "purple", "text": f"{recovery_compact} · відновлення"})
    if work_rest_compact:
        rest_desc = "зміни 14 год" if is_default else "вихідні / зміни"
        sidebar_rows.append({"tone": "slate", "text": f"{work_rest_compact} · {rest_desc}"})

    footnote_parts: list[str] = []
    if recovery_compact:
        footnote_parts.append(f"{recovery_compact} — відновлення (опц. ≤{min_minutes} хв)")
    if study_compact:
        goal_txt = (
            f"мін. {min_minutes} хв, ціль {target_minutes} хв"
            if target_minutes > min_minutes
            else f"мін. {min_minutes} хв"
        )
        footnote_parts.append(f"{study_compact} — навчальні дні ({goal_txt})")
    if work_rest_compact:
        rest_foot = "робочі зміни 14 год" if is_default else "робота / відпочинок"
        footnote_parts.append(f"{work_rest_compact} — {rest_foot} (0 хв, серія захищена)")
    footnote_parts_str = " · ".join(footnote_parts)
    rhythm_footnote = f"{footnote_parts_str}. Натисни на день для фільтрації журналу."

    if is_default:
        rest_banner_title = "Сьогодні робоча зміна (14 годин) — 0 хвилин коду"
        rest_banner_text = (
            "Субота і неділя захищені як «Робота / Відпочинок». "
            "Серія не ламається і повідомлень про пропуск немає."
        )
        recovery_banner_title = "Понеділок — день відновлення після змін"
        recovery_banner_text = (
            f"За замовчуванням вихідний від коду (серія залишається цілою). "
            f"Якщо є ресурс — доступне легке повторення до {min_minutes} хв."
        )
    else:
        rest_banner_title = "Сьогодні вихідний / робочий день — 0 хвилин коду"
        rest_banner_text = (
            f"Дні {work_rest_compact} захищені у твоєму графіку як «Робота / Відпочинок». "
            "Серія не ламається і повідомлень про пропуск немає."
        )
        recovery_banner_title = "Сьогодні день відновлення"
        recovery_banner_text = (
            f"За замовчуванням вихідний від коду (серія залишається цілою). "
            f"Якщо є ресурс — доступне легке повторення до {min_minutes} хв."
        )

    return {
        "weekly_schedule": list(norm),
        "is_default": is_default,
        "study_days_per_week": len(study_days),
        "study_compact": study_compact,
        "recovery_compact": recovery_compact,
        "work_rest_compact": work_rest_compact,
        "protected_compact": protected_compact,
        "role_labels": role_labels,
        "sidebar_rows": sidebar_rows,
        "kpi_study_hint": f"Навчальні дні: {study_compact}",
        "kpi_protected_hint": (
            f"{protected_compact} серію не ламають"
            if protected_compact
            else "Щодня у навчальному ритмі"
        ),
        "kpi_week_hint": f"Виконано (мін. {min_minutes} хв)",
        "rhythm_footnote": rhythm_footnote,
        "rest_banner_title": rest_banner_title,
        "rest_banner_text": rest_banner_text,
        "recovery_banner_title": recovery_banner_title,
        "recovery_banner_text": recovery_banner_text,
    }


@dataclass(frozen=True)
class StreakInfo:
    current_streak: int
    best_streak: int
    today_completed: bool
    today_minutes: int


@dataclass(frozen=True)
class NeverMissTwiceState:
    show_reminder: bool
    missed_count: int
    last_missed_date: Optional[date]
    title: str
    message: str


@dataclass(frozen=True)
class DayCellInfo:
    day: date
    role: str
    status: str
    label: str
    sublabel: str
    minutes: int
    is_today: bool


def get_day_role(d: date, schedule: Optional[Sequence[str]] = None) -> str:
    norm = DEFAULT_WEEKLY_SCHEDULE if schedule is None else normalize_schedule(schedule)
    return norm[d.weekday()]


def is_study_day(d: date, schedule: Optional[Sequence[str]] = None) -> bool:
    return get_day_role(d, schedule) == DAY_ROLE_STUDY


def previous_study_day(d: date, schedule: Optional[Sequence[str]] = None) -> date:
    """Return the most recent study day strictly before `d`."""
    norm = DEFAULT_WEEKLY_SCHEDULE if schedule is None else normalize_schedule(schedule)
    cur = d - timedelta(days=1)
    for _ in range(7):
        if norm[cur.weekday()] == DAY_ROLE_STUDY:
            return cur
        cur -= timedelta(days=1)
    return cur


def get_week_days(reference_date: date) -> list[date]:
    """Return [Mon, Tue, Wed, Thu, Fri, Sat, Sun] containing `reference_date`."""
    monday = reference_date - timedelta(days=reference_date.weekday())
    return [monday + timedelta(days=i) for i in range(7)]


def format_ukrainian_date(d: date) -> str:
    weekday = UK_WEEKDAYS_FULL[d.weekday()]
    month = UK_MONTHS_GENITIVE[d.month]
    return f"{weekday}, {d.day} {month} {d.year}"


def format_short_date(d: date) -> str:
    return f"{d.day} {UK_MONTHS_SHORT[d.month]}"


def format_week_range(week_days: list[date]) -> str:
    start, end = week_days[0], week_days[-1]
    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{end.day} {UK_MONTHS_GENITIVE[end.month]} {end.year}"
    if start.year == end.year:
        return (
            f"{start.day} {UK_MONTHS_SHORT[start.month]} – "
            f"{end.day} {UK_MONTHS_SHORT[end.month]} {end.year}"
        )
    return (
        f"{start.day} {UK_MONTHS_SHORT[start.month]} {start.year} – "
        f"{end.day} {UK_MONTHS_SHORT[end.month]} {end.year}"
    )


def _activity_counts(
    iso_date: str,
    daily_minutes: dict[str, int],
    daily_activity: Optional[dict[str, dict[str, int]]] = None,
) -> tuple[int, int, int]:
    entry = daily_activity.get(iso_date) if daily_activity else None
    minutes = int(daily_minutes.get(iso_date, entry.get("minutes", 0) if entry else 0))
    wins = int(entry.get("wins", 0)) if entry else 0
    topics = int(entry.get("topics", 0)) if entry else 0
    return minutes, wins, topics


def is_day_credited(
    iso_date: str,
    daily_minutes: dict[str, int],
    min_minutes: int = 20,
    daily_activity: Optional[dict[str, dict[str, int]]] = None,
) -> bool:
    """A day counts when user logs >= min_minutes OR records a win OR checks off a topic."""
    minutes, wins, topics = _activity_counts(iso_date, daily_minutes, daily_activity)
    return minutes >= min_minutes or wins > 0 or topics > 0


def _uk_plural(n: int, one: str, few: str, many: str) -> str:
    n_abs = abs(n) % 100
    n1 = n_abs % 10
    if 11 <= n_abs <= 19:
        return many
    if n1 == 1:
        return one
    if 2 <= n1 <= 4:
        return few
    return many


def _activity_sublabel(minutes: int, wins: int, topics: int, bonus: bool = False) -> str:
    parts: list[str] = []
    if minutes > 0:
        parts.append(f"{minutes} хв")
    if topics > 0:
        parts.append(f"{topics} {_uk_plural(topics, 'тема', 'теми', 'тем')}")
    if wins > 0:
        parts.append(f"{wins} {_uk_plural(wins, 'перемога', 'перемоги', 'перемог')}")
    text = " · ".join(parts) if parts else "0 хв"
    return f"{text} · бонус" if bonus else text


def compute_streaks(
    today: date,
    daily_minutes: dict[str, int],
    min_minutes: int = 20,
    daily_activity: Optional[dict[str, dict[str, int]]] = None,
    schedule: Optional[Sequence[str]] = None,
) -> StreakInfo:
    """Compute current & best streak counting ONLY scheduled study days.

    A study day counts if timer >= min_minutes, OR a win was logged, OR a topic was checked.
    Work/rest and recovery days never break or advance the streak.
    """
    norm = DEFAULT_WEEKLY_SCHEDULE if schedule is None else normalize_schedule(schedule)
    today_iso = today.isoformat()
    today_minutes, _tw, _tt = _activity_counts(today_iso, daily_minutes, daily_activity)
    today_is_study = is_study_day(today, norm)
    today_completed = today_is_study and is_day_credited(
        today_iso, daily_minutes, min_minutes, daily_activity
    )

    if today_completed:
        cursor = today
    else:
        cursor = previous_study_day(today, norm)

    all_keys = set(daily_minutes.keys()) | (set(daily_activity.keys()) if daily_activity else set())
    credited_dates = [
        date.fromisoformat(k)
        for k in all_keys
        if is_day_credited(k, daily_minutes, min_minutes, daily_activity)
    ]

    current_streak = 0
    if credited_dates:
        earliest = min(credited_dates)
        while cursor >= earliest:
            if is_day_credited(cursor.isoformat(), daily_minutes, min_minutes, daily_activity):
                current_streak += 1
                cursor = previous_study_day(cursor, norm)
            else:
                break

    best_streak = current_streak
    if credited_dates:
        start = min(credited_dates)
        running = 0
        d = start
        while d <= today:
            if is_study_day(d, norm):
                if is_day_credited(d.isoformat(), daily_minutes, min_minutes, daily_activity):
                    running += 1
                    if running > best_streak:
                        best_streak = running
                else:
                    running = 0
            d += timedelta(days=1)

    return StreakInfo(
        current_streak=current_streak,
        best_streak=best_streak,
        today_completed=today_completed,
        today_minutes=today_minutes,
    )


def check_never_miss_twice(
    today: date,
    daily_minutes: dict[str, int],
    app_start_date: date,
    min_minutes: int = 20,
    daily_activity: Optional[dict[str, dict[str, int]]] = None,
    schedule: Optional[Sequence[str]] = None,
) -> NeverMissTwiceState:
    """Evaluate the gentle 'Never Miss Twice' rule for scheduled study days."""
    norm = DEFAULT_WEEKLY_SCHEDULE if schedule is None else normalize_schedule(schedule)
    if not is_study_day(today, norm):
        return NeverMissTwiceState(False, 0, None, "", "")

    if is_day_credited(today.isoformat(), daily_minutes, min_minutes, daily_activity):
        return NeverMissTwiceState(False, 0, None, "", "")

    prev = previous_study_day(today, norm)
    if prev < app_start_date:
        return NeverMissTwiceState(False, 0, None, "", "")

    if is_day_credited(prev.isoformat(), daily_minutes, min_minutes, daily_activity):
        return NeverMissTwiceState(False, 0, None, "", "")

    prev2 = previous_study_day(prev, norm)
    if prev2 >= app_start_date and not is_day_credited(
        prev2.isoformat(), daily_minutes, min_minutes, daily_activity
    ):
        return NeverMissTwiceState(
            show_reminder=True,
            missed_count=2,
            last_missed_date=prev,
            title="М’яке повернення в ритм",
            message=(
                f"Повертайся у ритм м’яко — сьогодні достатньо {min_minutes}-хвилинного мінімуму, "
                "маленької перемоги або 1 галочки, щоб перезапустити серію."
            ),
        )

    return NeverMissTwiceState(
        show_reminder=True,
        missed_count=1,
        last_missed_date=prev,
        title="Правило «Ніколи не пропускати двічі»",
        message=f"Не пропускай двічі — зроби хоча б {min_minutes}-хвилинний мінімум сьогодні.",
    )


def get_day_cell_status(
    d: date,
    today: date,
    daily_minutes: dict[str, int],
    app_start_date: date,
    min_minutes: int = 20,
    target_minutes: int = 45,
    daily_activity: Optional[dict[str, dict[str, int]]] = None,
    schedule: Optional[Sequence[str]] = None,
) -> DayCellInfo:
    """Compute calm visual state and Ukrainian labels for one day in the weekly grid."""
    role = get_day_role(d, schedule)
    minutes, wins, topics = _activity_counts(d.isoformat(), daily_minutes, daily_activity)
    is_today = d == today

    if role == DAY_ROLE_WORK_REST:
        return DayCellInfo(
            day=d,
            role=role,
            status="work_rest",
            label="Робота / Відпочинок",
            sublabel="0 хв · серія захищена",
            minutes=minutes,
            is_today=is_today,
        )

    if role == DAY_ROLE_RECOVERY:
        if minutes > 0 or wins > 0 or topics > 0:
            return DayCellInfo(
                day=d,
                role=role,
                status="recovery_light",
                label="Легке повторення",
                sublabel=_activity_sublabel(minutes, wins, topics, bonus=True),
                minutes=minutes,
                is_today=is_today,
            )
        return DayCellInfo(
            day=d,
            role=role,
            status="recovery_rest",
            label="День відновлення",
            sublabel="вихідний від коду",
            minutes=0,
            is_today=is_today,
        )

    # Scheduled study day
    if minutes >= target_minutes:
        return DayCellInfo(
            day=d,
            role=role,
            status="done_target",
            label="Ціль досягнуто",
            sublabel=_activity_sublabel(minutes, wins, topics),
            minutes=minutes,
            is_today=is_today,
        )
    if minutes >= min_minutes:
        return DayCellInfo(
            day=d,
            role=role,
            status="done_min",
            label="Мінімум виконано",
            sublabel=_activity_sublabel(minutes, wins, topics),
            minutes=minutes,
            is_today=is_today,
        )
    if wins > 0 or topics > 0:
        return DayCellInfo(
            day=d,
            role=role,
            status="done_min",
            label="День зараховано",
            sublabel=_activity_sublabel(minutes, wins, topics),
            minutes=minutes,
            is_today=is_today,
        )
    if d > today:
        return DayCellInfo(
            day=d,
            role=role,
            status="planned_future",
            label="Заплановано",
            sublabel=f"мін. {min_minutes} хв",
            minutes=minutes,
            is_today=False,
        )
    if is_today:
        if minutes > 0:
            return DayCellInfo(
                day=d,
                role=role,
                status="partial",
                label="В процесі",
                sublabel=f"{minutes}/{min_minutes} хв",
                minutes=minutes,
                is_today=True,
            )
        return DayCellInfo(
            day=d,
            role=role,
            status="pending_today",
            label="Навчальний день",
            sublabel=f"мін. {min_minutes} хв",
            minutes=0,
            is_today=True,
        )
    # Past study day
    if d < app_start_date and minutes == 0:
        return DayCellInfo(
            day=d,
            role=role,
            status="planned_future",
            label="До старту",
            sublabel="—",
            minutes=0,
            is_today=False,
        )
    if minutes > 0:
        return DayCellInfo(
            day=d,
            role=role,
            status="partial",
            label="Частково",
            sublabel=f"{minutes} хв",
            minutes=minutes,
            is_today=False,
        )
    return DayCellInfo(
        day=d,
        role=role,
        status="missed_soft",
        label="Пауза",
        sublabel="0 хв",
        minutes=0,
        is_today=False,
    )
