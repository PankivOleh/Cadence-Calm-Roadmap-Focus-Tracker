"""Entry point for BackendDevRoadMap desktop app (Edge WebView2 + pywebview)."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

import webview

from app.config import APP_TITLE
from app.storage.database import Database
from app.storage.paths import get_db_path, get_resource_path
from app.web_api import DesktopAPI, normalize_theme

THEME_BG_COLORS: dict[str, str] = {
    "warm-obsidian": "#0D0E11",
    "warm-paper": "#F6F5F1",
    "nordic-forest": "#0E1412",
    "deep-space": "#090B12",
    "midnight-ocean": "#0A1217",
    "kyoto-zen": "#131110",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="BackendDevRoadMap desktop tracker")
    parser.add_argument("--db-path", type=str, default=None, help="Override SQLite DB file path")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Open WebView2 UI, verify bootstrap + views + theme toggle, and exit cleanly",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else get_db_path()
    index_path = get_resource_path("app/web/index.html")
    icon_path = get_resource_path("assets/app_icon.ico")

    if not index_path.exists():
        print(f"UI asset not found: {index_path}", file=sys.stderr)
        return 1

    db = Database(db_path)
    api = DesktopAPI(db, smoke_mode=args.smoke_test)
    theme = normalize_theme(db.get_setting("theme", "warm-obsidian"))
    bg_color = THEME_BG_COLORS.get(theme, "#0D0E11")

    window = webview.create_window(
        APP_TITLE,
        url=str(index_path),
        js_api=api,
        width=1280,
        height=840,
        min_size=(980, 660),
        background_color=bg_color,
        text_select=True,
    )
    api._attach_window(window)

    def _run_smoke_check() -> None:
        deadline = time.monotonic() + 18.0
        ready = False
        while time.monotonic() < deadline:
            try:
                res = window.evaluate_js(
                    "Boolean(window.pywebview && window.pywebview.api && "
                    "document.querySelectorAll('#mini-week-grid .mini-day').length === 7)"
                )
                if res:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(0.25)

        if not ready:
            api.finish_smoke_test(False, "UI did not bootstrap within timeout")
            return

        try:
            check = window.evaluate_js(
                """
                (() => {
                  const navRoadmap = document.querySelector('[data-view="roadmap"]');
                  const navRhythm = document.querySelector('[data-view="rhythm"]');
                  const navToday = document.querySelector('[data-view="today"]');
                  const themePopBtn = document.querySelector('#btn-theme-popover');
                  const stagesBefore = document.querySelectorAll('.stage-card').length;
                  navRoadmap.click();
                  const stages = document.querySelectorAll('.stage-card').length;
                  const roadmapActive = document.querySelector('#view-roadmap').classList.contains('active');
                  navRhythm.click();
                  const rhythmActive = document.querySelector('#view-rhythm').classList.contains('active');
                  navToday.click();
                  document.querySelector('#btn-open-settings').click();
                  document.querySelector('[data-settings-tab="schedule"]').click();
                  const scheduleRows = document.querySelectorAll('.schedule-day-row').length;
                  document.querySelector('#btn-settings-close').click();
                  if (themePopBtn) themePopBtn.click();
                  const popOpen = document.querySelectorAll('#theme-popover .theme-preset-card').length;
                  document.querySelector('#theme-popover [data-theme-opt="warm-paper"]')?.click();
                  const switchedLight = document.documentElement.dataset.theme === 'warm-paper';
                  document.querySelector('#theme-popover [data-theme-opt="nordic-forest"]')?.click();
                  const switchedForest = document.documentElement.dataset.theme === 'nordic-forest';
                  document.querySelector('#theme-popover [data-theme-opt="warm-obsidian"]')?.click();
                  const glassToggle = document.querySelector('#popover-liquid-glass');
                  if (glassToggle && !glassToggle.checked) glassToggle.click();
                  const glassOn = document.documentElement.dataset.glass === 'liquid';
                  if (glassToggle && glassToggle.checked) glassToggle.click();
                  try { document.querySelector('#theme-popover')?.hidePopover?.(); } catch (_e) {}
                  navRoadmap.click();
                  document.querySelector('#roadmap-view-toggle [data-roadmap-mode="map"]')?.click();
                  const mapStages = document.querySelectorAll('#roadmap-visual-map .map-stage').length;
                  document.querySelector('#roadmap-view-toggle [data-roadmap-mode="list"]')?.click();
                  return { stagesBefore, stages, roadmapActive, rhythmActive, scheduleRows, popOpen, switchedLight, switchedForest, glassOn, mapStages };
                })()
                """
            )
            ok = bool(
                check
                and check.get("stagesBefore") == 0
                and check.get("stages", 0) >= 8
                and check.get("roadmapActive")
                and check.get("rhythmActive")
                and check.get("scheduleRows") == 7
                and check.get("popOpen") == 6
                and check.get("switchedLight")
                and check.get("switchedForest")
                and check.get("glassOn")
                and check.get("mapStages", 0) >= 8
            )
            api.finish_smoke_test(ok, str(check))
        except Exception as exc:
            api.finish_smoke_test(False, str(exc))

    def _watchdog() -> None:
        time.sleep(22.0)
        if not api._smoke_result[0]:
            try:
                window.destroy()
            except Exception:
                pass

    start_kwargs: dict[str, object] = {
        "http_server": True,
        "private_mode": True,
    }
    if sys.platform == "win32":
        start_kwargs["gui"] = "edgechromium"
    if icon_path.exists() and sys.platform != "darwin":
        start_kwargs["icon"] = str(icon_path)

    if args.smoke_test:
        start_kwargs["func"] = _run_smoke_check
        threading.Thread(target=_watchdog, daemon=True).start()

    try:
        webview.start(**start_kwargs)  # type: ignore[arg-type]
    finally:
        db.close()

    if args.smoke_test:
        passed, details = api._smoke_result
        print(f"SMOKE_TEST passed={passed} details={details}")
        return 0 if passed else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
