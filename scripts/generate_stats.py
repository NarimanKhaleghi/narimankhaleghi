#!/usr/bin/env python3
"""Render the minimalist monochrome GitHub stats + top-languages cards.

Data modes:
  1. GITHUB_TOKEN env set           -> live GitHub GraphQL v4 query (used in Actions)
  2. --data FILE / GITHUB_DATA_JSON -> pre-fetched JSON (offline seed render)

Outputs (transparent background, theme pairs):
  generated/github-stats-light.svg / generated/github-stats-dark.svg
  generated/top-languages-light.svg / generated/top-languages-dark.svg
"""
import argparse
import json
import os
import time
import urllib.request
from xml.sax.saxutils import escape as esc

FONT = "'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
THEMES = {
    "light": {"primary": "#1f2328", "muted": "#57606a", "line": "#d0d7de", "accent": "#24292f", "track": "#eaeef2"},
    "dark": {"primary": "#e6edf3", "muted": "#8b949e", "line": "#30363d", "accent": "#e6edf3", "track": "#1b2129"},
}

QUERY = """query($login:String!){ user(login:$login){
  followers{totalCount}
  repositories(first:100, ownerAffiliations:OWNER){
    totalCount
    nodes{ stargazerCount isFork languages(first:10){edges{size node{name}}} }
  }
  contributionsCollection{ contributionCalendar{ totalContributions } }
} }"""


def fetch_graphql(login: str, token: str) -> dict:
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
    )
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.load(resp)
            if payload.get("errors"):
                raise RuntimeError(f"GraphQL errors: {payload['errors']}")
            user = payload["data"]["user"]
            repos = user["repositories"]["nodes"]
            lang_bytes = {}
            for repo in repos:
                if repo["isFork"]:
                    continue
                for edge in repo["languages"]["edges"]:
                    name = edge["node"]["name"]
                    lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]
            top = sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:6]
            return {
                "followers": user["followers"]["totalCount"],
                "public_repos": user["repositories"]["totalCount"],
                "total_stars": sum(r["stargazerCount"] for r in repos if not r["isFork"]),
                "contributions_12mo": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
                "languages": dict(top),
                "mode": "live",
            }
        except Exception as err:  # noqa: BLE001 - retry then re-raise
            last_err = err
            time.sleep(3)
    raise RuntimeError(f"GitHub GraphQL query failed after retries: {last_err}")


def load_seed(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    langs = raw["languages"]
    if isinstance(langs, dict):
        langs = dict(sorted(langs.items(), key=lambda kv: -kv[1]))
    raw["languages"] = langs
    return raw


def render_stats(data: dict, theme: str, footnote: str) -> str:
    t = THEMES[theme]
    cells = [
        (f"{data['public_repos']}", "PUBLIC REPOSITORIES"),
        (f"{data['total_stars']}", "STARS EARNED"),
        (f"{data['followers']}", "FOLLOWERS"),
        (f"{data['contributions_12mo']}", "CONTRIBUTIONS · 12 MO"),
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="300" viewBox="0 0 500 300" role="img" aria-labelledby="st st2">',
        f'  <title id="st">GitHub profile numbers</title>',
        f'  <desc id="st2">{esc(footnote)}</desc>',
        f'  <rect x="1" y="1" width="498" height="298" rx="12" fill="none" stroke="{t["line"]}" stroke-width="1"/>',
        f'  <line x1="250" y1="24" x2="250" y2="280" stroke="{t["line"]}" stroke-width="1" opacity="0.7"/>',
        f'  <line x1="24" y1="150" x2="476" y2="150" stroke="{t["line"]}" stroke-width="1" opacity="0.7"/>',
    ]
    coords = [(125, 92), (375, 92), (125, 236), (375, 236)]
    for (cx, cy), (value, label) in zip(coords, cells):
        parts.append(
            f'  <text x="{cx}" y="{cy}" text-anchor="middle" font-family="{FONT}" font-size="44" '
            f'font-weight="700" fill="{t["primary"]}">{esc(value)}</text>'
        )
        parts.append(
            f'  <text x="{cx}" y="{cy + 30}" text-anchor="middle" font-family="{FONT}" font-size="12" '
            f'letter-spacing="2" fill="{t["muted"]}">{esc(label)}</text>'
        )
    parts.append(
        f'  <text x="28" y="288" font-family="{FONT}" font-size="10.5" letter-spacing="1" fill="{t["muted"]}" opacity="0.85">{esc(footnote)}</text>'
    )
    parts.append("</svg>\n")
    return "\n".join(parts)


def render_langs(data: dict, theme: str, footnote: str) -> str:
    t = THEMES[theme]
    langs = list(data["languages"].items())[:6]
    total = sum(v for _, v in langs) or 1
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="300" viewBox="0 0 500 300" role="img" aria-labelledby="tl tl2">',
        f'  <title id="tl">Top languages</title>',
        f'  <desc id="tl2">{esc(footnote)}</desc>',
        f'  <rect x="1" y="1" width="498" height="298" rx="12" fill="none" stroke="{t["line"]}" stroke-width="1"/>',
        f'  <text x="28" y="46" font-family="{FONT}" font-size="13" font-weight="600" letter-spacing="3" fill="{t["primary"]}">TOP LANGUAGES</text>',
    ]
    y = 78
    for name, value in langs:
        pct = value / total * 100
        width = max(4, round(pct / 100 * 250))
        parts.append(
            f'  <text x="28" y="{y + 10}" font-family="{FONT}" font-size="13" fill="{t["muted"]}">{esc(name)}</text>'
        )
        parts.append(
            f'  <rect x="170" y="{y}" width="250" height="10" rx="5" fill="{t["track"]}"/>'
        )
        parts.append(
            f'  <rect x="170" y="{y}" width="{width}" height="10" rx="5" fill="{t["accent"]}"/>'
        )
        parts.append(
            f'  <text x="472" y="{y + 10}" text-anchor="end" font-family="{FONT}" font-size="12" fill="{t["muted"]}">{pct:.1f}%</text>'
        )
        y += 36
    parts.append(
        f'  <text x="28" y="288" font-family="{FONT}" font-size="10.5" letter-spacing="1" fill="{t["muted"]}" opacity="0.85">{esc(footnote)}</text>'
    )
    parts.append("</svg>\n")
    return "\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="path to pre-fetched JSON (seed mode)")
    ap.add_argument("--out", default="generated", help="output directory")
    ap.add_argument("--user", default=os.environ.get("GITHUB_USER", "NarimanKhaleghi"))
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        data = fetch_graphql(args.user, token)
        stats_note = "LIVE GITHUB GRAPHQL · REFRESHED WEEKLY BY GITHUB ACTIONS"
        langs_note = "BYTE WEIGHT ACROSS PUBLIC REPOSITORIES · REFRESHED WEEKLY BY GITHUB ACTIONS"
    elif args.data or os.environ.get("GITHUB_DATA_JSON"):
        path = args.data or "seed.json"
        data = load_seed(path)
        stats_note = "SNAPSHOT 2026-12-10 · REFRESHED WEEKLY BY GITHUB ACTIONS"
        langs_note = "WEIGHTED BY REPOSITORY COUNT · REFRESHED WEEKLY BY GITHUB ACTIONS"
    else:
        raise SystemExit("No data source: set GITHUB_TOKEN for live mode or pass --data for seed mode.")

    os.makedirs(args.out, exist_ok=True)
    for theme in ("light", "dark"):
        with open(os.path.join(args.out, f"github-stats-{theme}.svg"), "w", encoding="utf-8") as fh:
            fh.write(render_stats(data, theme, stats_note))
        with open(os.path.join(args.out, f"top-languages-{theme}.svg"), "w", encoding="utf-8") as fh:
            fh.write(render_langs(data, theme, langs_note))
    print(
        "stats rendered:",
        f"repos={data['public_repos']} stars={data['total_stars']} followers={data['followers']} "
        f"contributions={data['contributions_12mo']} langs={list(data['languages'])[:3]}...",
    )


if __name__ == "__main__":
    main()
