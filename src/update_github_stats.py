#!/usr/bin/env python3
"""Fetch live GitHub contribution stats (GraphQL) and render assets/github-proof.svg.

Zero third-party dependencies (Python stdlib only). Safe for GitHub Actions with GITHUB_TOKEN.

Usage:
  python src/update_github_stats.py --user rehmanoncloud9       # fetch live via GraphQL
  python src/update_github_stats.py --offline                   # regenerate from data/github-activity.json
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "github-activity.json"
SVG_PATH = ROOT / "assets" / "github-proof.svg"
README_PATH = ROOT / "README.md"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_github_stats(username: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "rehmanoncloud9-readme-updater",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {detail}") from exc

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")

    user = (body.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {username}")

    public_repos = int(user["repositories"]["totalCount"])
    cal = user["contributionsCollection"]["contributionCalendar"]
    all_days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    if not all_days:
        raise ValueError("Contribution calendar returned no days")

    counts = [int(d["contributionCount"]) for d in all_days]
    dates = [str(d["date"]) for d in all_days]

    cur = best = 0
    for c in counts:
        if c > 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0

    peak_count = max(counts)
    peak_idx = counts.index(peak_count)
    peak_dt = datetime.date.fromisoformat(dates[peak_idx])

    return {
        "username": username,
        "startDate": dates[0],
        "endDate": dates[-1],
        "totalContributions": int(cal["totalContributions"]),
        "publicRepos": public_repos,
        "longestStreakDays": best,
        "peakDayCount": peak_count,
        "peakDayDate": peak_dt.strftime("%b %d, %Y").replace(" 0", " "),
        "days": counts,
    }


def validate(data: dict) -> dict:
    days = data.get("days") or []
    if not days:
        raise ValueError("github-activity.json has empty 'days'")
    # GitHub's contributionCalendar.totalContributions can slightly exceed sum(contributionDays)
    # (e.g. boundary/restricted contributions rolled into the total).
    if int(data["totalContributions"]) < sum(days):
        raise ValueError(
            f"totalContributions ({data['totalContributions']}) < days sum ({sum(days)})"
        )
    if max(days) != int(data["peakDayCount"]):
        raise ValueError(f"days max ({max(days)}) != peakDayCount ({data['peakDayCount']})")
    return data


def fmt_month_year(iso_date: str) -> str:
    return datetime.date.fromisoformat(iso_date).strftime("%b %Y").upper()


def build_svg(data: dict) -> str:
    W, H = 1200, 352
    INK = "#14110f"
    PAPER = "#f4efe6"
    MUTED = "#b6aea2"
    ACCENT = "#ff4a1c"
    ACCENT_TXT = "#ff6a3d"
    LINE = "rgba(244,239,230,0.14)"

    days: list[int] = data["days"]
    total = int(data["totalContributions"])
    repos = int(data["publicRepos"])
    streak = int(data["longestStreakDays"])
    peak = int(data["peakDayCount"])
    peak_date = str(data["peakDayDate"]).upper()
    username = str(data["username"]).upper()
    start_lbl = fmt_month_year(data["startDate"])
    end_lbl = fmt_month_year(data["endDate"])

    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    week_sums = [sum(w) for w in weeks]
    max_week = max(week_sums)
    if max_week <= 0:
        raise ValueError("All weeks have zero contributions")

    peak_week_idx = max(range(len(weeks)), key=lambda i: max(weeks[i]))
    peak_week_sum = week_sums[peak_week_idx]
    last_week_len = len(weeks[-1])

    # Chart bounds (exact linear Y scale)
    cx0, cx1 = 84, 1160
    cy_top, cy_bot = 152, 294
    ch = cy_bot - cy_top
    n_wks = len(weeks)
    gap = 4.0
    bw = (cx1 - cx0 - gap * (n_wks - 1)) / n_wks

    bars: list[str] = []
    for wi, w_sum in enumerate(week_sums):
        x = cx0 + wi * (bw + gap)
        is_peak = wi == peak_week_idx
        is_partial = wi == n_wks - 1 and last_week_len < 7
        if w_sum == 0:
            bars.append(
                f'<rect x="{x:.2f}" y="{cy_bot - 2}" width="{bw:.2f}" height="2" fill="rgba(244,239,230,0.13)"/>'
            )
            continue
        bh = max(3.0, w_sum / max_week * ch)
        y = cy_bot - bh
        if is_peak:
            bars.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="1" fill="{ACCENT}"/>')
        elif is_partial:
            bars.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="1" '
                f'fill="rgba(244,239,230,0.34)" stroke="rgba(244,239,230,0.75)" stroke-width="1" stroke-dasharray="3 2"/>'
            )
        else:
            bars.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="1" fill="{PAPER}"/>')

    partial_note = f" · W{n_wks}={last_week_len}D" if last_week_len < 7 else ""
    aria = html.escape(
        f"GitHub activity as of {end_lbl}: {total:,} contributions, {repos} public repos, "
        f"{streak}-day longest streak, linear {n_wks}-week chart (W{n_wks}={last_week_len}d), "
        f"peak week {peak_week_sum}, peak day {peak} on {peak_date}."
    )

    disp = "Impact,'Arial Narrow','Roboto Condensed','Helvetica Neue',Arial,sans-serif"
    mono = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

    stats = [
        (790, f"{total:,}", "CONTRIBUTIONS", PAPER),
        (910, f"{repos}", "PUBLIC REPOS", PAPER),
        (1038, f"{streak}D", "LONGEST STREAK", PAPER),
        (1160, f"{peak}", "PEAK DAY", ACCENT),
    ]
    stats_svg = "".join(
        f'<text x="{x}" y="86" text-anchor="end" font-family="{disp}" font-size="48" font-weight="700" '
        f'fill="{col}" letter-spacing="-0.5">{val}</text>'
        f'<text x="{x}" y="108" text-anchor="end" font-family="{mono}" font-size="11" fill="{MUTED}" '
        f'letter-spacing="1.2">{lbl}</text>'
        for x, val, lbl, col in stats
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'role="img" aria-label="{aria}"><title>{aria}</title>'
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" fill="{INK}" stroke="{LINE}"/>'
        f'<text x="40" y="48" font-family="{mono}" font-size="12" font-weight="700" fill="{ACCENT_TXT}" letter-spacing="1.3">'
        f'07 / PROOF · @{html.escape(username)} · AS OF {end_lbl}</text>'
        f'<text x="40" y="106" font-family="{disp}" font-size="56" font-weight="700" fill="{PAPER}" letter-spacing="-0.8">'
        f'GITHUB ACTIVITY</text>'
        f'{stats_svg}'
        f'<line x1="40" y1="128" x2="1160" y2="128" stroke="{LINE}"/>'
        f'<text x="72" y="{cy_top + 9}" text-anchor="end" font-family="{mono}" font-size="10.5" fill="{MUTED}">{max_week}</text>'
        f'<text x="72" y="{(cy_top + cy_bot) / 2 + 4:.0f}" text-anchor="end" font-family="{mono}" font-size="10.5" fill="{MUTED}">{max_week // 2}</text>'
        f'<text x="72" y="{cy_bot}" text-anchor="end" font-family="{mono}" font-size="10.5" fill="{MUTED}">0</text>'
        f'<g>{"".join(bars)}</g>'
        f'<line x1="40" y1="306" x2="1160" y2="306" stroke="{LINE}"/>'
        f'<text x="40" y="330" font-family="{mono}" font-size="11" fill="{MUTED}" letter-spacing="1">{start_lbl}</text>'
        f'<text x="345" y="330" text-anchor="middle" font-family="{mono}" font-size="11" fill="{MUTED}" letter-spacing="1">'
        f'LINEAR WEEKLY SUM ({n_wks} WKS{partial_note})</text>'
        f'<rect x="572" y="321" width="8" height="8" fill="{ACCENT}"/>'
        f'<text x="588" y="330" font-family="{mono}" font-size="11" fill="{MUTED}" letter-spacing="1">'
        f'PEAK WK: {peak_week_sum} · PEAK DAY: {peak} ({html.escape(peak_date)})</text>'
        f'<text x="1160" y="330" text-anchor="end" font-family="{mono}" font-size="11" fill="{MUTED}" letter-spacing="1">{end_lbl}</text>'
        f'</svg>\n'
    )


def update_readme_markers(data: dict) -> bool:
    if not README_PATH.exists():
        return False
    text = README_PATH.read_text(encoding="utf-8")
    end_lbl = datetime.date.fromisoformat(data["endDate"]).strftime("%b %Y")
    weeks = [data["days"][i:i + 7] for i in range(0, len(data["days"]), 7)]
    peak_week_sum = max(sum(w) for w in weeks if max(w) == max(data["days"]))
    alt = (
        f"07 GitHub activity as of {end_lbl}: {int(data['totalContributions']):,} contributions, "
        f"{int(data['publicRepos'])} public repos, {int(data['longestStreakDays'])}-day longest streak, "
        f"linear {len(weeks)}-week chart, peak week {peak_week_sum}, peak day {int(data['peakDayCount'])} on {data['peakDayDate']}."
    )
    block = (
        f'<!-- GH-STATS:START -->\n'
        f'<a href="https://github.com/{data["username"]}">'
        f'<img src="assets/github-proof.svg" alt="{html.escape(alt)}" width="100%" /></a>\n'
        f'<!-- GH-STATS:END -->'
    )
    new_text, count = re.subn(
        r"<!-- GH-STATS:START -->.*?<!-- GH-STATS:END -->",
        block,
        text,
        flags=re.DOTALL,
    )
    if count == 0:
        return False
    # Keep "Updated:" month stamp fresh too if marker exists
    new_text = re.sub(
        r"<!-- UPDATED:START -->.*?<!-- UPDATED:END -->",
        f"<!-- UPDATED:START -->{end_lbl}<!-- UPDATED:END -->",
        new_text,
        flags=re.DOTALL,
    )
    if new_text != text:
        README_PATH.write_text(new_text, encoding="utf-8")
        return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Update GitHub stats JSON, SVG, and README markers.")
    parser.add_argument("--user", default="rehmanoncloud9", help="GitHub username")
    parser.add_argument("--offline", action="store_true", help="Regenerate SVG from local data/github-activity.json")
    args = parser.parse_args()

    if args.offline:
        data = validate(json.loads(DATA_PATH.read_text(encoding="utf-8")))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            raise SystemExit("Set GITHUB_TOKEN or GH_TOKEN, or pass --offline")
        data = validate(fetch_github_stats(args.user, token))
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        DATA_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    svg = build_svg(data)
    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(svg, encoding="utf-8")
    readme_changed = update_readme_markers(data)
    print(
        f"wrote {SVG_PATH.name} ({SVG_PATH.stat().st_size / 1024:.1f} KB), "
        f"total={data['totalContributions']:,}, repos={data['publicRepos']}, "
        f"streak={data['longestStreakDays']}d, readme_updated={readme_changed}"
    )


if __name__ == "__main__":
    main()
