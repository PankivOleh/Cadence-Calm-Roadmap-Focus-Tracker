"""Application constants and Ukrainian localization metadata."""

from dataclasses import dataclass

APP_NAME = "BackendDevRoadMap"
APP_DISPLAY_NAME = "Cadence"
APP_TITLE = "Cadence — Трекер навчання та дорожньої карти"
APP_VERSION = "1.0.0"

STATUS_NOT_STARTED = "not_started"
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETED = "completed"
STATUS_VERIFIED = "verified"

STATUS_ORDER = (
    STATUS_NOT_STARTED,
    STATUS_IN_PROGRESS,
    STATUS_COMPLETED,
    STATUS_VERIFIED,
)

STATUS_LABELS: dict[str, str] = {
    STATUS_NOT_STARTED: "Не почато",
    STATUS_IN_PROGRESS: "В процесі",
    STATUS_COMPLETED: "Пройдено",
    STATUS_VERIFIED: "Перевірено на практиці",
}

DONE_STATUSES = frozenset({STATUS_COMPLETED, STATUS_VERIFIED})


@dataclass(frozen=True)
class TimerPreset:
    key: str
    label: str
    short_label: str
    focus_minutes: int
    break_minutes: int
    description: str
    is_recovery: bool = False


TIMER_PRESETS: tuple[TimerPreset, ...] = (
    TimerPreset(
        key="min_20",
        label="20 хв (Мінімум)",
        short_label="20 хв",
        focus_minutes=20,
        break_minutes=0,
        description="Непорушний щоденний мінімум для збереження ритму без перевтоми.",
    ),
    TimerPreset(
        key="pomodoro_25_5",
        label="25/5 (Pomodoro)",
        short_label="25/5",
        focus_minutes=25,
        break_minutes=5,
        description="Класичний блок фокусу 25 хвилин із м’якою перервою 5 хвилин.",
    ),
    TimerPreset(
        key="deep_50_10",
        label="50/10 (Глибокий фокус)",
        short_label="50/10",
        focus_minutes=50,
        break_minutes=10,
        description="Довга сесія для кодингу мініпроєктів та складних тем.",
    ),
    TimerPreset(
        key="recovery_15",
        label="15 хв (Легке повторення)",
        short_label="15 хв",
        focus_minutes=15,
        break_minutes=0,
        description="Опціональне м’яке повторення у день відновлення (понеділок).",
        is_recovery=True,
    ),
)

TIMER_PRESETS_BY_KEY: dict[str, TimerPreset] = {p.key: p for p in TIMER_PRESETS}

UK_WEEKDAYS_FULL = (
    "Понеділок",
    "Вівторок",
    "Середа",
    "Четвер",
    "П’ятниця",
    "Субота",
    "Неділя",
)

UK_WEEKDAYS_SHORT = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд")

UK_MONTHS_GENITIVE = (
    "",
    "січня",
    "лютого",
    "березня",
    "квітня",
    "травня",
    "червня",
    "липня",
    "серпня",
    "вересня",
    "жовтня",
    "листопада",
    "грудня",
)

UK_MONTHS_SHORT = (
    "",
    "січ",
    "лют",
    "бер",
    "кві",
    "тра",
    "чер",
    "лип",
    "сер",
    "вер",
    "жов",
    "лис",
    "гру",
)
