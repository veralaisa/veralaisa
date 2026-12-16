"""Gera assets/stats-{dark,light}.svg a partir da API GraphQL do GitHub.

Uso: GITHUB_TOKEN=... python3 scripts/stats.py
Sem a variável, tenta `gh auth token`. Roda todo dia em .github/workflows/stats.yml.
O calendário de contribuições usa uma rampa de cores de fogo.
"""

import datetime as dt
import json
import os
import subprocess
import urllib.request
from collections import Counter

from build import MONO, OUT, SANS, THEMES, svg

USER = "veralaisa"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionLevel } }
      }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
    }
  }
}
"""

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
RAMP = {
    "dark": ["#161b22", "#5c2a0e", "#a8461a", "#e8742a", "#ffc15e"],
    "light": ["#ebeef1", "#ffd8a8", "#ffa94d", "#f76707", "#c2410c"],
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def token():
    return os.environ.get("GITHUB_TOKEN") or subprocess.run(
        ["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def fetch():
    user = gql({"login": USER, "cursor": None})
    repos, page = list(user["repositories"]["nodes"]), user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = gql({"login": USER, "cursor": page["endCursor"]})["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]
    langs, colors = Counter(), {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] += e["size"]
            colors[e["node"]["name"]] = e["node"]["color"] or "#8b949e"
    cal = user["contributionsCollection"]["contributionCalendar"]
    return dict(contributions=cal["totalContributions"], weeks=cal["weeks"],
                repos=user["repositories"]["totalCount"], stars=sum(r["stargazerCount"] for r in repos),
                followers=user["followers"]["totalCount"], langs=langs, colors=colors)


def render(theme, d):
    t, ramp = THEMES[theme], RAMP[theme]
    W, H = 1200, 400
    p = []
    figures = [(f'{d["contributions"]:,}', "CONTRIBUTIONS, LAST YEAR"), (str(d["repos"]), "PUBLIC REPOSITORIES"),
               (str(d["stars"]), "STARS"), (str(d["followers"]), "FOLLOWERS")]
    for i, (num, label) in enumerate(figures):
        x = 2 + i * 300
        p.append(f'<text x="{x}" y="46" font-family="{SANS}" font-size="40" font-weight="700" letter-spacing="-1.2" fill="{t["text"]}">{num}</text>'
                 f'<text x="{x + 1}" y="72" font-family="{MONO}" font-size="11.5" letter-spacing="1.6" fill="{t["muted"]}">{label}</text>')

    cell, gap, gx, gy = 18, 4.6, 2, 124
    weeks = d["weeks"][-52:]
    last = None
    for wi, week in enumerate(weeks):
        x = gx + wi * (cell + gap)
        first = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != last and first.day <= 7 and wi < len(weeks) - 2:
            p.append(f'<text x="{x}" y="{gy - 12}" font-family="{MONO}" font-size="11" fill="{t["muted"]}">{MONTHS[first.month - 1]}</text>')
            last = first.month
        for day in week["contributionDays"]:
            wd = (dt.date.fromisoformat(day["date"]).weekday() + 1) % 7  # domingo = 0
            p.append(f'<rect x="{x:.1f}" y="{gy + wd * (cell + gap):.1f}" width="{cell}" height="{cell}" rx="4" '
                     f'fill="{ramp[LEVELS.index(day["contributionLevel"])]}"/>')
    gw, gh = len(weeks) * (cell + gap) - gap, 7 * (cell + gap) - gap

    sx, sy = gx + gw - 5 * 16 - 70, gy + gh + 28
    p.append(f'<text x="{sx - 8}" y="{sy + 10}" text-anchor="end" font-family="{MONO}" font-size="11" fill="{t["muted"]}">less</text>')
    p += [f'<rect x="{sx + i * 16}" y="{sy}" width="12" height="12" rx="3" fill="{c}"/>' for i, c in enumerate(ramp)]
    p.append(f'<text x="{sx + 84}" y="{sy + 10}" font-family="{MONO}" font-size="11" fill="{t["muted"]}">more</text>')

    top, total = d["langs"].most_common(6), sum(d["langs"].values()) or 1
    by, x = sy + 50, gx
    for name, size in top:
        w = gw * size / total
        p.append(f'<rect x="{x:.1f}" y="{by}" width="{max(w - 3, 2):.1f}" height="8" rx="4" fill="{d["colors"][name]}"/>')
        x += w
    lx = gx
    for name, size in top:
        label = f"{name} {100 * size / total:.1f}%"
        p.append(f'<circle cx="{lx + 5}" cy="{by + 32}" r="5" fill="{d["colors"][name]}"/>'
                 f'<text x="{lx + 16}" y="{by + 36}" font-family="{MONO}" font-size="11.5" fill="{t["muted"]}">{label}</text>')
        lx += 16 + len(label) * 7.1 + 26
    return svg(W, H, "".join(p), f'{d["contributions"]} contributions in the last year')


def main():
    d = fetch()
    for theme in THEMES:
        (OUT / f"stats-{theme}.svg").write_text(render(theme, d), encoding="utf-8")
    print(f'ok: {d["contributions"]} contributions, {d["repos"]} repos, {d["stars"]} stars, {d["followers"]} followers')


if __name__ == "__main__":
    main()
