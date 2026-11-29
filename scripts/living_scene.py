#!/usr/bin/env python3
"""Living Scene for avadhutgiri12's profile README.

Renders three SVGs into assets/:
  scene.svg   a sky that follows the real weather over Maharashtra, and a
              garden where each plant is one week of GitHub contributions
  beds.svg    "garden beds": languages across my repos
  season.svg  "growing season": the last 26 weeks, streaks and yearly total

Stdlib only. Runs in GitHub Actions on a schedule (see .github/workflows).
Every source is optional: if one fails, the last good data in
assets/data.json is reused so the README never breaks.
"""
import datetime as dt
import html
import json
import math
import os
import random
import re
import sys
import urllib.request
from pathlib import Path

USER = os.environ.get("GH_USER", "avadhutgiri12")
PLACE = os.environ.get("PLACE_LABEL", "MAHARASHTRA, INDIA")
LAT = float(os.environ.get("LAT", "18.39"))   # Udgir, Latur district
LON = float(os.environ.get("LON", "77.12"))
TZ = dt.timezone(dt.timedelta(hours=5, minutes=30))  # IST
TOKEN = os.environ.get("GITHUB_TOKEN", "")
EXTRA_REPOS = {"dyansetu"}  # forks that are really mine
# Showcase cards, in order (two per row in the README)
PROJECTS = os.environ.get(
    "PROJECTS", "hirecraft,Addy_clips,fall-detection,HousePricePrediction,dyansetu,Portfolio"
).split(",")
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CACHE = ASSETS / "data.json"

FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


# --------------------------------------------------------------- fetching
def get(url, headers=None, data=None):
    h = {"User-Agent": "living-scene"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, data=data)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8")


def gh(url):
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return json.loads(get(url, h))


def fetch_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LAT}&longitude={LON}"
        "&current=temperature_2m,weather_code,is_day,cloud_cover,wind_speed_10m"
        "&daily=sunrise,sunset&timezone=Asia%2FKolkata&forecast_days=1"
    )
    d = json.loads(get(url))
    c = d["current"]
    return {
        "temp": round(c["temperature_2m"]),
        "code": int(c["weather_code"]),
        "is_day": int(c["is_day"]),
        "cloud": int(c.get("cloud_cover", 0)),
        "wind": float(c.get("wind_speed_10m", 0)),
        "sunrise": d["daily"]["sunrise"][0],
        "sunset": d["daily"]["sunset"][0],
    }


def fetch_days_graphql():
    q = """query($u:String!){user(login:$u){contributionsCollection{
      contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    body = json.dumps({"query": q, "variables": {"u": USER}}).encode()
    r = json.loads(get("https://api.github.com/graphql",
                       {"Authorization": f"Bearer {TOKEN}",
                        "Content-Type": "application/json"}, body))
    weeks = r["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def fetch_days_html():
    page = get(f"https://github.com/users/{USER}/contributions")
    ids = {}
    for td in re.finditer(r"<td[^>]*>", page):
        tag = td.group(0)
        date = re.search(r'data-date="([^"]+)"', tag)
        cid = re.search(r'id="([^"]+)"', tag)
        if date and cid:
            ids[cid.group(1)] = date.group(1)
    days = {d: 0 for d in ids.values()}
    for tip in re.finditer(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)', page):
        date = ids.get(tip.group(1))
        n = re.match(r"\s*([\d,]+) contribution", tip.group(2))
        if date and n:
            days[date] = int(n.group(1).replace(",", ""))
    if not days:
        raise RuntimeError("no contribution cells found")
    return days


def fetch_days():
    if TOKEN:
        try:
            return fetch_days_graphql()
        except Exception as e:  # noqa: BLE001
            print("graphql failed, scraping:", e, file=sys.stderr)
    return fetch_days_html()


def fetch_languages():
    repos = gh(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner")
    totals = {}
    for r in repos:
        if r["archived"] or r["name"] == USER:
            continue
        if r["fork"] and r["name"] not in EXTRA_REPOS:
            continue
        for lang, n in gh(r["languages_url"]).items():
            totals[lang] = totals.get(lang, 0) + n
    return totals


def fetch_projects():
    out = []
    for name in PROJECTS:
        r = gh(f"https://api.github.com/repos/{USER}/{name}")
        out.append({
            "name": r["name"],
            "description": r.get("description") or "",
            "topics": r.get("topics") or [],
            "stars": r["stargazers_count"],
            "pushed_at": r["pushed_at"],
            "language": r.get("language") or "",
            "languages": gh(r["languages_url"]),
        })
    return out


# --------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s), quote=True)


WEATHER = {
    0: "CLEAR", 1: "MOSTLY CLEAR", 2: "PARTLY CLOUDY", 3: "OVERCAST",
    45: "FOG", 48: "FOG", 51: "DRIZZLE", 53: "DRIZZLE", 55: "DRIZZLE",
    56: "DRIZZLE", 57: "DRIZZLE", 61: "RAIN", 63: "RAIN", 65: "HEAVY RAIN",
    66: "RAIN", 67: "RAIN", 71: "SNOW", 73: "SNOW", 75: "SNOW", 77: "SNOW",
    80: "SHOWERS", 81: "SHOWERS", 82: "HEAVY SHOWERS", 85: "SNOW", 86: "SNOW",
    95: "THUNDERSTORM", 96: "THUNDERSTORM", 99: "THUNDERSTORM",
}


def kind(code):
    if code in (0, 1):
        return "clear"
    if code == 2:
        return "partly"
    if code == 3:
        return "overcast"
    if code in (45, 48):
        return "fog"
    if code >= 95:
        return "storm"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    return "rain"


def moon_phase(now):
    """0 = new, 0.5 = full."""
    ref = dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)
    days = (now - ref).total_seconds() / 86400
    return (days % 29.530588853) / 29.530588853


def sky_phase(now, w):
    """night / dawn / day / dusk from today's sunrise and sunset."""
    try:
        rise = dt.datetime.fromisoformat(w["sunrise"]).replace(tzinfo=TZ)
        sset = dt.datetime.fromisoformat(w["sunset"]).replace(tzinfo=TZ)
    except Exception:  # noqa: BLE001
        rise = now.replace(hour=6, minute=30)
        sset = now.replace(hour=18, minute=0)
    m = dt.timedelta(minutes=40)
    if rise - m <= now <= rise + m:
        return "dawn"
    if sset - m <= now <= sset + m:
        return "dusk"
    return "day" if rise < now < sset else "night"


# --------------------------------------------------------------- scene.svg
def scene_svg(now, w, weeks, year_total):
    W, H = 880, 300
    ground = 262
    rnd = random.Random(now.strftime("%Y%m%d"))
    phase = sky_phase(now, w)
    k = kind(w["code"])
    dim = k in ("overcast", "rain", "storm", "fog", "snow")

    skies = {
        "night": ("#070b1f", "#141c45", "#26306a"),
        "dawn": ("#27305e", "#9a6a8e", "#f2a46d"),
        "day": ("#2f7fd0", "#6fb2e8", "#bfe3f5"),
        "dusk": ("#1d2150", "#7a4a7a", "#f08a5d"),
    }
    if dim and phase == "day":
        skies["day"] = ("#5d7486", "#8ea2b1", "#c2ced6")
    if dim and phase == "night":
        skies["night"] = ("#0c0f1c", "#1a1f33", "#2a3048")
    s0, s1, s2 = skies[phase]
    night = phase in ("night", "dusk")

    hill_far = "#1f2a5a" if night else ("#5b7a8f" if dim else "#6a9a7a")
    hill_near = "#17204a" if night else ("#4b6a58" if dim else "#4f8a5a")
    soil = "#2a2a1e" if night else "#6b5a3a"
    grass = "#2f3f24" if night else "#5e8f3a"
    txt = "#c9d1f5" if night else "#0f1d2b"
    sub = "#8890b8" if night else "#24384a"

    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
      f'role="img" aria-label="Living scene: {esc(WEATHER.get(w["code"], ""))} over {esc(PLACE)}">')
    a("<defs>")
    a(f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{s0}"/>'
      f'<stop offset=".6" stop-color="{s1}"/><stop offset="1" stop-color="{s2}"/></linearGradient>')
    a('<radialGradient id="glow"><stop offset="0" stop-color="#fff6c8" stop-opacity=".55"/>'
      '<stop offset="1" stop-color="#fff6c8" stop-opacity="0"/></radialGradient>')
    a('<radialGradient id="sunglow"><stop offset="0" stop-color="#ffe08a" stop-opacity=".8"/>'
      '<stop offset="1" stop-color="#ffe08a" stop-opacity="0"/></radialGradient>')
    a('<clipPath id="card"><rect width="100%" height="100%" rx="14"/></clipPath>')
    a("</defs>")
    a("<style>"
      "@keyframes tw{0%,100%{opacity:.25}50%{opacity:1}}"
      ".st{animation:tw 3.2s ease-in-out infinite}"
      "@keyframes drift{from{transform:translateX(-1000px)}to{transform:translateX(1000px)}}"
      ".cl{animation:drift linear infinite}"
      "@keyframes fall{from{transform:translate(0,-40px)}to{transform:translate(-30px,320px)}}"
      ".rn{animation:fall linear infinite}"
      "@keyframes snow{from{transform:translate(0,-20px)}to{transform:translate(20px,320px)}}"
      ".sn{animation:snow linear infinite}"
      "@keyframes sway{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}"
      ".pl{transform-box:fill-box;transform-origin:50% 100%;animation:sway 4s ease-in-out infinite}"
      "@keyframes flash{0%,92%,100%{opacity:0}93%,96%{opacity:.55}}"
      ".fl{animation:flash 7s linear infinite}"
      "@keyframes tail{0%,100%{transform:rotate(0)}50%{transform:rotate(18deg)}}"
      ".tl{transform-box:fill-box;transform-origin:0 100%;animation:tail 2.4s ease-in-out infinite}"
      "@keyframes blink{0%,94%,100%{opacity:1}96%{opacity:.1}}"
      ".win{animation:blink 9s infinite}"
      "@keyframes ff{0%,100%{opacity:0}50%{opacity:.9}}"
      ".ff{animation:ff 2.6s ease-in-out infinite}"
      "</style>")
    a('<g clip-path="url(#card)">')
    a(f'<rect width="{W}" height="{H}" fill="url(#sky)"/>')

    # stars
    if night and k not in ("overcast", "rain", "storm", "fog", "snow"):
        for _ in range(90):
            x, y = rnd.uniform(8, W - 8), rnd.uniform(30, 190)
            r = rnd.choice([0.6, 0.8, 1, 1, 1.3])
            a(f'<circle class="st" cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#fff" '
              f'style="animation-delay:{rnd.uniform(0, 3.2):.2f}s"/>')
        a('<path d="M120 70 l70 18" stroke="#fff" stroke-opacity=".35" stroke-width="1">'
          '<animate attributeName="stroke-opacity" values="0;0;.7;0;0" dur="11s" repeatCount="indefinite"/></path>')

    # moon or sun
    if night:
        mx, my, mr = 262, 92, 17
        p = moon_phase(now.astimezone(dt.timezone.utc))
        lit = 1 - abs(p - 0.5) * 2          # 0 new .. 1 full
        off = (1 - lit) * mr * 2.1 * (1 if p < 0.5 else -1)
        a(f'<circle cx="{mx}" cy="{my}" r="{mr * 3}" fill="url(#glow)"/>')
        a(f'<mask id="mm"><rect width="{W}" height="{H}" fill="#fff"/>'
          f'<circle cx="{mx - off:.1f}" cy="{my}" r="{mr}" fill="#000"/></mask>')
        a(f'<circle cx="{mx}" cy="{my}" r="{mr}" fill="#fbf6dc" mask="url(#mm)"/>')
    else:
        sx, sy = (150, 160) if phase == "dawn" else (730, 160) if phase == "dusk" else (690, 70)
        so = ".25" if dim else "1"
        a(f'<g opacity="{so}"><circle cx="{sx}" cy="{sy}" r="80" fill="url(#sunglow)"/>'
          f'<circle cx="{sx}" cy="{sy}" r="22" fill="#ffd45e"/></g>')

    # clouds
    ncl = {"clear": 0, "partly": 3, "overcast": 6, "rain": 6, "storm": 7, "fog": 2, "snow": 5}[k]
    ccol = "#c9cfe0" if not night else "#3a4266"
    if k in ("rain", "storm", "overcast"):
        ccol = "#8a93a6" if not night else "#2c3352"
    for i in range(ncl):
        y = rnd.uniform(35, 120)
        sc = rnd.uniform(0.7, 1.3)
        dur = rnd.uniform(140, 240)
        a(f'<g class="cl" style="animation-duration:{dur:.0f}s;animation-delay:-{rnd.uniform(0, dur):.0f}s">'
          f'<g transform="translate({rnd.uniform(-40, W - 120):.0f} {y:.0f}) scale({sc:.2f})" fill="{ccol}" opacity=".92">'
          '<ellipse cx="60" cy="20" rx="46" ry="16"/><ellipse cx="38" cy="12" rx="24" ry="16"/>'
          '<ellipse cx="74" cy="6" rx="28" ry="18"/></g></g>')

    # hills
    a(f'<path d="M0 205 C120 160 230 175 330 196 C430 216 520 150 640 168 C740 182 820 196 {W} 186 '
      f'L{W} {H} L0 {H}Z" fill="{hill_far}"/>')
    a(f'<path d="M0 232 C150 205 260 220 380 230 C520 242 600 200 720 214 C800 222 850 230 {W} 226 '
      f'L{W} {H} L0 {H}Z" fill="{hill_near}"/>')

    # trees
    def tree(x, base, r, col):
        a(f'<rect x="{x - 2}" y="{base - r - 18}" width="4" height="{r + 18}" fill="#3b2a1a"/>')
        a(f'<circle cx="{x}" cy="{base - r - 18}" r="{r}" fill="{col}"/>')
    tc = "#7a3f1e" if night else "#3f7a3a"
    tc2 = "#8a4a22" if night else "#4b8a42"
    tree(110, ground, 17, tc)
    tree(148, ground, 12, tc2)
    tree(560, ground, 15, tc)

    # house
    hx = 640
    a(f'<g transform="translate({hx} {ground - 34})">'
      '<rect x="0" y="12" width="40" height="22" fill="#4a3a2e"/>'
      '<path d="M-4 14 L20 -4 L44 14Z" fill="#2e2420"/>'
      '<rect x="28" y="-2" width="5" height="9" fill="#2e2420"/>'
      f'<rect class="win" x="7" y="18" width="9" height="8" fill="{"#ffc94a" if night else "#9cc3d8"}"/>'
      '<rect x="24" y="20" width="9" height="14" fill="#2a201a"/></g>')

    # ground
    a(f'<rect x="0" y="{ground}" width="{W}" height="{H - ground}" fill="{soil}"/>')
    a(f'<rect x="0" y="{ground - 3}" width="{W}" height="5" fill="{grass}"/>')

    # garden: one plant per week, left to right, oldest first
    n = len(weeks)
    peak = max([c for _, c in weeks] + [1])
    x0, x1 = 196, 860
    step = (x1 - x0) / max(n, 1)
    skip = range(hx - 14, hx + 56)
    for i, (_, c) in enumerate(weeks):
        x = x0 + i * step + step / 2
        if int(x) in skip or 548 < x < 572:
            continue
        if c == 0:
            a(f'<path d="M{x:.1f} {ground} l-2 -3 M{x:.1f} {ground} l2 -3" stroke="{grass}" stroke-width="1.2"/>')
            continue
        h = 8 + 44 * math.sqrt(c / peak)
        bloom = ["#f4d35e", "#ee6c4d", "#e0a3ff", "#ffffff", "#9be15d"][i % 5]
        stem = "#5f9e3a" if not night else "#4c7a33"
        delay = (i % 7) * 0.4
        a(f'<g class="pl" style="animation-delay:{delay:.1f}s">'
          f'<path d="M{x:.1f} {ground} q{rnd.uniform(-3, 3):.1f} {-h / 2:.1f} 0 {-h:.1f}" '
          f'stroke="{stem}" stroke-width="1.8" fill="none"/>'
          f'<path d="M{x:.1f} {ground - h * .45:.1f} q5 -3 7 -8 q-6 1 -7 8Z" fill="{stem}"/>')
        if c >= peak * 0.25:
            a(f'<circle cx="{x:.1f}" cy="{ground - h:.1f}" r="{2.2 + 2.6 * c / peak:.1f}" fill="{bloom}"/>')
        else:
            a(f'<circle cx="{x:.1f}" cy="{ground - h:.1f}" r="1.8" fill="{stem}"/>')
        a("</g>")

    # cat by the trees
    a(f'<g transform="translate(300 {ground - 14})" fill="#0b0b10">'
      '<ellipse cx="10" cy="9" rx="10" ry="6"/><circle cx="20" cy="2" r="5"/>'
      '<path d="M17 -2 l1 -5 l3 4Z M21 -2 l2 -5 l2 5Z"/>'
      '<path class="tl" d="M0 8 q-8 -2 -6 -12" stroke="#0b0b10" stroke-width="2.4" fill="none"/></g>')

    # fireflies at night when calm
    if night and k in ("clear", "partly"):
        for i in range(7):
            fx, fy = rnd.uniform(200, 840), rnd.uniform(ground - 50, ground - 10)
            a(f'<circle class="ff" cx="{fx:.0f}" cy="{fy:.0f}" r="1.6" fill="#e9ff8a" '
              f'style="animation-delay:{rnd.uniform(0, 2.6):.1f}s"/>')

    # precipitation
    if k in ("rain", "storm"):
        for _ in range(70):
            x, d = rnd.uniform(0, W + 40), rnd.uniform(0.7, 1.4)
            a(f'<line class="rn" x1="{x:.0f}" y1="0" x2="{x - 4:.0f}" y2="12" stroke="#9fb3d9" '
              f'stroke-opacity=".6" stroke-width="1" style="animation-duration:{d:.2f}s;'
              f'animation-delay:-{rnd.uniform(0, d):.2f}s"/>')
    if k == "snow":
        for _ in range(60):
            x, d = rnd.uniform(0, W), rnd.uniform(5, 9)
            a(f'<circle class="sn" cx="{x:.0f}" cy="0" r="{rnd.uniform(1, 2.2):.1f}" fill="#fff" '
              f'style="animation-duration:{d:.1f}s;animation-delay:-{rnd.uniform(0, d):.1f}s"/>')
    if k == "storm":
        a(f'<rect class="fl" width="{W}" height="{H}" fill="#fff"/>')
    if k == "fog":
        a(f'<rect y="150" width="{W}" height="150" fill="#c8ccd4" opacity=".35"/>')

    # captions
    label = f'{PLACE} · {w["temp"]}°C · {WEATHER.get(w["code"], "")} · {now.strftime("%-I:%M %p")}'
    a(f'<text x="18" y="24" font-family="{FONT}" font-size="10.5" letter-spacing="1.5" fill="{txt}">'
      f'{esc(label)}</text>')
    a(f'<text x="18" y="{H - 12}" font-family="{FONT}" font-size="9.5" fill="#d9d2b8" opacity=".8">'
      f'github.com/{USER}</text>')
    a(f'<text x="{W - 18}" y="{H - 12}" text-anchor="end" font-family="{FONT}" font-size="9.5" '
      f'fill="#d9d2b8" opacity=".85">each plant is a week of contributions · {year_total} this year</text>')
    a("</g>")
    a(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="none" stroke="{sub}" stroke-opacity=".35"/>')
    a("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------- beds.svg
LANG_COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "HTML": "#e34c26", "CSS": "#a476d8",
    "Python": "#3572A5", "Java": "#b07219", "C": "#555555", "C++": "#f34b7d",
    "Jupyter Notebook": "#DA5B0B", "Shell": "#89e051", "Dockerfile": "#384d54",
    "SCSS": "#c6538c", "PHP": "#4F5D95", "Go": "#00ADD8", "Rust": "#dea584",
}


def beds_svg(langs):
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6]
    W, row = 880, 30
    H = 54 + row * len(top) + 10
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-label="Languages across my repos">',
         "<style>@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
         ".b{transform-box:fill-box;transform-origin:0 50%;animation:grow 1.4s ease-out both}</style>",
         f'<rect width="{W}" height="{H}" rx="14" fill="#16261f"/>',
         f'<text x="24" y="32" font-family="{FONT}" font-size="11" letter-spacing="1.5" fill="#8fd18b">'
         "✿ GARDEN BEDS</text>"]
    for i, (lang, n) in enumerate(top):
        y = 56 + i * row
        pct = 100 * n / total
        col = LANG_COLORS.get(lang, "#7bc47f")
        o.append(f'<text x="24" y="{y + 9}" font-family="{FONT}" font-size="12" fill="#e7efe9">{esc(lang)}</text>')
        o.append(f'<rect x="190" y="{y}" width="600" height="10" rx="5" fill="#26372e"/>')
        o.append(f'<rect class="b" style="animation-delay:{i * 0.12:.2f}s" x="190" y="{y}" '
                 f'width="{max(600 * pct / 100, 4):.1f}" height="10" rx="5" fill="{col}"/>')
        o.append(f'<text x="856" y="{y + 9}" text-anchor="end" font-family="{FONT}" font-size="11" '
                 f'fill="#a9bdb1">{pct:.0f}%</text>')
    o.append("</svg>")
    return "\n".join(o)


# --------------------------------------------------------------- season.svg
def streaks(days, today):
    dates = sorted(d for d in days if d <= today.isoformat())
    longest = run = 0
    for d in dates:
        run = run + 1 if days[d] > 0 else 0
        longest = max(longest, run)
    cur = 0
    for d in reversed(dates):
        if days[d] > 0:
            cur += 1
        elif d == today.isoformat() and cur == 0:
            continue  # today isn't over yet
        else:
            break
    return cur, longest


def season_svg(days, today, year_total):
    W, H = 880, 210
    cell, gap = 13, 3
    start = today - dt.timedelta(days=today.weekday() + 1 + 25 * 7)  # a Sunday, 26 weeks back
    if start.weekday() != 6:
        start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    vals = [v for v in days.values() if v > 0]
    peak = max(vals + [1])
    levels = ["#1d2c22", "#2f5a2c", "#3f8a36", "#69b84a", "#a6e06a"]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-label="Contributions over the last 26 weeks">',
         "<style>@keyframes pop{from{opacity:0}to{opacity:1}}.c{animation:pop .5s ease-out both}</style>",
         f'<rect width="{W}" height="{H}" rx="14" fill="#16261f"/>',
         f'<text x="24" y="32" font-family="{FONT}" font-size="11" letter-spacing="1.5" fill="#8fd18b">'
         "✿ GROWING SEASON · 26 WEEKS</text>"]
    gx, gy = 24, 50
    for wk in range(26):
        for dow in range(7):
            d = start + dt.timedelta(days=wk * 7 + dow)
            if d > today:
                continue
            v = days.get(d.isoformat(), 0)
            lv = 0 if v == 0 else min(4, 1 + int(3 * v / peak))
            o.append(f'<rect class="c" style="animation-delay:{wk * 0.03:.2f}s" x="{gx + wk * (cell + gap)}" '
                     f'y="{gy + dow * (cell + gap)}" width="{cell}" height="{cell}" rx="3" fill="{levels[lv]}"/>')
    cur, longest = streaks(days, today)
    sx = 24 + 26 * (cell + gap) + 40
    for i, (lab, val) in enumerate([("WATERED IN A ROW", f"{cur} day{'s' if cur != 1 else ''}"),
                                    ("LONGEST BLOOM", f"{longest} day{'s' if longest != 1 else ''}"),
                                    ("SEEDS THIS YEAR", f"{year_total}")]):
        y = gy + 8 + i * 46
        o.append(f'<text x="{sx}" y="{y}" font-family="{FONT}" font-size="9.5" letter-spacing="1.5" fill="#8aa596">{lab}</text>')
        o.append(f'<text x="{sx}" y="{y + 22}" font-family="{FONT}" font-size="18" font-weight="700" fill="#e7efe9">{esc(val)}</text>')
    for i in range(0, W, 22):  # grass at the bottom edge
        o.append(f'<path d="M{i + 6} {H} q2 -9 6 -13" stroke="#2f5a2c" stroke-width="1.4" fill="none"/>')
    o.append("</svg>")
    return "\n".join(o)



# --------------------------------------------------------------- project cards
def ago(iso, now):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    s = (now - t).total_seconds()
    for unit, n in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{int(s // n)}{unit} ago"
    return "just now"


def wrap(text, width, lines):
    words, rows, cur = text.split(), [], ""
    for wd in words:
        if len(cur) + len(wd) + (1 if cur else 0) <= width:
            cur = f"{cur} {wd}".strip()
        else:
            rows.append(cur)
            cur = wd
    if cur:
        rows.append(cur)
    if len(rows) > lines:
        rows = rows[:lines]
        rows[-1] = rows[-1][: width - 1].rstrip(" .,") + "…"
    return rows


def ring(cx, cy, r, langs):
    """Language donut: one arc per language, biggest first."""
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])
    o, start = [], -90.0
    circ = 2 * math.pi * r
    o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#1f2633" stroke-width="7"/>')
    for i, (lang, n) in enumerate(top[:5]):
        frac = n / total
        if frac < 0.01:
            continue
        col = LANG_COLORS.get(lang, "#7bc47f")
        dash = max(circ * frac - 1.5, 0.5)
        o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col}" stroke-width="7" '
                 f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate({start:.1f} {cx} {cy})">'
                 f'<animate attributeName="stroke-dasharray" from="0 {circ:.1f}" to="{dash:.1f} {circ:.1f}" '
                 f'dur="1.2s" begin="{i * 0.15:.2f}s" fill="freeze"/></circle>')
        start += 360 * frac
    pct = round(100 * top[0][1] / total) if top else 0
    o.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="{FONT}" font-size="11.5" '
             f'font-weight="700" fill="#e6edf3">{pct}%</text>')
    return "".join(o), (top[0][0] if top else "")


def project_svg(p, now, idx):
    W, H = 440, 168
    glow = ["#2f81f7", "#3fb950", "#a371f7", "#f78166", "#2f81f7", "#3fb950"][idx % 6]
    fresh = (now - dt.datetime.fromisoformat(p["pushed_at"].replace("Z", "+00:00"))).days <= 7
    donut, top_lang = ring(372, 96, 24, p["languages"] or ({p["language"]: 1} if p["language"] else {}))
    star_col = LANG_COLORS.get(top_lang, "#e3b341")
    chips = (p["topics"] or [x for x in [p["language"]] if x])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-label="{esc(p["name"])}: {esc(p["description"])}">',
         "<defs>"
         f'<radialGradient id="g" cx="{"15%" if idx % 2 == 0 else "85%"}" cy="0%" r="80%">'
         f'<stop offset="0" stop-color="{glow}" stop-opacity=".22"/>'
         f'<stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>'
         '<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#111722"/>'
         '<stop offset="1" stop-color="#0c1018"/></linearGradient></defs>',
         "<style>@keyframes cur{0%,49%{opacity:1}50%,100%{opacity:0}}.cu{animation:cur 1.1s steps(1) infinite}"
         "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}.pu{animation:pulse 2s ease-in-out infinite}</style>",
         f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="url(#bg)"/>',
         f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="url(#g)"/>',
         f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="none" stroke="#3b6fd1" stroke-opacity=".75"/>',
         f'<line x1="1" y1="30" x2="{W - 1}" y2="30" stroke="#3b6fd1" stroke-opacity=".45"/>',
         f'<text x="16" y="20" font-family="{FONT}" font-size="10.5" fill="#8b98ad">'
         f'<tspan fill="#58a6ff">•</tspan>  {esc(p["name"])}</text>',
         f'<circle class="{"pu" if fresh else "st0"}" cx="{W - 18}" cy="16" r="4" '
         f'fill="{"#3fb950" if fresh else "#6e7681"}"/>']
    name = p["name"]
    o.append(f'<text x="16" y="58" font-family="{FONT}" font-size="17" font-weight="700" fill="#f0f6fc">'
             f'{esc(name)}<tspan class="cu" fill="#58a6ff" font-weight="400"> _</tspan></text>')
    for i, line in enumerate(wrap(p["description"], 46, 2)):
        o.append(f'<text x="16" y="{80 + i * 16}" font-family="{FONT}" font-size="11" fill="#9aa7b8">{esc(line)}</text>')
    x = 16
    for t in chips:
        w = len(t) * 6.2 + 18
        if x + w > 330:
            break
        o.append(f'<rect x="{x}" y="{112}" width="{w:.0f}" height="18" rx="9" fill="#13233d" stroke="#2f5fa8" stroke-opacity=".8"/>'
                 f'<text x="{x + w / 2:.0f}" y="{124.5}" text-anchor="middle" font-family="{FONT}" font-size="9.5" fill="#79b8ff">{esc(t)}</text>')
        x += w + 6
    o.append(f'<text x="16" y="152" font-family="{FONT}" font-size="11" fill="#8b98ad">'
             f'<tspan fill="{star_col}">★</tspan> {p["stars"]}</text>'
             f'<text x="56" y="152" font-family="{FONT}" font-size="11" fill="#8b98ad">updated {ago(p["pushed_at"], now)}</text>')
    o.append(donut)
    o.append("</svg>")
    return "\n".join(o)


def projects_header_svg(n):
    W, H = 880, 44
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Projects">'
            f'<text x="6" y="24" font-family="{FONT}" font-size="13" letter-spacing="2.5" fill="#58a6ff">PROJECTS.LIST</text>'
            f'<text x="160" y="24" font-family="{FONT}" font-size="11" fill="#8b98ad">./projects.sh --all</text>'
            f'<text x="{W - 6}" y="24" text-anchor="end" font-family="{FONT}" font-size="11" fill="#8b98ad">{n} projects</text>'
            f'<line x1="4" y1="36" x2="{W - 4}" y2="36" stroke="#3b6fd1" stroke-width="1.5" stroke-opacity=".7"/></svg>')


# --------------------------------------------------------------- main
def main():
    ASSETS.mkdir(exist_ok=True)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    now = dt.datetime.now(TZ)
    if os.environ.get("FAKE_NOW"):
        now = dt.datetime.fromisoformat(os.environ["FAKE_NOW"]).replace(tzinfo=TZ)

    for key, fn in (("weather", fetch_weather), ("days", fetch_days), ("langs", fetch_languages), ("projects", fetch_projects)):
        if os.environ.get("OFFLINE"):
            break
        try:
            cache[key] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"{key}: keeping cached value ({e})", file=sys.stderr)
    w = cache.get("weather") or {"temp": 24, "code": 0, "is_day": 0, "cloud": 0, "wind": 0,
                                 "sunrise": now.strftime("%Y-%m-%dT06:40"),
                                 "sunset": now.strftime("%Y-%m-%dT17:50")}
    days = cache.get("days", {})
    langs = cache.get("langs", {})

    today = now.date()
    year_total = sum(v for d, v in days.items() if d.startswith(str(today.year)))
    # weekly totals, oldest first, last 52 weeks ending this week
    sun = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    weeks = []
    for i in range(51, -1, -1):
        ws = sun - dt.timedelta(weeks=i)
        weeks.append((ws, sum(days.get((ws + dt.timedelta(days=j)).isoformat(), 0) for j in range(7))))

    (ASSETS / "scene.svg").write_text(scene_svg(now, w, weeks, year_total))
    (ASSETS / "beds.svg").write_text(beds_svg(langs))
    (ASSETS / "season.svg").write_text(season_svg(days, today, year_total))
    projects = cache.get("projects", [])
    if projects:
        (ASSETS / "projects").mkdir(exist_ok=True)
        (ASSETS / "projects" / "header.svg").write_text(projects_header_svg(len(projects)))
        for i, p in enumerate(projects):
            (ASSETS / "projects" / f"{p['name']}.svg").write_text(project_svg(p, now, i))
    cache["updated"] = now.isoformat(timespec="minutes")
    CACHE.write_text(json.dumps(cache, indent=1, sort_keys=True))
    print("rendered", cache["updated"], WEATHER.get(w["code"]), f'{w["temp"]}C', "year", year_total)


if __name__ == "__main__":
    main()
