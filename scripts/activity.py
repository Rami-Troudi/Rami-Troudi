"""Redraws the Activity section from GitHub's own numbers.

Needs only Python 3.9+ and a token in GITHUB_TOKEN. Run with --offline to
redraw from data/activity.json without calling GitHub.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "activity.json"
README = ROOT / "README.md"
LOGIN = "Rami-Troudi"

# Update by hand after a competition.
PODIUMS, WINS = 8, 3

# Nicer names for the "Last commit" line.
NAMES = {
    "Netvision": "NetVision",
    "Computer-Vision-NRW": "Candela",
    "Youtube-Video-Downloader": "YouTube Downloader",
    "Hackathon-TBS": "Sanad",
    "ieee-insat-sb-logistics": "Logistics platform",
    "cinecopilot": "Agora",
    "Electrique-Eurobot-IEEE-INSAT-2026": "Eurobot 2026",
    "EURO_ROS2_GAZEBO_SIM": "Eurobot simulation",
}

THEMES = {
    "dark": dict(ln="#f0f6fc", mu="#9198a1", ft="#30363d", low="#5b8cff", high="#2fd3bf"),
    "light": dict(ln="#1f2328", mu="#59636e", ft="#d1d9e0", low="#2f5fe0", high="#0b8f86"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
    contributionsCollection {
      totalRepositoriesWithContributedCommits
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { name url isPrivate owner { login } }
        contributions(first: 1, orderBy: {field: OCCURRED_AT, direction: DESC}) {
          nodes { occurredAt }
        }
      }
    }
  }
}
"""


def fetch(token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": LOGIN},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise SystemExit(f"GitHub returned an error: {reply['errors']}")
    return parse(reply["data"]["user"])


def parse(user):
    contributions = user["contributionsCollection"]
    calendar = contributions["contributionCalendar"]
    commits = [
        (node["occurredAt"], entry["repository"])
        for entry in contributions["commitContributionsByRepository"]
        for node in entry["contributions"]["nodes"]
        # Skip private work, this profile repository and the old site, which only redirects.
        if not entry["repository"]["isPrivate"]
        and entry["repository"]["name"] not in (LOGIN, f"{LOGIN}.github.io")
    ]
    last = None
    if commits:
        when, repo = max(commits, key=lambda item: item[0])
        last = {"date": when[:10], "name": repo["name"], "url": repo["url"]}
    return {
        "days": [
            [day["date"], day["contributionCount"]]
            for week in calendar["weeks"]
            for day in week["contributionDays"]
        ],
        "public_repos": user["repositories"]["totalCount"],
        "contributed_to": contributions["totalRepositoriesWithContributedCommits"],
        "last_commit": last,
    }


def total(data):
    return sum(count for _, count in data["days"])


def check(new, old):
    """Refuse numbers that look wrong, so a bad reply never reaches the page."""
    if len(new["days"]) < 360:
        raise SystemExit(f"Only {len(new['days'])} days received, nothing changed.")
    if old and total(new) < total(old) / 2:
        raise SystemExit(
            f"Total fell from {total(old)} to {total(new)}, nothing changed. "
            "Check that private contributions are shown on your profile, "
            "or delete data/activity.json to accept the new total."
        )


def mix(low, high, share):
    parts = [
        round(int(low[i : i + 2], 16) * (1 - share) + int(high[i : i + 2], 16) * share)
        for i in (1, 3, 5)
    ]
    return "#%02x%02x%02x" % tuple(parts)


def shade(color, amount):
    return mix(color, "#000000", amount)


def svg(box, body, label, style=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" role="img" '
        f'aria-label="{label}" font-family="{FONT}">{style}{body}</svg>\n'
    )


def level(count, top):
    return math.sqrt(count / top) if top else 0


def skyline(days, theme):
    top = max(count for _, count in days)
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7  # weeks start on Sunday
    unit, size = 9.6, 0.84

    def at(x, y, z):
        return f"{80 + x * unit * 1.62 + y * unit * 1.1:.1f} {250 - x * unit * .36 + y * unit * .62 - z:.1f}"

    def face(points, color, extra=""):
        return f'<path d="M{"L".join(points)}Z" fill="{color}"{extra}/>'

    cells = [((i + offset) // 7, (i + offset) % 7, count) for i, (_, count) in enumerate(days)]
    body = ""
    for x, y, count in sorted(cells, key=lambda cell: (-cell[0], cell[1])):
        corners = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
        if not count:
            body += face([at(*c, 0) for c in corners], theme["ft"], ' fill-opacity=".7"')
            continue
        height = 6 + 150 * level(count, top)
        color = mix(theme["low"], theme["high"], min(1, level(count, top) * 1.25))
        a, _, c, d = corners
        body += (
            '<g class="t">'
            + face([at(*d, 0), at(*c, 0), at(*c, height), at(*d, height)], shade(color, 0.28))
            + face([at(*a, 0), at(*d, 0), at(*d, height), at(*a, height)], shade(color, 0.48))
            + face([at(*p, height) for p in corners], color)
            + "</g>"
        )
    style = (
        "<style>@keyframes g{from{transform:scaleY(0)}}"
        ".t{transform-box:fill-box;transform-origin:bottom;animation:g 1.4s cubic-bezier(.2,.8,.2,1) both}"
        "@media (prefers-reduced-motion:reduce){.t{animation:none}}</style>"
    )
    label = f"{sum(c for _, c in days):,} contributions over a year, as a skyline"
    return svg("60 -62 940 362", body, label, style)


def ring(days, theme):
    top = max(count for _, count in days)
    amount = sum(count for _, count in days)
    body = ""
    for i, (date, count) in enumerate(days):
        angle = i / len(days) * 2 * math.pi - math.pi / 2
        cos, sin = math.cos(angle), math.sin(angle)
        start, length = 112, 9 + 78 * level(count, top) if count else 5
        color = mix(theme["low"], theme["high"], min(1, level(count, top) * 1.25)) if count else theme["ft"]
        end = start + length
        body += (
            f'<path d="M{210 + start * cos:.1f} {210 + start * sin:.1f}L{210 + end * cos:.1f} {210 + end * sin:.1f}" '
            f'stroke="{color}" stroke-width="{2.6 if count else 1.4}"/>'
        )
        day = dt.date.fromisoformat(date)
        if day.day == 15:
            body += (
                f'<text x="{210 + 94 * cos:.0f}" y="{214 + 94 * sin:.0f}" text-anchor="middle" '
                f'font-size="12" fill="{theme["mu"]}">{day:%b}</text>'
            )
    body += (
        f'<text x="210" y="214" text-anchor="middle" font-size="44" font-weight="600" letter-spacing="-1.5" '
        f'fill="{theme["ln"]}">{amount:,}</text>'
        f'<text x="210" y="237" text-anchor="middle" font-size="14" fill="{theme["mu"]}">contributions</text>'
    )
    return svg("0 0 420 420", body, f"{amount:,} contributions as a ring, one line per day")


def figures(data):
    longest = run = 0
    for _, count in data["days"]:
        run = run + 1 if count else 0
        longest = max(longest, run)
    date, most = max(data["days"], key=lambda day: day[1])
    day = dt.date.fromisoformat(date)
    return [
        (sum(count > 0 for _, count in data["days"]), "active days", ""),
        (longest, "days, longest streak", ""),
        (most, f"on {day.day} {day:%B},", "the busiest day"),
        (data["contributed_to"], "repositories", "contributed to"),
        (data["public_repos"], "public repositories", ""),
        (PODIUMS, "competition podiums,", f"{WINS} of them wins"),
    ]


def stats(data, theme):
    items = figures(data)
    body = ""
    for i, (number, first, second) in enumerate(items):
        x, y = 20 + i % 2 * 205, 84 + i // 2 * 116
        body += (
            f'<text x="{x}" y="{y}" font-size="36" font-weight="600" letter-spacing="-1" fill="{theme["ln"]}">{number:,}</text>'
            f'<text x="{x}" y="{y + 25}" font-size="17" fill="{theme["mu"]}">{first}</text>'
            f'<text x="{x}" y="{y + 47}" font-size="17" fill="{theme["mu"]}">{second}</text>'
        )
    label = "; ".join(f"{n:,} {a} {b}".strip() for n, a, b in items)
    return svg("0 0 420 420", body, label)


def update_readme(last):
    if not last:
        return
    day = dt.date.fromisoformat(last["date"])
    name = NAMES.get(last["name"], last["name"])
    line = f'Last commit: <a href="{last["url"]}">{name}</a>, {day.day} {day:%B %Y}'
    text = README.read_text(encoding="utf-8")
    new, found = re.subn(
        r"(<!-- last-commit -->).*?(<!-- /last-commit -->)",
        lambda match: match[1] + line + match[2],
        text,
        flags=re.S,
    )
    if found != 1:
        raise SystemExit("The last-commit markers are missing from README.md.")
    README.write_text(new, encoding="utf-8")


def main():
    old = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else None
    if "--offline" in sys.argv:
        data = old
    else:
        data = fetch(os.environ["GITHUB_TOKEN"])
        check(data, old)
    for name, theme in THEMES.items():
        for kind, drawing in (
            ("skyline", skyline(data["days"], theme)),
            ("ring", ring(data["days"], theme)),
            ("stats", stats(data, theme)),
        ):
            (ROOT / "assets" / f"{kind}-{name}.svg").write_text(drawing, encoding="utf-8")
    update_readme(data["last_commit"])
    DATA.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{total(data):,} contributions, last commit {data['last_commit']}")


if __name__ == "__main__":
    main()
