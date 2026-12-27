"""Render the profile README's stats SVGs from GitHub's GraphQL API.

Standard library only. Writes stats.svg, languages.svg and snake.svg.

    GITHUB_TOKEN=... python scripts/profile_stats.py --login Caleb-Aheto

GITHUB_TOKEN reads public repositories only. If PROFILE_STATS_TOKEN is set it is
used instead, and private repositories count towards the language totals.
Repository names are never written to the output. See SETUP.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from html import escape
from pathlib import Path

API = "https://api.github.com/graphql"

CANVAS, BORDER, TRACK = "#0d1117", "#30363d", "#161b22"
INK, MUTED, ACCENT = "#e6edf3", "#8b949e", "#38bdf8"
FONT = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

# Markup and stylesheets swamp byte counts without saying much about the work.
EXCLUDED_LANGUAGES = {"HTML", "CSS", "SCSS", "Less"}
MAX_LANGUAGES = 5  # rows on the card, including "other"
MIN_SHARE = 0.01  # anything smaller is folded into "other"

LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}
LEVEL_COLORS = [TRACK, "#0c4a6e", "#0369a1", "#0ea5e9", "#7dd3fc"]

ACTIVITY_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""

LANGUAGES_QUERY = """
query($login: String!, $privacy: RepositoryPrivacy, $cursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER,
                 isFork: false, privacy: $privacy) {
      pageInfo { hasNextPage endCursor }
      nodes { languages(first: 50) { edges { size node { name } } } }
    }
  }
}
"""


# --- data ------------------------------------------------------------------


def graphql(token: str, query: str, **variables) -> dict:
    request = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f"GitHub API returned HTTP {error.code}. Is the token valid and unexpired?")
    except urllib.error.URLError as error:
        sys.exit(f"Could not reach the GitHub API: {error.reason}")
    if body.get("errors"):
        sys.exit("GraphQL error: " + "; ".join(e["message"] for e in body["errors"]))
    if not body["data"]["user"]:
        sys.exit("No such GitHub user.")
    return body["data"]["user"]


def fetch_languages(token: str, login: str, include_private: bool) -> Counter:
    sizes: Counter = Counter()
    cursor = None
    while True:
        page = graphql(
            token,
            LANGUAGES_QUERY,
            login=login,
            privacy=None if include_private else "PUBLIC",
            cursor=cursor,
        )["repositories"]
        for repo in page["nodes"]:
            for edge in repo["languages"]["edges"]:
                sizes[edge["node"]["name"]] += edge["size"]
        if not page["pageInfo"]["hasNextPage"]:
            return sizes
        cursor = page["pageInfo"]["endCursor"]


def language_shares(sizes: Counter) -> list[tuple[str, float]]:
    kept = {name: size for name, size in sizes.items() if name not in EXCLUDED_LANGUAGES}
    total = sum(kept.values())
    if not total:
        return []
    ranked = sorted(((n, s / total) for n, s in kept.items()), key=lambda row: -row[1])
    shown = [row for row in ranked if row[1] >= MIN_SHARE]
    if len(shown) < len(ranked) or len(shown) > MAX_LANGUAGES:
        shown = shown[: MAX_LANGUAGES - 1]
        shown.append(("other", 1 - sum(share for _, share in shown)))
    return shown


# --- rendering -------------------------------------------------------------


def svg(width: int, height: int, label: str, body: str, style: str = "") -> str:
    label = escape(label)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{label}">\n'
        f"<title>{label}</title>\n"
        f"<style>text{{font-family:{FONT};fill:{MUTED};font-size:11px}}"
        f".h{{fill:{INK};font-size:13px;font-weight:600}}{style}</style>\n"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="{CANVAS}" stroke="{BORDER}"/>\n'
        f"{body}\n</svg>\n"
    )


def render_stats(activity: dict) -> str:
    calendar = activity["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    total = calendar["totalContributions"]
    # x positions leave room for each label at 11px monospace.
    tiles = [
        (20, "commits", activity["totalCommitContributions"]),
        (108, "pull requests", activity["totalPullRequestContributions"]),
        (222, "issues", activity["totalIssueContributions"]),
        (300, "active days", sum(day["contributionCount"] > 0 for day in days)),
    ]
    body = [
        '<text class="h" x="20" y="31">overview</text>',
        '<text x="388" y="31" text-anchor="end">last 12 months</text>',
        f'<text class="n" x="20" y="88">{total:,}</text>',
        '<text x="20" y="108">contributions</text>',
        f'<path d="M20 125.5H388" stroke="{BORDER}"/>',
    ]
    for x, name, value in tiles:
        body.append(f'<text class="v" x="{x}" y="152">{value:,}</text>')
        body.append(f'<text x="{x}" y="170">{name}</text>')
    style = (
        f".n{{fill:{ACCENT};font-size:48px;font-weight:700}}"
        f".v{{fill:{INK};font-size:18px;font-weight:600}}"
    )
    label = f"{total:,} contributions in the last 12 months: " + ", ".join(
        f"{value:,} {name}" for _, name, value in tiles
    )
    return svg(408, 190, label, "\n".join(body), style)


def render_languages(shares: list[tuple[str, float]]) -> str:
    body = [
        '<text class="h" x="20" y="31">languages</text>',
        '<text x="388" y="31" text-anchor="end">by bytes, excl. html/css</text>',
    ]
    if not shares:
        body.append('<text x="204" y="108" text-anchor="middle">no language data yet</text>')
    left, full = 146, 186
    pitch = min(36, 130 / max(len(shares), 1))
    top = 112 - pitch * (len(shares) - 1) / 2
    for index, (name, share) in enumerate(shares):
        y = top + index * pitch
        width = max(full * share, 3)
        radius = min(4, width / 2)
        shown = name if len(name) <= 17 else name[:16] + "…"
        body += [
            f'<text class="l" x="20" y="{y + 4:.1f}">{escape(shown.lower())}</text>',
            f'<rect x="{left}" y="{y - 4:.1f}" width="{full}" height="8" rx="4" fill="{TRACK}"/>',
            f'<path d="M{left} {y - 4:.1f}h{width - radius:.1f}a{radius:.1f} 4 0 0 1 0 8'
            f'h-{width - radius:.1f}z" fill="{ACCENT}"/>',
            f'<text class="l" x="388" y="{y + 4:.1f}" text-anchor="end">{share:.1%}</text>',
        ]
    label = "Top languages by bytes, excluding HTML and CSS: " + ", ".join(
        f"{name} {share:.1%}" for name, share in shares
    )
    return svg(408, 190, label, "\n".join(body), f".l{{fill:{INK};font-size:12px}}")


def snake_route(columns: int) -> list[tuple[int, int]]:
    """Corners of a closed loop: down and up each week, then home around the edge."""
    route = []
    for column in range(columns):
        rows = (0, 6) if column % 2 == 0 else (6, 0)
        route += [(column, row) for row in rows]
    if route[-1][1] == 0:  # finished at the top, so leave by the right-hand side
        route.append((columns, 0))
    route += [(route[-1][0], 7), (-1, 7), (-1, 0), (0, 0)]
    return route


def render_snake(calendar: dict) -> str:
    weeks = calendar["weeks"]
    size, pitch, seconds_per_step = 12, 15, 0.1
    left = (860 - (len(weeks) * pitch - (pitch - size))) / 2
    top = 64

    def position(column: int, row: int) -> tuple[float, float]:
        return left + column * pitch, top + row * pitch

    route = snake_route(len(weeks))
    distances = [0]
    for (c1, r1), (c2, r2) in zip(route, route[1:]):
        distances.append(distances[-1] + abs(c2 - c1) + abs(r2 - r1))
    steps = distances[-1]
    duration = steps * seconds_per_step

    frames = "".join(
        "{:.3f}%{{transform:translate({:g}px,{:g}px)}}".format(100 * d / steps, *position(*corner))
        for corner, d in zip(route, distances)
    )

    body = [
        '<text class="h" x="33" y="31">contributions</text>',
        '<text x="715" y="31" text-anchor="end">less</text>',
        '<text x="827" y="31" text-anchor="end">more</text>',
    ]
    for level, color in enumerate(LEVEL_COLORS):
        x = 722 + level * pitch
        body.append(f'<rect x="{x}" y="21" width="{size}" height="{size}" rx="2.5" fill="{color}"/>')

    months = [week["contributionDays"][0]["date"][5:7] for week in weeks]
    for column, week in enumerate(weeks):
        # Label a month where it starts, unless it is too short a sliver to fit the text.
        starts = column == 0 or months[column] != months[column - 1]
        if starts and months[column : column + 3] == [months[column]] * 3:
            month = "jan feb mar apr may jun jul aug sep oct nov dec".split()[int(months[column]) - 1]
            body.append(f'<text x="{position(column, 0)[0]:g}" y="55">{month}</text>')
        for day in week["contributionDays"]:
            row, level = day["weekday"], LEVELS[day["contributionLevel"]]
            x, y = position(column, row)
            eaten = ""
            if level:
                step = column * 7 + (row if column % 2 == 0 else 6 - row)
                eaten = f' style="animation-delay:{step * seconds_per_step:.1f}s"'
            body.append(
                f'<rect class="l{level}" x="{x:g}" y="{y:g}" width="{size}" height="{size}" '
                f'rx="2.5"{eaten}/>'
            )

    # Tail first, so the head is painted on top.
    for segment in range(4, -1, -1):
        inset = segment * 0.75
        side = size - 2 * inset
        delay = segment * seconds_per_step - duration if segment else 0
        body.append(
            f'<rect class="s" x="{inset:g}" y="{inset:g}" width="{side:g}" height="{side:g}" '
            f'rx="3.5" opacity="{1 - segment * 0.12:.2f}" style="animation-delay:{delay:.1f}s"/>'
        )

    style = (
        "".join(f".l{i}{{--c:{color};fill:{color}}}" for i, color in enumerate(LEVEL_COLORS))
        + f".l1,.l2,.l3,.l4{{animation:eat {duration:.1f}s linear infinite}}"
        + f".s{{fill:#f0f9ff;animation:move {duration:.1f}s linear infinite}}"
        + f"@keyframes eat{{0%,12%{{fill:{TRACK}}}16%,100%{{fill:var(--c)}}}}"
        + f"@keyframes move{{{frames}}}"
        + "@media (prefers-reduced-motion:reduce){.l1,.l2,.l3,.l4{animation:none}.s{display:none}}"
    )
    label = f"Contribution grid: {calendar['totalContributions']:,} contributions in the last 12 months"
    return svg(860, 196, label, "\n".join(body), style)


# --- entry point -----------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--login", required=True)
    parser.add_argument("--out", type=Path, default=Path("assets/generated"))
    args = parser.parse_args()

    private_token = os.environ.get("PROFILE_STATS_TOKEN")
    token = private_token or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN (or PROFILE_STATS_TOKEN).")

    activity = graphql(token, ACTIVITY_QUERY, login=args.login)["contributionsCollection"]
    languages = fetch_languages(token, args.login, include_private=bool(private_token))

    images = {
        "stats.svg": render_stats(activity),
        "languages.svg": render_languages(language_shares(languages)),
        "snake.svg": render_snake(activity["contributionCalendar"]),
    }
    # Parse everything before writing anything, so a bad run keeps the old images.
    for image in images.values():
        ET.fromstring(image)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, image in images.items():
        (args.out / name).write_text(image, encoding="utf-8", newline="\n")
        print(f"wrote {args.out / name} ({len(image):,} bytes)")


if __name__ == "__main__":
    main()
