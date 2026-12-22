"""Parse custom user roadmaps from Markdown (.md/.txt) or JSON (.json) files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import (
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_NOT_STARTED,
    STATUS_ORDER,
    STATUS_VERIFIED,
)

ROADMAP_TEMPLATE_MD = """# Моя дорожня карта навчання
> Короткий опис мети (наприклад, Англійська B2, React Frontend або System Design)

## Етап 1. Основи
- [ ] Перша базова тема
  - Нотатка: можна додавати вкладені нотатки або посилання
  - https://developer.mozilla.org/
- [~] Тема, яку вже почав
- [x] Вже пройдена тема
- [ ] [Мініпроєкт] Невелика перша практика

## Етап 2. Поглиблення [MIN. JOB READY]
- [ ] Важлива тема до мінімального рівня
- [ ] (Додатково) Бонусна тема для закріплення
- [★] Тема, перевірена на практиці

## Етап 3. Просунутий рівень
- [ ] Тема на виріст
- [ ] [Мініпроєкт] Підсумковий пет-проєкт
"""

_JOB_READY_MARKER_RE = re.compile(
    r"\s*\[(?:МАРКЕР:\s*)?MIN\.?\s*JOB\s*READY\]\s*|\s*\[JOB\s*READY\]\s*",
    re.IGNORECASE,
)
_MINI_PROJECT_RE = re.compile(
    r"\[(?:міні[\s-]?проєкт|mini[\s-]?project|проєкт|project)\]",
    re.IGNORECASE,
)
_BONUS_RE = re.compile(
    r"[\(\[](?:додатково|бонус|bonus|extra)[\)\]]",
    re.IGNORECASE,
)
_CHECKBOX_RE = re.compile(r"^\[([ xX★*~])\]\s*")
_BULLET_RE = re.compile(r"^(?:[-*•]|\d+\.)\s+(.*)$")
_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def _parse_topic_text(raw: str) -> dict[str, Any]:
    text = raw.strip()
    status = STATUS_NOT_STARTED
    cb = _CHECKBOX_RE.match(text)
    if cb:
        mark = cb.group(1)
        if mark in ("x", "X"):
            status = STATUS_COMPLETED
        elif mark in ("★", "*"):
            status = STATUS_VERIFIED
        elif mark == "~":
            status = STATUS_IN_PROGRESS
        text = text[cb.end() :].strip()

    is_mini = bool(_MINI_PROJECT_RE.search(text))
    is_bonus = bool(_BONUS_RE.search(text))
    if is_bonus:
        text = _BONUS_RE.sub("", text).strip()

    return {
        "title": text,
        "status": status,
        "is_mini_project": is_mini,
        "is_bonus": is_bonus,
        "notes": "",
        "links": "",
    }


def _parse_json_roadmap(text: str, fallback_name: str) -> dict[str, Any]:
    raw = json.loads(text)
    if not isinstance(raw, dict):
        raise ValueError("JSON дорожньої карти має бути об’єктом з полем 'stages'.")

    name = str(raw.get("name") or raw.get("title") or fallback_name).strip()
    subtitle = str(raw.get("subtitle") or raw.get("description") or "").strip()
    raw_stages = raw.get("stages")
    if not isinstance(raw_stages, list) or not raw_stages:
        raise ValueError("У JSON-файлі бракує непустого списку 'stages'.")

    stages: list[dict[str, Any]] = []
    marker_idx: int | None = None
    for idx, st in enumerate(raw_stages):
        if not isinstance(st, dict):
            continue
        title = str(st.get("title") or st.get("name") or f"Етап {idx + 1}").strip()
        badge = str(st.get("badge") or "").strip()
        if _JOB_READY_MARKER_RE.search(title):
            title = _JOB_READY_MARKER_RE.sub(" ", title).strip()
            badge = badge or "MIN. JOB READY"
            marker_idx = idx
        elif badge.upper() == "MIN. JOB READY":
            marker_idx = idx

        topics: list[dict[str, Any]] = []
        for item in st.get("topics") or []:
            if isinstance(item, str):
                parsed = _parse_topic_text(item)
                if parsed["title"]:
                    topics.append(parsed)
            elif isinstance(item, dict):
                t_title = str(item.get("title") or item.get("name") or "").strip()
                if not t_title:
                    continue
                t_status = str(item.get("status") or STATUS_NOT_STARTED)
                if t_status not in STATUS_ORDER:
                    t_status = STATUS_NOT_STARTED
                topics.append(
                    {
                        "title": t_title,
                        "status": t_status,
                        "is_mini_project": bool(item.get("is_mini_project", False)),
                        "is_bonus": bool(item.get("is_bonus", False)),
                        "notes": str(item.get("notes") or ""),
                        "links": str(item.get("links") or ""),
                    }
                )
        if topics:
            stages.append(
                {
                    "code": str(st.get("code") or idx + 1),
                    "title": title,
                    "is_job_ready_stage": bool(st.get("is_job_ready_stage", False)),
                    "badge": badge,
                    "topics": topics,
                }
            )

    if not stages:
        raise ValueError("У файлі не знайдено жодної теми.")

    # Apply job-ready flags if none were explicitly provided
    if not any(s["is_job_ready_stage"] for s in stages):
        cutoff = marker_idx if marker_idx is not None else max(0, (len(stages) - 1) // 2)
        for i, s in enumerate(stages):
            s["is_job_ready_stage"] = i <= cutoff

    return {"name": name, "subtitle": subtitle, "stages": stages}


def _parse_markdown_roadmap(text: str, fallback_name: str) -> dict[str, Any]:
    lines = text.splitlines()
    name = fallback_name
    subtitle = ""

    # Determine heading level for stages (prefer ##, fallback to ###)
    has_h2 = any(re.match(r"^##\s+", ln.strip()) for ln in lines)
    stage_heading_re = re.compile(r"^##\s+(.*)$") if has_h2 else re.compile(r"^###\s+(.*)$")

    stages: list[dict[str, Any]] = []
    current_stage: dict[str, Any] | None = None
    current_topic: dict[str, Any] | None = None
    marker_idx: int | None = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue

        # Top-level title
        if raw_line.startswith("# ") and name == fallback_name:
            name = raw_line[2:].strip() or fallback_name
            continue

        # Subtitle quote right before first stage
        if stripped.startswith("> ") and not stages and not subtitle:
            subtitle = stripped[2:].strip()
            continue

        # Stage heading
        sm = stage_heading_re.match(stripped)
        if sm:
            st_title = sm.group(1).strip()
            badge = ""
            if _JOB_READY_MARKER_RE.search(st_title):
                st_title = _JOB_READY_MARKER_RE.sub(" ", st_title).strip()
                badge = "MIN. JOB READY"
                marker_idx = len(stages)
            current_stage = {
                "code": str(len(stages) + 1),
                "title": st_title,
                "is_job_ready_stage": False,
                "badge": badge,
                "topics": [],
            }
            stages.append(current_stage)
            current_topic = None
            continue

        # Bullet / numbered line
        indent = len(raw_line) - len(raw_line.lstrip(" \t"))
        bm = _BULLET_RE.match(stripped)
        if bm:
            content = bm.group(1).strip()
            # Indented sub-bullet attaches as note or link to current topic
            if indent >= 2 and current_topic is not None:
                if _URL_RE.match(content):
                    prev_links = current_topic["links"]
                    current_topic["links"] = f"{prev_links}\n{content}".strip()
                else:
                    clean_note = re.sub(r"^(?:нотатка|note)\s*:\s*", "", content, flags=re.IGNORECASE)
                    prev_notes = current_topic["notes"]
                    current_topic["notes"] = f"{prev_notes}\n{clean_note}".strip()
                continue

            if current_stage is None:
                current_stage = {
                    "code": "1",
                    "title": "Основні теми",
                    "is_job_ready_stage": True,
                    "badge": "",
                    "topics": [],
                }
                stages.append(current_stage)

            topic = _parse_topic_text(content)
            if topic["title"]:
                current_stage["topics"].append(topic)
                current_topic = topic

    stages = [s for s in stages if s["topics"]]
    if not stages:
        raise ValueError(
            "Не вдалося знайти етапи або теми. Використовуйте формат:\n"
            "# Назва\n## Етап 1\n- Тема 1\n- Тема 2"
        )

    cutoff = marker_idx if marker_idx is not None else max(0, (len(stages) - 1) // 2)
    for i, s in enumerate(stages):
        s["code"] = str(i + 1)
        s["is_job_ready_stage"] = i <= cutoff

    return {"name": name, "subtitle": subtitle, "stages": stages}


def parse_roadmap_file(path: Path | str) -> dict[str, Any]:
    """Load and parse a custom roadmap file (.md, .txt, or .json)."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError("Вибраний файл порожній.")
    fallback = file_path.stem.replace("_", " ").replace("-", " ").strip() or "Нова дорожня карта"
    if file_path.suffix.lower() == ".json":
        return _parse_json_roadmap(text, fallback)
    return _parse_markdown_roadmap(text, fallback)
