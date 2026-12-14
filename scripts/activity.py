"""Render assets/activity.svg: public commit activity drawn as a heart-rate monitor.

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

# ---------- render: a heart-rate monitor of commits ----------
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
W, H = 1200, 400
X0, X1 = 48, 1152
BASE = 300          # baseline of the trace
AMP = 150           # tallest spike
peak = max(per_day) or 1
step = (X1 - X0) / DAYS

pts = [(X0, BASE)]
for i, n in enumerate(per_day):
    x = X0 + i * step
    h = AMP * (n / peak) ** 0.5 if n else 0
    if h:
        pts += [(x + step * .30, BASE), (x + step * .40, BASE + h * .12), (x + step * .50, BASE - h),
                (x + step * .60, BASE + h * .22), (x + step * .70, BASE)]
    pts.append((x + step, BASE))
d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
length = sum(((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** .5 for i in range(len(pts) - 1))

grid = "".join(f'<line x1="{x}" y1="120" x2="{x}" y2="{BASE + 40}" stroke="#12251c" stroke-width="1"/>' for x in range(X0, X1 + 1, 48))
grid += "".join(f'<line x1="{X0}" y1="{y}" x2="{X1}" y2="{y}" stroke="#12251c" stroke-width="1"/>' for y in range(120, BASE + 41, 30))
pi = per_day.index(max(per_day))
px = min(max(X0 + pi * step + step * .5, X0 + 60), X1 - 60)
fmt = lambda dd: dd.strftime("%b %d").replace(" 0", " ")
repos_line = "   ·   ".join(f"{E(n)} {c:,}" for n, c in per_repo[:4])
label = (f"Pulse: {total:,} commits in public repositories over the last {DAYS} days, active on {active_days} days. "
         + "; ".join(f"{n}: {c:,}" for n, c in per_repo))

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{E(label)}">
<style>text{{font-family:{FONT}}}</style>
<defs><filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<rect width="{W}" height="{H}" rx="16" fill="#0b0f14"/>
{grid}
<text x="{X0}" y="58" fill="{MINT}" font-size="16" font-weight="600" letter-spacing="2">PULSE</text>
<circle cx="{X0 + 82}" cy="52" r="6" fill="#ff5f57"><animate attributeName="opacity" values="1;.2;1" dur="1.1s" repeatCount="indefinite"/></circle>
<text x="{X0}" y="88" fill="#9198a1" font-size="17">Commits per day in my public repositories, last {DAYS} days</text>
<text x="{X1}" y="66" fill="#ffffff" font-size="44" font-weight="700" text-anchor="end">{total:,}</text>
<text x="{X1}" y="94" fill="#9198a1" font-size="16" text-anchor="end">commits · active {active_days} of {DAYS} days</text>
<path d="{d}" fill="none" stroke="{MINT}" stroke-width="2.5" stroke-linejoin="round" filter="url(#glow)" stroke-dasharray="{length:.0f}" stroke-dashoffset="{length:.0f}"><animate attributeName="stroke-dashoffset" from="{length:.0f}" to="0" dur="4s" fill="freeze"/></path>
<circle r="5" fill="#ffffff" filter="url(#glow)"><animateMotion dur="4s" repeatCount="indefinite" path="{d}"/></circle>
<text x="{px:.0f}" y="{BASE - AMP - 12}" fill="{MINT}" font-size="14" text-anchor="middle">{per_day[pi]:,} on {fmt(days[pi])}</text>
<text x="{X0}" y="{BASE + 70}" fill="#59636e" font-size="15">{fmt(days[0])}</text>
<text x="{W // 2}" y="{BASE + 70}" fill="#9198a1" font-size="15" text-anchor="middle">{repos_line}</text>
<text x="{X1}" y="{BASE + 70}" fill="#59636e" font-size="15" text-anchor="end">{fmt(days[-1])} · redrawn daily</text>
</svg>"""
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
open(OUT, "w", encoding="utf-8").write(svg)
print(label)
