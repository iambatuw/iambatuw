#!/usr/bin/env python3
"""Generate dark & light animated sky-blue contribution heatmap SVGs."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
SNAPSHOT_PATH = ROOT / "data" / "snapshot.json"
OUT_DARK = ROOT / "assets" / "dark"
OUT_LIGHT = ROOT / "assets" / "light"

FONT_MONO = "'JetBrains Mono','Fira Code','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"
FONT_SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def fetch_contributions(username: str) -> list[dict[str, Any]] | None:
    try:
        r = requests.get(
            f"https://github.com/users/{username}/contributions",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        if r.status_code != 200:
            return None
        page = r.text
        tooltips = dict(re.findall(r'for="([^"]+)"[^>]*>\s*([^<]+?)\s*</tool-tip>', page))
        cells = re.findall(r'<td[^>]*data-date="([^"]+)"[^>]*id="([^"]+)"[^>]*data-level="(\d+)"', page)
        if not cells:
            cells = [
                (d, i, l)
                for i, d, l in re.findall(
                    r'<td[^>]*id="([^"]+)"[^>]*data-date="([^"]+)"[^>]*data-level="(\d+)"',
                    page,
                )
            ]
        if not cells:
            return None
        days = []
        for d, i, l in cells:
            tip = tooltips.get(i, "")
            m = re.match(r"(\d+)\s+contribution", tip)
            cnt = int(m.group(1)) if m else 0
            days.append({"date": d, "level": int(l), "count": cnt})
        days.sort(key=lambda x: x["date"])
        return days
    except Exception:
        return None


def compute_streaks(days: list[dict[str, Any]]) -> tuple[int, str, int, str, set[str]]:
    if not days:
        return 0, "-", 0, "-", set()

    def fmt_range(a: str, b: str) -> str:
        da = dt.date.fromisoformat(a)
        db = dt.date.fromisoformat(b)
        if da == db:
            return da.strftime("%b %d")
        if da.month == db.month and da.year == db.year:
            return f"{da.strftime('%b %d')} - {db.day}"
        return f"{da.strftime('%b %d')} - {db.strftime('%b %d')}"

    best_run: list[str] = []
    cur_run: list[str] = []
    for d in days:
        if d["count"] > 0:
            cur_run.append(d["date"])
            if len(cur_run) > len(best_run):
                best_run = list(cur_run)
        else:
            cur_run = []

    idx = len(days) - 1
    if days[idx]["count"] == 0 and idx > 0 and days[idx - 1]["count"] > 0:
        idx -= 1
    end_d = days[idx]["date"]
    start_d = end_d
    cur_streak = 0
    while idx >= 0 and days[idx]["count"] > 0:
        start_d = days[idx]["date"]
        cur_streak += 1
        idx -= 1

    longest = len(best_run)
    long_range = fmt_range(best_run[0], best_run[-1]) if best_run else "-"
    cur_range = fmt_range(start_d, end_d) if cur_streak > 0 else "no active streak"
    return cur_streak, cur_range, longest, long_range, set(best_run)


def build_streak(days: list[dict[str, Any]], total: int, theme: dict[str, Any]) -> str:
    W, H = 900, 218
    cur_streak, cur_range, longest, long_range, long_dates = compute_streaks(days)

    css_lines = [
        ".sq { animation: streakSq 14.0s ease-in-out infinite both; }",
        "@keyframes streakSq {",
        "  0% { opacity: 0.25; }",
        "  10% { opacity: 1; }",
        "  88% { opacity: 1; }",
        "  95% { opacity: 0.35; }",
        "  100% { opacity: 0.25; }",
        "}",
    ]
    for i in range(24):
        css_lines.append(f".d{i} {{ animation-delay: {i * 0.07:.2f}s; }}")
    css_lines.append(f".mono {{ font-family: {FONT_MONO}; }}")
    css_lines.append(f".sans {{ font-family: {FONT_SANS}; }}")
    css = "\n".join(css_lines)

    parts = [
        f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="10" fill="{theme["bg"]}" stroke="{theme["card_border"]}"/>',
        f'<rect x="24" y="20" width="10" height="10" rx="2" fill="{theme["accent"]}"/>',
        f'<text x="42" y="29" class="mono" font-size="14" font-weight="700" fill="{theme["accent_bright"]}">contributions</text>',
        f'<text x="876" y="29" text-anchor="end" class="mono" font-size="11.5" fill="{theme["muted"]}">{total:,} contributions in the last year</text>',
    ]

    if days:
        first_d = dt.date.fromisoformat(days[0]["date"])
        first_dow = (first_d.weekday() + 1) % 7
        gx0, gy0 = 56, 68
        pitch, sq = 11.4, 9.4

        for row_idx, lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
            parts.append(
                f'<text x="24" y="{gy0 + row_idx * pitch + 8:.1f}" class="mono" font-size="10.5" fill="{theme["muted"]}">{lbl}</text>'
            )

        last_month = -1
        for d in days:
            cur_d = dt.date.fromisoformat(d["date"])
            offset = (cur_d - first_d).days + first_dow
            col = offset // 7
            row = offset % 7
            if col >= 54:
                continue
            if row == 0 and cur_d.month != last_month:
                last_month = cur_d.month
                if col <= 51:
                    parts.append(
                        f'<text x="{gx0 + col * pitch:.1f}" y="58" class="mono" font-size="10.5" fill="{theme["muted"]}">{MONTH_NAMES[cur_d.month - 1]}</text>'
                    )

            lvl = min(4, max(0, int(d["level"])))
            fill = theme["levels"][lvl]
            px = gx0 + col * pitch
            py = gy0 + row * pitch
            d_cls = f"d{min(23, col // 3)}"
            if d["date"] in long_dates and lvl > 0:
                parts.append(
                    f'<rect x="{px:.1f}" y="{py:.1f}" width="{sq}" height="{sq}" rx="2" '
                    f'fill="{fill}" stroke="{theme["text"]}" stroke-width="1.1" class="sq {d_cls}"/>'
                )
            else:
                parts.append(
                    f'<rect x="{px:.1f}" y="{py:.1f}" width="{sq}" height="{sq}" rx="2" '
                    f'fill="{fill}" class="sq {d_cls}"/>'
                )

    lx, ly = 528, 172
    parts.append(f'<text x="{lx - 8}" y="{ly + 8}" text-anchor="end" class="mono" font-size="10" fill="{theme["muted"]}">Less</text>')
    for i, lcol in enumerate(theme["levels"]):
        parts.append(f'<rect x="{lx + i * 13}" y="{ly}" width="9.5" height="9.5" rx="2" fill="{lcol}"/>')
    parts.append(f'<text x="{lx + 5 * 13 + 4}" y="{ly + 8}" class="mono" font-size="10" fill="{theme["muted"]}">More</text>')

    sx = 702
    parts.append(f'<line x1="680" y1="48" x2="680" y2="{H - 22}" stroke="{theme["card_border"]}"/>')
    parts.append(f'<text x="{sx}" y="78" class="mono" font-size="26" font-weight="800" fill="{theme["accent_bright"]}">{total:,}</text>')
    parts.append(f'<text x="{sx}" y="96" class="sans" font-size="11.5" fill="{theme["muted"]}">contributions this year</text>')

    parts.append(f'<text x="{sx}" y="130" class="mono" font-size="19" font-weight="700" fill="{theme["text"]}">{cur_streak} days</text>')
    parts.append(f'<text x="{sx}" y="147" class="sans" font-size="11" fill="{theme["muted"]}">current streak · {esc(cur_range)}</text>')

    parts.append(f'<text x="{sx}" y="180" class="mono" font-size="19" font-weight="700" fill="{theme["accent"]}">{longest} days</text>')
    parts.append(f'<text x="{sx}" y="197" class="sans" font-size="11" fill="{theme["muted"]}">longest streak · {esc(long_range)}</text>')

    body = "\n".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" fill="none">\n'
        f"<style>\n{css}\n</style>\n"
        f"{body}\n"
        f"</svg>\n"
    )


def main() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")) if SNAPSHOT_PATH.exists() else {}

    days = fetch_contributions(cfg["username"])
    if days:
        snap["days"] = days
        snap["total_contributions"] = sum(d["count"] for d in days)
    else:
        days = snap.get("days", [])

    total = snap.get("total_contributions", sum(d["count"] for d in days))
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps({"username": cfg["username"], "total_contributions": total, "days": days}, indent=2), encoding="utf-8")

    for mode, out_dir in [("dark", OUT_DARK), ("light", OUT_LIGHT)]:
        out_dir.mkdir(parents=True, exist_ok=True)
        svg = build_streak(days, total, cfg["theme"][mode])
        (out_dir / "streak.svg").write_text(svg, encoding="utf-8")

    print(f"Generated dark & light streak.svg for @{cfg['username']} | total={total}")


if __name__ == "__main__":
    main()
