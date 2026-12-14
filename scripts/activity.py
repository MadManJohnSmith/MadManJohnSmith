"""Render assets/activity.svg: a terminal-style summary of public commit activity.

Runs in GitHub Actions with the default GITHUB_TOKEN; no personal token needed.
Only public repositories are counted (the search query uses is:public).
"""
import datetime as dt
import html
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

USER = os.environ.get("ACTIVITY_USER", "MadManJohnSmith")
SKIP = {USER}  # the profile repo itself
DAYS = 30
OUT = os.environ.get("ACTIVITY_OUT", "assets/activity.svg")
MINT = "#b8f5d0"
E = html.escape


def api(path, params):
    if os.environ.get("USE_GH"):
        args = ["gh", "api", "-X", "GET", path]
        for k, v in params.items():
            args += ["-f", f"{k}={v}"]
        return json.loads(subprocess.check_output(args))
    url = f"https://api.github.com/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "User-Agent": "profile-activity",
    })
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def count(q):
    # The search API allows 30 requests per minute; back off if GitHub asks us to slow down.
    for attempt in range(6):
        time.sleep(3)
        try:
            return api("search/commits", {"q": q, "per_page": 1})["total_count"]
        except Exception:
            if attempt == 5:
                raise
            time.sleep(30 * (attempt + 1))


today = dt.datetime.now(dt.timezone.utc).date()
days = [today - dt.timedelta(days=i) for i in range(DAYS - 1, -1, -1)]
since = days[0].isoformat()
base = f"author:{USER} is:public"

CACHE = os.environ.get("ACTIVITY_CACHE")
if CACHE and os.path.exists(CACHE):
    data = json.load(open(CACHE))
    total, per_day, per_repo = data["total"], data["per_day"], [tuple(x) for x in data["per_repo"]]
else:
    total = count(f"{base} committer-date:>={since}")
    per_day = [count(f"{base} committer-date:{d.isoformat()}") for d in days]

    repos = api("search/repositories", {"q": f"user:{USER} is:public pushed:>={since}", "per_page": 100})["items"]
    per_repo = []
    for r in repos:
        if r["name"] in SKIP:
            continue
        n = count(f"{base} repo:{USER}/{r['name']} committer-date:>={since}")
        if n:
            per_repo.append((r["name"], n))
    per_repo.sort(key=lambda x: -x[1])
    per_repo = per_repo[:5]
    if CACHE:
        json.dump({"total": total, "per_day": per_day, "per_repo": per_repo}, open(CACHE, "w"))
active_days = sum(1 for n in per_day if n)

# ---------- render ----------
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
rows, t, y = [], 0.4, 92


def typed(i, prompt, text, color, y, t, cmd):
    w = int(len(prompt + text) * 11.6) + 40
    dur = 0.05 * len(text) if cmd else 0.25
    pre = f'<tspan fill="{MINT}">{E(prompt)}</tspan>' if prompt else ""
    return (f'<clipPath id="a{i}"><rect x="40" y="{y-22}" height="32" width="0"><animate attributeName="width" '
            f'from="0" to="{w}" begin="{t:.2f}s" dur="{dur:.2f}s" fill="freeze"/></rect></clipPath>'
            f'<text clip-path="url(#a{i})" x="44" y="{y}" fill="{color}" font-size="19">{pre}{E(text)}</text>'), dur


def line(i, prompt, text, cmd=True, color=None):
    global t, y
    s, dur = typed(i, prompt, text, color or ("#e6edf3" if cmd else "#9198a1"), y, t, cmd)
    rows.append(s)
    t += dur + (0.3 if cmd else 0.4)
    y += 36 if cmd else 44


line(0, "$ ", f'git log --author=alan --since="{DAYS} days ago" --oneline | wc -l')
line(1, "", f"{total:,} commits across public repos · active on {active_days} of the last {DAYS} days", cmd=False, color=MINT)
line(2, "$ ", "activity --by-repo")

top = per_repo[0][1] if per_repo else 1
for name, n in per_repo:
    bw = max(6, int(560 * n / top))
    rows.append(
        f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{t:.2f}s" dur="0.2s" fill="freeze"/>'
        f'<text x="44" y="{y}" fill="#c9d1d9" font-size="19">{E(name)}</text>'
        f'<rect x="300" y="{y-17}" height="20" rx="3" fill="{MINT}" width="0"><animate attributeName="width" from="0" '
        f'to="{bw}" begin="{t:.2f}s" dur="0.8s" fill="freeze"/></rect>'
        f'<text x="{300+bw+14}" y="{y}" fill="#9198a1" font-size="17">{n:,}</text></g>')
    t += 0.25
    y += 32
y += 12
t += 0.4
line(3, "$ ", "activity --by-day")

peak = max(per_day) or 1
bar_w, gap, x0, h = 30, 6, 44, 90
base_y = y + h - 10
for i, n in enumerate(per_day):
    bh = max(4, int(h * (n / peak) ** 0.5)) if n else 3
    col = MINT if n else "#2a3440"
    rows.append(
        f'<rect x="{x0+i*(bar_w+gap)}" y="{base_y-bh}" width="{bar_w}" height="{bh}" rx="3" fill="{col}" opacity="0">'
        f'<title>{days[i].isoformat()}: {n} commits</title>'
        f'<animate attributeName="opacity" from="0" to="1" begin="{t+i*0.03:.2f}s" dur="0.2s" fill="freeze"/></rect>')
fmt = lambda d: d.strftime("%b %d").replace(" 0", " ")
rows.append(f'<text x="{x0}" y="{base_y+28}" fill="#59636e" font-size="15">{fmt(days[0])}</text>'
            f'<text x="{x0+(DAYS-1)*(bar_w+gap)+bar_w}" y="{base_y+28}" fill="#59636e" font-size="15" text-anchor="end">{fmt(days[-1])}</text>')
t += DAYS * 0.03 + 0.4
y = base_y + 74
rows.append(f'<text x="44" y="{y}" fill="#59636e" font-size="16"># refreshed daily by a GitHub Action · public repositories only · updated {today.isoformat()}</text>')
height = y + 34

label = f"Activity in the last {DAYS} days: {total:,} commits across public repositories. " + \
        "; ".join(f"{n}: {c:,}" for n, c in per_repo)
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xml:space="preserve" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img" aria-label="{E(label)}">
<style>text{{font-family:{FONT};white-space:pre}}</style>
<rect width="1200" height="{height}" rx="14" fill="#0b0f14"/>
<rect width="1200" height="40" rx="14" fill="#151b23"/><rect y="26" width="1200" height="14" fill="#151b23"/>
<circle cx="28" cy="20" r="7" fill="#ff5f57"/><circle cx="52" cy="20" r="7" fill="#febc2e"/><circle cx="76" cy="20" r="7" fill="#28c840"/>
<text x="600" y="26" fill="#9198a1" font-size="15" text-anchor="middle">alan@github: ~/activity</text>
{"".join(rows)}
</svg>'''
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
open(OUT, "w", encoding="utf-8").write(svg)
print(label)
