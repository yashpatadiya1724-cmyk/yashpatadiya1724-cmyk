#!/usr/bin/env python3
"""Generate live GitHub profile SVGs from the GitHub REST & GraphQL APIs (stdlib only).

Run by .github/workflows/profile.yml with GITHUB_TOKEN. Usage:
    python3 scripts/gen_live_stats.py <owner> <live_stats.svg> [pills.svg] [contributions.svg]
Set STATS_FIXTURE=<json file> to render from saved data instead of the API.
"""
import json
import os
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape

F = "'Impact','Arial Black',ui-sans-serif,system-ui,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
COLORS = ["#ff1f3d", "#f3f4f6", "#c9d1da", "#ff1f3d", "#f3f4f6"]
MONTH_NAMES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def api(path, token):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-stats",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def graphql_contributions(owner, token):
    if not token:
        return [], 0
    query = """
    query($login: String!) {
      user(login: $login) {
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
    body = json.dumps({"query": query, "variables": {"login": owner}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "profile-stats",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    cal = (
        res.get("data", {})
        .get("user", {})
        .get("contributionsCollection", {})
        .get("contributionCalendar", {})
    )
    total = cal.get("totalContributions", 0)
    by_month = defaultdict(int)
    for week in cal.get("weeks", []):
        for day in week.get("contributionDays", []):
            ym = day["date"][:7]
            by_month[ym] += day["contributionCount"]
    months_sorted = sorted(by_month.items())[-12:]
    return months_sorted, total


def collect(owner, token):
    user = api(f"/users/{owner}", token)
    repos, page = [], 1
    while True:
        chunk = api(f"/users/{owner}/repos?per_page=100&type=owner&page={page}", token)
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    langs = Counter(r["language"] for r in own if r.get("language"))
    monthly, total_contrib = [], 0
    try:
        monthly, total_contrib = graphql_contributions(owner, token)
    except Exception as e:
        print(f"Warning: GraphQL contributions fetch failed: {e}", file=sys.stderr)
    return {
        "followers": user["followers"],
        "public_repos": user["public_repos"],
        "original_repos": len(own),
        "forks": len(repos) - len(own),
        "stars": sum(r["stargazers_count"] for r in own),
        "forks_received": sum(r["forks_count"] for r in own),
        "langs": langs.most_common(5),
        "monthly_contributions": monthly,
        "total_contributions": total_contrib,
    }


def render_pills(d):
    """3 red comic-pop SVG badges: public repos, original repos, followers."""
    items = [
        ("PUBLIC REPOS", d["public_repos"]),
        ("ORIGINAL REPOS", d["original_repos"]),
        ("FOLLOWERS", d["followers"]),
    ]
    x, out = 4, []
    for lab, v in items:
        val_str = str(v)
        lw = len(lab) * 9 + 26
        vw = max(46, len(val_str) * 11 + 24)
        total_w = lw + vw
        out.append(
            f'<g transform="translate({x},4)">'
            f'<rect x="4" y="4" width="{total_w}" height="34" fill="#000000"/>'
            f'<rect width="{lw}" height="34" fill="#ff1f3d" stroke="#000000" stroke-width="2.5"/>'
            f'<text x="{lw/2}" y="22" text-anchor="middle" class="l">{lab}</text>'
            f'<rect x="{lw}" width="{vw}" height="34" fill="#f3f4f6" stroke="#000000" stroke-width="2.5"/>'
            f'<text x="{lw+vw/2}" y="23" text-anchor="middle" class="v">{val_str}</text>'
            f'</g>'
        )
        x += total_w + 18
    w = x - 10
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="44" viewBox="0 0 {w} 44" role="img" aria-label="Public repos, original repos, followers">'
        f'<style>.l{{font:800 12px {MONO};fill:#f3f4f6;letter-spacing:1.2px}}.v{{font:900 15px {MONO};fill:#000000}}</style>'
        + "".join(out)
        + "</svg>"
    )


def render_contributions(d):
    """Render 12-month contributions area/line chart in comic-pop red/black/white."""
    monthly = d.get("monthly_contributions") or []
    total = d.get("total_contributions", 0)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not monthly:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="120" viewBox="0 0 900 120" role="img" aria-label="Contributions chart">'
            '<rect x="2" y="2" width="896" height="116" fill="#000000" stroke="#ff1f3d" stroke-width="3"/>'
            f'<text x="450" y="65" text-anchor="middle" style="font:700 14px {MONO};fill:#c9d1da">Contributions GraphQL data unavailable — see contribution snake below.</text>'
            '</svg>'
        )

    W, H = 900, 280
    pad_l, pad_r, pad_t, pad_b = 58, 36, 62, 48
    chart_w = W - pad_l - pad_r
    chart_h = H - pad_t - pad_b
    max_val = max((c for _, c in monthly), default=1)
    max_y = max(10, ((max_val + 9) // 10) * 10)

    n = len(monthly)
    step_x = chart_w / max(1, n - 1)
    pts = []
    for i, (ym, count) in enumerate(monthly):
        px = pad_l + i * step_x
        py = pad_t + chart_h - (count / max_y) * chart_h
        m_idx = int(ym.split("-")[1]) - 1
        pts.append((px, py, MONTH_NAMES[m_idx], count))

    line_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
    area_d = (
        f"M {pts[0][0]:.1f},{pad_t + chart_h:.1f} "
        + " ".join(f"L {x:.1f},{y:.1f}" for x, y, _, _ in pts)
        + f" L {pts[-1][0]:.1f},{pad_t + chart_h:.1f} Z"
    )

    grid = []
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gy = pad_t + chart_h - frac * chart_h
        gval = int(round(frac * max_y))
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{W - pad_r}" y2="{gy:.1f}" stroke="#262626" stroke-width="1" stroke-dasharray="4,4"/>'
            f'<text x="{pad_l - 10}" y="{gy + 4:.1f}" text-anchor="end" class="ax">{gval}</text>'
        )

    nodes = []
    for x, y, m_lbl, cnt in pts:
        nodes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#f3f4f6" stroke="#000000" stroke-width="2"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="#ff1f3d"/>'
            f'<text x="{x:.1f}" y="{y - 11:.1f}" text-anchor="middle" class="val">{cnt}</text>'
            f'<text x="{x:.1f}" y="{pad_t + chart_h + 20:.1f}" text-anchor="middle" class="ax">{m_lbl}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="280" viewBox="0 0 900 280" role="img" aria-label="12-month GitHub contributions chart">
<defs>
  <pattern id="ht" width="8" height="8" patternUnits="userSpaceOnUse">
    <circle cx="2" cy="2" r="1.1" fill="#ff1f3d" fill-opacity="0.16"/>
  </pattern>
  <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#ff1f3d" stop-opacity="0.55"/>
    <stop offset="100%" stop-color="#ff1f3d" stop-opacity="0.04"/>
  </linearGradient>
</defs>
<style>
  .title{{font:900 16px {MONO};fill:#f3f4f6;letter-spacing:2px}}
  .badge{{font:900 12px {MONO};fill:#000000;letter-spacing:1px}}
  .ax{{font:700 11px {MONO};fill:#c9d1da}}
  .val{{font:800 11px {MONO};fill:#f3f4f6}}
  .foot{{font:400 11px {MONO};fill:#c9d1da}}
</style>
<rect width="900" height="280" fill="#000000"/>
<rect width="900" height="280" fill="url(#ht)"/>
<rect x="3" y="3" width="894" height="274" fill="none" stroke="#ff1f3d" stroke-width="3"/>
<polygon points="0,0 26,0 0,26" fill="#ff1f3d"/>
<polygon points="900,280 874,280 900,254" fill="#ff1f3d"/>
<rect x="24" y="16" width="8" height="22" fill="#ff1f3d"/>
<text x="40" y="33" class="title">12-MONTH CONTRIBUTION PULSE</text>
<rect x="708" y="14" width="168" height="26" fill="#f3f4f6" stroke="#ff1f3d" stroke-width="2"/>
<text x="792" y="31" text-anchor="middle" class="badge">{total:,} CONTRIBUTIONS</text>
{"".join(grid)}
<path d="{area_d}" fill="url(#areaGrad)"/>
<path d="{line_d}" fill="none" stroke="#ff1f3d" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round"/>
{"".join(nodes)}
<text x="876" y="268" text-anchor="end" class="foot">GitHub GraphQL · updated {today} UTC</text>
</svg>'''


def render(d):
    tiles = [
        ("public repos", d["public_repos"]),
        ("original (not forks)", d["original_repos"]),
        ("stars received", d["stars"]),
        ("followers", d["followers"]),
    ]
    t = []
    for i, (label, val) in enumerate(tiles):
        x = 24 + i * 214
        t.append(
            f'<g opacity="0"><animate attributeName="opacity" values="0;1" dur="0.4s" begin="{0.12*i:.2f}s" fill="freeze"/>'
            f'<rect x="{x}" y="50" width="196" height="64" fill="#000000" stroke="#ff1f3d" stroke-width="2"/>'
            f'<text x="{x+16}" y="88" class="n" fill="{COLORS[i]}">{val}</text>'
            f'<text x="{x+16}" y="105" class="s">{escape(label)}</text></g>'
        )
    total = sum(c for _, c in d["langs"]) or 1
    bars, x, leg = [], 24, []
    for i, (name, c) in enumerate(d["langs"]):
        w = 852 * c / total
        bars.append(
            f'<rect x="{x:.1f}" y="152" width="{w:.1f}" height="12" fill="{COLORS[i]}" opacity="0">'
            f'<animate attributeName="opacity" values="0;1" dur="0.4s" begin="{0.5+0.12*i:.2f}s" fill="freeze"/></rect>'
        )
        x += w
        lx = 24 + i * 172
        pct = 100 * c / total
        leg.append(
            f'<circle cx="{lx+5}" cy="190" r="5" fill="{COLORS[i]}"/>'
            f'<text x="{lx+16}" y="194" class="s">{escape(name)} {pct:.0f}%</text>'
        )
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="240" viewBox="0 0 900 240" role="img" aria-label="Live GitHub stats">
<style>.n{{font:900 28px {MONO}}} .s{{font:400 12px {MONO};fill:#c9d1da}} .h{{font:900 13px {MONO};fill:#f3f4f6;letter-spacing:2px}}</style>
<rect width="900" height="240" fill="#000000" stroke="#ff1f3d" stroke-width="3"/>
<text x="24" y="32" class="h">LIVE GITHUB STATS</text>
{''.join(t)}
<text x="24" y="142" class="s">Languages (by number of original repos)</text>
<clipPath id="lc"><rect x="24" y="152" width="852" height="12"/></clipPath>
<g clip-path="url(#lc)">{''.join(bars)}</g>
{''.join(leg)}
<text x="876" y="226" text-anchor="end" class="s">auto-updated daily by GitHub Actions · {today} UTC</text>
</svg>'''


if __name__ == "__main__":
    owner, out = sys.argv[1], sys.argv[2]
    fx = os.environ.get("STATS_FIXTURE")
    data = json.load(open(fx)) if fx else collect(owner, os.environ.get("GITHUB_TOKEN"))
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(data))
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            f.write(render_pills(data))
    if len(sys.argv) > 4:
        with open(sys.argv[4], "w", encoding="utf-8") as f:
            f.write(render_contributions(data))
    print("wrote", out, {k: v for k, v in data.items() if k != "monthly_contributions"})
