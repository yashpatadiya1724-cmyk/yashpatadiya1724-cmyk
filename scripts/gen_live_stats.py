#!/usr/bin/env python3
"""Generate assets/live_stats.svg from the GitHub REST API (stdlib only).

Run by .github/workflows/profile.yml with GITHUB_TOKEN. Usage:
    python3 scripts/gen_live_stats.py <owner> <out.svg>
Set STATS_FIXTURE=<json file> to render from saved data instead of the API.
"""
import json, os, sys, urllib.request
from collections import Counter
from datetime import datetime, timezone
from html import escape

F = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
COLORS = ["#ff1f3d", "#9fd8ff", "#ffb020", "#c9d1da", "#ff6b4a"]


def api(path, token):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-stats",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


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
    return {
        "followers": user["followers"],
        "public_repos": user["public_repos"],
        "original_repos": len(own),
        "forks": len(repos) - len(own),
        "stars": sum(r["stargazers_count"] for r in own),
        "forks_received": sum(r["forks_count"] for r in own),
        "langs": langs.most_common(5),
    }


def render_pills(d):
    items = [("STARS", d["stars"]), ("FORKS", d.get("forks_received", 0)), ("FOLLOWERS", d["followers"])]
    x, out = 0, []
    for lab, v in items:
        lw, vw = len(lab) * 9 + 28, len(str(v)) * 10 + 28
        out.append(f'<g transform="translate({x},0)"><rect width="{lw}" height="30" rx="4" fill="#ff1f3d"/>'
                   f'<text x="{lw/2}" y="20" text-anchor="middle" class="l">{lab}</text>'
                   f'<rect x="{lw}" width="{vw}" height="30" rx="4" fill="#0d0d12" stroke="#ff1f3d" stroke-opacity=".6"/>'
                   f'<text x="{lw+vw/2}" y="20" text-anchor="middle" class="v">{v}</text></g>')
        x += lw + vw + 14
    w = x - 14
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="30" viewBox="0 0 {w} 30">'
            f'<style>.l{{font:800 12px {F};fill:#fff;letter-spacing:1px}}.v{{font:800 13px {F};fill:#f3f4f6}}</style>'
            + "".join(out) + "</svg>")


def render(d):
    tiles = [("public repos", d["public_repos"]), ("original (not forks)", d["original_repos"]),
             ("stars received", d["stars"]), ("followers", d["followers"])]
    t = []
    for i, (label, val) in enumerate(tiles):
        x = 24 + i * 214
        t.append(f'''<g opacity="0"><animate attributeName="opacity" values="0;1" dur="0.5s" begin="{0.15*i:.2f}s" fill="freeze"/>
 <rect x="{x}" y="50" width="196" height="64" rx="10" fill="#0d0d12" stroke="#3a1018"/>
 <text x="{x+16}" y="88" class="n" fill="{COLORS[i]}">{val}</text>
 <text x="{x+16}" y="105" class="s">{escape(label)}</text></g>''')
    total = sum(c for _, c in d["langs"]) or 1
    bars, x = [], 24
    leg = []
    for i, (name, c) in enumerate(d["langs"]):
        w = 852 * c / total
        bars.append(f'<rect x="{x:.1f}" y="152" width="{w:.1f}" height="12" fill="{COLORS[i]}" opacity="0">'
                    f'<animate attributeName="opacity" values="0;1" dur="0.4s" begin="{0.6+0.15*i:.2f}s" fill="freeze"/></rect>')
        x += w
        lx = 24 + i * 172
        pct = 100 * c / total
        leg.append(f'<circle cx="{lx+5}" cy="190" r="5" fill="{COLORS[i]}"/>'
                   f'<text x="{lx+16}" y="194" class="s">{escape(name)} {pct:.0f}%</text>')
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="240" viewBox="0 0 900 240" role="img" aria-label="Live GitHub stats">
<style>.n{{font:800 28px {F}}} .s{{font:400 12px {F};fill:#8a8f98}} .h{{font:700 13px {F};fill:#8a8f98;letter-spacing:2px}}</style>
<rect width="900" height="240" rx="16" fill="#050507" stroke="#ff1f3d" stroke-opacity=".45"/>
<text x="24" y="32" class="h">LIVE GITHUB STATS</text>
{''.join(t)}
<text x="24" y="142" class="s">Languages (by number of original repos)</text>
<clipPath id="lc"><rect x="24" y="152" width="852" height="12" rx="6"/></clipPath>
<g clip-path="url(#lc)">{''.join(bars)}</g>
{''.join(leg)}
<text x="876" y="226" text-anchor="end" class="s">auto-updated daily by GitHub Actions · {today} UTC</text>
</svg>'''


if __name__ == "__main__":
    owner, out = sys.argv[1], sys.argv[2]
    fx = os.environ.get("STATS_FIXTURE")
    data = json.load(open(fx)) if fx else collect(owner, os.environ.get("GITHUB_TOKEN"))
    open(out, "w").write(render(data))
    if len(sys.argv) > 3:
        open(sys.argv[3], "w").write(render_pills(data))
    print("wrote", out, data)
