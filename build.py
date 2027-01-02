#!/usr/bin/env python3
"""VectorPicks.com static site generator (stdlib only).

Usage:
  python3 build.py              # regenerate public/ from data/
  python3 build.py --validate   # build, then validate feed.xml (+ a test feed with a sample episode)

Inputs (data/):
  site_config.json   base_url, titles, podcast metadata, ga_measurement_id (one place to change the domain)
  ai-picks/*.json    AI chatbot picks per week -> ai-picks.html (+ archive per week)
  weeks/*.json       one file per week (e.g. 2026-w04.json); newest = "latest card"
  ats-tracker.csv    graded picks (synced from tracker_sync_from if that path exists)
  episodes.json      podcast episodes -> episodes.html + feed.xml
  shorts.json        YouTube Shorts list (+ local latest Short, unofficial contest-leader grades)
  methodology.html   methodology body
Static files in assets/ are copied to public/assets/.
The Live Board (live.html) reads /api/odds in the browser and joins it to
public/live-spreads.json, written here from the latest week's card.
"""
import csv, glob, hashlib, html, json, os, re, shutil, subprocess, sys
from datetime import datetime, date, timezone
from email.utils import format_datetime
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "public")
SHOW_TYPES = ["Tuesday Rankings", "Thursday Picks", "Sunday Update", "Sunday Recap"]
TIER_CLASS = {"Best Bet": "bestbet", "Lean": "lean", "Pick": "pick", "Card": "card", "Pass": "pass",
              "Provisional": "provisional", "Conditional": "conditional", "Hold": "hold"}
e = lambda s: html.escape(str(s), quote=True)
# First week that must carry a Vector side on every game. Week 9 Thursday
# stays a historical card and is allowed to keep its original passes.
FULL_CARD_FROM_WEEK = 10
PRIVATE_VIDEO_IDS = {"cXnzFQPN7mE"}
# Inclusive NFL 2026 windows. Gap days before the next window belong to the
# upcoming week, so a Tuesday or Wednesday build does not keep last week as current.
NFL_2026 = [
    (1, date(2026, 9, 9), date(2026, 9, 14)),
    (2, date(2026, 9, 17), date(2026, 9, 21)),
    (3, date(2026, 9, 24), date(2026, 9, 28)),
    (4, date(2026, 10, 1), date(2026, 10, 5)),
    (5, date(2026, 10, 8), date(2026, 10, 12)),
    (6, date(2026, 10, 15), date(2026, 10, 19)),
    (7, date(2026, 10, 22), date(2026, 10, 26)),
    (8, date(2026, 10, 29), date(2026, 11, 2)),
    (9, date(2026, 11, 5), date(2026, 11, 9)),
    (10, date(2026, 11, 12), date(2026, 11, 16)),
    (11, date(2026, 11, 19), date(2026, 11, 23)),
    (12, date(2026, 11, 25), date(2026, 11, 30)),
    (13, date(2026, 12, 3), date(2026, 12, 7)),
    (14, date(2026, 12, 10), date(2026, 12, 14)),
    (15, date(2026, 12, 17), date(2026, 12, 21)),
    (16, date(2026, 12, 24), date(2026, 12, 28)),
    (17, date(2026, 12, 31), date(2027, 1, 4)),
]

def today_pt():
    """Calendar date in Pacific time. VECTORPICKS_TODAY=YYYY-MM-DD overrides the clock for tests."""
    raw = os.environ.get("VECTORPICKS_TODAY", "").strip()
    if raw:
        return date.fromisoformat(raw)
    return datetime.now(ZoneInfo("America/Los_Angeles")).date()

def nfl_week(day):
    """NFL week number for a calendar date, or None outside the 2026 regular season."""
    if not isinstance(day, date):
        day = date.fromisoformat(str(day))
    for i, (week, start, end) in enumerate(NFL_2026):
        if start <= day <= end:
            return week
        nxt = NFL_2026[i + 1][1] if i + 1 < len(NFL_2026) else None
        if day > end and nxt and day < nxt:
            return NFL_2026[i + 1][0]
    return None

def week_window(week, season=2026):
    if int(season) != 2026:
        raise SystemExit(f"no NFL calendar for season {season}")
    for w, start, end in NFL_2026:
        if w == int(week):
            return start, end
    raise SystemExit(f"no 2026 window for week {week}")

def stamp_pt(day):
    return day.strftime("%A, %b %-d, %Y PT")

def load(name):
    with open(os.path.join(DATA, name)) as f:
        return json.load(f)

CFG = load("site_config.json")
BASE = CFG["base_url"].rstrip("/")
ASSET_Q = {}

def sha10(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:10]

def asset(rel):
    rel = rel.lstrip("/")
    q = ASSET_Q.get(rel)
    return f"{rel}?v={q}" if q else rel

def index_assets():
    ASSET_Q.clear()
    base = os.path.join(OUT, "assets")
    for dirpath, _, names in os.walk(base):
        for name in names:
            full = os.path.join(dirpath, name)
            rel = "assets/" + os.path.relpath(full, base).replace(os.sep, "/")
            ASSET_Q[rel] = sha10(full)

def minus(s):  # typographic minus for display
    return re.sub(r"(?<![\w])-(?=\d)", "\u2212", str(s))

# ---------------------------------------------------------------- data
def load_weeks():
    weeks = []
    for p in sorted(glob.glob(os.path.join(DATA, "weeks", "*.json"))):
        w = json.load(open(p))
        w["slug"] = f"card-{w['season']}-w{int(w['week']):02d}"
        weeks.append(w)
    weeks.sort(key=lambda w: (w["season"], w["week"]))
    return weeks

def load_tracker():
    src = CFG.get("tracker_sync_from")
    dst = os.path.join(ROOT, CFG["tracker_csv"])
    # A file on a disconnected box is not a publish. Copy only when a human
    # sets the flag, and the finals check below still has to pass.
    if src and os.path.exists(src):
        if os.environ.get("VECTORPICKS_SYNC_TRACKER") == "1":
            shutil.copyfile(src, dst)
            print(f"tracker sync copied {src} because VECTORPICKS_SYNC_TRACKER=1")
        else:
            print(f"tracker sync ignored ({src}). Committed {CFG['tracker_csv']} is the source.")
    rows = list(csv.DictReader(open(dst, newline="")))
    start = CFG["record_start"]
    out = []
    for r in rows:
        season = int(r.get("Season") or start["season"])
        wk = int(r["Week"])
        if (season, wk) < (start["season"], start["week"]):
            continue
        r["Season"] = season
        r["_res"] = (r.get("ATS Result") or "").strip()
        out.append(r)
    return out

def tally(rows, tier=None):
    t = {"W": 0, "L": 0, "P": 0, "pending": 0}
    for r in rows:
        if tier and r["Tier"] != tier:
            continue
        res = r["_res"]
        if res in ("W", "L", "P"):
            t[res] += 1
        elif res == "pending":
            t["pending"] += 1
    t["units"] = t["W"] - t["L"]
    t["rec"] = f"{t['W']}-{t['L']}-{t['P']}"
    g = t["W"] + t["L"]
    t["pct"] = f"{100*t['W']/g:.1f}%" if g else "\u2014"
    return t

def tracker_index(rows):
    return {(r["Season"], int(r["Week"]), r["Game"]): r for r in rows}

# ---------------------------------------------------------------- layout
NAV = [("index.html", "Home"), ("card.html", "Weekly Card"), ("ai-picks.html", "AI Picks"), ("live.html", "Live Board"),
       ("record.html", "Record"), ("methodology.html", "Methodology"),
       ("episodes.html", "Podcast"), ("shorts.html", "Shorts")]

def gtag_snippet():
    """Standard GA4 gtag snippet, or "" when ga_measurement_id is empty."""
    gid = str(CFG.get("ga_measurement_id") or "").strip()
    if not gid:
        return ""
    if not re.fullmatch(r"G-[A-Z0-9]+", gid):
        raise SystemExit("ga_measurement_id must be a GA4 id like G-XXXXXXXX, or empty")
    return (
        "<!-- Google tag (gtag.js) -->\n"
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>\n'
        "<script>\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        "  function gtag(){dataLayer.push(arguments);}\n"
        "  gtag('js', new Date());\n"
        f"  gtag('config', '{gid}');\n"
        "</script>\n"
    )

def nav_html(active):
    parts = []
    for href, label in NAV:
        cur = ' aria-current="page"' if href == active else ""
        parts.append(f'<a href="{e(href)}"{cur}>{e(label)}</a>')
    yt = CFG.get("youtube_url") or "https://www.youtube.com/@VectorPicks"
    parts.append(f'<a class="nav-yt" href="{e(yt)}" target="_blank" rel="noopener">YouTube</a>')
    return "".join(parts)

def youtube_subscribe():
    base = (CFG.get("youtube_url") or "https://www.youtube.com/@VectorPicks").split("?")[0].rstrip("/")
    return base + "?sub_confirmation=1"

def home_json_ld():
    logo = f"{BASE}/{asset('assets/icon-512.png')}"
    yt = CFG.get("youtube_url") or "https://www.youtube.com/@VectorPicks"
    payload = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "@id": BASE + "/#organization",
                "name": "Vector Picks",
                "url": BASE + "/",
                "logo": logo,
                "sameAs": [yt],
            },
            {
                "@type": "WebSite",
                "@id": BASE + "/#website",
                "name": "Vector Picks",
                "url": BASE + "/",
                "publisher": {"@id": BASE + "/#organization"},
            },
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(payload, separators=(",", ":")) + "</script>\n"

def font_preload():
    rel = "assets/fonts/Anton-Regular.woff2"
    if rel not in ASSET_Q:
        return ""
    return f'<link rel="preload" href="{e(asset(rel))}" as="font" type="font/woff2" crossorigin>\n'

def og_image_meta():
    rel = "assets/og-image.png"
    url = f"{BASE}/{asset(rel)}"
    width, height = 1200, 630
    try:
        from PIL import Image
        path = os.path.join(OUT, rel)
        if os.path.exists(path):
            with Image.open(path) as im:
                width, height = im.size
    except Exception:
        pass
    return (
        f'<meta property="og:image" content="{e(url)}">\n'
        f'<meta property="og:image:width" content="{width}">\n'
        f'<meta property="og:image:height" content="{height}">\n'
        f'<meta property="og:image:alt" content="Vector Picks">\n'
        f'<meta name="twitter:image" content="{e(url)}">\n'
    )

def page(fname, title, body, desc=None, active=None, extra_head=""):
    active = active or fname
    nav = nav_html(active)
    full_title = f"{title} | {CFG['site_name']}" if title else f"{CFG['site_name']} | {CFG['title']}"
    desc = desc or CFG["description"]
    canon = f"{BASE}/" if fname == "index.html" else f"{BASE}/{fname}"
    touch = "assets/apple-touch-icon.png"
    doc = f"""<!doctype html>
<html lang="en">
<head>
{gtag_snippet()}<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canon)}">
<meta property="og:title" content="{e(full_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canon)}">
{og_image_meta()}<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#081834">
{font_preload()}<link rel="icon" href="{e(asset('assets/favicon.png'))}" type="image/png">
<link rel="apple-touch-icon" href="{e(asset(touch))}">
<link rel="manifest" href="site.webmanifest">
<link rel="alternate" type="application/rss+xml" title="{e(CFG['title'])} podcast" href="feed.xml">
<link rel="stylesheet" href="{e(asset('assets/style.css'))}">
{extra_head}</head>
<body>
<div class="topbar"></div>
<header class="site-header">
  <a class="brand" href="index.html">
    <span class="brand-name">VECTOR<b>PICKS</b><small>.com</small></span>
    <span class="brand-tag">AI NFL WEEKLY SELECTIONS</span>
  </a>
  <button class="nav-toggle" aria-expanded="false" aria-controls="nav" aria-label="Menu">&#9776;</button>
  <nav id="nav" class="site-nav">{nav}</nav>
</header>
<main>
{body}
</main>
<footer class="site-footer">
  <div class="rg"><span class="age">21+</span> <span>Entertainment and opinion only. Not betting advice. Gambling problem? Call <a href="tel:18004262537"><b>1-800-GAMBLER</b></a>.</span></div>
  <p>Each page names its own line of record. Every pick is graded at that posted line, flat 1 unit, losses included. <a href="methodology.html#integrity">Integrity rules</a>.</p>
  <p class="small">&copy; {date.today().year} {e(CFG['site_name'])} &middot; {e(CFG['title'])} &middot; <a href="{e(CFG.get('youtube_url',''))}" target="_blank" rel="noopener">YouTube {e(CFG.get('youtube_handle',''))}</a> &middot; <a href="mailto:{e(CFG['email'])}">{e(CFG['email'])}</a> &middot; <a href="feed.xml">Podcast RSS</a></p>
</footer>
<script src="{e(asset('assets/site.js'))}" defer></script>
</body>
</html>
"""
    with open(os.path.join(OUT, fname), "w") as f:
        f.write(doc)

def tier_key(t):
    raw = str(t or "")
    for name in ("Best Bet", "Lean", "Pick", "Card", "Pass", "Provisional", "Conditional", "Hold"):
        if raw == name or raw.startswith(name + " ") or raw.startswith(name + "("):
            return name
    return raw

def tier_badge(t):
    return f'<span class="tier tier-{TIER_CLASS.get(tier_key(t), "card")}">{e(t)}</span>'

def pick5_note(w):
    """Pick 5 line when the week file publishes one. Empty for older cards."""
    p5 = w.get("pick5") or []
    if not p5:
        return ""
    tb = w.get("tiebreaker")
    tb_bit = f" Tiebreaker {e(tb)}." if tb not in (None, "") else ""
    return f'<p class="note">Pick 5: {e(minus(", ".join(str(x) for x in p5)))}.{tb_bit}</p>'

def gap_text(g):
    gap = g.get("edge", g.get("gap")) if isinstance(g, dict) else g
    if gap is None or gap == "":
        return "\u2014"
    n = float(gap)
    tenths = round(n * 10) / 10
    if abs(n - tenths) > 1e-9:
        return f"{n:g}"
    return f"{n:.1f}"

def result_badge(r):
    res = (r or {}).get("_res", "")
    cls = {"W": "win", "L": "loss", "P": "push"}.get(res, "pend")
    label = {"W": "WIN", "L": "LOSS", "P": "PUSH", "n/a": "NO SIDE", "pending": "PENDING", "": "\u2014"}.get(res, res)
    return f'<span class="res res-{cls}">{e(label)}</span>'

def record_box(rows, heading="Tracked weeks"):
    cells = ""
    for label, tier in (("Best Bets", "Best Bet"), ("Leans", "Lean"), ("Card tier", "Card"), ("Full card", None)):
        t = tally(rows, tier)
        u = f"{t['units']:+d}u" if t["units"] else "0u"
        cells += f'<div class="rec-cell"><div class="rec-label">{label}</div><div class="rec-num">{t["rec"]}</div><div class="rec-sub">{u} &middot; {t["pending"]} pending</div></div>'
    s = CFG["record_start"]
    return f'<section class="panel record-box"><h2 class="kicker">{e(heading)}</h2><div class="rec-grid tiers-4">{cells}</div><p class="note">W-L-P at each row\'s posted line, flat 1 unit. Tracked weeks since Week {s["week"]} {s["season"]}. Weeks 1 and 2 are not in this tracker. This is not a full-season total. The full card also counts Hold and Provisional. A pass is not a pick. Pending means the game has not been played. A final with no grade is a gap, not a result. <a href="record.html">Every pick &rarr;</a></p></section>'

def load_rankings(current=None):
    """Latest power-rankings file. None when it is not the file for this calendar week."""
    paths = sorted(glob.glob(os.path.join(DATA, "rankings", "*.json")))
    if not paths:
        return None
    data = json.load(open(paths[-1]))
    rows = data.get("rows") or []
    if len(rows) != 32:
        raise SystemExit(f"rankings have {len(rows)} rows, expected 32")
    if [r.get("rank") for r in rows] != list(range(1, 33)):
        raise SystemExit("rankings are not listed 1 through 32")
    teams = [r.get("team") for r in rows]
    if len(teams) != len(set(teams)):
        raise SystemExit("rankings repeat a team")
    for r in rows:
        if "rating" not in r or "move" not in r or "last_week_rank" not in r or "team" not in r:
            raise SystemExit(f"rankings row {r.get('team')} is missing a field")
    if current is not None and int(data.get("week") or 0) != int(current):
        return None
    return data

def fmt_rating(n):
    return minus(f"{float(n):.1f}")

def fmt_move(n):
    n = int(n)
    if n > 0:
        return f"+{n}", "pos"
    if n < 0:
        return minus(str(n)), "neg"
    return "0", ""

def week_status_html(rankings, rankings_href="index.html#rankings"):
    if not rankings or not rankings.get("status"):
        return ""
    week = int(rankings["week"])
    extra = ""
    byes = rankings.get("byes") or []
    games = rankings.get("games") or []
    if byes:
        extra += f'<p class="note">Byes: {e(", ".join(byes))}.</p>'
    if games:
        items = "".join(f"<li>{e(g)}</li>" for g in games)
        extra += f'<p class="note">Schedule, no sides:</p><ul class="picks">{items}</ul>'
    return (
        f'<section class="panel callout" id="week-{week}-status"><h2>Week {week} <span class="g">status</span></h2>'
        f'<p>{e(rankings["status"])}</p>'
        f'{extra}'
        f'<p class="note">No Week {week} picks, edges, or line comparisons are published here. '
        f'<a href="{e(rankings_href)}">Week {week} power rankings</a>.</p></section>'
    )

def rankings_html(rankings):
    if not rankings:
        return ""
    body = ""
    for r in rankings["rows"]:
        move_txt, cls = fmt_move(r["move"])
        attr = f' class="{cls}"' if cls else ""
        body += (
            f'<tr><td class="rank">{int(r["rank"])}</td><td><b>{e(r["team"])}</b></td>'
            f'<td>{e(fmt_rating(r["rating"]))}</td><td>{int(r["last_week_rank"])}</td>'
            f'<td{attr}>{e(move_txt)}</td></tr>'
        )
    week = int(rankings["week"])
    return (
        f'<section class="panel" id="rankings"><h2>Week {week} <span class="g">power rankings</span></h2>'
        f'<p class="note">{e(rankings.get("label") or "")}</p>'
        f'<div class="table-wrap"><table class="rank-table"><thead><tr>'
        f'<th scope="col">#</th><th scope="col">Team</th><th scope="col">Rating</th>'
        f'<th scope="col">Last week</th><th scope="col">Move</th>'
        f'</tr></thead><tbody>{body}</tbody></table></div>'
        f'<p class="note">{e(rankings.get("note") or "")}</p></section>'
    )

def played_rows(rows, season, week):
    out = []
    for r in rows:
        if r["Season"] != season or int(r["Week"]) != week:
            continue
        if r["Tier"] == "Pass" or str(r["Pick"]).startswith("No side"):
            continue
        out.append(r)
    return out

def rec_text(rs):
    t = tally(rs)
    return t["rec"][:-2] if t["P"] == 0 else t["rec"]

def week16_pending_html(rows):
    pending17 = [r for r in rows if int(r["Week"]) == 17 and r["_res"] == "pending"]
    if pending17:
        best = sum(1 for r in pending17 if r["Tier"] == "Best Bet")
        lean = sum(1 for r in pending17 if r["Tier"] == "Lean")
        card = sum(1 for r in pending17 if r["Tier"] == "Card")
        return f'<p class="note">Week 17 pending: {len(pending17)} ({best} Best Bet, {lean} Lean, {card} Card)</p>'
    pending = [r for r in rows if int(r["Week"]) == 16 and r["_res"] == "pending"]
    if not pending:
        return ""
    best = sum(1 for r in pending if r["Tier"] == "Best Bet")
    card = sum(1 for r in pending if r["Tier"] == "Card")
    return f'<p class="note">Week 16 pending: {len(pending)} ({best} Best Bet, {card} Card)</p>'

def week_final_sentence(rows, season, week):
    """Graded W-L for one week, from the tracker. Empty while a side is still pending."""
    played = played_rows(rows, season, week)
    if not played or any(r["_res"] not in ("W", "L", "P") for r in played):
        return ""
    has_push = any(r["_res"] == "P" for r in played)
    def fmt(group):
        if not group:
            return "0-0-0"
        return tally(group)["rec"] if has_push else rec_text(group)
    parts = []
    for label, tier in (("Best Bets", "Best Bet"), ("Leans", "Lean"), ("Card", "Card")):
        group = [r for r in played if r["Tier"] == tier]
        if group or tier == "Best Bet":
            parts.append(f"{label} {fmt(group)}")
    full = tally(played)["rec"] if has_push else rec_text(played)
    text = f"Week {int(week)} final {full} ({', '.join(parts)})."
    buf = next((r for r in played if r["Game"] == "BUF@MIN"), None)
    if buf and buf["_res"] == "L":
        text += f' {buf["Pick"]} {buf["Line"]} is a loss, {buf["Final Score"]}.'
    return text

def published_pass_sentence(w):
    """Name a week's published passes. A full card has none."""
    if int((w or {}).get("week") or 0) == 9:
        return " NYJ @ KC and LV @ SF stayed passes with no pregame side."
    return ""

def week_record_label(wt):
    """Big number on the current card. Pending while nothing has been graded."""
    if wt["W"] + wt["L"] + wt["P"] == 0 and wt["pending"]:
        return "Pending"
    return wt["rec"][:-2] if wt["P"] == 0 else wt["rec"]

def tnf_row_for(w, tidx):
    tnf = (w or {}).get("tnf") or {}
    gid = re.sub(r"[^A-Z@]", "", (tnf.get("game") or "").upper())
    if not gid or not tidx:
        return None
    return tidx.get((w["season"], int(w["week"]), gid))

def tnf_html(w, row=None):
    tnf = (w or {}).get("tnf") or {}
    if not tnf.get("pick"):
        return ""
    grade = ""
    if row and row.get("_res") in ("W", "L", "P"):
        grade = f'<p>Result {result_badge(row)} {e(row.get("Final Score") or "")}.</p>'
    elif row and row.get("_res") == "pending":
        grade = '<p>Result <span class="res res-pend">PENDING</span>.</p>'
    note = (tnf.get("note") or "").strip()
    note_html = f'<p class="note">{e(note)}</p>' if note else ""
    history = (tnf.get("tuesday_view") or "").strip()
    history_html = f'<p class="note">{e(history)}</p>' if history else ""
    approx = "approximately " if tnf.get("approximate") else ""
    return (
        f'<div class="callout" id="tnf"><p class="kicker">Thursday night</p>'
        f'<p><b>{e(minus(tnf.get("pick") or ""))}</b> {tier_badge(tnf.get("tier") or "")} '
        f'{e(tnf.get("game") or "")}. Kickoff {e(tnf.get("kickoff_pt") or "")}. '
        f'Westgate {e(minus(tnf.get("westgate") or ""))}.</p>'
        f'<p class="note">Our Spread {approx}{e(minus(tnf.get("our_spread") or ""))}. '
        f'{"Edge" if int((w or {}).get("week") or 0) >= 16 else "Gap"} {approx}{gap_text({"gap": tnf.get("gap")})}.</p>'
        f'{note_html}{history_html}{grade}</div>\n'
    )

def feature_row_for(w, tidx, key):
    block = (w or {}).get(key) or {}
    gid = re.sub(r"[^A-Z@]", "", (block.get("game") or "").upper())
    if not gid or not tidx:
        return None
    return tidx.get((w["season"], int(w["week"]), gid))

def saturday_home_headline(w):
    saturday = (w or {}).get("saturday_update") or {}
    heading = (saturday.get("best_bets_heading") or "").strip()
    if not heading:
        return ""
    return f'<p class="note" id="saturday-headline">{e(heading)}</p>\n'

def highlight_html(w, row=None):
    """Top callout for a week whose featured game is not Thursday night."""
    block = (w or {}).get("highlight") or {}
    if not block.get("pick"):
        return ""
    grade = ""
    if row and row.get("_res") in ("W", "L", "P"):
        grade = f'<p>Result {result_badge(row)} {e(row.get("Final Score") or "")}.</p>'
    elif row and row.get("_res") == "pending":
        grade = '<p>Result <span class="res res-pend">PENDING</span>.</p>'
    note = (block.get("note") or "").strip()
    note_html = f'<p class="note">{e(note)}</p>' if note else ""
    kicker = block.get("kicker") or "Tonight"
    return (
        f'<div class="callout" id="highlight"><p class="kicker">{e(kicker)}</p>'
        f'<p><b>{e(minus(block.get("pick") or ""))}</b> {tier_badge(block.get("tier") or "")} '
        f'{e(block.get("game") or "")}. Kickoff {e(block.get("kickoff_pt") or block.get("when") or "")}. '
        f'Westgate {e(minus(block.get("westgate") or ""))}.</p>'
        f'<p class="note">Our Spread {e(minus(block.get("our_spread") or ""))}. '
        f'Gap {gap_text({"gap": block.get("gap")})}.</p>'
        f'{note_html}{grade}</div>\n'
    )

def best_bets_home(s, items_html):
    """Empty Best Bets render as a heading plus the week's note.

    best_bets_heading overrides the default label. Earlier weeks leave it unset.
    A heading on a non-empty list names the preserved card, so a later Saturday
    section with no Best Bet is not read as a second Best Bet.
    """
    note = (s.get("best_bets_note") or "").strip()
    note_html = f'<p class="note">{e(note)}</p>\n' if note else ""
    bets = s.get("best_bets") or []
    custom = (s.get("best_bets_heading") or "").strip()
    if not bets:
        heading = custom or "No Best Bets"
        return f'<p class="kicker">{e(heading)}</p>\n{note_html}'
    if custom:
        kicker = custom
    else:
        noun = "Best Bet" if len(bets) == 1 else "Best Bets"
        kicker = f"{len(bets)} {noun}"
    return f'<p class="kicker">{e(kicker)}</p><ul class="picks big">{items_html}</ul>\n{note_html}'

def stated_record(text):
    parts = str(text or "").split("-")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        return f"{parts[0]}-{parts[1]}-0"
    return str(text or "")

def tracker_mismatch_note(rows, saturday, week=None):
    """Say when the audited box differs from the Saturday statement. Do not rewrite the box.

    A statement labeled through Thursday or TNF is that morning's record, not a
    competing full-week tally, so a later grade does not print a mismatch.
    Archived weeks keep the mismatch note they already published.
    """
    stated = (saturday or {}).get("season_tracker") or {}
    if not rows or not stated:
        return ""
    if re.search(r"through thursday|through tnf", stated.get("note") or "", re.I):
        return ""
    current = nfl_week(today_pt())
    if week is not None and current and int(week) != int(current):
        return None
    pairs = (
        ("Best Bets", "Best Bet", stated.get("best_bets")),
        ("Leans", "Lean", stated.get("leans")),
        ("Card tier", "Card", stated.get("card_tier")),
        ("Full card", None, stated.get("full_card")),
    )
    diffs = []
    for label, tier, raw in pairs:
        if not raw:
            continue
        site = tally(rows, tier)["rec"]
        if site != stated_record(raw):
            diffs.append(f"{label} {site} on this page, {raw} in that statement")
    if not diffs:
        return ""
    return (
        '<p class="note">The Tracked weeks box on this page counts audited rows only. '
        "It was not rewritten to the Saturday statement. "
        + e("; ".join(diffs))
        + ".</p>\n"
    )

def saturday_legacy_html(saturday):
    items = "".join(f"<li>{e(x)}</li>" for x in saturday.get("items") or [])
    related_items = saturday.get("related") or []
    related = "".join(f'<p class="note">{e(x)}</p>\n' for x in related_items)
    folded = "These notes are not folded into the graded rows." if not saturday.get("folded_into_grades") else ""
    extra = f"\n{related}" if related_items else ""
    return f'''<section class="panel callout"><h2>Saturday update, separate from the original card</h2>
<p class="note">As of {e(saturday.get("as_of",""))}. Source: {e(saturday.get("source",""))}. {e(folded)}</p>
<ul class="picks">{items}</ul>{extra}</section>'''

def saturday_gap(gap):
    """One decimal when the source is on a tenth. Keep 2.45 as 2.45."""
    g = float(gap)
    if abs(g - round(g, 1)) < 1e-9:
        return f"{g:.1f}"
    return f"{g:.2f}".rstrip("0").rstrip(".")

def saturday_row_note(raw):
    return str(raw[9]).strip() if len(raw) > 9 else ""

def saturday_row_kickoff(raw):
    return str(raw[10]).strip() if len(raw) > 10 else ""

def saturday_row_result(raw):
    """Optional result and final appended after the Saturday row. Empty when absent."""
    if len(raw) >= 12 and str(raw[11]).strip().upper() in ("WIN", "LOSS", "PUSH", "PENDING"):
        res = str(raw[11]).strip().upper()
        final = str(raw[12]).strip() if len(raw) > 12 else ""
        return res, final
    return "", ""

def saturday_shows_results(saturday):
    return any(saturday_row_result(raw)[0] for raw in saturday.get("card") or [])

def saturday_shows_notes(saturday):
    return any(saturday_row_note(raw) for raw in saturday.get("card") or [])

def saturday_shows_kickoff(saturday):
    return any(saturday_row_kickoff(raw) for raw in saturday.get("card") or [])

def saturday_prior_name(saturday):
    """The card this Saturday note sits beside. Week 12 is Wednesday; earlier weeks are Thursday."""
    name = str((saturday or {}).get("prior_card") or "Thursday").strip()
    return name or "Thursday"

def saturday_card_rows(saturday):
    body = ""
    show_note = saturday_shows_notes(saturday)
    show_kick = saturday_shows_kickoff(saturday)
    show_res = saturday_shows_results(saturday)
    prior = saturday_prior_name(saturday)
    for raw in saturday.get("card") or []:
        if len(raw) < 9:
            raise SystemExit("Saturday card row is short")
        game, westgate, our, pick, gap, tier, thu_pick, thu_tier, thu_gap = raw[:9]
        note = saturday_row_note(raw)
        model_only = (
            str(tier).strip().lower() == "model only"
            or "not a recommendation" in note.lower()
            or "never recommended" in note.lower()
            or "never recommended" in str(tier).lower()
        )
        cls = "card model-only" if model_only else TIER_CLASS.get(tier_key(tier), "card")
        changed = (not model_only) and (thu_tier != tier or thu_pick != pick)
        mark = " changed" if changed else ""
        note_cell = f'<td class="note-cell" data-l="Note">{e(note)}</td>' if show_note else ""
        kick_cell = f'<td data-l="Kickoff">{e(saturday_row_kickoff(raw))}</td>' if show_kick else ""
        res_cell = ""
        if show_res:
            res, final = saturday_row_result(raw)
            res_cls = {"WIN": "win", "LOSS": "loss", "PUSH": "push"}.get(res, "pend")
            score = f'<span class="sub">{e(final)}</span>' if final else ""
            res_cell = f'<td data-l="Result"><span class="res res-{res_cls}">{e(res or "—")}</span>{score}</td>'
        body += (
            f'<tr class="t-{cls}{mark}">'
            f'<td class="game" data-l="Game"><b>{e(minus(game))}</b></td>'
            f"{kick_cell}"
            f'<td data-l="Westgate">{e(minus(westgate))}</td>'
            f'<td data-l="Our Spread"><b>{e(minus(our))}</b></td>'
            f'<td data-l="Saturday pick" class="pick">{e(minus(pick))}</td>'
            f'<td data-l="Gap" class="gap">{saturday_gap(gap)}</td>'
            f'<td data-l="Tier">{tier_badge(tier)}</td>'
            f'<td data-l="{e(prior)} pick">{e(minus(thu_pick))}</td>'
            f'<td data-l="{e(prior)} tier">{tier_badge(thu_tier)}</td>'
            f'<td data-l="{e(prior)} gap" class="gap">{saturday_gap(thu_gap)}</td>'
            f"{note_cell}"
            f"{res_cell}"
            f"</tr>"
        )
    return body

def early_results_html(saturday):
    items = saturday.get("early_results") or []
    if not items:
        return ""
    prior = saturday_prior_name(saturday)
    bits = ""
    for item in items:
        res = item.get("result") or ""
        res_cls = {"WIN": "win", "LOSS": "loss", "PUSH": "push"}.get(res, "pend")
        pick = item.get("wednesday_pick") or item.get("thursday_pick") or ""
        note = (item.get("note") or "").strip()
        note_bit = f" {e(note)}" if note else ""
        bits += (
            f"<li>{e(item.get('game') or '')}: {e(prior)} pick "
            f"{e(minus(pick))} {tier_badge(item.get('tier') or '')} "
            f'<span class="res res-{res_cls}">{e(res)}</span>. '
            f"Final {e(item.get('final') or '')}.{note_bit}</li>"
        )
    source = (saturday.get("early_results_source") or "").strip()
    source_html = f'<p class="note">{e(source)}.</p>\n' if source else ""
    return f'<h3>Early results</h3><ul class="picks">{bits}</ul>\n{source_html}'

def saturday_section_html(w, rows=None):
    saturday = w.get("saturday_update") or {}
    if not saturday:
        return ""
    if not saturday.get("card"):
        return saturday_legacy_html(saturday)
    week = int(w["week"])
    title = saturday.get("title") or f"Week {week} Saturday update"
    prior = saturday_prior_name(saturday)
    folded = "These notes are not folded into the graded rows." if not saturday.get("folded_into_grades") else ""
    vid = yt_id(saturday.get("video_url") or "")
    if saturday.get("video_url"):
        assert_public_video(vid, f"week {week} Saturday update")
    tnf = saturday.get("tnf_result") or {}
    tnf_bit = ""
    if tnf:
        res_cls = {"WIN": "win", "LOSS": "loss", "PUSH": "push"}.get(tnf.get("result"), "pend")
        note = (tnf.get("note") or "").strip()
        note_bit = f" {e(note)}" if note else ""
        tnf_bit = (
            f'<p><b>{"Thursday night" if int(w.get("week") or 0) >= 16 else "TNF"} {e(minus(tnf.get("thursday_pick") or tnf.get("wednesday_pick") or ""))}</b> '
            f'{tier_badge(tnf.get("tier") or "")} {e(tnf.get("game") or "")}: '
            f'<span class="res res-{res_cls}">{e(tnf.get("result") or "")}</span>. '
            f'Final {e(tnf.get("final") or "")}.{note_bit} '
            f'Westgate {e(minus(tnf.get("westgate") or ""))}. '
            f'Source: {e(tnf.get("source") or "")}.</p>\n'
        )
    changes = saturday.get("changes") or {}
    change_items = ""
    for ch in changes.get("side_changes") or []:
        tier_bit = f', {e(ch.get("tier") or "")}' if ch.get("tier") else ""
        change_items += (
            f'<li>{e(ch.get("game") or "")}: {e(minus(ch.get("from") or ""))} to '
            f'{e(minus(ch.get("to") or ""))}{tier_bit}. {e(ch.get("reason") or "")}</li>'
        )
    for ch in changes.get("tier_changes") or []:
        change_items += (
            f'<li>{e(ch.get("game") or "")}: {e(ch.get("from") or "")} to {e(ch.get("to") or "")}. '
            f'{e(ch.get("reason") or "")}</li>'
        )
    if changes.get("note"):
        change_items += f'<li>{e(changes["note"])}</li>'
    bet_items = "".join(f"<li>{e(minus(x))}</li>" for x in saturday.get("best_bets") or [])
    bet_note = (saturday.get("best_bets_note") or "").strip()
    bet_note_html = f'<p class="note">{e(bet_note)}</p>\n' if bet_note else ""
    if saturday.get("best_bets"):
        heading = (saturday.get("best_bets_heading") or "Best Bets").strip() or "Best Bets"
        bets_html = f'<h3>{e(heading)}</h3><ul class="picks big">{bet_items}</ul>\n{bet_note_html}'
    else:
        heading = (saturday.get("best_bets_heading") or "No Best Bets").strip() or "No Best Bets"
        bets_html = f'<h3>{e(heading)}</h3>\n{bet_note_html}' if bet_note_html else f'<h3>{e(heading)}</h3>'
    top_plays = saturday.get("top_plays") or []
    top_html = ""
    if top_plays:
        top_items = "".join(f"<li>{e(minus(x))}</li>" for x in top_plays)
        top_html = f'<h3>Top plays</h3><ul class="picks">{top_items}</ul>\n'
    leans = "".join(f"<li>{e(minus(x))}</li>" for x in saturday.get("leans") or [])
    if leans:
        leans_html = f'<h3>Leans</h3><ul class="picks">{leans}</ul>\n'
    else:
        lean_note = (saturday.get("leans_note") or "").strip()
        leans_html = f'<h3>Leans</h3><p class="note">{e(lean_note)}</p>\n' if lean_note else ""
    picks = "".join(f"<li>{e(minus(x))}</li>" for x in saturday.get("picks") or [])
    picks_html = f'<h3>Picks</h3><ul class="picks">{picks}</ul>\n' if picks else ""
    kickoffs = saturday.get("schedule_kickoffs_pt") or {}
    kick_html = ""
    if kickoffs:
        bits = []
        for label, key in (("Saturday", "saturday"), ("Sunday", "sunday"), ("Monday", "monday")):
            items = kickoffs.get(key) or []
            if items:
                bits.append(f"{label}: {', '.join(str(x) for x in items)}")
        if bits:
            kick_html = f'<p class="note">Kickoffs, PT. {e("; ".join(bits))}.</p>\n'
    model_only = saturday.get("model_only_not_recommended") or []
    model_html = ""
    if model_only:
        model_html = (
            f'<p class="note">{e(model_only_label(w))}: '
            f'{e(minus(", ".join(str(x) for x in model_only)))}. '
            'Not a Best Bet or a Lean.</p>\n'
        )
    flags = saturday.get("flags") or {}
    if isinstance(flags, dict):
        flag_html = "".join(f"<li>{e(k)}: {e(v)}</li>" for k, v in flags.items())
    else:
        flag_html = "".join(f"<li>{e(x)}</li>" for x in flags)
    injuries = "".join(f"<li>{e(x)}</li>" for x in saturday.get("key_injuries_official") or [])
    tracker = saturday.get("season_tracker") or {}
    wtd = saturday.get("week_to_date") or {}
    recap = saturday.get("week9_recap") or {}
    passes = ", ".join(recap.get("passes_ungraded") or [])
    video = saturday.get("video_url") or ""
    thu_video = saturday.get("prior_video_url") or saturday.get("thursday_video_url") or ""
    prior_short_label = saturday.get("prior_short_label") or "Thursday Short"
    video_html = ""
    if video:
        video_html += (
            f'<p class="note">Saturday Short: <a href="{e(video)}" target="_blank" rel="noopener">'
            f'{e(saturday.get("video_title") or video)}</a>.</p>\n'
        )
    if thu_video:
        video_html += (
            f'<p class="note">{e(prior_short_label)}: <a href="{e(thu_video)}" target="_blank" rel="noopener">'
            f'{e(thu_video)}</a>.</p>\n'
        )
    leaders_video = saturday.get("leaders_video_url") or ""
    if leaders_video:
        leaders_vid = yt_id(leaders_video)
        if leaders_vid:
            assert_public_video(leaders_vid, f"week {week} leaders short")
        video_html += (
            f'<p class="note">SuperContest Leaders Short: <a href="{e(leaders_video)}" target="_blank" rel="noopener">'
            f'{e(saturday.get("leaders_video_title") or leaders_video)}</a>.</p>\n'
        )
    if saturday.get("leaders_video_note"):
        video_html += f'<p class="note">{e(saturday["leaders_video_note"])}</p>\n'
    rec_html = ""
    if tracker:
        tracker_note = tracker.get("note") or ""
        if re.search(r"through friday", tracker_note, re.I):
            span = f"Weeks 3-{week} through Friday"
        elif re.search(r"\bcomplete\b", tracker_note, re.I):
            span = f"Weeks 3-{week} complete"
        elif week == 10:
            span = "Weeks 3-10 through TNF"
        else:
            span = f"Weeks 3-{week} through TNF"
        rec_html += (
            f"<p>Stated tracker, {span}: "
            f'Best Bets {e(tracker.get("best_bets") or "")}. '
            f'Leans {e(tracker.get("leans") or "")}. '
            f'Card tier {e(tracker.get("card_tier") or "")}. '
            f'Full card {e(tracker.get("full_card") or "")}. '
            f'{e(tracker.get("note") or "")}</p>\n'
        )
    if wtd:
        card_bit = f' Card {e(wtd.get("card"))}.' if wtd.get("card") else ""
        picks_bit = f' Picks {e(wtd.get("picks"))}.' if wtd.get("picks") else ""
        leans_bit = f' Leans {e(wtd.get("leans"))}.' if wtd.get("leans") else ""
        rec_html += (
            f'<p>Week {week} to date: {e(wtd.get("graded") or "")} graded. '
            f'Full card {e(wtd.get("full_card") or "")}.{card_bit}{picks_bit}'
            f'{leans_bit} '
            f'Best Bets {e(wtd.get("best_bets") or "")}.</p>\n'
        )
    if recap:
        rec_html += (
            f'<p>Week 9 recap: full card {e(recap.get("full_card") or "")}, '
            f'Best Bets {e(recap.get("best_bets") or "")}, '
            f'Leans {e(recap.get("leans") or "")}. '
            f'{e(recap.get("mnf") or "")}. '
            f'Passes left ungraded: {e(passes)}.</p>\n'
        )
    kick_head = '<th scope="col">Kickoff</th>' if saturday_shows_kickoff(saturday) else ""
    head = (
        f'<th scope="col">Game</th>{kick_head}<th scope="col">Westgate</th><th scope="col">Our Spread</th>'
        f'<th scope="col">Saturday pick</th><th scope="col">{"Edge" if week >= 16 else "Gap"}</th><th scope="col">Tier</th>'
        f'<th scope="col">{e(prior)} pick</th><th scope="col">{e(prior)} tier</th><th scope="col">{e(prior)} gap</th>'
    )
    if saturday_shows_notes(saturday):
        head += '<th scope="col">Note</th>'
    if saturday_shows_results(saturday):
        head += '<th scope="col">Result</th>'
    early_html = early_results_html(saturday)
    if prior == "Thursday":
        column_note = f"{prior} pick, tier, and gap stay in the last three columns."
    else:
        column_note = f"{prior} pick, tier, and gap stay in the columns after Tier."
    return f'''<section class="panel callout saturday-update" id="week-{week}-saturday"><h2>{e(title)}</h2>
<p class="note">As of {e(saturday.get("as_of",""))}. Line of record: {e(saturday.get("line_of_record",""))}. {e(folded)} The {e(prior)} card is preserved unchanged.</p>
<p class="note">{e(saturday.get("model_note",""))}</p>
{early_html}{tnf_bit}{bets_html}
{picks_html}{leans_html}{top_html}{model_html}{kick_html}<h3>Changes from {e(prior)}</h3><ul class="picks">{change_items}</ul>
<h3>Saturday card</h3>
<p class="note">Separate from the {e(prior)} card. {e(column_note)}</p>
<div class="table-wrap"><table class="card-table"><thead><tr>{head}</tr></thead><tbody>{saturday_card_rows(saturday)}</tbody></table></div>
<h3>Flags</h3><ul class="picks">{flag_html}</ul>
<h3>Key injuries, official</h3><ul class="picks">{injuries}</ul>
{rec_html}{(tracker_mismatch_note(rows, saturday, week) or "")}{video_html}<p class="note">{e(saturday.get("disclaimer",""))}</p>
</section>'''

def leaders_text(w):
    block = (w or {}).get("westgate_leaders") or {}
    sc = block.get("supercontest") or []
    gold = block.get("gold") or []
    if not sc and not gold:
        return ""
    def fmt(rows):
        bits = []
        for row in rows:
            extra = f"; {row[3]}" if len(row) > 3 and str(row[3]).strip() else ""
            bits.append(f"{row[0]} {row[1]} ({row[2]}{extra})")
        return "; ".join(bits)
    crowd = block.get("crowd_top5") or block.get("crowd_top5_w10") or {}
    status = (block.get("status") or "").strip()
    # Week 10's published sentence stays word for word. Later cards use their status.
    if status.lower() == "official westgate week 9 standings" or not status:
        lead = "Official Westgate standings after Week 9"
    else:
        lead = status[0].upper() + status[1:].rstrip(".")
    gold_status = (block.get("gold_status") or "").strip()
    shared_w14 = (block.get("sc_top5_shared_picks_w14") or "").strip()
    shared_w13 = (block.get("sc_top5_shared_picks_w13") or "").strip()
    shared = (block.get("sc_top5_shared_picks_w12") or "").strip()
    if shared_w14:
        crowd_sentence = f"SuperContest top 5 shared picks in Week 14: {shared_w14}. "
    elif shared_w13:
        crowd_sentence = f"SuperContest top 5 shared picks in Week 13: {shared_w13}. "
    elif shared:
        crowd_sentence = f"SuperContest top 5 shared picks in Week 12: {shared}. "
    elif crowd.get("sc") or crowd.get("gold"):
        crowd_sentence = (
            f"The crowd top 5 went {crowd.get('sc', '')} in the SuperContest and {crowd.get('gold', '')} in Gold. "
        )
    else:
        crowd_sentence = ""
    gold_note = (block.get("gold_note") or "").strip()
    gold_note_sentence = f"{gold_note} " if gold_note else ""
    if gold_status:
        gold_lead = gold_status[0].upper() + gold_status[1:].rstrip(".")
        return (
            f"{lead}: "
            f"SuperContest {fmt(sc)}. "
            f"{gold_lead}: SuperContest Gold {fmt(gold)}. "
            f"{gold_note_sentence}"
            f"{crowd_sentence}"
            "These standings are not Vector picks."
        )
    return (
        f"{lead}: "
        f"SuperContest {fmt(sc)}. "
        f"SuperContest Gold {fmt(gold)}. "
        f"{gold_note_sentence}"
        f"{crowd_sentence}"
        "These standings are not Vector picks."
    )

def leaders_html(w):
    text = leaders_text(w)
    if not text:
        return ""
    return f'<p class="note" id="westgate-leaders">{e(text)}</p>\n'

def changes_since_tuesday_html(w):
    """Thursday note for a card that replaces a Tuesday provisional board. Empty on older weeks."""
    items = (w or {}).get("changes_since_tuesday") or []
    if not items:
        return ""
    bits = "".join(f"<li>{e(minus(x))}</li>" for x in items)
    prov = ((w or {}).get("line_provenance_note") or "").strip()
    prov_html = f'<p class="note">{e(prov)}</p>\n' if prov else ""
    return (
        f'<section class="panel" id="changes-since-tuesday"><h2>Changes <span class="g">since Tuesday</span></h2>'
        f'{prov_html}<ul class="picks">{bits}</ul></section>\n'
    )

def prior_recap_html(w):
    recap = (w or {}).get("prior_recap") or {}
    if not recap:
        return ""
    return (
        f'<section class="panel" id="week-{int(recap["week"])}-recap">'
        f'<h2>Week {int(recap["week"])} <span class="g">recap</span></h2>'
        f'<p>{e(recap.get("text") or "")}</p>'
        f'{leaders_html(w)}</section>\n'
    )

def short_placeholder_html(w):
    """Visible placeholder when this week's Short is built but not uploaded."""
    saturday = (w or {}).get("saturday_update") or {}
    sat_text = (saturday.get("video_placeholder") or "").strip()
    if sat_text and not yt_id(saturday.get("video_url") or ""):
        return f'<p class="note" id="week-short-placeholder">{e(sat_text)}</p>\n'
    text = ((w or {}).get("short_placeholder") or "").strip()
    url = (w or {}).get("video_url") or ((w or {}).get("short") or {}).get("youtube_url") or (w or {}).get("youtube_short_url")
    if text and not yt_id(url or ""):
        return f'<p class="note" id="week-short-placeholder">{e(text)}</p>\n'
    return ""

def card_short_html(w):
    short = (w or {}).get("short") or {}
    # video_url is the Thursday Short slot. Empty or null renders nothing.
    url = (w or {}).get("video_url") or short.get("youtube_url") or ""
    placeholder = short_placeholder_html(w)
    if placeholder and not yt_id(url):
        return placeholder
    vid = yt_id(url)
    saturday = (w or {}).get("saturday_update") or {}
    sat_url = saturday.get("video_url") or ""
    sat_vid = yt_id(sat_url)
    # Week 11 sets latest_on_card so the Saturday Short is the card's Latest Short.
    # Week 10 leaves it unset, and the hero stays the Thursday Short.
    if saturday.get("latest_on_card") and sat_vid:
        assert_public_video(sat_vid, f"week {w.get('week')} card")
        title = saturday.get("video_title") or "YouTube Short"
        html = ""
        if saturday.get("embed_on_card"):
            html += yt_facade({"youtube_url": sat_url, "title": title})
        html += f'<p class="note">Latest Short: <a href="{e(sat_url)}" target="_blank" rel="noopener">{e(title)}</a>.</p>\n'
        if vid and vid != sat_vid:
            assert_public_video(vid, f"week {w.get('week')} card")
            prior_short_label = saturday.get("prior_short_label") or "Thursday Short"
            thu_title = short.get("title") or prior_short_label
            html += f'<p class="note">{e(prior_short_label)}: <a href="{e(url)}" target="_blank" rel="noopener">{e(thu_title)}</a>.</p>\n'
        return html
    if saturday.get("latest_on_card") and placeholder:
        html = placeholder
        if vid:
            assert_public_video(vid, f"week {w.get('week')} card")
            prior_short_label = saturday.get("prior_short_label") or "Thursday Short"
            thu_title = short.get("title") or prior_short_label
            html += f'<p class="note">{e(prior_short_label)}: <a href="{e(url)}" target="_blank" rel="noopener">{e(thu_title)}</a>.</p>\n'
        return html
    if not vid:
        return ""
    assert_public_video(vid, f"week {w.get('week')} card")
    title = short.get("title") or "YouTube Short"
    return f'<p class="note">Latest Short: <a href="{e(url)}" target="_blank" rel="noopener">{e(title)}</a>.</p>\n'

def model_only_label(w):
    if int((w or {}).get("week") or 0) >= 16:
        return "model side only, never recommended"
    return "Model side only, not a recommendation"

def week_uses_edge_table(w):
    return int((w or {}).get("week") or 0) >= 16

def edge_card_table_html(w, tidx):
    """Week 16 card table: Game, Westgate line, Our Spread, Pick, Edge, Tier, Predicted score, Note."""
    line_col = w.get("line_column") or "Westgate"
    rows = ""
    for g in w["games"]:
        our = g.get("our") or ""
        approx = "approx. " if g.get("approximate") else ""
        our_cell = f"<b>{approx}{e(minus(our))}</b>" if str(our).strip() else "\u2014"
        cls = TIER_CLASS.get(tier_key(g.get("tier")), "card")
        pick_html = e(minus(g["pick"]))
        tier_html = tier_badge(tier_key(g.get("tier")) if g.get("model_only") else g["tier"])
        if g.get("model_only"):
            cls += " model-only"
            pick_html += f'<span class="sub">{e(model_only_label(w))}</span>'
        predicted = (g.get("predicted_score") or "").strip() or "\u2014"
        rows += f"""<tr class="t-{cls}">
<td class="game"><b>{e(g['label'])}</b><span class="sub">{e(g['day'])} {e(g['date'][5:].replace('-','/'))}</span></td>
<td data-l="{e(line_col)} line">{e(minus(g['westgate']))}</td>
<td data-l="Our Spread">{our_cell}</td>
<td data-l="Pick" class="pick">{pick_html}</td>
<td data-l="Edge" class="gap">{approx}{gap_text(g)}</td>
<td data-l="Tier">{tier_html}</td>
<td data-l="Predicted score">{e(predicted)}</td>
<td class="note-cell" data-l="Note">{e(minus(g['note']))}</td>
</tr>"""
    return (
        f'<section class="panel full-span" id="week-{int(w["week"])}-card-table"><h2>Full card</h2>'
        f'<p class="note"><b>{e(line_col)} line</b> = contest line of record. '
        f'<b>Edge</b> = points between the {e(line_col)} line and Our Spread, toward the card side. '
        f'{e(w.get("hfa_note") or "")}</p>'
        f'<div class="table-wrap"><table class="card-table"><thead><tr>'
        f'<th scope="col">Game</th><th scope="col">{e(line_col)} line</th><th scope="col">Our Spread</th>'
        f'<th scope="col">Pick</th><th scope="col">Edge</th><th scope="col">Tier</th>'
        f'<th scope="col">Predicted score</th><th scope="col">Note</th>'
        f'</tr></thead><tbody>{rows}</tbody></table></div></section>'
    )

def top5_html(w):
    items = (w or {}).get("top5") or []
    if not items:
        return ""
    note = ((w or {}).get("top5_note") or "").strip()
    note_html = f'<p class="note">{e(note)}</p>' if note else ""
    bits = "".join(f"<li>{e(minus(x))}</li>" for x in items)
    return (
        f'<section class="panel full-span" id="week-{int(w["week"])}-top5"><h2>Ranked <span class="g">top 5</span></h2>'
        f'<ol class="picks">{bits}</ol>{note_html}</section>\n'
    )

def picks_panel_html(w):
    picks = ((w or {}).get("summary") or {}).get("picks") or []
    if not picks:
        return ""
    bits = "".join(f"<li>{e(minus(x))}</li>" for x in picks)
    return f'<div class="panel"><h2>{tier_badge("Pick")} Picks</h2><ul class="picks">{bits}</ul></div>'

# ---------------------------------------------------------------- pages
def build_card(w, tidx, fname, preface=""):
    line_col = w.get("line_column") or "Westgate"
    rows = ""
    for g in w["games"]:
        tr = tidx.get((w["season"], w["week"], g["game"]))
        score = e(tr["Final Score"]) if tr and tr.get("Final Score") else ""
        our = g.get("our") or ""
        our_cell = f"<b>{e(minus(our))}</b>" if str(our).strip() else "\u2014"
        cls = TIER_CLASS.get(tier_key(g['tier']), 'card')
        pick_html = e(minus(g['pick']))
        if g.get("model_only"):
            cls += " model-only"
            pick_html += f'<span class="sub">{e(model_only_label(w))}</span>'
        rows += f"""<tr class="t-{cls}">
<td class="game"><b>{e(g['label'])}</b><span class="sub">{e(g['day'])} {e(g['date'][5:].replace('-','/'))}</span></td>
<td data-l="{e(line_col)}">{e(minus(g['westgate']))}</td>
<td data-l="Market" class="muted">{e(minus(g.get('market') or ''))}</td>
<td data-l="Our Spread">{our_cell}</td>
<td data-l="Gap" class="gap">{gap_text(g)}</td>
<td data-l="Tier">{tier_badge(g['tier'])}</td>
<td data-l="Card side" class="pick">{pick_html}</td>
<td data-l="Result">{result_badge(tr)}{f'<span class="sub">{score}</span>' if score else ''}</td>
<td class="note-cell" data-l="Why">{e(minus(g['note']))}</td>
</tr>"""
    pw = ""
    for i, (team, h, d, a, why) in enumerate(sorted(w.get("powers", []), key=lambda x: -x[3]), 1):
        dcls = "neg" if d < 0 else ("pos" if d > 0 else "")
        pw += f'<tr><td class="rank">{i}</td><td><b>{e(team)}</b></td><td>{minus(f"{h:+.1f}")}</td><td class="{dcls}">{minus(f"{d:+.1f}") if d else "0"}</td><td><b>{minus(f"{a:+.1f}")}</b></td><td class="muted">{e(minus(why))}</td></tr>'
    s = w["summary"]
    li = lambda xs: "".join(f"<li>{e(minus(x))}</li>" for x in xs)
    flags = s.get("flags") or []
    if flags:
        confirmed = '<p class="note">Confirmed Friday/Saturday.</p>' if w.get("flags_confirmed", True) else ""
        flags_html = f'<div class="panel"><h2>Flags</h2><ul class="picks">{li(flags)}</ul>{confirmed}</div>'
    else:
        flags_html = ""
    passes_html = f'<div class="panel"><h2>{tier_badge("Pass")} Passes</h2><ul class="picks">{li(s["passes"])}</ul></div>' if s.get("passes") else ""
    model_only = s.get("model_only") or []
    model_html = ""
    if model_only:
        model_html = (
            '<div class="panel"><h2>Not a recommendation</h2>'
            f'<p class="note">{e(model_only_label(w))}: '
            f'{e(minus(", ".join(str(x) for x in model_only)))}. '
            'These stay on the full card so every game has a side. They are not Best Bets or Leans.</p></div>'
        )
    card_label = (s.get("card_label") or "").strip()
    bets_note = (s.get("best_bets_note") or "").strip()
    bets_note_html = f'<p class="note">{e(bets_note)}</p>' if bets_note else ""
    if s.get("best_bets"):
        prefix = f'{e(card_label)} ' if card_label else ""
        bets_panel = (
            f'<div class="panel"><h2>{prefix}{tier_badge("Best Bet")} Best Bets</h2>'
            f'<ul class="picks big">{li(s["best_bets"])}</ul>{bets_note_html}</div>'
        )
    else:
        bets_heading = (s.get("best_bets_heading") or "No Best Bets").strip() or "No Best Bets"
        empty_note = bets_note or "No Best Bets"
        bets_panel = f'<div class="panel"><h2>{e(bets_heading)}</h2><p class="note">{e(empty_note)}</p></div>'
    lean_prefix = f'{e(card_label)} ' if card_label else ""
    if s.get("leans"):
        leans_panel = f'<div class="panel"><h2>{lean_prefix}{tier_badge("Lean")} Leans</h2><ul class="picks">{li(s["leans"])}</ul></div>'
    else:
        leans_heading = (s.get("leans_note") or "No Leans this week").strip() or "No Leans this week"
        leans_panel = f'<div class="panel"><h2>{e(leans_heading)}</h2></div>'
    update = f'<p class="note">{e(w["update_note"])}</p>' if w.get("update_note") else ""
    short_html = card_short_html(w)
    p5_html = pick5_note(w)
    if p5_html:
        p5_html += "\n"
    custom = (w.get("line_note") or "").strip()
    if custom:
        line_note = f"{e(custom)} <b>Market</b> = {e(w['market_source'])}. {e(w['hfa_note'])}"
    else:
        line_note = (
            f"<b>{e(line_col)}</b> = contest line of record (graded here). <b>Market</b> = {e(w['market_source'])}. "
            f"<b>Gap</b> = points between the {e(line_col)} line and Our Spread, toward the card side. {e(w['hfa_note'])}"
        )
    saturday_html = saturday_section_html(w, rows=list(tidx.values()))
    prior_banner = ""
    if (w.get("saturday_update") or {}).get("preserve_label"):
        prior_name = saturday_prior_name(w.get("saturday_update") or {})
        preserve_heading = ((w.get("saturday_update") or {}).get("preserve_heading") or f"{prior_name} card").strip()
        prior_banner = (
            f'<h2 id="thursday-card">{e(preserve_heading)}</h2>\n'
            f'<p class="note">{e(preserve_heading)}. Preserved unchanged. '
            f'Graded results use the {e(prior_name)} picks.</p>\n'
        )
    changes_html = changes_since_tuesday_html(w)
    as_of_attr = ' id="card-as-of"' if int(w.get("week") or 0) in (13, 14, 15, 16, 17) else ""
    grade_html = ""
    if int(w["week"]) >= FULL_CARD_FROM_WEEK:
        sentence = week_final_sentence(list(tidx.values()), w["season"], w["week"])
        if sentence:
            grade_html = f'<p class="note" id="week-{int(w["week"])}-final">{e(sentence)}</p>\n'
    if w.get("final_note"):
        grade_html += f'<p class="note">{e(w["final_note"])}</p>\n'
    powers_html = ""
    if w.get("powers"):
        powers_html = f"""<section class="panel" id="powers"><h2>{e(w.get("powers_title", "Power ratings: healthy &rarr; injury-adjusted"))}</h2>
<p class="note">{e(w.get("powers_note", "Points vs a league-average team. Injury Δ = our player-value layer (Out/Doubtful full value, Questionable/DNP ~half). Rank is display only."))}</p>
<div class="table-wrap"><table class="power-table"><thead><tr><th scope="col">#</th><th scope="col">Team</th><th scope="col">{e(w.get("powers_healthy_label", "Healthy"))}</th><th scope="col">Injury &Delta;</th><th scope="col">Adjusted</th><th scope="col">Drivers</th></tr></thead><tbody>{pw}</tbody></table></div></section>
"""
    body = f"""
{preface}<section class="hero hero-sm"><p class="kicker">Week {w['week']} &middot; {w['season']}</p><h1>Weekly <span class="g">Card</span></h1>
<p class="muted"{as_of_attr}>As of {e(w['as_of'])}.</p>{update}{short_html}</section>
{highlight_html(w, feature_row_for(w, tidx, "highlight"))}{tnf_html(w, tnf_row_for(w, tidx))}{grade_html}<section class="summary-grid">
{bets_panel}
{leans_panel}
{flags_html}{passes_html}{model_html}
</section>
{saturday_html}{changes_html}{p5_html}{top5_html(w)}{picks_panel_html(w)}{edge_card_table_html(w, tidx) if week_uses_edge_table(w) else f'''<section class="panel">{prior_banner}<h2>Full card: Market vs Our Spread</h2>
<p class="note">{line_note}</p>
<div class="table-wrap"><table class="card-table"><thead><tr><th scope="col">Game</th><th scope="col">{e(line_col)}</th><th scope="col">Market</th><th scope="col">Our Spread</th><th scope="col">Gap</th><th scope="col">Tier</th><th scope="col">Card side</th><th scope="col">Result</th><th scope="col">Why</th></tr></thead><tbody>{rows}</tbody></table></div>
</section>'''}
{powers_html}{prior_recap_html(w)}<section class="panel"><h2>Missing / not used this week</h2><ul class="missing">{li(w.get('missing', []))}</ul>
<p class="note">Lines: {e(w['line_source'])}</p></section>
"""
    archived = fname != "card.html"
    title = f"Week {w['week']} {w['season']} Card" + (" archive" if archived else "")
    board = w.get("line_column") or "Westgate"
    if archived:
        desc = f"Archived Week {w['week']} {w['season']} NFL card: {board} versus Our Spread, with the gap and tier for every game."
    else:
        desc = f"Week {w['week']} {w['season']} NFL card: {board} versus Our Spread, with the gap and tier for every game."
    page(fname, title, body, desc=desc, active="card.html")

def build_week_index(weeks):
    items = "".join(f'<li><a href="{w["slug"]}.html">Week {w["week"]} &middot; {w["season"]}</a></li>' for w in reversed(weeks))
    return f'<section class="panel"><h2>All weekly cards</h2><ul class="weeklist">{items}</ul></section>'

def build_record(rows, tidx, extra=""):
    graded = [r for r in rows if r["_res"] in ("W", "L", "P")]
    pending = [r for r in rows if r["_res"] == "pending"]
    def tbl(rs, show_score=True):
        if not rs:
            return '<p class="muted">None yet.</p>'
        b = ""
        for r in rs:
            pick = r["Pick"] if r["Pick"].startswith("No side") else f'{r["Pick"]} {r["Line"]}'
            b += f"""<tr><td data-l="Wk">{e(r['Week'])}</td><td data-l="Date">{e(r['Date'][5:].replace('-','/'))}</td><td class="game" data-l="Game"><b>{e(r['Game'])}</b></td>
<td data-l="Pick" class="pick">{e(minus(pick))}</td><td data-l="Our Spread">{e(minus(r['Our Spread']))}</td><td data-l="Gap">{e(r['Gap'])}</td><td data-l="Tier">{tier_badge(r['Tier'])}</td>
<td data-l="Result">{result_badge(r)}</td>{f'<td data-l="Score">{e(r["Final Score"])}</td><td data-l="Units">{e(r["Units"] and ("%+d" % int(r["Units"])) or "")}</td>' if show_score else ''}</tr>"""
        head = '<th scope="col">Wk</th><th scope="col">Date</th><th scope="col">Game</th><th scope="col">Pick (line)</th><th scope="col">Our Spread</th><th scope="col">Gap</th><th scope="col">Tier</th><th scope="col">Result</th>' + ('<th scope="col">Score</th><th scope="col">Units</th>' if show_score else "")
        return f'<div class="table-wrap"><table class="rec-table"><thead><tr>{head}</tr></thead><tbody>{b}</tbody></table></div>'
    gap_path = os.path.join(DATA, "record-gaps.json")
    gap_html = ""
    if os.path.exists(gap_path):
        gaps = json.load(open(gap_path))
        items = "".join(f"<li>{e(x)}</li>" for x in gaps.get("items") or [])
        gap_html = f'<section class="panel"><h2>Gaps, not a complete season</h2><p class="note">As of {e(gaps.get("as_of",""))}.</p><ul class="missing">{items}</ul></section>'
    ungraded = [r for r in rows if r["_res"] not in ("W", "L", "P", "pending", "n/a", "")]
    ungraded_html = ""
    if ungraded:
        ungraded_html = f'<section class="panel"><h2>Ungraded</h2>{tbl(ungraded, show_score=False)}<p class="note">These rows are not wins, losses, or pushes. They are not counted in the record.</p></section>'
    body = f"""
<section class="hero hero-sm"><p class="kicker">Transparent &middot; graded at the posted line</p><h1>The <span class="g">Record</span></h1>
<p class="muted">Every stored pick since Week {CFG['record_start']['week']} {CFG['record_start']['season']}. Wins and losses stay up. Flat 1 unit: win +1, loss &minus;1, push 0. This is the graded slice in the tracker, not a claim that every week is complete.</p></section>
{record_box(rows, heading="Tracked weeks")}
{week16_pending_html(rows)}
<section class="panel"><p class="note">{e(week_final_sentence(rows, 2026, 16))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 15))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 14))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 13))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 12))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 11))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 10))}</p>
<p class="note">{e(week_final_sentence(rows, 2026, 9))} NYJ @ KC and LV @ SF stayed passes with no pregame side.</p>
{extra}</section>
{gap_html}
<section class="panel"><h2>Graded picks</h2>{tbl(graded)}</section>
<section class="panel"><h2>Pending</h2>{tbl(pending, show_score=False)}
<p class="note">Pending means the game has not been played. A pass has no side and is not a pick. A final score with no W, L, or P is a gap and is not shown here as a result.</p></section>
{ungraded_html}
"""
    page("record.html", "Record", body, desc="VectorPicks picks graded at each row's posted line. Pending games and labeled gaps are separate from the graded record.")

def fmt_date(d):
    return datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d, %Y")

def load_episodes(path=None):
    data = json.load(open(path)) if path else load("episodes.json")
    eps = data.get("episodes", [])
    for ep in eps:
        if ep["show_type"] not in SHOW_TYPES:
            raise SystemExit(f"episodes.json: bad show_type {ep['show_type']!r}; use one of {SHOW_TYPES}")
        local = os.path.join(OUT, ep["mp3"])
        if not ep.get("bytes") and os.path.exists(local):
            ep["bytes"] = os.path.getsize(local)
    return sorted(eps, key=lambda x: x["date"], reverse=True)

def episode_card(ep):
    return f"""<article class="ep"><div class="ep-meta"><span class="show">{e(ep['show_type'])}</span> <span class="muted">{fmt_date(ep['date'])} &middot; {e(ep['duration'])}</span></div>
<h3>{e(ep['title'])}</h3><p>{e(ep['description'])}</p><audio controls preload="none" src="{e(ep['mp3'])}"></audio></article>"""

def build_episodes(eps):
    lst = "".join(episode_card(x) for x in eps) or '<div class="empty"><b>No episodes published yet.</b><br>New shows drop weekly: Tuesday Rankings, Thursday Picks, Sunday Update and Sunday Recap.</div>'
    shows = "".join(f"<li><b>{s}</b></li>" for s in SHOW_TYPES)
    body = f"""
<section class="hero hero-sm ep-hero"><img src="{e(asset('assets/podcast-cover-600.webp'))}" alt="{e(CFG['title'])} podcast cover" width="600" height="600" decoding="async">
<div><p class="kicker">Podcast</p><h1>{e(CFG['title'])}</h1><p class="muted">Vector talks power ratings, our spreads and the weekly card. Four shows a week.</p>
<p class="muted">Play every episode on this Podcast page, or subscribe with the RSS feed in Apple Podcasts, Spotify, or your app.</p>
<p><a class="btn" href="feed.xml">RSS feed</a></p></div></section>
<section class="panel"><h2>Shows</h2><ul class="shows">{shows}</ul></section>
<section class="panel"><h2>Episodes</h2>{lst}</section>
"""
    page("episodes.html", "Podcast", body, desc=f"{CFG['title']} podcast episodes: Tuesday Rankings, Thursday Picks, Sunday Update, Sunday Recap.")

def yt_id(url):
    m = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{6,})", url or "")
    return m.group(1) if m else None

def newest_short(sh):
    """Most recent YouTube Short from the same list the Shorts page embeds."""
    rows = [s for s in (sh.get("shorts") or []) if yt_id(s.get("youtube_url"))]
    rows.sort(key=lambda s: (s.get("date") or "", int(s.get("week") or 0)), reverse=True)
    if rows:
        return rows[0]
    lt = sh.get("latest_local") or {}
    if yt_id(lt.get("youtube_url")):
        return lt
    return None

def other_shorts_same_week(sh, featured):
    """Other public Shorts from the same NFL week as the one the home page features."""
    if not featured:
        return []
    week = int(featured.get("week") or 0)
    current = yt_id(featured.get("youtube_url"))
    found = []
    for s in sh.get("shorts") or []:
        vid = yt_id(s.get("youtube_url"))
        if vid and vid != current and int(s.get("week") or 0) == week:
            found.append(s)
    return found

def yt_facade(item):
    vid = yt_id(item.get("youtube_url") if item else "")
    if not vid:
        return ""
    title = item.get("title") or "YouTube Short"
    thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    return (
        f'<button type="button" class="yt-facade" data-yt="{e(vid)}" data-title="{e(title)}" '
        f'aria-label="Play {e(title)}">'
        f'<img src="{e(thumb)}" alt="" width="480" height="360" loading="lazy" decoding="async">'
        f'<span class="yt-play" aria-hidden="true"></span></button>'
    )

def assert_public_video(vid, where):
    banned = set(PRIVATE_VIDEO_IDS)
    extra = set()
    # filled by caller via shorts json; this helper only knows the hard denylist
    if vid in banned or vid in extra:
        raise SystemExit(f"refusing to embed private or blocked video {vid} in {where}")

def wl_pending(wins, losses, pending):
    rec = f"{int(wins)}-{int(losses)}"
    if int(pending):
        return f"{rec} with {int(pending)} pending"
    return rec

def contest_games_index(games, pending_games):
    """Team -> (game id, (away, home) or None when that game has not been played)."""
    if not games:
        raise SystemExit("contest results have no games")
    idx = {}
    pending = []
    for g in games:
        gid = g.get("game") or ""
        parts = gid.split("@")
        if len(parts) != 2 or not all(re.fullmatch(r"[A-Z]{2,3}", t) for t in parts):
            raise SystemExit(f"contest game {gid!r} is not away@home")
        away, home = parts
        if away in idx or home in idx:
            raise SystemExit(f"team repeats on the contest board: {gid}")
        if g.get("pending"):
            if "away" in g or "home" in g:
                raise SystemExit(f"{gid} is pending and also has a score")
            score = None
            pending.append(gid)
        else:
            try:
                score = (int(g["away"]), int(g["home"]))
            except (KeyError, TypeError, ValueError):
                raise SystemExit(f"{gid} is final and has no score")
        idx[away] = (gid, score)
        idx[home] = (gid, score)
    if pending != list(pending_games or []):
        raise SystemExit(f"pending games {pending} do not match {list(pending_games or [])}")
    return idx

def grade_contest_pick(pick, idx):
    if not parse_ats_pick(pick):
        raise SystemExit(f"contest pick is not a side: {pick!r}")
    team = parse_ats_pick(pick)[0]
    if team not in idx:
        raise SystemExit(f"contest pick {pick!r} is not on this board")
    gid, score = idx[team]
    if score is None:
        return "pending", gid
    g = {"game": gid, "score": {"away": score[0], "home": score[1], "status": "final"}}
    res = grade_ats(pick, g)
    if res not in ("W", "L", "P"):
        raise SystemExit(f"could not grade {pick} on {gid}")
    return res, gid

def grade_leader_block(block):
    """Grade contest-leader cards. Expected W-L-pending totals must match the arithmetic."""
    if not isinstance(block, dict):
        raise SystemExit("leader results are missing")
    raw = json.dumps(block)
    if BANNED_PUBLIC.search(raw):
        raise SystemExit("leader results include a paid-source name")
    for bad in ("splash", "bman", "oddstrader", "odds trader"):
        if bad in raw.lower():
            raise SystemExit(f"leader results name another pool: {bad}")
    idx = contest_games_index(block.get("games"), block.get("pending_games"))
    if block.get("pending_games") != ["BUF@MIN"]:
        raise SystemExit("BUF@MIN is the only contest game that may still be pending")
    contests = []
    seen_ids = []
    for contest in block.get("contests") or []:
        cid = contest.get("id")
        seen_ids.append(cid)
        entries = []
        tw = tl = tp = 0
        names = []
        for ent in contest.get("entries") or []:
            picks = ent.get("picks") or []
            if len(picks) != 5 or len(set(picks)) != 5:
                raise SystemExit(f"{ent.get('name')} needs five different picks")
            names.append(ent.get("name"))
            results = []
            w = l = pushes = pnd = 0
            for pick in picks:
                res, gid = grade_contest_pick(pick, idx)
                if res == "pending" and gid != "BUF@MIN":
                    raise SystemExit(f"{pick} is pending on {gid}, not BUF@MIN")
                results.append({"pick": pick, "result": res, "game": gid})
                if res == "W":
                    w += 1
                elif res == "L":
                    l += 1
                elif res == "P":
                    pushes += 1
                else:
                    pnd += 1
            if pushes:
                raise SystemExit(f"{ent.get('name')} has a push; this unofficial card does not")
            got = (w, l, pnd)
            want = (int(ent["wins"]), int(ent["losses"]), int(ent["pending"]))
            if got != want:
                raise SystemExit(f"{ent.get('name')} graded {got[0]}-{got[1]} with {got[2]} pending, data says {want[0]}-{want[1]} with {want[2]} pending")
            tw += w
            tl += l
            tp += pnd
            entries.append({**ent, "results": results})
        if len(names) != len(set(names)):
            raise SystemExit(f"{contest.get('name')} lists the same entry twice")
        got = (tw, tl, tp)
        want = (int(contest["wins"]), int(contest["losses"]), int(contest["pending"]))
        if got != want:
            raise SystemExit(f"{contest.get('name')} group graded {got[0]}-{got[1]} with {got[2]} pending, data says {want[0]}-{want[1]} with {want[2]} pending")
        if cid == "supercontest" and len(entries) != 5:
            raise SystemExit("SuperContest results must list the top 5")
        if cid == "gold" and len(entries) != 6:
            raise SystemExit("SuperContest Gold results must list 6 entries when fifth is tied")
        contests.append({**contest, "entries": entries})
    if seen_ids != ["supercontest", "gold"]:
        raise SystemExit(f"leader results contests are {seen_ids}, expected SuperContest then Gold")
    return {**block, "contests": contests}

def leader_badge(res):
    if res == "pending":
        return ' <span class="res res-pend">Pending</span>'
    return ats_badge(res)

def leader_results_html(block):
    graded = grade_leader_block(block)
    week = int(graded["week"])
    panels = ""
    for i, contest in enumerate(graded["contests"]):
        total = wl_pending(contest["wins"], contest["losses"], contest["pending"])
        cards = ""
        for ent in contest["entries"]:
            rec = wl_pending(ent["wins"], ent["losses"], ent["pending"])
            items = ""
            for row in ent["results"]:
                extra = ""
                if row["result"] == "pending":
                    extra = ' <span class="sub">BUF@MIN, Monday night</span>'
                items += f'<li>{e(minus(row["pick"]))}{leader_badge(row["result"])}{extra}</li>'
            note = f'<p class="note">{e(ent["note"])}</p>' if ent.get("note") else ""
            cards += (
                f'<article class="panel"><p class="kicker">{e(ent["place"])} &middot; entered {e(ent["entering"])}</p>'
                f'<p><b>{e(ent["name"])}</b></p>'
                f'<p class="note">Week {week}: <b>{e(rec)}</b></p>{note}'
                f'<ul class="picks">{items}</ul></article>'
            )
        if i == 0:
            intro = (
                f'<div class="callout"><b>Unofficial.</b> Graded {e(graded["as_of"])} from public final scores '
                f'against the Westgate lines on these cards. Not Westgate official standings. '
                f'These stay unofficial until Westgate posts the Week {week} standings. '
                f'BUF@MIN (Monday night) is Pending.</div>'
            )
            anchor = ' id="week-9-results"'
            closer = ""
        else:
            intro = (
                '<p class="note">Same unofficial grade. Not Westgate official standings. '
                'BUF@MIN (Monday night) is Pending.</p>'
            )
            anchor = ""
            closer = (
                '<p class="note">Contest-leader cards are not Vector picks. '
                'Entertainment and opinion only. Not betting advice.</p>'
            )
        panels += (
            f'<section class="panel"{anchor}>'
            f'<h2>Week {week} {e(contest["heading"])}</h2>{intro}'
            f'<p class="note">{e(contest["blurb"])} Group total: {e(total)}.</p>'
            f'<div class="summary-grid">{cards}</div>{closer}</section>'
        )
    return panels

def leader_home_note(sh, week):
    block = sh.get("leader_results")
    if not block or int(block.get("week") or 0) != int(week):
        return ""
    graded = grade_leader_block(block)
    bits = [
        f'{c["name"]} {wl_pending(c["wins"], c["losses"], c["pending"])}'
        for c in graded["contests"]
    ]
    return (
        f'<p class="note">Unofficial Week {int(week)} leader grades, not Westgate official standings: '
        f'<a href="shorts.html#week-9-results">{e("; ".join(bits))}</a>. BUF@MIN is Pending.</p>'
    )

def build_shorts(sh, official_note=""):
    blocked = set(PRIVATE_VIDEO_IDS) | set(sh.get("never_embed") or [])
    cards = ""
    for s in sh["shorts"]:
        vid = yt_id(s.get("youtube_url"))
        if vid and vid in blocked:
            raise SystemExit(f"shorts.json embeds blocked video {vid}")
        if vid:
            role = "Archive. " if s.get("role") == "archive" else ""
            extra = f'<span class="sub">{e(role + (s.get("note") or ""))}</span>' if (role or s.get("note")) else ""
            tiktok = ""
            if s.get("tiktok_url"):
                if "cXnzFQPN7mE" in s["tiktok_url"]:
                    raise SystemExit("blocked video id in a TikTok url")
                tiktok = f'<p><a href="{e(s["tiktok_url"])}" target="_blank" rel="noopener">TikTok</a></p>'
            cards += f'<div class="short"><div class="yt"><iframe src="https://www.youtube-nocookie.com/embed/{e(vid)}" title="{e(s.get("title",""))}" width="315" height="560" loading="lazy" allowfullscreen></iframe></div><p>{e(s.get("title",""))}</p>{extra}{tiktok}</div>'
    for i in range(max(0, sh.get("placeholder_slots", 3) - len(sh["shorts"]))):
        cards += '<div class="short"><div class="yt placeholder"><span>YouTube Short<br>coming soon</span></div></div>'
    lt = sh.get("latest_local")
    latest = ""
    if lt:
        poster = asset(lt["thumbnail"]) if lt.get("thumbnail") else ""
        video_rel = lt.get("video") or ""
        video_file = os.path.join(ROOT, video_rel.lstrip("/")) if video_rel else ""
        if video_file and os.path.isfile(video_file):
            media = f'<video controls preload="none" poster="{e(poster)}" src="{e(asset(video_rel))}" playsinline width="576" height="1024"></video>'
        else:
            vid = yt_id(lt.get("youtube_url"))
            title = lt.get("title") or "YouTube Short"
            thumb = poster or (f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else "")
            media = (
                f'<button type="button" class="yt-facade" data-yt="{e(vid)}" data-title="{e(title)}" '
                f'aria-label="Play {e(title)}">'
                f'<img src="{e(thumb)}" alt="" width="1080" height="1920" loading="lazy" decoding="async">'
                f'<span class="yt-play" aria-hidden="true"></span></button>'
            ) if vid else ""
        latest = f"""<section class="panel latest-short"><h2>Latest Short &middot; Week {lt['week']} {lt['season']}</h2>
<div class="short-feature">{media}
<div><h3>{e(lt['title'])}</h3><p class="muted">Vertical 9:16 recap. {'<a href="'+e(lt['youtube_url'])+'" target="_blank" rel="noopener">Watch on YouTube</a>' if lt.get('youtube_url') else 'Follow <a href="'+e(CFG.get('youtube_url',''))+'" target="_blank" rel="noopener">'+e(CFG.get('youtube_handle',''))+'</a> on YouTube for every Short.'}</p></div></div></section>"""
    results = leader_results_html(sh["leader_results"]) if sh.get("leader_results") else ""
    official = f'<section class="panel"><p class="note" id="official-standings">{e(official_note)}</p></section>' if official_note else ""
    placeholder = ""
    current_week = nfl_week(today_pt())
    featured_week = next((item for item in (globals().get("WEEKS") or []) if int(item.get("week") or 0) == int(current_week or 0)), None)
    if featured_week:
        placeholder = short_placeholder_html(featured_week)
    body = f"""<section class="hero hero-sm"><p class="kicker">60 seconds, every week</p><h1><span class="g">Shorts</span></h1></section>
{placeholder}{latest}{official}{results}<section class="panel"><h2>On YouTube</h2><div class="shorts-grid">{cards}</div></section>"""
    page("shorts.html", "Shorts", body, desc="Weekly NFL Shorts from Vector Picks: the card and power ratings in about a minute, on YouTube.")

def result_lines(wk_rows):
    """Show every graded side. A loss is not painted as a win."""
    html_bits = ""
    for r in wk_rows:
        if r["Pick"].startswith("No side") or r["_res"] not in ("W", "L", "P"):
            continue
        word = {"W": "WIN", "L": "LOSS", "P": "PUSH"}[r["_res"]]
        matchup = (r.get("Game") or "").replace("@", " @ ")
        side = e(minus(r["Pick"] + " " + r["Line"]))
        lead = f"{e(matchup)}: {side}" if matchup else side
        if r["_res"] == "W":
            html_bits += f'<div class="cashed">{lead} WIN <span>{e(r["Final Score"])}</span></div>'
        else:
            html_bits += f'<p class="note">{lead} <span class="res res-{"loss" if r["_res"]=="L" else "push"}">{word}</span> {e(r["Final Score"])}</p>'
    return html_bits

def pending_home(week_no, today, weeks):
    links = "".join(f'<li><a href="{w["slug"]}.html">Week {w["week"]} &middot; {w["season"]}</a></li>' for w in reversed(weeks))
    body = f"""
<section class="hero"><p class="kicker">with VECTOR &middot; your AI analyst</p>
<h1>Week {week_no}<br><span class="g">AI NFL Picks</span></h1>
<p class="muted">{e(stamp_pt(today))}. The Week {week_no} card is not in this repo. Older weeks stay archived. Nothing below is a made-up line or a model rerun.</p></section>
<section class="panel"><h2>Card pending</h2><p class="note">No complete Vector card is published for this week yet. That is a gap, not a pass and not a result.</p>
<ul class="weeklist">{links}</ul></section>
"""
    page("index.html", None, body, desc=f"Week {week_no} {today.year} card is not published yet. Older VectorPicks cards stay archived.")

def build_home(weeks, rows, tidx, eps, sh, featured, today, rankings=None):
    w = featured
    s = w["summary"]
    bb = "".join(f'<li>{e(minus(x))}</li>' for x in s["best_bets"])
    wk_rows = [r for r in rows if r["Season"] == w["season"] and int(r["Week"]) == w["week"]]
    wt = tally(wk_rows)
    cash_html = result_lines(wk_rows)
    ep = episode_card(eps[0]) if eps else '<div class="empty">First episode coming soon. <a href="episodes.html">Podcast page &rarr;</a></div>'
    p5_html = pick5_note(w)
    if p5_html:
        p5_html += "\n"
    flags = s.get("flags") or []
    flags_html = ""
    if flags:
        tail = " Confirmed Friday/Saturday." if w.get("flags_confirmed", True) else ""
        flags_html = f'<p class="note">Flags: {e(minus("; ".join(str(x) for x in flags)))}.{tail}</p>\n'
    rest = s.get("card") or []
    rest_html = f'<p class="note">Rest of card: {e(minus(", ".join(str(x) for x in rest)))}.</p>\n' if rest else ""
    picks = s.get("picks") or []
    picks_html = f'<p class="note">Picks: {e(minus(", ".join(str(x) for x in picks)))}.</p>\n' if picks else ""
    model_only = s.get("model_only") or []
    model_html = ""
    if model_only:
        model_html = (
            f'<p class="note">{e(model_only_label(w))}: '
            f'{e(minus(", ".join(str(x) for x in model_only)))}. '
            'On the full card, not a Best Bet or a Lean.</p>\n'
        )
    pending_html = ""
    graded_n = wt["W"] + wt["L"] + wt["P"]
    if wt["pending"] and graded_n == 0:
        pending_html = f'<p class="note">{wt["pending"]} games pending. Not graded.</p>\n'
    elif wt["pending"]:
        bits = []
        for label, tier in (("Leans", "Lean"), ("Best Bets", "Best Bet"), ("Card", "Card")):
            group = [r for r in wk_rows if r["Tier"] == tier and r["_res"] in ("W", "L", "P")]
            bits.append(f"{label} {rec_text(group)}")
        pending_html = (
            f'<p class="note">{graded_n} of {graded_n + wt["pending"]} graded. '
            f'{wt["pending"]} games pending. '
            f'Week {int(w["week"])} so far {week_record_label(wt)} '
            f'({"; ".join(bits)}).</p>\n'
        )
    line_html = f'<p class="note">Lines: {e(w["line_source"])}</p>\n' if w.get("line_source") else ""
    as_of_bit = f" As of {e(w['as_of'])}." if w.get("as_of") else ""
    card_label = (s.get("card_label") or "").strip()
    if s.get("leans"):
        leans_line = (
            f'<p class="note">{e((card_label + " Leans") if card_label else "Leans")}: '
            f'{e(minus(", ".join(s["leans"])))}.</p>\n'
        )
    else:
        leans_line = f'<p class="note">{e((s.get("leans_note") or "No Leans this week.").strip())}</p>\n'
    card_id = ' id="thursday-card"' if card_label in ("Thursday card", "Wednesday-night card") else ""
    short_block = home_short_section(sh, w["week"])
    rank_html = rankings_html(rankings) if rankings else ""
    body = f"""
<section class="hero"><p class="kicker">with VECTOR &middot; your AI analyst</p>
<h1>Week {w['week']}<br><span class="g">AI NFL Picks</span></h1>
<p class="muted">{e(stamp_pt(today))}.{as_of_bit} Our own power ratings. Our own spreads. Graded at the posted line, losses included.</p>
<p class="btn-row"><a class="btn" href="{e(youtube_subscribe())}" target="_blank" rel="noopener">Watch &amp; Subscribe on YouTube</a></p></section>
<div class="home-grid">
<section class="panel week-card"{card_id}><div class="wc-head"><h2>Week {w['week']} &middot; {w['season']}</h2><div class="wk-rec"><small>WEEK {w['week']} RECORD</small><b>{week_record_label(wt)}</b></div></div>
{highlight_html(w, feature_row_for(w, tidx, "highlight"))}{tnf_html(w, tnf_row_for(w, tidx))}{saturday_home_headline(w)}{pending_html}{best_bets_home(s, bb)}{cash_html}
{leans_line}
{picks_html}{rest_html}{model_html}{flags_html}{p5_html}{line_html}{f'<p class="note">{e(w["update_note"])}</p>' if w.get("update_note") else ""}
<div class="btn-row"><a class="btn" href="card.html">Full card &rarr;</a><a class="btn ghost" href="live.html">Live Board &rarr;</a></div></section>
{top5_html(w)}
{edge_card_table_html(w, tidx) if week_uses_edge_table(w) else ""}
{changes_since_tuesday_html(w)}
{saturday_section_html(w, rows)}
{record_box(rows)}
{week16_pending_html(rows)}
{prior_recap_html(w)}
<section class="panel"><h2>Latest episode</h2>{ep}</section>
{short_block}
{HOW_IT_WORKS}
</div>
{rank_html}
<div id="live-strip"></div>
<script src="{e(asset('assets/live.js'))}" defer></script>"""
    page("index.html", None, body,
         desc=f"Week {w['week']} {w['season']} AI NFL picks from Vector: power ratings, our own spreads, and a graded record. Watch on YouTube. Entertainment only. 21+.",
         extra_head=home_json_ld())

HOW_IT_WORKS = """<section class="panel how"><h2>How it works</h2><ol><li><b>v3</b> starts from the market, then adds 0.35 times the gap to healthy v2.</li><li><b>Injuries</b> apply after that blend. An open injury ledger is labeled, not refreshed in secret.</li><li><b>Our Spread</b> uses about 2 points of home field, and 0 at a neutral site.</li><li><b>The side</b> is separate from confidence and from the Best Bet label. There is no validated probability cutoff.</li></ol><a class="btn ghost" href="methodology.html">Methodology &rarr;</a></section>"""

def home_short_section(sh, week_no):
    short = newest_short(sh)
    facade = yt_facade(short) if short else ""
    short_title = (short or {}).get("title") or "Latest Short"
    others = other_shorts_same_week(sh, short)
    also_html = ""
    if others:
        links = " &middot; ".join(
            f'<a href="{e(item.get("youtube_url") or "")}" target="_blank" rel="noopener">{e(item.get("title") or "Short")}</a>'
            for item in others
        )
        also_html = f'<p class="note">Also this week: {links}.</p>'
    results_note = leader_home_note(sh, week_no)
    placeholder = ""
    featured_week = next((item for item in (globals().get("WEEKS") or []) if int(item.get("week") or 0) == int(week_no or 0)), None)
    if featured_week:
        placeholder = short_placeholder_html(featured_week)
    saturday = ((featured_week or {}).get("saturday_update") or {})
    thu_label = ""
    if placeholder and saturday.get("video_placeholder") and short:
        thu_label = f'<p class="note">Thursday Short: {e(short_title)}</p>'
    if not facade:
        return (
            '<section class="panel"><h2>Latest Short</h2>'
            f'{placeholder}'
            '<p class="muted">A new Short is on the way.</p><p><a href="shorts.html">Shorts &rarr;</a></p></section>'
        )
    return (
        f'<section class="panel home-short"><h2>Latest Short</h2>{placeholder}{facade}'
        f'<p class="muted">{e(short_title)}</p>'
        f'{thu_label}'
        f'{also_html}'
        f'{results_note}'
        f'<p><a href="shorts.html">All Shorts &rarr;</a></p></section>'
    )

def prior_week(weeks, current, season=2026):
    prior = [w for w in weeks if (int(w["season"]), int(w["week"])) < (int(season), int(current))]
    if not prior:
        raise SystemExit(f"no published card before week {current}")
    return prior[-1]

def build_gap_home(current, today, weeks, rows, eps, sh, prev, rankings):
    """Home page for a calendar week that has rankings and no card file yet."""
    w = prev
    s = w["summary"]
    bb = "".join(f'<li>{e(minus(x))}</li>' for x in s["best_bets"])
    wk_rows = [r for r in rows if r["Season"] == w["season"] and int(r["Week"]) == w["week"]]
    wt = tally(wk_rows)
    if wt["pending"]:
        raise SystemExit(f"week {w['week']} still has a pending side, so it cannot be shown as final")
    rec = wt["rec"][:-2] if wt["P"] == 0 else wt["rec"]
    final_line = week_final_sentence(rows, w["season"], w["week"])
    if not final_line:
        raise SystemExit(f"week {w['week']} has no final sentence")
    pass_sentence = published_pass_sentence(w)
    final_note = f'<p class="note">{e(w["final_note"])}</p>\n' if w.get("final_note") else ""
    ep = episode_card(eps[0]) if eps else '<div class="empty">First episode coming soon. <a href="episodes.html">Podcast page &rarr;</a></div>'
    note = f'<p class="note">{e(w["update_note"])}</p>' if w.get("update_note") else ""
    model_only = s.get("model_only") or []
    model_html = ""
    if model_only:
        model_html = (
            '<p class="note">Model side only, not a recommendation: '
            f'{e(minus(", ".join(str(x) for x in model_only)))}. '
            'On the full card, not a Best Bet or a Lean.</p>\n'
        )
    tnf_gid = re.sub(r"[^A-Z@]", "", ((w.get("tnf") or {}).get("game") or "").upper())
    tnf_row = next((r for r in wk_rows if r["Game"] == tnf_gid), None)
    highlight_gid = re.sub(r"[^A-Z@]", "", ((w.get("highlight") or {}).get("game") or "").upper())
    highlight_row = next((r for r in wk_rows if highlight_gid and r["Game"] == highlight_gid), None)
    line_html = f'<p class="note">Lines: {e(w["line_source"])}</p>\n' if w.get("line_source") else ""
    body = f"""
<section class="hero"><p class="kicker">with VECTOR &middot; your AI analyst</p>
<h1>Week {int(current)}<br><span class="g">AI NFL Picks</span></h1>
<p class="muted">{e(stamp_pt(today))}. Week {int(current)} power rankings are posted. The Week {int(current)} card is not.</p>
<p class="btn-row"><a class="btn" href="{e(youtube_subscribe())}" target="_blank" rel="noopener">Watch &amp; Subscribe on YouTube</a></p></section>
{week_status_html(rankings, "#rankings")}
<div class="home-grid">
<section class="panel week-card" id="week-{int(w['week'])}-final"><div class="wc-head"><h2>Week {w['week']} &middot; {w['season']}</h2><div class="wk-rec"><small>WEEK {w['week']} RECORD</small><b>{rec}</b></div></div>
{highlight_html(w, highlight_row)}{tnf_html(w, tnf_row)}<p class="note">{e(final_line)}{e(pass_sentence)}</p>
{final_note}{best_bets_home(s, bb)}{result_lines(wk_rows)}
<p class="note">Leans: {e(minus(', '.join(s['leans'])))}.</p>
{model_html}{line_html}{note}
<div class="btn-row"><a class="btn" href="card.html">Week {w['week']} card &rarr;</a></div></section>
{saturday_section_html(w, rows)}
{record_box(rows)}
{prior_recap_html(w)}
<section class="panel"><h2>Latest episode</h2>{ep}</section>
{home_short_section(sh, w['week'])}
{HOW_IT_WORKS}
</div>
{rankings_html(rankings)}
"""
    page("index.html", None, body,
         desc=f"Week {int(current)} {today.year} power rankings from Vector. Week {w['week']} is final. The Week {int(current)} card is not posted. Entertainment only. 21+.",
         extra_head=home_json_ld())

def build_gap_live(current, rows, prev, rankings):
    final_line = week_final_sentence(rows, prev["season"], prev["week"])
    pass_sentence = published_pass_sentence(prev)
    pass_html = f'<p class="note">{e(pass_sentence.strip())}</p>\n' if pass_sentence else ""
    body = f"""
<section class="hero hero-sm"><p class="kicker">Market vs Our Spread</p><h1>Live <span class="g">Board</span></h1>
<p class="muted">Week {int(current)} has no card in the repo, so this board is not treating an older card as this week's lines.</p></section>
{week_status_html(rankings)}
<section class="panel"><h2>Week {int(prev['week'])} final</h2>
<p>{e(final_line)}</p>
{pass_html}
<p class="btn-row"><a class="btn" href="card.html">Week {int(prev['week'])} card &rarr;</a><a class="btn ghost" href="index.html#rankings">Week {int(current)} rankings &rarr;</a></p>
<div class="rg"><span class="age">21+</span> <span>Entertainment and opinion only. Not betting advice. Gambling problem? Call <a href="tel:18004262537"><b>1-800-GAMBLER</b></a>.</span></div>
</section>
"""
    page("live.html", "Live Board", body,
         desc=f"Week {int(current)} lines are not posted. Week {int(prev['week'])} is graded. Entertainment and opinion only. Not betting advice. 21+.")

# NFL abbreviations used on the card -> Odds API full names. Display only;
# a game with no parseable Our Spread is omitted so the page shows a dash.
ABBR = {
    "ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
    "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs", "LV": "Las Vegas Raiders", "LAC": "Los Angeles Chargers",
    "LAR": "Los Angeles Rams", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings",
    "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "SF": "San Francisco 49ers", "SEA": "Seattle Seahawks", "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans", "WAS": "Washington Commanders",
}

def split_matchup(label):
    base = re.sub(r"\s*\([^)]*\)\s*$", "", label or "").strip()
    parts = re.split(r"\s*@\s*", base)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return parts[0].strip(), parts[1].strip()

def parse_our(text):
    m = re.match(r"^([A-Z]{2,3})\s+([+-]?\d+(?:\.\d+)?)$", (text or "").strip())
    if not m:
        return None
    return m.group(1), round(float(m.group(2)), 2)

PUBLISHED_TIERS = {"Best Bet", "Lean", "Card", "Provisional", "Conditional", "Hold"}

def published_pick(game, away_abbr, home_abbr):
    """Westgate side we actually publish. Pass and 'No side' stay blank."""
    tier = (game.get("tier") or "").strip()
    empty = {"pick_team": None, "pick_abbr": None, "pick_line": None, "pick_label": None, "tier": tier or None}
    if tier not in PUBLISHED_TIERS and tier_key(tier) not in PUBLISHED_TIERS and tier_key(tier) != "Pick":
        return empty
    parsed = parse_our(game.get("pick") or "")
    if not parsed or parsed[0] not in (away_abbr, home_abbr) or parsed[0] not in ABBR:
        return empty
    return {
        "pick_team": ABBR[parsed[0]],
        "pick_abbr": parsed[0],
        "pick_line": parsed[1],
        "pick_label": game["pick"].strip(),
        "tier": tier,
    }

def live_spreads_payload(week):
    """Current-week card numbers for the Live Board, matched by full team name.

    our_point is the card quote from our_team's side (negative = that team favored),
    the same sign the weekly card prints. The page restates it from the home side
    before Gap = Market − Our Spread.
    """
    games = []
    for g in week.get("games") or []:
        mu = split_matchup(g.get("label") or "")
        if not mu:
            continue
        away_abbr, home_abbr = mu
        if away_abbr not in ABBR or home_abbr not in ABBR:
            continue
        parsed = parse_our(g.get("our") or "")
        our_team = our_point = our_label = None
        if parsed:
            our_abbr, our_point = parsed
            if our_abbr not in ABBR or our_abbr not in (away_abbr, home_abbr):
                continue
            our_team = ABBR[our_abbr]
            our_label = (g.get("our") or "").strip()
        games.append({
            "away_team": ABBR[away_abbr],
            "home_team": ABBR[home_abbr],
            "away_abbr": away_abbr,
            "home_abbr": home_abbr,
            "our_team": our_team,
            "our_point": our_point,
            "our_label": our_label,
            **published_pick(g, away_abbr, home_abbr),
        })
    return {
        "season": week["season"],
        "week": week["week"],
        "as_of": week.get("as_of"),
        "line_column": week.get("line_column") or "Westgate",
        "line_source": week.get("line_source"),
        "score_week": int(week["week"]),
        "score_season": int(week["season"]),
        "teams": {name: abbr for abbr, name in sorted(ABBR.items(), key=lambda kv: kv[1])},
        "games": games,
    }

def write_live_spreads(week):
    path = os.path.join(OUT, "live-spreads.json")
    with open(path, "w") as f:
        json.dump(live_spreads_payload(week), f, indent=2)
        f.write("\n")

def saturday_live_note(w):
    saturday = (w or {}).get("saturday_update") or {}
    tnf = saturday.get("tnf_result") or {}
    wtd = saturday.get("week_to_date") or {}
    if tnf and wtd:
        return (
            f'<p class="note">Week {int(w["week"])} to date: {e(wtd.get("graded") or "")} graded. '
            f'Full card {e(wtd.get("full_card") or "")}. Leans {e(wtd.get("leans") or "")}. '
            f'Best Bets {e(wtd.get("best_bets") or "")}. '
            f'TNF {e(minus(tnf.get("thursday_pick") or ""))} is a {e(tnf.get("result") or "")}, '
            f'final {e(tnf.get("final") or "")}. '
            f'The Saturday card is separate and is not the line of record on this board.</p>\n'
        )
    early = saturday.get("early_results") or []
    if not early or not wtd:
        return ""
    bits = [
        f'{item.get("game") or ""} {item.get("wednesday_pick") or item.get("thursday_pick") or ""} {item.get("result") or ""}'
        for item in early
    ]
    card_bit = f' Card {e(wtd.get("card") or "")}.' if wtd.get("card") else ""
    return (
        f'<p class="note">Week {int(w["week"])} to date: {e(wtd.get("graded") or "")} graded. '
        f'Full card {e(wtd.get("full_card") or "")}.{card_bit} '
        f'Leans {e(wtd.get("leans") or "")}. '
        f'Best Bets {e(wtd.get("best_bets") or "")}. '
        f'Early results: {e(minus("; ".join(bits)))}. '
        f'The Saturday card is separate and is not the line of record on this board.</p>\n'
    )

def build_live(week):
    body = f"""
<section class="hero hero-sm"><p class="kicker">Market vs Our Spread</p><h1>Live <span class="g">Board</span></h1>
<p class="muted">NFL games with the market spread next to Our Spread, and the score when ESPN has one. The market spread is the median of DraftKings, FanDuel, BetMGM and Caesars, from the home team's side. Negative means the home team is favored.</p></section>
<section class="panel">
<p id="live-updated" class="note" hidden></p>
<div id="live-board" class="table-wrap" aria-live="polite"><p class="muted">Loading lines…</p></div>
{saturday_live_note(week)}
<p class="note">Our Spread is the Week {int(week['week'])} {int(week['season'])} card ({e(week.get('line_column') or 'posted line')}), restated on the same home-team side as the market number. <b>Gap</b> = Market &minus; Our Spread. A dash means that game has no Our Spread on the card. A pick badge is the published side on this card (Best Bet, Lean, Card, Provisional, Conditional, or Hold). Scores are requested for NFL week {int(week['week'])} of {int(week['season'])}, not whatever week a cached scoreboard happens to return.</p>
<p class="note">Scores via ESPN; unofficial, may lag.</p>
<div class="rg"><span class="age">21+</span> <span>Entertainment and opinion only. Not betting advice. Gambling problem? Call <a href="tel:18004262537"><b>1-800-GAMBLER</b></a>.</span></div>
</section>
<script src="{e(asset('assets/live.js'))}" defer></script>
"""
    page("live.html", "Live Board", body,
         desc="Live NFL scores and spreads next to this week's Our Spread, with covering status for published picks. Entertainment and opinion only. Not betting advice. 21+.")

def validate_live(week):
    path = os.path.join(OUT, "live-spreads.json")
    data = json.load(open(path))
    expect = live_spreads_payload(week)
    if data != expect:
        raise SystemExit("live-spreads.json does not match the current weekly card")
    if len(data["games"]) != len(week.get("games") or []):
        raise SystemExit(f"live-spreads.json has {len(data['games'])} games; card has {len(week.get('games') or [])}")
    for g in data["games"]:
        if not g.get("our_label"):
            if g.get("our_team") is not None or g.get("our_point") is not None:
                raise SystemExit(f"live-spreads.json quote mismatch: {g}")
            continue
        parsed = parse_our(g["our_label"])
        if not parsed or ABBR[parsed[0]] != g["our_team"] or parsed[1] != g["our_point"]:
            raise SystemExit(f"live-spreads.json quote mismatch: {g}")
        if g["our_team"] not in (g["home_team"], g["away_team"]):
            raise SystemExit(f"Our Spread team is not in the matchup: {g}")
    # Independent spot check while this file is still the Week 3 2026 card (Sat 9/26 v3 update).
    if week["season"] == 2026 and int(week["week"]) == 3:
        want = {
            ("Atlanta Falcons", "Green Bay Packers"): ("Green Bay Packers", -2.4),
            ("Philadelphia Eagles", "Chicago Bears"): ("Philadelphia Eagles", -2.0),
            ("Cincinnati Bengals", "Pittsburgh Steelers"): ("Cincinnati Bengals", -1.0),
            ("Los Angeles Rams", "Denver Broncos"): ("Los Angeles Rams", -0.7),
            ("Arizona Cardinals", "San Francisco 49ers"): ("San Francisco 49ers", -9.9),
        }
        for (away, home), (our_team, our_point) in want.items():
            g = next(x for x in data["games"] if x["away_team"] == away and x["home_team"] == home)
            if g["our_team"] != our_team or g["our_point"] != our_point:
                raise SystemExit(f"Our Spread mismatch for {away} @ {home}: {g['our_team']} {g['our_point']}")
    live_html = open(os.path.join(OUT, "live.html")).read()
    for needle in ("Live Board", "assets/live.js", "1-800-GAMBLER", "Entertainment and opinion only",
                   'href="live.html" aria-current="page"', "Scores via ESPN; unofficial, may lag."):
        if needle not in live_html:
            raise SystemExit(f"live.html missing {needle}")
    if week["season"] == 2026 and int(week["week"]) == 3:
        by_matchup = {(g["away_abbr"], g["home_abbr"]): g for g in data["games"]}
        expect_pub = {
            ("PHI", "CHI"): ("CHI +4.5", "Best Bet"), ("CIN", "PIT"): ("PIT +3.5", "Best Bet"),
            ("LAR", "DEN"): ("DEN +2.5", "Best Bet"), ("KC", "MIA"): ("MIA +11.5", "Lean"),
            ("ARI", "SF"): ("SF -8.5", "Lean"), ("ATL", "GB"): ("ATL +5.5", "Lean"),
        }
        for mu, (label, tier) in expect_pub.items():
            g = by_matchup[mu]
            if g["pick_label"] != label or g["tier"] != tier:
                raise SystemExit(f"published pick mismatch for {mu}: {g}")
        for mu in (("HOU", "IND"), ("NE", "JAX"), ("LV", "NO"), ("TEN", "NYG"), ("SEA", "WAS"),
                   ("CAR", "CLE"), ("LAC", "BUF"), ("BAL", "DAL"), ("NYJ", "DET"), ("MIN", "TB")):
            g = by_matchup[mu]
            if g["pick_label"] is not None:
                raise SystemExit(f"removed game should not publish a pick: {g}")
    home = open(os.path.join(OUT, "index.html")).read()
    if 'id="live-strip"' not in home or "assets/live.js" not in home:
        raise SystemExit("home page is missing the live scores strip")
    note = "Updated model (v3): starts from the betting market"
    card_html = open(os.path.join(OUT, "card.html")).read()
    archive_path = os.path.join(OUT, "card-2026-w03.html")
    if os.path.exists(archive_path):
        archive = open(archive_path).read().replace("&#x27;", "'")
        if note not in archive:
            raise SystemExit("Sat 9/26 v3 model note missing from the Week 3 archive card")
    if week["season"] == 2026 and int(week["week"]) == 3:
        if note not in card_html.replace("&#x27;", "'") or note not in home.replace("&#x27;", "'"):
            raise SystemExit("Sat 9/26 v3 model note missing from the card or home page")
    if week["season"] == 2026 and int(week["week"]) == 4:
        by_matchup = {(g["away_abbr"], g["home_abbr"]): g for g in data["games"]}
        expect_pub = {
            ("ARI", "NYG"): "NYG +1.5",
            ("LAR", "PHI"): "PHI +3",
            ("DET", "CAR"): "CAR +3.5",
        }
        for mu, label in expect_pub.items():
            g = by_matchup[mu]
            if g["pick_label"] != label or g["tier"] != "Best Bet" or g.get("our_label"):
                raise SystemExit(f"Week 4 Best Bet mismatch for {mu}: {g}")
        for g in data["games"]:
            if (g["away_abbr"], g["home_abbr"]) not in expect_pub and g["pick_label"] is not None:
                raise SystemExit(f"Week 4 game should not publish an extra pick: {g}")
        block_m = re.search(r'<section class="panel week-card">.*?</section>', home, re.S)
        block = block_m.group(0) if block_m else ""
        for needle in ("NYG +1.5", "PHI +3", "CAR +3.5", "Week 4"):
            if needle not in block or needle not in card_html:
                raise SystemExit(f"Week 4 Best Bet missing from home card or weekly card: {needle}")
        for old in ("CHI +4.5 vs PHI", "PIT +3.5 vs CIN", "DEN +2.5 vs LAR"):
            if old in block:
                raise SystemExit(f"Week 3 Best Bet still on the home card: {old}")
        if "Pick 5:" not in block or "TB +3.5" not in block or "Tiebreaker 45" not in block:
            raise SystemExit("Week 4 Pick 5 missing from the home card")
        if "Pick 5:" not in card_html or "TB +3.5" not in card_html or "Tiebreaker 45" not in card_html:
            raise SystemExit("Week 4 Pick 5 missing from the weekly card")
    for gone in ("DET -6.5 vs NYJ", "TB +1.5 vs MIN", "DET \u22126.5 vs NYJ"):
        if gone in home or gone in card_html:
            raise SystemExit(f"removed Lean still listed on the card/home page: {gone}")
    if "IND +2.5 vs HOU" in home or "IND +2.5 vs HOU" in card_html:
        raise SystemExit("IND +2.5 still listed on the card/home page")
    for fname in ("index.html", "card.html", "record.html"):
        doc = open(os.path.join(OUT, fname)).read()
        if 'href="live.html"' not in doc:
            raise SystemExit(f"{fname} missing Live Board link")
    if "live-spreads.json" not in os.listdir(OUT):
        raise SystemExit("live-spreads.json was not written")
    n_our = sum(1 for g in data["games"] if g.get("our_label"))
    print(f"OK live board: Week {data['week']} {data['season']}, {n_our} Our Spreads, {len(data['games'])} games, nav + home link")

def validate_analytics():
    gid = str(CFG.get("ga_measurement_id") or "").strip()
    pages = []
    for dirpath, _, names in os.walk(OUT):
        for name in names:
            if name.endswith(".html"):
                pages.append(os.path.join(dirpath, name))
    basenames = {os.path.basename(p) for p in pages}
    for name in ("index.html", "live.html", "404.html"):
        if name not in basenames:
            raise SystemExit(f"analytics check missing {name}")
    for path in pages:
        text = open(path).read()
        has_tag = "googletagmanager.com/gtag/js" in text or "gtag('config'" in text
        if gid and not has_tag:
            raise SystemExit(f"{os.path.basename(path)} is missing the gtag snippet")
        if not gid and has_tag:
            raise SystemExit(f"{os.path.basename(path)} includes gtag but ga_measurement_id is empty")
    saved = CFG.get("ga_measurement_id", "")
    try:
        CFG["ga_measurement_id"] = "G-TEST1234"
        snippet = gtag_snippet()
        if "https://www.googletagmanager.com/gtag/js?id=G-TEST1234" not in snippet:
            raise SystemExit("gtag snippet missing async script")
        if "gtag('config', 'G-TEST1234')" not in snippet:
            raise SystemExit("gtag snippet missing gtag('config')")
        CFG["ga_measurement_id"] = "   "
        if gtag_snippet() != "":
            raise SystemExit("blank ga_measurement_id should inject nothing")
        CFG["ga_measurement_id"] = "<script>"
        try:
            gtag_snippet()
        except SystemExit as err:
            if "GA4" not in str(err):
                raise
        else:
            raise SystemExit("invalid ga_measurement_id should fail the build")
    finally:
        CFG["ga_measurement_id"] = saved
    print(f"OK analytics: ga_measurement_id {gid or 'empty'}, {len(pages)} pages, snippet injects only when set")

def validate_seo():
    pages = []
    for dirpath, _, names in os.walk(OUT):
        for name in names:
            if name.endswith(".html"):
                pages.append(os.path.join(dirpath, name))
    titles, descs = {}, {}
    for path in pages:
        text = open(path).read()
        name = os.path.basename(path)
        if re.search(r"https://(?!www\.)vectorpicks\.com", text):
            raise SystemExit(f"{name} still points at the apex domain")
        title = re.search(r"<title>(.*?)</title>", text)
        desc = re.search(r'<meta name="description" content="(.*?)"', text)
        if not title or not desc:
            raise SystemExit(f"{name} missing title or description")
        if title.group(1) in titles:
            raise SystemExit(f"duplicate title {title.group(1)!r} on {name} and {titles[title.group(1)]}")
        if desc.group(1) in descs:
            raise SystemExit(f"duplicate description on {name} and {descs[desc.group(1)]}")
        titles[title.group(1)] = name
        descs[desc.group(1)] = name
        for needle in ('property="og:image"', 'og:image:width', 'og:image:height', 'twitter:card" content="summary_large_image"',
                       'rel="canonical"', 'name="viewport"', 'name="theme-color"', 'rel="manifest"', 'apple-touch-icon',
                       'rel="icon"'):
            if needle not in text:
                raise SystemExit(f"{name} missing {needle}")
        if 'class="nav-yt"' not in text or 'target="_blank" rel="noopener">YouTube' not in text:
            raise SystemExit(f"{name} missing the YouTube nav link")
        if "<th" in text and 'scope="col"' not in text:
            raise SystemExit(f"{name} has a table header without scope")
    home = open(os.path.join(OUT, "index.html")).read()
    for needle in ("sub_confirmation=1", "yt-facade", "i.ytimg.com/vi/", "application/ld+json", '"sameAs"',
                   "https://www.youtube.com/@VectorPicks", "Watch &amp; Subscribe on YouTube"):
        if needle not in home:
            raise SystemExit(f"home missing {needle}")
    live_js = open(os.path.join(ROOT, "assets", "live.js")).read()
    if 'scope="col"' not in live_js:
        raise SystemExit("live board headers are missing scope")
    for path in ("sitemap.xml", "robots.txt", "feed.xml"):
        text = open(os.path.join(OUT, path)).read()
        if "https://www.vectorpicks.com" not in text or re.search(r"https://(?!www\.)vectorpicks\.com", text):
            raise SystemExit(f"{path} is not on https://www.vectorpicks.com")
    if not os.path.exists(os.path.join(OUT, "site.webmanifest")):
        raise SystemExit("site.webmanifest was not written")
    print(f"OK seo: www canonical, {len(pages)} unique titles, YouTube nav, JSON-LD, manifest")

def build_methodology():
    body = f'<section class="hero hero-sm"><p class="kicker">How Vector picks</p><h1><span class="g">Methodology</span></h1></section><article class="panel prose">{open(os.path.join(DATA,"methodology.html")).read()}</article>'
    page("methodology.html", "Methodology", body, desc="How VectorPicks builds power ratings, injury adjustments, Our Spread, and Best Bet / Lean / Pass tiers.")

# ---------------------------------------------------------------- feed
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"

def build_feed(eps, out_path):
    def x(s): return html.escape(str(s), quote=False)
    now = format_datetime(datetime.now(timezone.utc))
    items = ""
    for ep in eps:
        # 06:00 UTC, so a Pacific build does not move an archived episode's pubDate.
        dt = datetime.strptime(ep["date"], "%Y-%m-%d").replace(hour=6, tzinfo=timezone.utc)
        url = f"{BASE}/{ep['mp3'].lstrip('/')}"
        guid = ep.get("guid") or url
        items += f"""
    <item>
      <title>{x(ep['title'])}</title>
      <description>{x(ep['description'])}</description>
      <itunes:summary>{x(ep['description'])}</itunes:summary>
      <pubDate>{format_datetime(dt)}</pubDate>
      <enclosure url="{x(url)}" length="{int(ep.get('bytes') or 0)}" type="audio/mpeg"/>
      <guid isPermaLink="false">{x(guid)}</guid>
      <itunes:duration>{x(ep['duration'])}</itunes:duration>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>{'true' if CFG.get('explicit') else 'false'}</itunes:explicit>
      <itunes:keywords>{x(ep['show_type'])}</itunes:keywords>
    </item>"""
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="{ITUNES}" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>{x(CFG['title'])}</title>
    <link>{x(BASE)}/</link>
    <atom:link href="{x(BASE)}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{x(CFG['description'])}</description>
    <language>{x(CFG['language'])}</language>
    <copyright>&#169; {date.today().year} {x(CFG['site_name'])}</copyright>
    <lastBuildDate>{now}</lastBuildDate>
    <itunes:author>{x(CFG['author'])}</itunes:author>
    <itunes:summary>{x(CFG['description'])}</itunes:summary>
    <itunes:owner>
      <itunes:name>{x(CFG['owner_name'])}</itunes:name>
      <itunes:email>{x(CFG['email'])}</itunes:email>
    </itunes:owner>
    <itunes:image href="{x(BASE)}/{x(CFG['artwork'])}"/>
    <image><url>{x(BASE)}/{x(CFG['artwork'])}</url><title>{x(CFG['title'])}</title><link>{x(BASE)}/</link></image>
    <itunes:category text="{x(CFG['itunes_category'])}"><itunes:category text="{x(CFG['itunes_subcategory'])}"/></itunes:category>
    <itunes:explicit>{'true' if CFG.get('explicit') else 'false'}</itunes:explicit>
    <itunes:type>episodic</itunes:type>{items}
  </channel>
</rss>
"""
    with open(out_path, "w") as f:
        f.write(feed)

def validate_feed(path, expect_items=None):
    tree = ET.parse(path)  # raises on malformed XML
    ch = tree.getroot().find("channel")
    ns = {"itunes": ITUNES}
    req_channel = ["title", "link", "description", "language", "itunes:author", "itunes:image", "itunes:category",
                   "itunes:explicit", "itunes:owner/itunes:email", "itunes:owner/itunes:name"]
    missing = [t for t in req_channel if ch.find(t, ns) is None]
    items = ch.findall("item")
    for it in items:
        for t in ["title", "enclosure", "guid", "pubDate", "itunes:duration", "itunes:explicit"]:
            if it.find(t, ns) is None:
                missing.append(f"item/{t}")
        enc = it.find("enclosure")
        if enc is not None and not all(enc.get(a) for a in ("url", "length", "type")):
            missing.append("item/enclosure@attrs")
    img = ch.find("itunes:image", ns).get("href")
    if missing:
        raise SystemExit(f"{path}: missing {missing}")
    if expect_items is not None and len(items) != expect_items:
        raise SystemExit(f"{path}: expected {expect_items} items, got {len(items)}")
    print(f"OK {os.path.relpath(path, ROOT)}: well-formed, {len(items)} item(s), required iTunes tags present, artwork {img}")

# ---------------------------------------------------------------- assets
FONT_UNICODES = "U+0020-007E,U+00A0-00FF,U+2013,U+2014,U+2018,U+2019,U+201C,U+201D,U+2022,U+2026,U+20AC,U+2122,U+2192,U+2212"

def subset_fonts():
    fonts = os.path.join(ROOT, "assets", "fonts")
    jobs = [
        ("Anton-Regular.ttf", "Anton-Regular.woff2", ["--layout-features=kern"]),
        ("Montserrat-VariableFont_wght.ttf", "Montserrat-Variable.woff2", ["--layout-features=kern,liga,calt", "--desubroutinize"]),
    ]
    try:
        subprocess.check_call([sys.executable, "-c", "import fontTools, brotli"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("fonttools/brotli not available; deployed CSS will keep the full TTF")
        return False
    for src, dest, extra in jobs:
        sp = os.path.join(fonts, src)
        dp = os.path.join(fonts, dest)
        if not os.path.exists(sp):
            continue
        before = os.path.getsize(sp)
        subprocess.check_call([
            sys.executable, "-m", "fontTools.subset", sp,
            f"--output-file={dp}", "--flavor=woff2", f"--unicodes={FONT_UNICODES}", *extra,
        ])
        print(f"font {src}: {before} -> {dest} {os.path.getsize(dp)} bytes (saved {before - os.path.getsize(dp)})")
    return True

def convert_webp():
    from PIL import Image
    jobs = [
        ("podcast-cover-600.png", "podcast-cover-600.webp"),
        ("shorts/wk3-2026-thumbnail.png", "shorts/wk3-2026-thumbnail.webp"),
        ("shorts/wk4-2026-thumbnail.png", "shorts/wk4-2026-thumbnail.webp"),
        ("shorts/wk4-2026-sat-thumbnail.png", "shorts/wk4-2026-sat-thumbnail.webp"),
        ("shorts/wk4-2026-leaders-thumbnail.png", "shorts/wk4-2026-leaders-thumbnail.webp"),
    ]
    for src, dest in jobs:
        sp = os.path.join(ROOT, "assets", src)
        dp = os.path.join(ROOT, "assets", dest)
        if os.path.exists(sp):
            before = os.path.getsize(sp)
            Image.open(sp).convert("RGB").save(dp, "WEBP", quality=78, method=6)
            after = os.path.getsize(dp)
            os.remove(sp)
            print(f"webp {src}: {before} -> {dest} {after} bytes (saved {before - after})")
        elif not os.path.exists(dp):
            raise SystemExit(f"missing image {src} (and no {dest})")

def recompress_pngs():
    from PIL import Image
    for rel in ("favicon.png", "og-image.png", "podcast-cover-3000.png"):
        path = os.path.join(ROOT, "assets", rel)
        if not os.path.exists(path):
            continue
        before = os.path.getsize(path)
        tmp = path + ".opt"
        Image.open(path).save(tmp, "PNG", optimize=True)
        after = os.path.getsize(tmp)
        if after + 32 < before:
            os.replace(tmp, path)
            print(f"png {rel}: {before} -> {after} bytes (saved {before - after})")
        else:
            os.remove(tmp)

def minify_css(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([{}:;,])\s*", r"\1", text)
    return text.strip() + "\n"

def version_css_urls(css):
    def repl(m):
        raw = m.group(1).strip().strip("'\"")
        if raw.startswith(("data:", "http:", "https:")):
            return m.group(0)
        path = os.path.normpath(os.path.join(OUT, "assets", raw.split("?", 1)[0]))
        if os.path.isfile(path):
            rel = raw.split("?", 1)[0]
            return f'url("{rel}?v={sha10(path)}")'
        return m.group(0)
    return re.sub(r"url\(([^)]+)\)", repl, css)

def write_public_css():
    src = os.path.join(ROOT, "assets", "style.css")
    css = version_css_urls(minify_css(open(src).read()))
    woff = os.path.join(OUT, "assets", "fonts", "Anton-Regular.woff2")
    if not os.path.exists(woff):
        css = css.replace("fonts/Anton-Regular.woff2", "fonts/Anton-Regular.ttf")
        css = css.replace("fonts/Montserrat-Variable.woff2", "fonts/Montserrat-VariableFont_wght.ttf")
        css = version_css_urls(css)
    with open(os.path.join(OUT, "assets", "style.css"), "w") as f:
        f.write(css)

def generate_icons():
    from PIL import Image
    src = os.path.join(ROOT, "brand", "youtube-profile.png")
    if not os.path.exists(src):
        src = os.path.join(ROOT, "assets", "favicon.png")
    im = Image.open(src).convert("RGBA")
    out = os.path.join(OUT, "assets")
    for size, name in ((180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
        im.resize((size, size), Image.Resampling.LANCZOS).save(os.path.join(out, name), "PNG", optimize=True)

def drop_unreferenced_fonts():
    fonts = os.path.join(OUT, "assets", "fonts")
    if not os.path.isdir(fonts):
        return
    if os.path.exists(os.path.join(fonts, "Anton-Regular.woff2")) and os.path.exists(os.path.join(fonts, "Montserrat-Variable.woff2")):
        for name in os.listdir(fonts):
            if name.endswith(".ttf"):
                os.remove(os.path.join(fonts, name))

def flag_large_assets():
    for root in (os.path.join(ROOT, "assets"), OUT):
        for dirpath, _, names in os.walk(root):
            for name in names:
                full = os.path.join(dirpath, name)
                n = os.path.getsize(full)
                if n > 300 * 1024:
                    print(f"LARGE {n} bytes  {os.path.relpath(full, ROOT)}")

def write_manifest():
    icons = []
    for name, size in (("icon-192.png", "192x192"), ("icon-512.png", "512x512")):
        rel = f"assets/{name}"
        icons.append({"src": "/" + asset(rel), "sizes": size, "type": "image/png", "purpose": "any"})
    manifest = {
        "name": "Vector Picks",
        "short_name": "Vector Picks",
        "description": CFG["description"],
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#081834",
        "theme_color": "#081834",
        "icons": icons,
    }
    with open(os.path.join(OUT, "site.webmanifest"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

# ---------------------------------------------------------------- AI picks
def load_ai_weeks():
    """data/ai-picks/YYYY-wNN.json, one file per week (same shape as 2026-w03.json)."""
    weeks = []
    for p in sorted(glob.glob(os.path.join(DATA, "ai-picks", "*.json"))):
        w = json.load(open(p))
        w["_path"] = p
        w["slug"] = f"ai-picks-{w['season']}-w{int(w['week']):02d}"
        regrade_ai_week(w)
        weeks.append(w)
    weeks.sort(key=lambda w: (w["season"], w["week"]))
    return weeks

def fmt_units(u):
    return (f"{u:g}U")

BANNED_PUBLIC = re.compile(
    r"dr\.?\s*bob|walterfootball|walter football|\bwalt\b|sharp football|numbers game|cynthia|frelund|unexpected points|kevin cole|sportsline",
    re.I,
)

def public_name_violation(text):
    """Paid-source name that must not ship, or None.

    The player Walter Nolen is not a source and stays in the Week 8 archive.
    """
    hit = BANNED_PUBLIC.search(text or "")
    if hit:
        return hit.group(0)
    scrubbed = re.sub(r"walter nolen", "", text or "", flags=re.I)
    word = re.search(r"\bwalter\b", scrubbed, re.I)
    if word:
        return word.group(0)
    return None
PICK_RE = re.compile(r"^([A-Z]{2,3})\s+([+-])(\d+(?:\.\d+)?)$")
FINAL_RE = re.compile(r"^([A-Z]{2,3})\s+(\d+),\s*([A-Z]{2,3})\s+(\d+)(?:\s*\(OT\))?$")
ATS_BADGE = {"W": ("win", "WIN"), "L": ("loss", "LOSS"), "P": ("push", "PUSH")}

def parse_ats_pick(pick):
    """Team and the points added to that team's score. None when it is not a side."""
    if not isinstance(pick, str):
        return None
    m = PICK_RE.match(pick.strip())
    if not m:
        return None
    points = float(m.group(3))
    return m.group(1), (points if m.group(2) == "+" else -points)

def final_score(g):
    """(away, home) only when the game is final. In-progress scores are ignored."""
    sc = g.get("score")
    if isinstance(sc, dict):
        if sc.get("status") != "final":
            return None
        try:
            return int(sc["away"]), int(sc["home"])
        except (KeyError, TypeError, ValueError):
            return None
    final = g.get("final")
    if not isinstance(final, str):
        return None
    m = FINAL_RE.match(final.strip())
    if not m:
        return None
    away, home = g["game"].split("@")
    if m.group(1) != away or m.group(3) != home:
        return None
    return int(m.group(2)), int(m.group(4))

def grade_ats(pick, g):
    """W/L/P at the listed line, or None when the game is not final."""
    parsed = parse_ats_pick(pick)
    scored = final_score(g)
    if not parsed or not scored:
        return None
    team, spread = parsed
    away, home = g["game"].split("@")
    away_s, home_s = scored
    if team == away:
        margin = away_s + spread - home_s
    elif team == home:
        margin = home_s + spread - away_s
    else:
        raise SystemExit(f"{g['game']}: pick {pick!r} is not one of the two teams")
    if margin > 0:
        return "W"
    if margin < 0:
        return "L"
    return "P"

def json_num(n):
    n = float(n)
    return int(n) if n == int(n) else n

def tally_marks(marks):
    w = l = p = pending = 0
    for mark in marks:
        if mark == "W":
            w += 1
        elif mark == "L":
            l += 1
        elif mark == "P":
            p += 1
        else:
            pending += 1
    return [w, l, p], pending

def as_pick(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return str(value.get("pick") or "").strip()
    return ""

def vector_bet_rows(raw, games, sides=None):
    """Ordered (game id, pick, units or None).

    Dict form is game-id keyed (Best Bets and Leans). List form is
    {game, pick, units}, the contest card used from Week 4.
    """
    known = {g["game"] for g in games}
    by_pick = {}
    if isinstance(sides, dict):
        for gid, value in sides.items():
            pick = as_pick(value)
            if gid in known and pick:
                by_pick.setdefault(pick, gid)
    rows = []
    if isinstance(raw, dict):
        for gid, value in raw.items():
            pick = as_pick(value)
            if gid in known and pick:
                units = value.get("units") if isinstance(value, dict) else None
                rows.append((gid, pick, units))
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                pick, gid, units = item.strip(), None, None
            elif isinstance(item, dict):
                pick = as_pick(item)
                gid = item.get("game") or None
                units = item.get("units")
            else:
                continue
            if not gid:
                gid = by_pick.get(pick)
            if gid in known and pick and parse_ats_pick(pick):
                rows.append((gid, pick, units))
    return rows

def vector_full_sides(vec, games):
    sides = vec.get("sides") if vec else None
    game_ids = [g["game"] for g in games]
    return isinstance(sides, dict) and bool(game_ids) and all(gid in sides for gid in game_ids)

def vector_published(vec, games):
    """Best bets, leans, grid sides, and stated best-bet units.

    A full `sides` map is the grid when every game is listed. Otherwise the
    grid is Best Bets and Leans only, with a dash on the rest.
    """
    if not vec:
        return {}, {}, {}, {}
    game_ids = [g["game"] for g in games]
    sides = vec.get("sides") if isinstance(vec.get("sides"), dict) else {}
    best_rows = vector_bet_rows(vec.get("best_bets"), games, sides)
    lean_rows = vector_bet_rows(vec.get("leans"), games, sides)
    best = {gid: pick for gid, pick, _ in best_rows}
    leans = {gid: pick for gid, pick, _ in lean_rows}
    units = {gid: u for gid, _, u in best_rows}
    if vector_full_sides(vec, games):
        full = {}
        for gid in game_ids:
            pick = as_pick(sides.get(gid))
            if pick and not parse_ats_pick(pick):
                raise SystemExit(f"{gid}: vector side {pick!r} is not a spread")
            if parse_ats_pick(pick):
                full[gid] = pick
        return best, leans, full, units
    shown = dict(best)
    shown.update(leans)
    return best, leans, shown, units

def vector_pick_game(vec, best, leans, pick):
    sides = vec.get("sides") if isinstance(vec.get("sides"), dict) else {}
    for gid, pk in list(sides.items()) + list(best.items()) + list(leans.items()):
        if pk == pick:
            return gid
    return None

def regrade_ai_week(w):
    """Grade every listed side from stored final scores and write the results back.

    Updating a game's score and rebuilding recomputes highlights and the scoreboard.
    Games without status "final" stay ungraded.
    """
    games = {g["game"]: g for g in w["games"]}
    for g in w["games"]:
        scored = final_score(g)
        if not scored:
            continue
        away, home = g["game"].split("@")
        ot = ""
        sc = g.get("score")
        if isinstance(sc, dict) and sc.get("overtime"):
            ot = " (OT)"
        g["final"] = f"{away} {scored[0]}, {home} {scored[1]}{ot}"
    best, leans, shown, bet_units = vector_published(w.get("vector") or {}, w["games"])
    picks = {}
    def add(gid, pick):
        if gid in games and isinstance(pick, str) and pick.strip():
            picks.setdefault(gid, set()).add(pick.strip())
    def side_pick(raw):
        return as_pick(raw)
    def hold_pick(raw):
        return isinstance(raw, dict) and raw.get("needs_confirmation")
    for a in w.get("ais") or []:
        held = set()
        for gid, raw in (a.get("sides") or {}).items():
            pick = side_pick(raw)
            if hold_pick(raw):
                if pick:
                    held.add(pick)
                continue
            add(gid, pick)
        def gid_for(pick):
            if pick in held:
                return None
            for gid, raw in (a.get("sides") or {}).items():
                if side_pick(raw) == pick and not hold_pick(raw):
                    return gid
            return None
        for b in a.get("best_bets") or []:
            if b.get("needs_confirmation"):
                continue
            add(gid_for(b.get("pick")), b.get("pick"))
        for pick in a.get("pick5") or []:
            add(gid_for(pick), pick)
    for gid, pick in {**best, **leans, **shown}.items():
        add(gid, pick)
    results = {}
    for g in w["games"]:
        gid = g["game"]
        bucket = {}
        for pick in sorted(picks.get(gid) or []):
            mark = grade_ats(pick, g)
            if mark:
                bucket[pick] = mark
        if bucket:
            results[gid] = bucket
    w["results"] = results
    def mark_of(gid, pick):
        return (results.get(gid) or {}).get(pick)
    def side_gid(a, pick):
        for gid, pk in (a.get("sides") or {}).items():
            if as_pick(pk) == pick:
                return gid
        return None
    grades = {}
    for a in w.get("ais") or []:
        side_marks = [mark_of(gid, as_pick(raw)) for gid, raw in (a.get("sides") or {}).items()]
        sides, sides_pending = tally_marks(side_marks)
        units = 0.0
        bb_marks = []
        for b in a.get("best_bets") or []:
            mark = mark_of(side_gid(a, b.get("pick")), b.get("pick"))
            bb_marks.append(mark)
            stake = b.get("units")
            stake = 1.0 if stake is None else float(stake)
            if mark == "W":
                units += stake
            elif mark == "L":
                units -= stake
        _, bb_pending = tally_marks(bb_marks)
        p5_marks = [mark_of(side_gid(a, pick), pick) for pick in (a.get("pick5") or [])]
        pick5, pick5_pending = tally_marks(p5_marks)
        grades[a["id"]] = {
            "sides": sides,
            "sides_pending": sides_pending,
            "best_bet_units": json_num(units),
            "best_bets_pending": bb_pending,
            "pick5": pick5,
            "pick5_pending": pick5_pending,
        }
    if w.get("vector"):
        # Stated unit size when the card has one; otherwise flat 1U. Leans count as sides, not best-bet units.
        vec = w["vector"]
        side_marks = [mark_of(gid, pick) for gid, pick in shown.items()]
        sides, sides_pending = tally_marks(side_marks)
        units = 0.0
        bb_marks = []
        for gid, pick in best.items():
            mark = mark_of(gid, pick)
            bb_marks.append(mark)
            stake = bet_units.get(gid)
            stake = 1.0 if stake is None else float(stake)
            if mark == "W":
                units += stake
            elif mark == "L":
                units -= stake
        _, bb_pending = tally_marks(bb_marks)
        p5_list = vec.get("pick5") if isinstance(vec.get("pick5"), list) else []
        entry = {
            "sides": sides,
            "sides_pending": sides_pending,
            "best_bet_units": json_num(units),
            "best_bets_pending": bb_pending,
            "pick5": None,
        }
        if p5_list:
            p5_marks = [mark_of(vector_pick_game(vec, best, leans, pick), pick) for pick in p5_list]
            pick5, pick5_pending = tally_marks(p5_marks)
            entry["pick5"] = pick5
            entry["pick5_pending"] = pick5_pending
        grades["vector"] = entry
    w["grades"] = grades
    ungraded = [g["game"] for g in w["games"] if g["game"] in picks and not final_score(g)]
    w["ungraded_games"] = ungraded
    w["graded"] = not ungraded and bool(picks)
    save_ai_week(w)

def save_ai_week(w):
    path = w.get("_path")
    if not path:
        return
    data = {k: v for k, v in w.items() if k != "slug" and not str(k).startswith("_")}
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if os.path.exists(path) and open(path).read() == text:
        return
    with open(path, "w") as f:
        f.write(text)

def ats_badge(res):
    if res not in ATS_BADGE:
        return ""
    cls, label = ATS_BADGE[res]
    return f' <span class="res res-{cls}">{label}</span>'

def predicted_score_text(raw):
    """Predicted score only when the side published a real one.

    Missing, blank, numeric, and the literal undefined are not scores.
    The grid does not print those, so a week without scores cannot show
    "undefined" or an empty score field.
    """
    if not isinstance(raw, dict):
        return ""
    score = raw.get("score")
    if not isinstance(score, str):
        return ""
    text = score.strip()
    if not text or text.lower() == "undefined":
        return ""
    return text

def ai_cell(pick, units=None, tag=None, res=None):
    if not pick:
        return '<span class="muted">&mdash;</span>'
    extra = ""
    if units is not None:
        extra += f' <span class="ai-u">{e(fmt_units(units))}</span>'
    if tag:
        extra += f' <span class="sub">{e(tag)}</span>'
    extra += ats_badge(res)
    return f"<b>{e(minus(pick))}</b>{extra}"

def pick_li(pick, res=None, units=None, sub=None):
    cls = ' class="covered"' if res == "W" else ""
    extra = ""
    if units is not None:
        extra += f' <span class="ai-u">{e(fmt_units(units))}</span>'
    if sub:
        extra += f' <span class="sub">{e(sub)}</span>'
    extra += ats_badge(res)
    return f"<li{cls}>{e(minus(pick))}{extra}</li>"

def missing_ai_list(w):
    """AIs this week names as missing. An id that also answered is not missing."""
    answered = {a.get("id") for a in (w.get("ais") or []) if isinstance(a, dict)}
    out = []
    for raw in w.get("missing_ais") or []:
        if isinstance(raw, dict) and raw.get("id") not in answered:
            out.append(raw)
    return out

def board_columns(w, ai_weeks):
    """Answered AIs, with a missing AI put back where it last appeared.

    A week that lists every AI keeps that week's order exactly.
    The previous week is the template. If that week also omitted someone,
    the slot comes from the last older week whose answers included that id,
    so a second missing week does not slide the column to the end.
    """
    answered = [a for a in (w.get("ais") or []) if isinstance(a, dict)]
    missing = missing_ai_list(w)
    if not missing:
        return [("ai", a) for a in answered]
    by_answer = {a.get("id"): a for a in answered}
    by_missing = {m.get("id"): m for m in missing}
    season, week = int(w.get("season") or 0), int(w.get("week") or 0)
    older = [x for x in (ai_weeks or []) if (int(x.get("season") or 0), int(x.get("week") or 0)) < (season, week)]
    prev = older[-1] if older else None
    columns = []
    used = set()
    if prev:
        for a in prev.get("ais") or []:
            eid = a.get("id")
            if eid in by_answer and eid not in used:
                columns.append(("ai", by_answer[eid]))
                used.add(eid)
            elif eid in by_missing and eid not in used:
                columns.append(("missing", by_missing[eid]))
                used.add(eid)
    for a in answered:
        eid = a.get("id")
        if eid not in used:
            columns.append(("ai", a))
            used.add(eid)
    for m in missing:
        eid = m.get("id")
        if eid in used:
            continue
        insert_at = None
        for src in reversed(older):
            ids = [a.get("id") for a in (src.get("ais") or []) if isinstance(a, dict)]
            if eid not in ids:
                continue
            idx = ids.index(eid)
            known = {item.get("id"): i for i, (_kind, item) in enumerate(columns)}
            insert_at = len(columns)
            placed = False
            for prev_id in reversed(ids[:idx]):
                if prev_id in known:
                    insert_at = known[prev_id] + 1
                    placed = True
                    break
            if not placed:
                for next_id in ids[idx + 1:]:
                    if next_id in known:
                        insert_at = known[next_id]
                        break
            break
        if insert_at is None:
            columns.append(("missing", m))
        else:
            columns.insert(insert_at, ("missing", m))
        used.add(eid)
    return columns

def scoreboard_entrants(weeks):
    """Latest week's order, plus anyone a later week dropped, in their old slot.

    When the latest week still lists everyone, the rows stay that week's order.
    """
    last = weeks[-1]
    entrants = [(a["id"], a["name"]) for a in last.get("ais") or []]
    seen = {eid for eid, _ in entrants}
    for older in reversed(weeks[:-1]):
        ids = [(a.get("id"), a.get("name") or a.get("id")) for a in (older.get("ais") or []) if isinstance(a, dict)]
        for idx, (eid, name) in enumerate(ids):
            if not eid or eid in seen:
                continue
            known = {item[0]: i for i, item in enumerate(entrants)}
            insert_at = len(entrants)
            placed = False
            for prev_id, _ in reversed(ids[:idx]):
                if prev_id in known:
                    insert_at = known[prev_id] + 1
                    placed = True
                    break
            if not placed:
                for next_id, _ in ids[idx + 1:]:
                    if next_id in known:
                        insert_at = known[next_id]
                        break
            entrants.insert(insert_at, (eid, name))
            seen.add(eid)
    return entrants

def ai_scoreboard(ai_weeks):
    """Season totals from stored grades. Partial weeks still show the games that are final."""
    last = ai_weeks[-1]
    entrants = scoreboard_entrants(ai_weeks)
    vec = last.get("vector")
    tot = {}
    for w in ai_weeks:
        for eid, g in (w.get("grades") or {}).items():
            t = tot.setdefault(eid, {"s": [0, 0, 0], "s_pend": 0, "u": 0.0, "u_pend": 0, "p5": [0, 0, 0], "p5_pend": 0, "has_p5": False})
            for i, n in enumerate(g.get("sides") or [0, 0, 0]):
                t["s"][i] += n
            t["s_pend"] += g.get("sides_pending") or 0
            t["u"] += g.get("best_bet_units") or 0
            t["u_pend"] += g.get("best_bets_pending") or 0
            if g.get("pick5") is not None:
                t["has_p5"] = True
                for i, n in enumerate(g["pick5"]):
                    t["p5"][i] += n
                t["p5_pend"] += g.get("pick5_pending") or 0
    pend_txt = "Grades after Monday night"
    def pend_sub(n):
        return f'<span class="sub">{int(n)} not final</span>' if n else ""
    def row(eid, name, has_p5=True, cls=""):
        t = tot.get(eid)
        if not t:
            cells = f'<td data-l="Sides W-L-P" class="muted">{pend_txt}</td><td data-l="Best-bet units" class="muted">{pend_txt}</td><td data-l="Pick 5" class="muted">{pend_txt if has_p5 else "n/a"}</td>'
        else:
            p5 = (f'<b>{"-".join(map(str, t["p5"]))}</b>{pend_sub(t["p5_pend"])}') if (has_p5 and t["has_p5"]) else "n/a"
            cells = (f'<td data-l="Sides W-L-P"><b>{"-".join(map(str, t["s"]))}</b>{pend_sub(t["s_pend"])}</td>'
                     f'<td data-l="Best-bet units"><b>{minus(f"{t["u"]:+g}U")}</b>{pend_sub(t["u_pend"])}</td>'
                     f'<td data-l="Pick 5">{p5}</td>')
        attr = f' class="{cls}"' if cls else ""
        return f'<tr{attr}><td class="game" data-l="Entrant"><b>{e(name)}</b></td>{cells}</tr>'
    head = '<thead><tr><th scope="col">Entrant</th><th scope="col">Sides W-L-P</th><th scope="col">Best-bet units</th><th scope="col">Pick 5</th></tr></thead>'
    ai_rows = "".join(row(i, n) for i, n in entrants)
    ai_tbl = f'<h3>The AIs</h3><div class="table-wrap"><table class="rec-table ai-score">{head}<tbody>{ai_rows}</tbody></table></div>'
    ref_rows = ""
    if vec:
        ref_rows += row("vector", vec["name"] + " (ours)", cls="vec-row")
    ref_tbl = f'<h3>Super Agent Vector (ours, not an AI chatbot entry)</h3><div class="table-wrap"><table class="rec-table ai-score">{head}<tbody>{ref_rows}</tbody></table></div>' if ref_rows else ""
    if ref_tbl:
        full = any(vector_full_sides(w.get("vector") or {}, w.get("games") or []) for w in ai_weeks)
        has_p5 = any(isinstance((w.get("vector") or {}).get("pick5"), list) and (w.get("vector") or {}).get("pick5") for w in ai_weeks)
        if full or has_p5:
            ref_tbl += '<p class="note">Vector sides are every game on a week that publishes a full side map, and Best Bets plus Leans on earlier weeks. Best-bet units use the stated size, or flat 1U when none is stated. Pick 5 counts when Vector published one.</p>'
        else:
            ref_tbl += '<p class="note">Vector sides are the published Best Bets and Leans. Best-bet units are flat 1U. Pick 5 does not apply.</p>'
    notes = []
    for w in ai_weeks:
        if w.get("graded"):
            continue
        left = w.get("ungraded_games") or []
        labels = []
        by_id = {g["game"]: g.get("label") or g["game"] for g in w.get("games") or []}
        for gid in left:
            labels.append(by_id.get(gid, gid))
        if w.get("grades") and labels:
            if len(labels) == len(w.get("games") or []):
                notes.append(f"Week {w['week']} {w['season']}: no finals yet, so those picks are left out of the records above.")
            else:
                notes.append(f"Week {w['week']} {w['season']}: {e(', '.join(labels))} not final, so those picks are left out of the records above.")
        elif not w.get("grades"):
            notes.append(f"Week {w['week']} {w['season']}: <b>{pend_txt}</b> (pending).")
        for miss in missing_ai_list(w):
            name = e(miss.get("name") or miss.get("id") or "An AI")
            reason = e(miss.get("reason") or "No answer this week")
            notes.append(
                f"Week {w['week']} {w['season']}: {name} has no answer this week. {reason} "
                f"Nothing was filled in, so {name} is not in the Week {w['week']} rows above."
            )
    pend_note = f'<p class="note">{" ".join(notes)}</p>' if notes else ""
    return ai_tbl + ref_tbl + pend_note

def card_link_for(w):
    """Link a week's AI page to that week's card, not whichever card is current."""
    weeks = globals().get("WEEKS") or []
    match = next((c for c in weeks if c.get("season") == w.get("season") and int(c.get("week")) == int(w.get("week"))), None)
    if not match:
        return ""
    latest = weeks[-1]
    current = latest.get("season") == w.get("season") and int(latest.get("week")) == int(w.get("week"))
    href = "card.html" if current else match["slug"] + ".html"
    return f' Full numbers on the <a href="{href}">Weekly Card</a>.'

def vector_flag_block(vec, games, shown, res):
    flag_map = vec.get("flags") if isinstance(vec.get("flags"), dict) else {}
    items = ""
    for gid, label in flag_map.items():
        pk = shown.get(gid)
        g = games.get(gid)
        if not pk or not g:
            continue
        mark = (res.get(gid) or {}).get(pk)
        items += pick_li(pk, res=mark, sub=f"{g.get('label') or gid} · {label}")
    if not items:
        return ""
    return f'<div><h3>Flags</h3><ul class="picks">{items}</ul><p class="note">Confirmed Friday/Saturday.</p></div>'

def vector_top5_section(w):
    """Westgate Vector Top 5, plus an optional provisional next-week look.

    This is a different board from the DraftKings AI grid. It renders only
    when the week file publishes it.
    """
    block = w.get("vector_top5")
    if not isinstance(block, dict) or not block.get("picks"):
        return ""
    items = ""
    for p in block["picks"]:
        res = str(p.get("result") or "").strip().upper()
        mark = {"WIN": "W", "LOSS": "L", "PUSH": "P"}.get(res)
        if res and mark is None:
            raise SystemExit(f"Vector Top 5 result {res!r} is not WIN, LOSS, or PUSH")
        cls = ' class="covered"' if mark == "W" else ""
        label = f"{p.get('rank', '')}. {p.get('pick', '')}"
        if p.get("matchup"):
            label += f" {p['matchup']}"
        extra = ats_badge(mark)
        if p.get("final"):
            extra += f' <span class="sub">{e(p["final"])}</span>'
        if p.get("note"):
            extra += f' <span class="sub">{e(p["note"])}</span>'
        items += f"<li{cls}>{e(minus(label))}{extra}</li>"
    note = f'<p class="note">{e(block["note"])}</p>' if block.get("note") else ""
    rec = e(block.get("record") or "")
    kicker = e(block.get("kicker") or "Westgate SuperContest lines")
    html_block = f'''<section class="panel top5-block" id="vector-top5"><div class="top5-head"><div><p class="kicker">{kicker}</p><h2>Vector <span class="g">Top 5</span></h2></div><div class="wk-rec"><small>WEEK {int(w["week"])}</small><b>{rec}</b></div></div>
{note}<ol class="picks top5-list">{items}</ol></section>'''
    nxt = w.get("vector_top5_next")
    if isinstance(nxt, dict) and nxt.get("edges"):
        rows = ""
        for edge in nxt["edges"]:
            label = f"{edge.get('rank', '')}. {edge.get('side', '')}"
            if edge.get("matchup"):
                label += f" {edge['matchup']}"
            rows += f"<li>{e(minus(label))}</li>"
        byes = [str(b) for b in (nxt.get("byes") or [])]
        bits = [nxt.get("label") or "Week 10 early look — provisional, lines will move, final card Thursday"]
        if nxt.get("line_source"):
            bits.append(f"Lines: {nxt['line_source']}.")
        if byes:
            bits.append("Byes: " + ", ".join(byes) + ".")
        if nxt.get("note"):
            bits.append(nxt["note"])
        html_block += f'''<section class="panel top5-next" id="week-10-early"><p class="kicker">Not a locked card</p><h2>Week 10 <span class="g">early look</span></h2>
<p class="note">{e(" ".join(bits))}</p>
<ul class="picks">{rows}</ul></section>'''
        early = html_block.split('id="week-10-early"', 1)[-1]
        if re.search(r"SEA\s*@\s*LV", early):
            raise SystemExit("Week 10 early look must not publish SEA@LV")
    if BANNED_PUBLIC.search(html_block):
        raise SystemExit("Vector Top 5 section names a source that stays off the site")
    return html_block

def build_ai_picks(w, ai_weeks, fname):
    ais = w["ais"]
    vec = w.get("vector") or {}
    res = w.get("results") or {}
    games = {g["game"]: g for g in w["games"]}
    best, leans, shown, bet_units = vector_published(vec, w["games"])
    full_card = vector_full_sides(vec, w["games"])
    p5_list = vec.get("pick5") if isinstance(vec.get("pick5"), list) else []
    columns = board_columns(w, ai_weeks)
    missing = missing_ai_list(w)
    def cell(name, pick, gid, extra_cls=""):
        mark = (res.get(gid) or {}).get(pick) if pick else None
        cls = " ".join(x for x in (extra_cls, "covered" if mark == "W" else "") if x)
        attr = f' class="{cls}"' if cls else ""
        return f'<td data-l="{e(name)}"{attr}>{ai_cell(pick, res=mark)}</td>'
    rows = ""
    for g in w["games"]:
        gid = g["game"]
        final = f'<span class="sub">Final: {e(g["final"])}</span>' if g.get("final") else ""
        if not final and g.get("status_note"):
            final = f'<span class="sub">{e(g["status_note"])}</span>'
        cells = ""
        for kind, a in columns:
            if kind == "missing":
                reason = a.get("reason") or "No answer this week"
                cells += (
                    f'<td data-l="{e(a.get("name") or "AI")}" class="muted">'
                    f'<b>No answer this week</b> <span class="why">{e(reason)}</span></td>'
                )
                continue
            raw = (a.get("sides") or {}).get(gid)
            side = as_pick(raw)
            if a.get("pending") and not side:
                cells += f'<td data-l="{e(a["name"])}" class="muted">pending</td>'
                continue
            held = isinstance(raw, dict) and raw.get("needs_confirmation")
            mark = None if held else ((res.get(gid) or {}).get(side) if side else None)
            cls = "covered" if mark == "W" else ""
            attr = f' class="{cls}"' if cls else ""
            extra = ""
            if held:
                extra += ' <span class="needs-confirm">needs confirmation</span>'
            if isinstance(raw, dict) and raw.get("after_kickoff"):
                extra += ' <span class="late-note">submitted after kickoff</span>'
            if isinstance(raw, dict) and raw.get("confidence"):
                extra += f' <span class="sub">{e(raw["confidence"])}</span>'
            # No predicted-score cell. predicted_score_text() is empty when the
            # side has no score, and older weeks already omit the score, so it
            # stays omitted. Never print "undefined" or a blank score.
            if isinstance(raw, dict) and raw.get("note"):
                extra += f' <span class="late-note">{e(raw["note"])}</span>'
            if isinstance(raw, dict) and raw.get("reason"):
                extra += f' <span class="why">{e(minus(raw["reason"]))}</span>'
            cells += f'<td data-l="{e(a["name"])}"{attr}>{ai_cell(side, res=mark)}{extra}</td>'
        if vec:
            pick = shown.get(gid)
            mark = (res.get(gid) or {}).get(pick) if pick else None
            cls = " ".join(x for x in ("vec-col", "covered" if mark == "W" else "") if x)
            attr = f' class="{cls}"' if cls else ""
            badge = ""
            if gid in best:
                badge += " " + tier_badge("Best Bet")
            flag = (vec.get("flags") or {}).get(gid) if isinstance(vec.get("flags"), dict) else None
            if flag:
                short = flag.split()[0]
                badge += " " + tier_badge(short)
                rest = flag[len(short):].strip()
                if rest:
                    badge += f' <span class="sub">{e(rest)}</span>'
            raw_side = (vec.get("sides") or {}).get(gid)
            if isinstance(raw_side, dict) and raw_side.get("note"):
                badge += f' <span class="late-note">{e(raw_side["note"])}</span>'
            cells += f'<td data-l="Vector"{attr}>{ai_cell(pick, res=mark)}{badge}</td>'
        line_label = w.get("line_label") or "Westgate"
        rows += f'<tr><td class="game"><b>{e(g["label"])}</b><span class="sub">{e(g["day"])} {e(g["date"][5:].replace("-", "/"))}{(" &middot; " + e(g["kickoff_pt"])) if g.get("kickoff_pt") else ""}</span>{final}</td><td data-l="{e(line_label)}" class="muted">{e(minus(g.get("line") or g["westgate"]))}</td>{cells}</tr>'
    line_label = w.get("line_label") or "Westgate"
    head_cells = ""
    for kind, a in columns:
        if kind == "missing":
            head_cells += f'<th scope="col">{e(a.get("name") or "AI")}<span class="sub">no answer</span></th>'
        else:
            head_cells += f'<th scope="col">{e(a["name"])}</th>'
    head = f'<th scope="col">Game</th><th scope="col">{e(line_label)}</th>' + head_cells
    if vec:
        head += '<th scope="col">Vector<span class="sub">ours</span></th>'
    def side_gid(a, pick):
        for gid, pk in (a.get("sides") or {}).items():
            if as_pick(pk) == pick:
                return gid
        return None
    def conf_sub(a, pick, held):
        if held:
            return "needs confirmation"
        for raw in (a.get("sides") or {}).values():
            if as_pick(raw) == pick and isinstance(raw, dict) and raw.get("confidence"):
                return raw["confidence"]
        return None
    def needs_confirmation(a, pick):
        for raw in (a.get("sides") or {}).values():
            if isinstance(raw, dict) and raw.get("needs_confirmation") and as_pick(raw) == pick:
                return True
        return False
    # Older boards keep the headings they already shipped. A provisional week
    # with no predicted score says Best Bets and Top 5.
    if w.get("provisional"):
        bet_heading = "Best Bets"
        pick_heading = "Top 5"
    else:
        bet_heading = "Best bets"
        pick_heading = "Pick 5"
    raw_p5_label = vec.get("pick5_label") if isinstance(vec, dict) else None
    if isinstance(raw_p5_label, str) and raw_p5_label.strip():
        p5_heading = e(raw_p5_label.strip())
    else:
        p5_heading = pick_heading
    cards = ""
    for kind, a in columns:
        if kind == "missing":
            reason = a.get("reason") or "No answer this week"
            cards += (
                f'<div class="panel" id="missing-{e(a.get("id") or "ai")}"><h2>{e(a.get("name") or "AI")}</h2>'
                f'<p class="sub">No answer this week</p><p class="note">{e(reason)}</p></div>'
            )
            continue
        if a.get("pending") and not (a.get("best_bets") or []) and not (a.get("pick5") or []):
            continue
        bb = ""
        for b in a["best_bets"]:
            held = b.get("needs_confirmation") or needs_confirmation(a, b.get("pick"))
            mark = None if held else (res.get(side_gid(a, b["pick"])) or {}).get(b["pick"])
            bb += pick_li(b["pick"], res=mark, units=b.get("units"), sub=conf_sub(a, b.get("pick"), held))
        p5 = ""
        for p in a["pick5"]:
            held = needs_confirmation(a, p)
            mark = None if held else (res.get(side_gid(a, p)) or {}).get(p)
            p5 += pick_li(p, res=mark, sub=conf_sub(a, p, held))
        stamp = e(a["timing"]) if a.get("timing") else f'Received {e(a.get("received", ""))}'
        tb = f'<p class="note">Tiebreaker: {e(a["tiebreaker"])}</p>' if a.get("tiebreaker") else ""
        card_note = f'<p class="note">{e(a["card_note"])}</p>' if a.get("card_note") else ""
        cards += f'<div class="panel"><h2>{e(a["name"])}</h2><p class="sub">{stamp}</p><h3>{bet_heading}</h3><ul class="picks big">{bb}</ul><h3>{pick_heading}</h3><ol class="picks">{p5}</ol>{tb}{card_note}</div>'
    if vec:
        bb = "".join(pick_li(pk, res=(res.get(gid) or {}).get(pk), units=bet_units.get(gid), sub=(games.get(gid) or {}).get("label")) for gid, pk in best.items())
        if not bb and int(w.get("week") or 0) >= 12 and not w.get("provisional"):
            bb = "<li>No Best Bets</li>"
        def vec_sub(gid):
            label = (games.get(gid) or {}).get("label") or ""
            raw = (vec.get("sides") or {}).get(gid)
            note = str(raw.get("note") or "").strip() if isinstance(raw, dict) else ""
            if label and note:
                return f"{label} · {note}"
            return note or label
        ln = "".join(pick_li(pk, res=(res.get(gid) or {}).get(pk), sub=vec_sub(gid)) for gid, pk in leans.items())
        lean_title = e(vec.get("lean_label") or "Leans")
        leans_html = f'<h3>{lean_title}</h3><ul class="picks">{ln}</ul>' if leans else ""
        if p5_list:
            p5 = "".join(pick_li(p, res=(res.get(vector_pick_game(vec, best, leans, p)) or {}).get(p)) for p in p5_list)
            p5_tb = f'<p class="note">Tiebreaker: {e(vec["tiebreaker"])}</p>' if vec.get("tiebreaker") else ""
            p5_html = f'<h3>{p5_heading}</h3><ol class="picks">{p5}</ol>{p5_tb}'
            foot = '<p class="note">Our model, not a chatbot entry.</p>'
        else:
            p5_html = ""
            foot = '<p class="note">Our model, not a chatbot entry. No pick 5.</p>'
        cards += f'<div class="panel vec-card"><h2>Vector</h2><p class="sub">{e(vec.get("name") or "Super Agent Vector")} &middot; ours</p><h3>{bet_heading}</h3><ul class="picks big">{bb}</ul>{leans_html}{p5_html}{foot}</div>'
    cons = "".join(f"<li>{e(minus(c))}</li>" for c in w.get("consensus", []))
    def vec_li(d, with_units=False):
        out = ""
        for gid, pk in d.items():
            if gid not in games:
                continue
            mark = (res.get(gid) or {}).get(pk)
            out += pick_li(pk, res=mark, units=bet_units.get(gid) if with_units else None, sub=vec_sub(gid))
        return out
    n_ais = {3: "three", 4: "four", 5: "five"}.get(len(ais), str(len(ais)))
    card_link = card_link_for(w)
    pending_names = [a["name"] for a in ais if a.get("pending") and not (a.get("sides") or {})]
    if pending_names and len(pending_names) == len(ais):
        vec_blurb = f"Vector's own Week {w['week']} card from our model. {', '.join(pending_names)} are pending.{card_link}"
    else:
        vec_blurb = f"Vector's own Week {w['week']} card from our model, kept separate from the {n_ais} chatbots.{card_link}"
    if missing:
        left = "; ".join(f"{m.get('name') or 'An AI'} has no answer this week" for m in missing)
        vec_blurb = (
            f"Vector's own Week {w['week']} card from our model, kept separate from the {n_ais} chatbots who answered. "
            f"{left}. Nothing was filled in.{card_link}"
        )
    vec_html = ""
    if vec and leans and not p5_list:
        flag_html = vector_flag_block(vec, games, shown, res)
        vec_html = f"""<section class="panel vec-block" id="vector"><p class="kicker">Not an AI chatbot entry &middot; our own model</p><h2><span class="g">{e(vec.get('name') or 'Super Agent Vector')}</span></h2>
<p class="note">{vec_blurb}</p>
<div class="summary-grid vec-grid"><div><h3>{tier_badge('Best Bet')} Best Bets</h3><ul class="picks big">{vec_li(best)}</ul></div>
<div><h3>{tier_badge('Lean')} Leans</h3><ul class="picks">{vec_li(leans)}</ul></div>{flag_html}</div></section>"""
    elif vec:
        bb_items = vec_li(best, with_units=True)
        if not bb_items and int(w.get("week") or 0) >= 12 and not w.get("provisional"):
            bb_items = "<li>No Best Bets</li>"
        blocks = f'<div><h3>{tier_badge("Best Bet")} Best Bets</h3><ul class="picks big">{bb_items}</ul></div>'
        if leans:
            lean_h = e(vec["lean_label"]) if vec.get("lean_label") else f'{tier_badge("Lean")} Leans'
            blocks += f'<div><h3>{lean_h}</h3><ul class="picks">{vec_li(leans)}</ul></div>'
        if p5_list:
            items = ""
            for p in p5_list:
                gid = vector_pick_game(vec, best, leans, p)
                mark = (res.get(gid) or {}).get(p) if gid else None
                items += pick_li(p, res=mark, sub=(games.get(gid) or {}).get("label") if gid else None)
            p5_tb = f'<p class="note">Tiebreaker: {e(vec["tiebreaker"])}</p>' if vec.get("tiebreaker") else ""
            blocks += f'<div><h3>{p5_heading}</h3><ol class="picks">{items}</ol>{p5_tb}</div>'
        blocks += vector_flag_block(vec, games, shown, res)
        vec_html = f"""<section class="panel vec-block" id="vector"><p class="kicker">Not an AI chatbot entry &middot; our own model</p><h2><span class="g">{e(vec.get('name') or 'Super Agent Vector')}</span></h2>
<p class="note">{vec_blurb}</p>
<div class="summary-grid vec-grid">{blocks}</div></section>"""
    names = " vs ".join(e(a["name"]) for a in ais)
    heading_names = names
    if missing:
        left = ", ".join(e(m.get("name") or "AI") for m in missing)
        heading_names = f"{names} ({left}: no answer)"
    who = e(vec.get("name") or "Super Agent Vector")
    if w.get("provisional"):
        note_html = (
            f'<div class="callout provisional-board" id="provisional-board">'
            f'<p><span class="tier tier-provisional">PROVISIONAL</span> '
            f'<b>{e(w.get("line_label") or "DraftKings line")}</b> board. Not a Westgate card.</p>'
            f'<p>{e(w.get("prompt_note") or "")}</p></div>'
        )
    else:
        note_html = f'<p class="note">{e(w.get("prompt_note", ""))}</p>'
    missing_html = ""
    if w.get("partial") or missing:
        missing_names = ", ".join(e(m.get("name") or "An AI") for m in missing) or "An AI"
        bits = f"<p><b>Partial board.</b> {missing_names} did not answer. Nothing was filled in.</p>"
        for m in missing:
            name = e(m.get("name") or m.get("id") or "An AI")
            reason = e(m.get("reason") or "No answer this week")
            bits += f"<p><b>{name}: No answer this week.</b> {reason}</p>"
        missing_html = f'<div class="callout" id="missing-ais">{bits}</div>'
    if full_card and len(shown) < len(w["games"]):
        grid_note = f"Each side is graded at the line that entrant listed. Vector is {who}, ours, with a side where we played and a dash where we passed. Yellow means the side covered. Pushes are not highlighted. Final scores are from ESPN, and games that are not final are not graded."
    elif full_card:
        grid_note = f"Each side is graded at the line that entrant listed. Vector is {who}, ours, with a side on every game. Yellow means the side covered. Pushes are not highlighted. Final scores are from ESPN, and games that are not final are not graded."
    else:
        grid_note = f"Each side is graded at the line that entrant listed. Vector is {who}, ours: Best Bets and Leans only, and a dash where we had no side. Yellow means the side covered. Pushes are not highlighted. Final scores are from ESPN, and games that are not final are not graded."
    if pending_names:
        grid_note += " " + ", ".join(pending_names) + ": pending."
    if missing:
        left = ", ".join(m.get("name") or "An AI" for m in missing)
        verb = "has" if len(missing) == 1 else "have"
        grid_note += f" {left} {verb} no answer this week. That column is empty on purpose. Nothing was filled in."
    cons_block = f'<section class="panel callout"><h2>Consensus</h2><ul class="picks">{cons}</ul></section>\n' if w.get("consensus") else ""
    top5_html = vector_top5_section(w)
    body = f"""
<section class="hero hero-sm"><p class="kicker">Week {w['week']} &middot; {w['season']} &middot; AI vs AI</p><h1>AI <span class="g">Picks</span></h1>
<p class="muted">{e(w['intro'])}</p>{note_html}{missing_html}
{f'<p class="note">{e(w["grade_note"])}</p>' if w.get("grade_note") else ''}
{f'<p class="note">{e(w["coverage_gap"])}</p>' if w.get("coverage_gap") else ''}</section>
{top5_html}{cons_block}<section class="panel"><h2>Game by game: {heading_names}, plus Vector</h2>
<p class="note">{grid_note}</p>
<div class="table-wrap"><table class="rec-table ai-grid"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">Lines: {e(w['line_source'])}</p></section>
<section class="summary-grid ai-cards">{cards}</section>
{vec_html}
<section class="panel" id="scoreboard"><h2>Season <span class="g">Scoreboard</span></h2>{ai_scoreboard([x for x in ai_weeks if (x['season'], x['week']) <= (w['season'], w['week'])])}
<p class="note">Entertainment and opinion only. Nothing here is betting advice.</p></section>
"""
    if fname == "ai-picks.html" and len(ai_weeks) > 1:
        items = "".join(f'<li><a href="{x["slug"]}.html">Week {x["week"]} &middot; {x["season"]}</a></li>' for x in reversed(ai_weeks))
        body += f'<section class="panel"><h2>All AI pick weeks</h2><ul class="weeklist">{items}</ul></section>\n'
    needs_reasons = any(isinstance(raw, dict) and raw.get("reason") for a in ais for raw in (a.get("sides") or {}).values()) or bool(missing)
    extra_head = AI_REASON_STYLE if needs_reasons else ""
    if w.get("provisional"):
        extra_head += PROVISIONAL_STYLE
    if fname == "ai-picks.html":
        body += '<p class="note"><a href="game.html">Week 6 TNF writeup (SEA @ DEN)</a> stays on its own page. It is not this week\'s board.</p>\n'
    if public_name_violation(body) or any(public_name_violation(a.get("name") or "") or public_name_violation(a.get("id") or "") for a in ais):
        raise SystemExit(f"{fname}: refused to publish a paid-source handicapper name")
    archived = fname != "ai-picks.html"
    title = f"AI Picks Week {w['week']} {w['season']}" + (" archive" if archived else "")
    if ais and all(a.get("pending") and not (a.get("sides") or {}) for a in ais):
        desc = (f"{'Archived ' if archived else ''}Week {w['week']} {w['season']} NFL picks against the spread from Super Agent Vector. "
                f"{', '.join(a['name'] for a in ais)} are pending. Entertainment only.")
    else:
        desc = (f"{'Archived ' if archived else ''}Week {w['week']} {w['season']} NFL picks against the spread from {", ".join(a["name"] for a in ais[:-1])} and {ais[-1]["name"]}, "
                f"side by side, plus Super Agent Vector's own card. Entertainment only.")
    if missing and desc.endswith("Entertainment only."):
        who = ", ".join(m.get("name") or "An AI" for m in missing)
        desc = desc[: -len("Entertainment only.")] + f"{who} did not answer. Entertainment only."
    page(fname, title, body, desc=desc, active="ai-picks.html", extra_head=extra_head)

# ---------------------------------------------------------------- current game (overwritten each week)
AI_REASON_STYLE = """<style>
.ai-grid td .why{display:block;color:var(--grey);font-size:.78rem;font-weight:600;line-height:1.35;margin-top:.2rem}
</style>
"""

PROVISIONAL_STYLE = """<style>
.callout.provisional-board{border:2px solid #38bdf8;background:#08243f;padding:1rem 1.1rem;margin:1rem 0}
.callout.provisional-board p{margin:.35rem 0}
</style>
"""

GAME_STYLE = """<style>
@media (max-width:759px){
 .tnf-table tr{grid-template-columns:1fr 1fr}
 .tnf-table td.why,.tnf-table td.game{grid-column:1/-1}
}
.tnf-table td.why{color:var(--grey);font-size:.82rem}
.tnf-table td.covered b{color:#ffd84d}
</style>
"""

def load_game():
    path = os.path.join(DATA, "game.json")
    if not os.path.exists(path):
        return None
    return json.load(open(path))

def game_pickers_table(g):
    rows = ""
    for p in g["pickers"]:
        res = p.get("ats")
        covered = " covered" if res == "W" else ""
        rows += (
            f'<tr><td class="game" data-l="Picker"><b>{e(p["name"])}</b></td>'
            f'<td data-l="Pick" class="pick{covered}"><b>{e(minus(p["pick"]))}</b>{ats_badge(res)}</td>'
            f'<td data-l="Score">{e(minus(p["score"]))}</td>'
            f'<td data-l="Confidence">{e(p["confidence"])}</td>'
            f'<td class="why" data-l="Handicap">{e(p["handicap"])}</td></tr>'
        )
    meta = f'{e(g["day"])} {e(g["date"][5:].replace("-", "/"))} &middot; {e(g["kickoff_pt"])}'
    if g.get("final"):
        meta += f' &middot; Final: {e(g["final"])}'
    return (
        '<div class="table-wrap"><table class="rec-table tnf-table"><thead><tr>'
        '<th scope="col">Picker</th><th scope="col">Pick</th><th scope="col">Score</th>'
        '<th scope="col">Confidence</th><th scope="col">Handicap</th>'
        f'</tr></thead><tbody><tr><td class="game" colspan="5"><a href="game.html"><b>{e(g["label"])}</b></a>'
        f'<span class="sub">{meta}</span>'
        f'</td></tr>{rows}</tbody></table></div>'
    )

def game_section(g):
    if g.get("final") and g.get("westgate"):
        other = g["line"].split(" / ", 1)[-1]
        line_html = f'<b>Westgate {e(minus(g["westgate"]))}</b> <span class="sub">{e(minus(other))}</span>'
        foot = "Entertainment only."
    else:
        line_html = f'<b>{e(minus(g["line"]))}</b> <span class="tier tier-provisional">{e(g["line_note"])}</span>'
        foot = "Entertainment only. The Westgate card for this game is not in yet, so the line above is provisional."
    return f"""<section class="panel" id="week-6"><p class="kicker">Week {g['week']} &middot; {g['season']} &middot; Thursday Night Football</p>
<h2><a href="game.html">{e(g['label'])}</a></h2>
<p class="note">Line: {line_html}</p>
<p class="note">Consensus: <b>{e(g['consensus'])}</b>. <a href="game.html">Game handicap &rarr;</a></p>
{game_pickers_table(g)}
<p class="note">{foot}</p></section>
"""

def build_game_page(g):
    if not g:
        return
    line = e(minus(g["line"]))
    fair = e(minus(g["fair_line"]))
    market = e(minus(g["market"]))
    lean = e(minus(g["lean"]))
    posted = bool(g.get("final") and g.get("westgate"))
    vec = next((p for p in g["pickers"] if p["name"] == "Vector"), None)
    grade = {"W": "WIN (covered)", "L": "LOSS", "P": "PUSH"}.get((vec or {}).get("ats"), "")
    writeups = ""
    for p in g["pickers"]:
        writeups += (
            f'<div class="panel"><h2>{e(p["name"])}</h2>'
            f'<p class="pick"><b>{e(minus(p["pick"]))}</b>{ats_badge(p.get("ats"))} <span class="sub">{e(p["confidence"])}</span></p>'
            f'<p class="note">Score: {e(minus(p["score"]))}</p>'
            f'<p>{e(p["handicap"])}</p></div>'
        )
    if posted:
        formula = f'Westgate {line}'
        banner = f'<div class="cashed">FINAL {e(g["final"])}<span>Vector {e(minus(g["vector_pick"]))}: {e(grade)}</span></div>'
        footer = "Entertainment only."
        desc = (f"Week {g['week']} {g['season']} {g['label']} game handicap. "
                f"Westgate {g['line']}. Final {g['final']}. Entertainment only.")
    else:
        formula = line
        banner = f'<p class="note"><span class="tier tier-provisional">{e(g["line_note"])}</span></p>'
        footer = "Entertainment only. Not a Westgate card line yet."
        desc = f"Week {g['week']} {g['season']} {g['label']} game handicap. Line {g['line']} ({g['line_note']}). Entertainment only."
    body = f"""
<section class="hero hero-sm"><p class="kicker">Week {g['week']} &middot; {g['season']} &middot; Thursday Night Football</p>
<h1>{e(g['label'])}</h1>
<p class="muted">{e(g['day'])} {e(g['date'][5:].replace('-', '/'))} &middot; {e(g['kickoff_pt'])}</p>
<p class="formula">{formula}</p>
{banner}</section>
<section class="panel vec-block"><p class="kicker">Vector</p><h2>Play: <span class="g">{e(minus(g['vector_pick']))}</span>{ats_badge((vec or {}).get("ats"))}</h2>
<p>{e(minus(g['vector_note']))}</p></section>
<section class="panel"><h2>Game handicap</h2>
<p>{e(minus(g['handicap']))}</p>
<div class="rec-grid"><div class="rec-cell"><div class="rec-label">Fair line</div><div class="rec-num">{fair}</div></div>
<div class="rec-cell"><div class="rec-label">Market</div><div class="rec-num">{market}</div></div>
<div class="rec-cell"><div class="rec-label">Lean</div><div class="rec-num">{lean}</div></div></div>
<p class="note">Final injury check: {e(g['injury'])}.</p></section>
<section class="panel callout"><h2>Consensus</h2><p><b>{e(g['consensus'])}</b></p></section>
{writeups}
<p class="note"><a href="ai-picks.html">All AI picks &rarr;</a> {footer}</p>
"""
    if BANNED_PUBLIC.search(body):
        raise SystemExit("game.html: refused to publish a paid-source handicapper name")
    page("game.html", f"{g['label']} Week {g['week']} {g['season']}", body,
         desc=desc, active="ai-picks.html", extra_head=GAME_STYLE)

def validate_game():
    path = os.path.join(OUT, "game.html")
    ai = open(os.path.join(OUT, "ai-picks.html")).read()
    if not os.path.exists(path):
        raise SystemExit("game.html was not built")
    doc = open(path).read()
    for needle in ("SEA @ DEN", "5:15 PM PT", "Westgate DEN +2.5",
                   "SEA \u22122.5", "FINAL DEN 17, SEA 14",
                   "Vector DEN +2.5: WIN (covered)",
                   "DEN \u22120.2", "3-2 Denver",
                   "2.35 points", "Tyrice Knight", "Pat Surtain II", "Talanoa Hufanga",
                   "modest, not maximum", "Moss (DEN) questionable",
                   "status is the swing.",
                   "laying 2.5 here is the wrong side",
                   "1-unit play at most.",
                   "limited Bo Nix",
                   "Best-bet candidate", "DEN 21, SEA 20", "SEA 20, DEN 17",
                   "SEA 24, DEN 21", "SEA 24, DEN 17", "href=\"ai-picks.html\""):
        if needle not in doc:
            raise SystemExit(f"game.html missing {needle}")
    if "provisional" in doc.lower() or "not in yet" in doc.lower() or "tier-provisional" in doc:
        raise SystemExit("game.html still treats the Westgate line as provisional")
    for name, mark in (("Vector", "res-win"), ("Claude", "res-win"), ("Grok", "res-win"),
                       ("ChatGPT", "res-loss"), ("Gemini", "res-loss")):
        block = re.search(rf'<div class="panel"><h2>{name}</h2>.*?</div>', doc, re.S)
        if not block or mark not in block.group(0):
            raise SystemExit(f"game.html {name} missing {mark}")
    if 'id="week-6"' in ai:
        raise SystemExit("current AI page still embeds the Week 6 TNF board")
    if 'href="game.html"' not in ai:
        raise SystemExit("current AI page should link the archived Week 6 TNF page")
    archive = open(os.path.join(OUT, "ai-picks-2026-w05.html")).read()
    if "id=\"week-6\"" in archive or "href=\"game.html\"" in archive:
        raise SystemExit("Week 5 AI archive should stay free of the Week 6 TNF section")
    blob = doc + "\n" + ai
    for bad in ("walterfootball", "walter football", "dr. bob", "dr bob", "kevin cole",
                "unexpected points", "sharp football", "numbers game", "cynthia", "frelund"):
        if bad in blob.lower():
            raise SystemExit(f"paid-source name on the TNF pages: {bad}")
    print("OK game: SEA @ DEN stays on game.html, current AI page only links it")

# ---------------------------------------------------------------- misc
def build_misc():
    pages = ["", "card.html", "live.html", "record.html", "methodology.html", "episodes.html", "shorts.html"] + \
            [f"{w['slug']}.html" for w in WEEKS] + \
            (["ai-picks.html", "game.html"] + [f"{w['slug']}.html" for w in AI_WEEKS] if AI_WEEKS else ["game.html"])
    urls = "".join(f"<url><loc>{BASE}/{p}</loc></url>" for p in pages)
    open(os.path.join(OUT, "sitemap.xml"), "w").write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    page("404.html", "Page not found", '<section class="hero hero-sm"><h1>404</h1><p class="muted">That page is not on the card. <a href="index.html">Back home</a>.</p></section>',
         desc="That page is not on the Vector Picks card. Go back to the weekly NFL picks.")
    write_manifest()

def validate_week5():
    """Week 5 stays archived. It is not the current home, card, or live board."""
    home = open(os.path.join(OUT, "index.html")).read()
    card = open(os.path.join(OUT, "card-2026-w05.html")).read()
    ai_page = open(os.path.join(OUT, "ai-picks.html")).read()
    ai = open(os.path.join(OUT, "ai-picks-2026-w05.html")).read()
    archive_ai = open(os.path.join(OUT, "ai-picks-2026-w04.html")).read()
    archive_card = open(os.path.join(OUT, "card-2026-w04.html")).read()
    lock = "Locked Thursday Oct 8, 2026, 7:31 AM PT, before Thursday Night Football kickoff."
    for name, doc in (("week 5 card archive", card), ("week 5 AI archive", ai)):
        if lock not in doc:
            raise SystemExit(f"Week 5 lock note missing from {name}")
    if lock in home:
        raise SystemExit("home is still showing the Week 5 lock note")
    block = card
    for needle in ("TB +8.5", "PHI +7.5", "DAL \u22126.4", "GB \u22123.3", "BAL \u22121.9",
                   "Provisional", "Hold", "tiebreaker", "Confirmed Friday/Saturday.",
                   "Updated Fri 10/9", "Christian Gonzalez", "already priced in", "DEN \u22121.5"):
        if needle not in card:
            raise SystemExit(f"Week 5 weekly card missing {needle}")
    if "Joe Alt" in card or "DEN -2" in card or "LAC +1.0" in card:
        raise SystemExit("weekly card still has the withdrawn DEN line or inactive list")
    den_row = re.search(r'<tr class="t-card">\s*<td class="game"><b>DEN @ LAC</b>.*?</tr>', card, re.S)
    if not den_row or "LAC +3.5" not in den_row.group(0) or "DEN \u22121.5" not in den_row.group(0) or "Conditional" in den_row.group(0) or "tier-bestbet" in den_row.group(0):
        raise SystemExit("DEN @ LAC must be a regular LAC +3.5 with Vector line DEN -1.5")
    ne_row = re.search(r'<tr class="t-card">\s*<td class="game"><b>LV @ NE</b>.*?</tr>', card, re.S)
    if not ne_row or "NE \u22123.5" not in ne_row.group(0) or "tier-bestbet" in ne_row.group(0) or "Christian Gonzalez" not in ne_row.group(0):
        raise SystemExit("NE -3.5 must stay the side and leave the Best Bet tier")
    if "Conditional (LAC OL injuries)" in card:
        raise SystemExit("weekly card still lists the LAC conditional flag")
    for needle in ("ai-picks-2026-w10.html", "ai-picks-2026-w09.html", "ai-picks-2026-w08.html", "ai-picks-2026-w07.html", "ai-picks-2026-w05.html", "ai-picks-2026-w04.html", "ai-picks-2026-w03.html"):
        if needle not in ai_page:
            raise SystemExit(f"AI Picks page missing link {needle}")
    for needle in ("submitted after kickoff", "Final: TB 24, DAL 16", "Running Week 5 records",
                   "DAL \u22128.5", "Under 47.5", "Gemini revised Thu 10/8 7 PM PT", "WAS \u22123.5", "LAC +3.5", "BAL +3.5"):
        if needle not in ai:
            raise SystemExit(f"Week 5 AI archive missing {needle}")
    if "In progress, ungraded" in ai or "left ungraded" in ai:
        raise SystemExit("Week 5 AI Picks still says a finished game is ungraded")
    if "needs confirmation" in ai or "CHI +3" in ai or "CHI \u22123" in ai or "DET +5.5" in ai:
        raise SystemExit("ChatGPT's old CHI and DET sides should be gone")
    if ">pending<" in ai:
        raise SystemExit("Week 5 AI columns are still pending")
    if "are not in yet" in card:
        raise SystemExit("weekly card still says the AI columns are not in")
    rows_by_label = {}
    for row in re.findall(r'<tr><td class="game"><b>(.*?)</b>(.*?)</tr>', re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S).group(0), re.S):
        rows_by_label[row[0]] = row[0] + row[1]
    def row_mark(label, name):
        row = rows_by_label.get(label, "")
        cell = re.search(rf'<td data-l="{re.escape(name)}"[^>]*>(.*?)</td>', row, re.S)
        html_cell = cell.group(1) if cell else ""
        marks = [m for m, token in (("W", "res-win"), ("L", "res-loss"), ("P", "res-push")) if token in html_cell]
        return marks[0] if len(marks) == 1 else (None if not marks else "multi")
    expected = {
        "TB @ DAL": ("Final: TB 24, DAL 16", {"Claude": "L", "Gemini": "W", "Grok": "W", "ChatGPT": "W", "Vector": "W"}),
        "PHI @ JAX (London)": ("Final: PHI 17, JAX 19", {"Claude": "W", "Gemini": "L", "Grok": "L", "ChatGPT": "W", "Vector": "W"}),
        "CHI @ GB": ("Final: CHI 7, GB 31", {"Claude": "W", "Gemini": "W", "Grok": "W", "ChatGPT": "W", "Vector": "W"}),
        "HOU @ TEN": ("Final: HOU 26, TEN 3", {"Claude": "L", "Gemini": "W", "Grok": "W", "ChatGPT": "W", "Vector": "L"}),
        "CIN @ MIA": ("Final: CIN 31, MIA 24", {"Claude": "P", "Gemini": "P", "Grok": "P", "ChatGPT": "P", "Vector": "P"}),
        "LV @ NE": ("Final: LV 17, NE 45", {"Claude": "W", "Gemini": "W", "Grok": "W", "ChatGPT": "W", "Vector": "W"}),
        "MIN @ NO": ("Final: MIN 23, NO 13", {"Claude": "L", "Gemini": "W", "Grok": "W", "ChatGPT": "L", "Vector": "L"}),
        "CLE @ NYJ": ("Final: CLE 12, NYJ 17", {"Claude": "W", "Gemini": "W", "Grok": "W", "ChatGPT": "L", "Vector": "W"}),
        "IND @ PIT": ("Final: IND 22, PIT 34", {"Claude": "L", "Gemini": "W", "Grok": "L", "ChatGPT": "L", "Vector": "L"}),
        "NYG @ WAS": ("Final: NYG 27, WAS 27", {"Claude": "L", "Gemini": "L", "Grok": "L", "ChatGPT": "L", "Vector": "L"}),
        "DEN @ LAC": ("Final: DEN 23, LAC 17", {"Claude": "L", "Gemini": "L", "Grok": "L", "ChatGPT": "L", "Vector": "L"}),
        "DET @ ARI": ("Final: DET 45, ARI 21", {"Claude": "W", "Gemini": "W", "Grok": "W", "ChatGPT": "L", "Vector": "L"}),
        "SF @ SEA": ("Final: SF 32, SEA 29", {"Claude": "W", "Gemini": "W", "Grok": "W", "ChatGPT": "W", "Vector": "W"}),
        "BAL @ ATL": ("Final: BAL 30, ATL 23", {"Claude": "W", "Gemini": "L", "Grok": "L", "ChatGPT": "L", "Vector": "W"}),
        "BUF @ LAR": ("Final: BUF 37, LAR 34", {"Claude": "W", "Gemini": "L", "Grok": "L", "ChatGPT": "L", "Vector": "W"}),
    }
    pending_labels = []
    totals = {name: {"W": 0, "L": 0, "P": 0} for name in ("Claude", "Gemini", "Grok", "ChatGPT", "Vector")}
    for label, (final, marks) in expected.items():
        row = rows_by_label.get(label, "")
        if final not in row:
            raise SystemExit(f"{label} missing {final}")
        for name, want in marks.items():
            got = row_mark(label, name)
            if got != want:
                raise SystemExit(f"{name} {label} graded {got}, expected {want}")
            totals[name][want] += 1
    want_records = {
        "Vector": (8, 6, 1),
        "Claude": (8, 6, 1),
        "ChatGPT": (6, 8, 1),
        "Gemini": (9, 5, 1),
        "Grok": (8, 6, 1),
    }
    for name, (w, l, p) in want_records.items():
        got = totals[name]
        if (got["W"], got["L"], got["P"]) != (w, l, p):
            raise SystemExit(f"{name} Week 5 record {got['W']}-{got['L']}-{got['P']}, expected {w}-{l}-{p}")
    for label in pending_labels:
        row = rows_by_label.get(label, "")
        if ">Pending<" not in row and "Pending" not in row:
            raise SystemExit(f"{label} should be marked pending")
        if "Final:" in row or "res-win" in row or "res-loss" in row or "res-push" in row:
            raise SystemExit(f"{label} should stay ungraded")
    tb = rows_by_label.get("TB @ DAL", "")
    if tb.count("submitted after kickoff") != 3:
        raise SystemExit("TB @ DAL should mark Gemini, ChatGPT, and Grok as submitted after kickoff")
    if "needs confirmation" in tb:
        raise SystemExit("TB @ DAL is not one of the lines that needs confirmation")
    vec_best = re.search(r'id="vector">.*?<h3><span class="tier tier-bestbet">Best Bet</span> Best Bets</h3><ul class="picks big">(.*?)</ul>', ai, re.S)
    if not vec_best:
        raise SystemExit("Vector best bets missing on AI Picks")
    best_html = vec_best.group(1)
    for needle, res in (("TB +8.5", "res-win"), ("PHI +7.5", "res-win"), ("GB +3", "res-win"), ("NO +2.5", "res-loss"), ("IND +2.5", "res-loss")):
        item = re.search(rf'<li[^>]*>{re.escape(needle)}.*?</li>', best_html, re.S)
        if not item or res not in item.group(0):
            raise SystemExit(f"Vector best bet {needle} missing {res}")
    if "NE" in best_html or "LAC" in best_html:
        raise SystemExit("NE and LAC are not Vector best bets")
    card_expect = {
        "TB @ DAL": ("res-win", "TB 24, DAL 16"),
        "PHI @ JAX (London)": ("res-win", "PHI 17, JAX 19"),
        "CHI @ GB": ("res-win", "CHI 7, GB 31"),
        "HOU @ TEN": ("res-loss", "HOU 26, TEN 3"),
        "CIN @ MIA": ("res-push", "CIN 31, MIA 24"),
        "LV @ NE": ("res-win", "LV 17, NE 45"),
        "MIN @ NO": ("res-loss", "MIN 23, NO 13"),
        "CLE @ NYJ": ("res-win", "CLE 12, NYJ 17"),
        "IND @ PIT": ("res-loss", "IND 22, PIT 34"),
        "NYG @ WAS": ("res-loss", "NYG 27, WAS 27"),
        "DEN @ LAC": ("res-loss", "DEN 23, LAC 17"),
        "DET @ ARI": ("res-loss", "DET 45, ARI 21"),
        "SF @ SEA": ("res-win", "SF 32, SEA 29"),
        "BAL @ ATL": ("res-win", "BAL 30, ATL 23"),
        "BUF @ LAR": ("res-win", "BUF 37, LAR 34"),
    }
    for label, (res, score) in card_expect.items():
        row = re.search(rf'<td class="game"><b>{re.escape(label)}</b>.*?</tr>', card, re.S)
        if not row or res not in row.group(0) or score not in row.group(0):
            raise SystemExit(f"weekly card missing {label} {res} {score}")
    for label in pending_labels:
        row = re.search(rf'<td class="game"><b>{re.escape(label)}</b>.*?</tr>', card, re.S)
        if not row or "PENDING" not in row.group(0) or "res-win" in row.group(0) or "res-loss" in row.group(0) or "res-push" in row.group(0):
            raise SystemExit(f"weekly card should leave {label} pending")
    if "8-6-1" not in card or "Best Bets 3-2" not in card:
        raise SystemExit("Week 5 archive should keep the 8-6-1 record and Best Bets 3-2")
    if "PENDING" in card:
        raise SystemExit("Week 5 archive still has pending language")
    if "not final</span>" in ai or "left out of the records" in ai or ">Pending<" in ai:
        raise SystemExit("Week 5 AI Picks still has pending games")
    def entrant_side(label, name):
        row = re.search(rf'<tr><td class="game"><b>{re.escape(label)}</b>.*?</tr>', ai, re.S)
        cell = re.search(rf'<td data-l="{re.escape(name)}"[^>]*>(.*?)</td>', row.group(0) if row else "", re.S)
        return cell.group(1) if cell else ""
    vec_den = entrant_side("DEN @ LAC", "Vector")
    if "LAC +3.5" not in vec_den or "already priced in" not in vec_den or "DEN \u22123.5" in vec_den or "DEN \u22122" in vec_den or "Conditional" in vec_den or "Best Bet" in vec_den:
        raise SystemExit(f"Vector DEN @ LAC should be restored LAC +3.5, not a best bet: {vec_den}")
    vec_ne = entrant_side("LV @ NE", "Vector")
    if "NE \u22123.5" not in vec_ne or "Updated Fri 10/9" not in vec_ne or "Best Bet" in vec_ne:
        raise SystemExit(f"Vector NE -3.5 should stay and leave Best Bets: {vec_ne}")
    if "Conditional (LAC OL injuries)" in ai:
        raise SystemExit("AI Picks still lists Vector's LAC conditional flag")
    chatgpt_sides = {
        "TB @ DAL": "TB +8.5",
        "PHI @ JAX (London)": "PHI +7.5",
        "CHI @ GB": "GB +3",
        "HOU @ TEN": "HOU \u22127.5",
        "CIN @ MIA": "CIN \u22127",
        "LV @ NE": "NE \u22123.5",
        "MIN @ NO": "NO +2.5",
        "CLE @ NYJ": "CLE +2.5",
        "IND @ PIT": "IND +2.5",
        "NYG @ WAS": "WAS \u22123.5",
        "DEN @ LAC": "LAC +3.5",
        "DET @ ARI": "ARI +5.5",
        "SF @ SEA": "SF +3",
        "BAL @ ATL": "ATL \u22123.5",
        "BUF @ LAR": "LAR \u22123",
    }
    for label, side in chatgpt_sides.items():
        cell = entrant_side(label, "ChatGPT")
        if side not in cell:
            raise SystemExit(f"ChatGPT {label} should be {side}, got {cell}")
    if "submitted after kickoff" not in entrant_side("TB @ DAL", "ChatGPT"):
        raise SystemExit("ChatGPT TB @ DAL should still say submitted after kickoff")
    cgpt = re.search(r'<div class="panel"><h2>ChatGPT</h2>.*?</div>', ai, re.S)
    if not cgpt:
        raise SystemExit("ChatGPT card missing")
    ccard = cgpt.group(0)
    for needle in ("GB +3", "ATL \u22123.5", "HOU \u22127.5", "LAC +3.5", "LAR \u22123",
                   "2U", "1.5U", "Tiebreaker: 47", "ChatGPT revised Thu 10/8 7 PM PT"):
        if needle not in ccard:
            raise SystemExit(f"ChatGPT card missing {needle}")
    for old in ("CHI \u22123", "DET \u22125.5", "CIN \u22127", "MIN \u22122.5", "IND +2.5", "PHI +7.5"):
        if old in ccard:
            raise SystemExit(f"ChatGPT card still has the old pick {old}")
    grok_sides = {
        "TB @ DAL": "TB +8.5",
        "PHI @ JAX (London)": "JAX \u22127.5",
        "CHI @ GB": "GB +3",
        "HOU @ TEN": "HOU \u22127.5",
        "CIN @ MIA": "CIN \u22127",
        "LV @ NE": "NE \u22123.5",
        "MIN @ NO": "MIN \u22122.5",
        "CLE @ NYJ": "NYJ \u22122.5",
        "IND @ PIT": "IND +2.5",
        "NYG @ WAS": "WAS \u22123.5",
        "DEN @ LAC": "LAC +3.5",
        "DET @ ARI": "DET \u22125.5",
        "SF @ SEA": "SF +3",
        "BAL @ ATL": "ATL \u22123.5",
        "BUF @ LAR": "LAR \u22123",
    }
    for label, side in grok_sides.items():
        cell = entrant_side(label, "Grok")
        if side not in cell:
            raise SystemExit(f"Grok {label} should be {side}, got {cell}")
    grok_tb = entrant_side("TB @ DAL", "Grok")
    if "submitted after kickoff" not in grok_tb or "original pick stands" not in grok_tb or "DAL \u22128.5" in grok_tb:
        raise SystemExit("Grok TB @ DAL must keep TB +8.5 and note that the DAL switch does not count")
    grok = re.search(r'<div class="panel"><h2>Grok</h2>.*?</div>', ai, re.S)
    if not grok:
        raise SystemExit("Grok card missing")
    gk = grok.group(0)
    for needle in ("SF +3", "CIN \u22127", "HOU \u22127.5", "LAC +3.5", "GB +3", "TB +8.5", "LAR \u22123",
                   "2.5U", "2U", "1.5U", "1U", "Tiebreaker: 47", "Grok revised Thu 10/8 7 PM PT"):
        if needle not in gk:
            raise SystemExit(f"Grok card missing {needle}")
    for old in ("CLE +2.5", "MIN \u22122.5", "BUF +3", "3U", "Tiebreaker: 48"):
        if old in gk:
            raise SystemExit(f"Grok card still has the old pick {old}")
    if "51.5 (Over)" in ai:
        raise SystemExit("Gemini's old Monday-night total is still on the AI Picks page")
    gem = re.search(r'<div class="panel"><h2>Gemini</h2>.*?</div>', ai, re.S)
    if not gem:
        raise SystemExit("Gemini card missing")
    gcard = gem.group(0)
    for needle in ("SF +3", "NE \u22123.5", "HOU \u22127.5", "LAC +3.5", "JAX \u22127.5",
                   "3U", "2.5U", "2U", "Under 47.5", "Gemini revised Thu 10/8 7 PM PT"):
        if needle not in gcard:
            raise SystemExit(f"Gemini card missing {needle}")
    for old in ("DET \u22125.5", "CIN \u22127", "MIN \u22122.5", "51.5"):
        if old in gcard:
            raise SystemExit(f"Gemini card still has the old pick {old}")
    def gemini_side(label):
        row = re.search(rf'<tr><td class="game"><b>{re.escape(label)}</b>.*?</tr>', ai, re.S)
        cell = re.search(r'<td data-l="Gemini"[^>]*>(.*?)</td>', row.group(0) if row else "", re.S)
        return cell.group(1) if cell else ""
    expect_sides = {
        "TB @ DAL": "TB +8.5",
        "PHI @ JAX (London)": "JAX \u22127.5",
        "LV @ NE": "NE \u22123.5",
        "CLE @ NYJ": "NYJ \u22122.5",
        "NYG @ WAS": "WAS \u22123.5",
        "BAL @ ATL": "ATL \u22123.5",
        "BUF @ LAR": "LAR \u22123",
    }
    for label, side in expect_sides.items():
        cell = gemini_side(label)
        if side not in cell:
            raise SystemExit(f"Gemini {label} should be {side}, got {cell}")
    tb_cell = gemini_side("TB @ DAL")
    if "original pick stands" not in tb_cell or "DAL \u22128.5" in tb_cell:
        raise SystemExit("Gemini TB @ DAL must keep TB +8.5 and note that the DAL switch does not count")
    if "Week 4" not in archive_ai or "NYG +1.5" not in archive_ai:
        raise SystemExit("Week 4 AI Picks archive was overwritten")
    if "Week 4" not in archive_card or "NYG +1.5" not in archive_card:
        raise SystemExit("Week 4 card archive was overwritten")
    if 'href="card-2026-w04.html"' not in archive_ai:
        raise SystemExit("Week 4 AI Picks archive should link to the Week 4 card")
    live_path = os.path.join(OUT, "live-spreads.json")
    if os.path.exists(live_path):
        live = json.load(open(live_path))
        if live.get("week") == 5:
            raise SystemExit("live board is still Week 5")
    for needle in ("WAS \u22123.5", "Provisional", "BAL +3.5", "Hold", "DEN \u22121.5"):
        if needle not in card:
            raise SystemExit(f"Week 5 archive dropped {needle}")
    blob = "\n".join((home, card, ai_page, ai, archive_ai, archive_card))
    for bad in ("walterfootball", "walter football", "dr. bob", "dr bob", "kevin cole", "unexpected points", "sharp football", "numbers game"):
        if bad in blob.lower():
            raise SystemExit(f"third-party handicapper name on a Week 5 page: {bad}")
    print("OK week 5 archive: unchanged card, Week 4 archived, Week 5 not current")

def validate_week7():
    """Week 7 AI archive keeps the DraftKings board. Finals are graded at those lines."""
    archive = open(os.path.join(OUT, "ai-picks-2026-w07.html")).read()
    ai = archive
    current = open(os.path.join(OUT, "ai-picks.html")).read()
    if "ai-picks-2026-w07.html" not in current:
        raise SystemExit("current AI page should link the Week 7 archive")
    w5 = open(os.path.join(OUT, "ai-picks-2026-w05.html")).read()
    if "DraftKings line" in w5:
        raise SystemExit("Week 5 AI archive picked up the Week 7 DraftKings card")
    if "Week 7" not in archive or "DraftKings line" not in archive:
        raise SystemExit("Week 7 AI archive was not built")
    grid_m = re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S)
    if not grid_m or "DraftKings line" not in grid_m.group(0):
        raise SystemExit("Week 7 grid is missing the DraftKings line column")
    rows = {}
    for label, rest in re.findall(r'<tr><td class="game"><b>(.*?)</b>(.*?)</tr>', grid_m.group(0), re.S):
        rows[label] = label + rest
    if len(rows) != 14:
        raise SystemExit(f"Week 7 grid has {len(rows)} games, expected 14")
    thu = rows.get("NE @ CHI", "")
    if "Final: NE 24, CHI 30" not in thu or "CHI \u22123" not in thu:
        raise SystemExit(f"NE @ CHI final or DraftKings line missing: {thu[:240]}")
    def cell(row, name):
        m = re.search(rf'<td data-l="{re.escape(name)}"[^>]*>(.*?)</td>', row, re.S)
        return m.group(1) if m else ""
    for name, side in (("Claude", "CHI \u22123"), ("Gemini", "CHI \u22123"), ("Grok", "CHI \u22123")):
        html = cell(thu, name)
        if side not in html or "res-win" not in html:
            raise SystemExit(f"{name} should win CHI -3 on NE @ CHI: {html[:200]}")
    cgpt = cell(thu, "ChatGPT")
    if "NE +3" not in cgpt or "res-loss" not in cgpt:
        raise SystemExit(f"ChatGPT should lose NE +3: {cgpt[:200]}")
    vec = cell(thu, "Vector")
    if "res-win" in vec or "res-loss" in vec or "CHI" in vec or "NE +" in vec:
        raise SystemExit(f"Vector passed NE @ CHI: {vec[:200]}")
    for label, row in rows.items():
        if "Final:" not in row:
            raise SystemExit(f"{label} is final and must show the score, not stay pending")
    for needle in ("Carlton Davis", "Vrabel", "Caleb Williams", "short-week travel",
                   "DET \u22123", "ATL +3", "DEN \u22124.5", "TEN +1.5", "IND +6.5",
                   "<h2>Consensus</h2>", "tied for fifth"):
        if needle not in ai:
            raise SystemExit(f"Week 7 AI Picks missing {needle}")
    grok = re.search(r'<div class="panel"><h2>Grok</h2>.*?</div>', ai, re.S)
    if not grok or "CHI \u22123" not in grok.group(0) or "NYG +10.5" not in grok.group(0):
        raise SystemExit("Grok's two fifth picks should both be on the card")
    blob = ai + "\n" + archive
    for bad in ("walterfootball", "walter football", "dr. bob", "dr bob", "kevin cole",
                "unexpected points", "sharp football", "numbers game", "cynthia", "frelund", "warren sharp"):
        if bad in blob.lower():
            raise SystemExit(f"paid-source name on Week 7: {bad}")
    print("OK week 7 archive: DraftKings line, all stored games graded, not the current page")

def norm_gid(game):
    return re.sub(r"\s*\([^)]*\)", "", game or "").replace(" ", "")

def apply_week9_snapshot(out, path):
    label = os.path.basename(path)
    if not os.path.exists(path):
        raise SystemExit(f"missing data/{label}")
    newer = json.load(open(path))
    games = newer.get("games") or {}
    pending = set(newer.get("pending") or [])
    week9 = [gid for (week, gid) in out if week == 9]
    if not week9:
        raise SystemExit("Week 9 is missing from the Nov 7 scoreboard")
    for gid in week9:
        if gid not in games:
            raise SystemExit(f"{label} is missing Week 9 game {gid}")
    for gid, g in games.items():
        key = (9, gid)
        if key not in out:
            raise SystemExit(f"{label} game {gid} is not on the Week 9 board")
        status = g.get("status")
        if gid in pending or status == "pending":
            if status == "final":
                raise SystemExit(f"{gid} is both pending and final")
            row = dict(out[key])
            row["state"] = "pre"
            row["away_score"] = 0
            row["home_score"] = 0
            row["detail"] = "Pending"
            out[key] = row
            continue
        if status != "final":
            raise SystemExit(f"{gid} status {status!r} is not final or pending")
        try:
            away_score = int(g["away"])
            home_score = int(g["home"])
        except (KeyError, TypeError, ValueError):
            raise SystemExit(f"{gid} final is missing an away or home score")
        row = dict(out[key])
        row["state"] = "post"
        row["away_score"] = away_score
        row["home_score"] = home_score
        row["detail"] = "Final/OT" if "OT" in str(g.get("final") or "") else "Final"
        out[key] = row
    return out

def apply_unplayed_week(out, path, week):
    """Add a week that was not on the Nov 7 board when every game is still pregame.

    A final score does not belong in this file. Grading a later week is a new snapshot.
    """
    label = os.path.basename(path)
    if not os.path.exists(path):
        raise SystemExit(f"missing data/{label}")
    snap = json.load(open(path))
    games = (snap.get("weeks") or {}).get(str(int(week))) or []
    if not games:
        raise SystemExit(f"{label} has no week {week} games")
    for g in games:
        gid = g.get("game")
        if g.get("state") != "pre":
            raise SystemExit(f"{label} {gid} is {g.get('state')}, not a pregame snapshot")
        try:
            away_score = int(g.get("away_score") or 0)
            home_score = int(g.get("home_score") or 0)
        except (TypeError, ValueError):
            raise SystemExit(f"{label} {gid} score is not a number")
        if away_score or home_score:
            raise SystemExit(f"{label} {gid} has a score before it is final")
        key = (int(week), gid)
        if key in out:
            raise SystemExit(f"{label} {gid} is already on the verified board")
        out[key] = g
    return out

def apply_final_games(out, path, week):
    """Upgrade games a later snapshot marks final. Unlisted games stay as they were."""
    label = os.path.basename(path)
    if not os.path.exists(path):
        raise SystemExit(f"missing data/{label}")
    snap = json.load(open(path))
    games = (snap.get("weeks") or {}).get(str(int(week))) or []
    if not games:
        raise SystemExit(f"{label} has no week {week} games")
    seen = set()
    for g in games:
        gid = g.get("game")
        if not gid or gid in seen:
            raise SystemExit(f"{label} lists {gid!r} twice or blank")
        seen.add(gid)
        key = (int(week), gid)
        if key not in out:
            raise SystemExit(f"{label} {gid} is not on the verified board")
        state = g.get("state")
        if state == "pre":
            continue
        if state != "post":
            raise SystemExit(f"{label} {gid} state {state!r} is not post or pre")
        try:
            away_score = int(g["away_score"])
            home_score = int(g["home_score"])
        except (KeyError, TypeError, ValueError):
            raise SystemExit(f"{label} {gid} final is missing a score")
        row = dict(out[key])
        row["state"] = "post"
        row["away_score"] = away_score
        row["home_score"] = home_score
        row["detail"] = g.get("detail") or "Final"
        out[key] = row
    return out

def load_finals_index():
    path = os.path.join(DATA, "verified-finals-2026-11-07.json")
    if not os.path.exists(path):
        raise SystemExit("missing data/verified-finals-2026-11-07.json")
    snap = json.load(open(path))
    out = {}
    for week, games in (snap.get("weeks") or {}).items():
        for g in games:
            out[(int(week), g["game"])] = g
    apply_week9_snapshot(out, os.path.join(DATA, "verified-finals-2026-11-09.json"))
    apply_week9_snapshot(out, os.path.join(DATA, "verified-finals-2026-11-10.json"))
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-11-11.json"), 10)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-14.json"), 10)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-17.json"), 10)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-11-18.json"), 11)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-21.json"), 11)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-24.json"), 11)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-11-25.json"), 12)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-26.json"), 12)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-11-28.json"), 12)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-01.json"), 12)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-12-02.json"), 13)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-05.json"), 13)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-08.json"), 13)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-12-09.json"), 14)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-12.json"), 14)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-17.json"), 14)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-12-16.json"), 15)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-19.json"), 15)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-22.json"), 15)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-12-23.json"), 16)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-26.json"), 16)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2026-12-29.json"), 16)
    apply_unplayed_week(out, os.path.join(DATA, "verified-finals-2026-12-30.json"), 17)
    apply_final_games(out, os.path.join(DATA, "verified-finals-2027-01-02.json"), 17)
    buf = out.get((9, "BUF@MIN")) or {}
    if buf.get("state") != "post" or buf.get("away_score") != 23 or buf.get("home_score") != 6:
        raise SystemExit("BUF@MIN verified final is not BUF 23, MIN 6")
    week10_finals = {
        "WAS@NYG": (24, 21),
        "NE@DET": (10, 35),
        "BUF@NYJ": (31, 12),
        "JAX@TEN": (40, 23),
        "MIA@IND": (22, 24),
        "KC@ATL": (35, 13),
        "HOU@CLE": (24, 27),
        "CAR@NO": (20, 17),
        "MIN@GB": (30, 10),
        "SEA@LV": (21, 13),
        "LAR@ARI": (34, 6),
        "SF@DAL": (46, 40),
        "PIT@CIN": (18, 38),
        "LAC@BAL": (23, 20),
    }
    week10_ids = {gid for (week, gid) in out if week == 10}
    if week10_ids != set(week10_finals):
        raise SystemExit(f"week 10 verified board is {sorted(week10_ids)}")
    for gid, (away_score, home_score) in week10_finals.items():
        row = out.get((10, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 10 {gid} verified final is not {away_score}-{home_score}")
    week11_ids = {
        "IND@HOU", "ARI@KC", "BAL@CAR", "MIA@BUF", "NO@CHI", "TEN@DAL",
        "TB@DET", "PIT@PHI", "NYJ@LAC", "LV@DEN", "JAX@NYG", "MIN@SF", "CIN@WAS",
    }
    got11 = {gid for (week, gid) in out if week == 11}
    if got11 != week11_ids:
        raise SystemExit(f"week 11 verified board is {sorted(got11)}")
    week11_finals = {
        "IND@HOU": (3, 26),
        "BAL@CAR": (33, 35),
        "TB@DET": (21, 31),
        "JAX@NYG": (18, 23),
        "NO@CHI": (13, 21),
        "ARI@KC": (7, 34),
        "TEN@DAL": (30, 51),
        "MIA@BUF": (9, 26),
        "NYJ@LAC": (27, 24),
        "LV@DEN": (24, 38),
        "PIT@PHI": (16, 19),
        "MIN@SF": (10, 35),
        "CIN@WAS": (20, 22),
    }
    if set(week11_finals) != week11_ids:
        raise SystemExit("week 11 final list does not match the verified board")
    for gid, (away_score, home_score) in week11_finals.items():
        row = out.get((11, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 11 {gid} verified final is not {away_score}-{home_score}")
    week12_finals = {
        "GB@LAR": (13, 26),
        "CHI@DET": (39, 35),
        "PHI@DAL": (39, 38),
        "KC@BUF": (10, 13),
        "DEN@PIT": (5, 27),
        "ATL@MIN": (14, 28),
        "BAL@HOU": (23, 26),
        "NO@CIN": (9, 19),
        "NYG@IND": (34, 30),
        "TEN@JAX": (20, 37),
        "NYJ@MIA": (23, 12),
        "NE@LAC": (35, 10),
        "WAS@ARI": (27, 17),
        "SEA@SF": (17, 20),
        "LV@CLE": (16, 13),
        "CAR@TB": (38, 20),
    }
    got12 = {gid for (week, gid) in out if week == 12}
    if got12 != set(week12_finals):
        raise SystemExit(f"week 12 verified board is {sorted(got12)}")
    for gid, (away_score, home_score) in week12_finals.items():
        row = out.get((12, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 12 {gid} verified final is not {away_score}-{home_score}")
    week13_finals = {
        "KC@LAR": (17, 10),
        "LAC@TB": (12, 20),
        "SF@NYG": (33, 23),
        "JAX@CHI": (9, 27),
        "GB@NO": (33, 20),
        "DET@ATL": (20, 12),
        "CIN@CLE": (10, 27),
        "WAS@TEN": (20, 27),
        "MIA@DEN": (10, 41),
        "PHI@ARI": (38, 39),
        "BUF@NE": (24, 26),
        "CAR@MIN": (17, 30),
        "HOU@PIT": (10, 13),
        "DAL@SEA": (10, 36),
    }
    got13 = {gid for (week, gid) in out if week == 13}
    if got13 != set(week13_finals):
        raise SystemExit(f"week 13 verified board is {sorted(got13)}")
    for gid, (away_score, home_score) in week13_finals.items():
        row = out.get((13, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 13 {gid} verified final is not {away_score}-{home_score}")
    week14_finals = {
        "MIN@NE": (10, 9),
        "HOU@WAS": (19, 22),
        "TB@BAL": (33, 32),
        "DEN@NYJ": (24, 22),
        "NO@CAR": (35, 52),
        "ATL@CLE": (13, 27),
        "CHI@MIA": (29, 23),
        "IND@PHI": (27, 0),
        "TEN@DET": (24, 31),
        "LAC@LV": (41, 18),
        "NYG@SEA": (10, 38),
        "LAR@SF": (12, 27),
        "KC@CIN": (20, 30),
        "BUF@GB": (40, 37),
        "PIT@JAX": (9, 27),
    }
    got14 = {gid for (week, gid) in out if week == 14}
    if got14 != set(week14_finals):
        raise SystemExit(f"week 14 verified board is {sorted(got14)}")
    for gid, (away_score, home_score) in week14_finals.items():
        row = out.get((14, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 14 {gid} verified final is not {away_score}-{home_score}")
    week15_finals = {
        "SF@LAC": (31, 21),
        "SEA@PHI": (25, 17),
        "CHI@BUF": (28, 34),
        "ATL@WAS": (22, 21),
        "MIA@GB": (7, 28),
        "CIN@CAR": (20, 45),
        "CLE@NYG": (13, 21),
        "JAX@HOU": (16, 10),
        "IND@TEN": (14, 20),
        "NO@TB": (32, 20),
        "BAL@PIT": (13, 13),
        "NYJ@ARI": (35, 14),
        "DAL@LAR": (23, 30),
        "DEN@LV": (31, 30),
        "DET@MIN": (27, 24),
        "NE@KC": (23, 20),
    }
    got15 = {gid for (week, gid) in out if week == 15}
    if got15 != set(week15_finals):
        raise SystemExit(f"week 15 verified board is {sorted(got15)}")
    for gid, (away_score, home_score) in week15_finals.items():
        row = out.get((15, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 15 {gid} verified final is not {away_score}-{home_score}")
    week16_finals = {
        "HOU@PHI": (17, 13),
        "GB@CHI": (19, 21),
        "BUF@DEN": (24, 20),
        "LAR@SEA": (13, 20),
        "CIN@IND": (41, 23),
        "WAS@MIN": (17, 10),
        "TB@ATL": (26, 9),
        "CAR@PIT": (16, 6),
        "ARI@NO": (16, 41),
        "CLE@BAL": (20, 23),
        "LAC@MIA": (22, 20),
        "NE@NYJ": (0, 34),
        "TEN@LV": (10, 16),
        "SF@KC": (9, 20),
        "JAX@DAL": (30, 24),
        "NYG@DET": (10, 17),
    }
    got16 = {gid for (week, gid) in out if week == 16}
    if got16 != set(week16_finals):
        raise SystemExit(f"week 16 verified board is {sorted(got16)}")
    for gid, (away_score, home_score) in week16_finals.items():
        row = out.get((16, gid)) or {}
        if row.get("state") != "post" or row.get("away_score") != away_score or row.get("home_score") != home_score:
            raise SystemExit(f"week 16 {gid} verified final is not {away_score}-{home_score}")
    week17_ids = {gid for (week, gid) in out if week == 17}
    if len(week17_ids) != 16 or "BAL@CIN" not in week17_ids:
        raise SystemExit(f"week 17 verified board is {sorted(week17_ids)}")
    bal = out.get((17, "BAL@CIN")) or {}
    if bal.get("state") != "post" or bal.get("away_score") != 30 or bal.get("home_score") != 37:
        raise SystemExit("week 17 BAL@CIN verified final is not 30-37")
    for gid in week17_ids:
        if gid == "BAL@CIN":
            continue
        row = out.get((17, gid)) or {}
        if row.get("state") != "pre":
            raise SystemExit(f"week 17 {gid} is marked final before that game is graded")
    return out

def validate_sources(weeks, rows, shorts):
    """Fail the build on a week/date mismatch, a stale pending final, a private video, or a mixed line board."""
    finals = load_finals_index()
    for w in weeks:
        for g in w.get("games") or []:
            if not game_date_ok(g.get("date"), w["week"], w["season"]):
                raise SystemExit(f"{w['season']} week {w['week']} game {g.get('game')} date {g.get('date')} is outside that NFL week")
        passes = [g for g in w.get("games") or [] if g.get("tier") == "Pass" or str(g.get("pick") or "").startswith("No side")]
        if int(w["week"]) >= FULL_CARD_FROM_WEEK and passes:
            raise SystemExit(f"week {w['week']} must have a Vector side on every game; {len(passes)} are blank")
        if passes and w.get("pass_policy") not in ("historical", "historical-thursday") and int(w["week"]) >= 8:
            raise SystemExit(f"week {w['week']} has passes without an explicit historical pass_policy")
        source = (w.get("line_source") or "")
        column = (w.get("line_column") or "")
        if re.search(r"draftkings", source, re.I) and re.search(r"westgate", column, re.I):
            raise SystemExit(f"week {w['week']} card labels a DraftKings source as Westgate")
    for path in sorted(glob.glob(os.path.join(DATA, "ai-picks", "*.json"))):
        aw = json.load(open(path))
        label = aw.get("line_label") or ""
        source = aw.get("line_source") or ""
        if re.search(r"draftkings", source, re.I) and not re.search(r"draftkings", label, re.I):
            raise SystemExit(f"{path}: DraftKings board is missing its DraftKings label")
        if re.search(r"westgate", label, re.I) and re.search(r"draftkings", source, re.I):
            raise SystemExit(f"{path}: Westgate label on a DraftKings board")
        for g in aw.get("games") or []:
            if not game_date_ok(g.get("date"), aw["week"], aw["season"]):
                raise SystemExit(f"AI {aw['week']} {g.get('game')} date {g.get('date')} is outside that NFL week")
            src = finals.get((int(aw["week"]), norm_gid(g.get("game"))))
            if not src:
                raise SystemExit(f"AI {aw['week']} {g.get('game')} is not on the verified scoreboard")
            scored = final_score(g)
            if src.get("state") == "post":
                want = (src["away_score"], src["home_score"])
                # The Week 11 Wednesday board stays DraftKings and ungraded.
                # The Week 12 through Week 17 AI boards stay their own boards and are not graded here.
                # The Westgate tracker is the graded card.
                if int(aw["week"]) in (11, 12, 13, 14, 15, 16, 17) and not scored:
                    pass
                elif scored != want:
                    raise SystemExit(f"AI {g.get('game')} final {scored} does not match verified {want}")
            elif scored:
                raise SystemExit(f"AI {g.get('game')} has a final but the verified board is not final")
        if int(aw["week"]) >= FULL_CARD_FROM_WEEK:
            sides = (aw.get("vector") or {}).get("sides") or {}
            for g in aw.get("games") or []:
                if not parse_ats_pick(as_pick(sides.get(g["game"]))):
                    raise SystemExit(f"week {aw['week']} AI card is missing a Vector side for {g['game']}")
    for r in rows:
        if r.get("Tier") == "SC Leaders":
            raise SystemExit("contest-leader row is not a Vector pick and cannot be graded as one")
        src = finals.get((int(r["Week"]), norm_gid(r["Game"])))
        if not src:
            raise SystemExit(f"tracker {r['Week']} {r['Game']} is not on the verified scoreboard")
        res = r["_res"]
        if src.get("state") != "post":
            if res not in ("pending", "n/a"):
                raise SystemExit(f"tracker graded {r['Game']} before it was final")
            continue
        if res == "n/a":
            continue
        if res not in ("W", "L", "P"):
            raise SystemExit(f"tracker {r['Game']} is final and {res or 'blank'}, not a grade")
        m = FINAL_RE.match((r.get("Final Score") or "").strip())
        away, home = norm_gid(r["Game"]).split("@")
        if not m or m.group(1) != away or m.group(3) != home:
            raise SystemExit(f"tracker final for {r['Game']} is not away, home")
        if int(m.group(2)) != src["away_score"] or int(m.group(4)) != src["home_score"]:
            raise SystemExit(f"tracker score for {r['Game']} does not match the verified final")
        if not str(r["Pick"]).startswith("No side"):
            spread = float(r["Line"])
            ea, eh = src["away_score"], src["home_score"]
            margin = ea + spread - eh if r["Pick"] == away else eh + spread - ea
            want = "W" if margin > 0 else ("L" if margin < 0 else "P")
            if want != res:
                raise SystemExit(f"tracker {r['Game']} is {res}, arithmetic says {want}")
    buf = next((r for r in rows if int(r["Week"]) == 9 and norm_gid(r["Game"]) == "BUF@MIN"), None)
    if not buf or buf["_res"] != "L" or (buf.get("Final Score") or "") != "BUF 23, MIN 6":
        raise SystemExit("tracker BUF@MIN is not the Tuesday final, BUF 23, MIN 6, loss")
    if buf["Pick"] != "MIN" or str(buf["Line"]) != "+3.5" or buf["Tier"] != "Lean" or buf.get("Our Spread") != "MIN +0.9":
        raise SystemExit("tracker BUF@MIN line, tier, or Our Spread changed")
    week10_rows = [r for r in rows if int(r["Week"]) == 10]
    if week10_rows:
        was_row = next((r for r in week10_rows if norm_gid(r["Game"]) == "WAS@NYG"), None)
        if not was_row or was_row["_res"] != "W" or (was_row.get("Final Score") or "") != "WAS 24, NYG 21":
            raise SystemExit("tracker WAS@NYG is not WAS 24, NYG 21, win")
        if was_row["Pick"] != "WAS" or str(was_row["Line"]) != "+2.5" or was_row["Tier"] != "Lean" or was_row.get("Our Spread") != "WAS +0.3":
            raise SystemExit("tracker WAS@NYG Thursday line changed")
        if str(was_row.get("Units") or "") not in ("1", "+1"):
            raise SystemExit("tracker WAS@NYG units are not +1")
        if len(week10_rows) != 14:
            raise SystemExit(f"week 10 tracker has {len(week10_rows)} rows, expected 14")
        for r in week10_rows:
            if r["_res"] not in ("W", "L", "P"):
                raise SystemExit(f"week 10 {r['Game']} is {r['_res'] or 'blank'}, not a grade")
        def tier_tally(tier):
            return tally([r for r in week10_rows if r["Tier"] == tier])
        bb, leans, card_tier, full = tier_tally("Best Bet"), tier_tally("Lean"), tier_tally("Card"), tally(week10_rows)
        if (bb["W"], bb["L"], bb["P"]) != (1, 1, 0):
            raise SystemExit(f"week 10 Best Bets are {bb['rec']}, expected 1-1-0")
        if (leans["W"], leans["L"], leans["P"]) != (3, 4, 0):
            raise SystemExit(f"week 10 Leans are {leans['rec']}, expected 3-4-0")
        if (card_tier["W"], card_tier["L"], card_tier["P"]) != (3, 2, 0):
            raise SystemExit(f"week 10 Card tier is {card_tier['rec']}, expected 3-2-0")
        if (full["W"], full["L"], full["P"]) != (7, 7, 0):
            raise SystemExit(f"week 10 full card is {full['rec']}, expected 7-7-0")
        tracked = (
            ("Best Bets", "Best Bet", (15, 12, 0)),
            ("Leans", "Lean", (23, 28, 0)),
            ("Card tier", "Card", (43, 44, 3)),
            ("Hold", "Hold", (1, 0, 0)),
            ("Provisional", "Provisional", (0, 1, 0)),
        )
        for label, tier, want in tracked:
            got = tally(rows, tier)
            if (got["W"], got["L"], got["P"]) != want:
                raise SystemExit(f"tracked {label} are {got['rec']}, expected {want[0]}-{want[1]}-{want[2]}")
        full_tracked = tally(rows)
        if (full_tracked["W"], full_tracked["L"], full_tracked["P"]) != (82, 85, 3):
            raise SystemExit(f"tracked full card is {full_tracked['rec']}, expected 82-85-3")
        if full_tracked["units"] != -3 or tally(rows, "Best Bet")["units"] != 3 or tally(rows, "Lean")["units"] != -5 or tally(rows, "Card")["units"] != -1:
            raise SystemExit("tracked units do not match wins minus losses")
    week11_rows = [r for r in rows if int(r["Week"]) == 11]
    if week11_rows:
        if len(week11_rows) != 13:
            raise SystemExit(f"week 11 tracker has {len(week11_rows)} rows, expected 13")
        ind_row = next((r for r in week11_rows if norm_gid(r["Game"]) == "IND@HOU"), None)
        if not ind_row or ind_row["_res"] != "L" or (ind_row.get("Final Score") or "") != "IND 3, HOU 26":
            raise SystemExit("tracker IND@HOU is not IND 3, HOU 26, loss")
        if ind_row["Pick"] != "IND" or str(ind_row["Line"]) != "+12.5" or ind_row["Tier"] != "Card" or ind_row.get("Our Spread") != "HOU -11.0":
            raise SystemExit("tracker IND@HOU Thursday line changed")
        if str(ind_row.get("Units") or "") != "-1":
            raise SystemExit("tracker IND@HOU units are not -1")
        week11_grades = {
            "IND@HOU": ("L", "IND 3, HOU 26", "-1"),
            "BAL@CAR": ("L", "BAL 33, CAR 35", "-1"),
            "TB@DET": ("L", "TB 21, DET 31", "-1"),
            "JAX@NYG": ("L", "JAX 18, NYG 23", "-1"),
            "NO@CHI": ("W", "NO 13, CHI 21", "1"),
            "ARI@KC": ("L", "ARI 7, KC 34", "-1"),
            "TEN@DAL": ("W", "TEN 30, DAL 51", "1"),
            "MIA@BUF": ("L", "MIA 9, BUF 26", "-1"),
            "NYJ@LAC": ("W", "NYJ 27, LAC 24", "1"),
            "LV@DEN": ("L", "LV 24, DEN 38", "-1"),
            "PIT@PHI": ("W", "PIT 16, PHI 19", "1"),
            "MIN@SF": ("W", "MIN 10, SF 35", "1"),
            "CIN@WAS": ("W", "CIN 20, WAS 22", "1"),
        }
        if {norm_gid(r["Game"]) for r in week11_rows} != set(week11_grades):
            raise SystemExit("week 11 tracker games do not match the graded card")
        for r in week11_rows:
            gid = norm_gid(r["Game"])
            want_res, want_score, want_units = week11_grades[gid]
            if r["_res"] != want_res or (r.get("Final Score") or "") != want_score:
                raise SystemExit(f"week 11 {gid} is {r['_res']} {r.get('Final Score')}, expected {want_res} {want_score}")
            if str(r.get("Units") or "") not in (want_units, f"+{want_units}" if want_units == "1" else want_units):
                raise SystemExit(f"week 11 {gid} units are not {want_units}")
        def tier_tally11(tier):
            return tally([r for r in week11_rows if r["Tier"] == tier])
        bb11, leans11, card11, full11 = tier_tally11("Best Bet"), tier_tally11("Lean"), tier_tally11("Card"), tally(week11_rows)
        if (bb11["W"], bb11["L"], bb11["P"]) != (1, 0, 0):
            raise SystemExit(f"week 11 Best Bets are {bb11['rec']}, expected 1-0-0")
        if (leans11["W"], leans11["L"], leans11["P"]) != (1, 1, 0):
            raise SystemExit(f"week 11 Leans are {leans11['rec']}, expected 1-1-0")
        if (card11["W"], card11["L"], card11["P"]) != (4, 6, 0):
            raise SystemExit(f"week 11 Card tier is {card11['rec']}, expected 4-6-0")
        if (full11["W"], full11["L"], full11["P"]) != (6, 7, 0):
            raise SystemExit(f"week 11 full card is {full11['rec']}, expected 6-7-0")
        if tally(week11_rows)["pending"]:
            raise SystemExit("week 11 still has a pending side")
        card_path = os.path.join(DATA, "weeks", "2026-w11.json")
        if os.path.exists(card_path):
            card = json.load(open(card_path))
            by_game = {r["Game"]: r for r in week11_rows}
            for g in card.get("games") or []:
                row = by_game.get(g["game"])
                if not row:
                    raise SystemExit(f"week 11 tracker is missing {g['game']}")
                if row["Pick"] != g["pick"].split()[0] or str(row["Line"]) != g["pick"].split()[1]:
                    raise SystemExit(f"week 11 tracker pick for {g['game']} does not match the card")
                if row["Tier"] != g["tier"] or row.get("Our Spread") != g["our"] or str(row["Gap"]) != f"{float(g['gap']):.1f}":
                    raise SystemExit(f"week 11 tracker line for {g['game']} does not match the card")
                if g["westgate"].split()[0] not in g["game"].split("@"):
                    raise SystemExit(f"week 11 Westgate side is not in {g['game']}")
    week12_rows = [r for r in rows if int(r["Week"]) == 12]
    if week12_rows:
        if len(week12_rows) != 16:
            raise SystemExit(f"week 12 tracker has {len(week12_rows)} rows, expected 16")
        week12_ids = {
            "GB@LAR", "CHI@DET", "PHI@DAL", "KC@BUF", "DEN@PIT", "ATL@MIN", "BAL@HOU", "NO@CIN",
            "NYG@IND", "TEN@JAX", "NYJ@MIA", "NE@LAC", "WAS@ARI", "SEA@SF", "LV@CLE", "CAR@TB",
        }
        if {norm_gid(r["Game"]) for r in week12_rows} != week12_ids:
            raise SystemExit("week 12 tracker games do not match the card")
        for r in week12_rows:
            gid = norm_gid(r["Game"])
            src = finals.get((12, gid)) or {}
            week12_grades = {
                "GB@LAR": ("W", "GB 13, LAR 26", "1", 13, 26),
                "CHI@DET": ("W", "CHI 39, DET 35", "1", 39, 35),
                "PHI@DAL": ("W", "PHI 39, DAL 38", "1", 39, 38),
                "KC@BUF": ("L", "KC 10, BUF 13", "-1", 10, 13),
                "DEN@PIT": ("L", "DEN 5, PIT 27", "-1", 5, 27),
                "ATL@MIN": ("L", "ATL 14, MIN 28", "-1", 14, 28),
                "BAL@HOU": ("L", "BAL 23, HOU 26", "-1", 23, 26),
                "NO@CIN": ("P", "NO 9, CIN 19", "0", 9, 19),
                "NYG@IND": ("W", "NYG 34, IND 30", "1", 34, 30),
                "TEN@JAX": ("L", "TEN 20, JAX 37", "-1", 20, 37),
                "NYJ@MIA": ("L", "NYJ 23, MIA 12", "-1", 23, 12),
                "NE@LAC": ("W", "NE 35, LAC 10", "1", 35, 10),
                "WAS@ARI": ("L", "WAS 27, ARI 17", "-1", 27, 17),
                "SEA@SF": ("P", "SEA 17, SF 20", "0", 17, 20),
                "LV@CLE": ("W", "LV 16, CLE 13", "1", 16, 13),
                "CAR@TB": ("L", "CAR 38, TB 20", "-1", 38, 20),
            }
            if gid not in week12_grades:
                raise SystemExit(f"week 12 {gid} has no stored grade")
            want_res, want_score, want_units, away_score, home_score = week12_grades[gid]
            if r["_res"] != want_res or (r.get("Final Score") or "") != want_score:
                raise SystemExit(f"week 12 {gid} is {r['_res']} {r.get('Final Score')}, expected {want_res} {want_score}")
            if str(r.get("Units") or "") not in (want_units, f"+{want_units}" if want_units == "1" else want_units):
                raise SystemExit(f"week 12 {gid} units are not {want_units}")
            if src.get("state") != "post" or src.get("away_score") != away_score or src.get("home_score") != home_score:
                raise SystemExit(f"week 12 {gid} verified final is not {away_score}-{home_score}")
            if gid == "GB@LAR" and (r["Pick"] != "LAR" or str(r["Line"]) != "-2.5" or r["Tier"] != "Lean" or r.get("Our Spread") != "LAR -5.6" or str(r["Gap"]) != "3.1" or r.get("Date") != "2026-11-25"):
                raise SystemExit("week 12 GB@LAR line, pick, Our Spread, gap, tier, or date changed")
        def tier_tally12(tier):
            return tally([r for r in week12_rows if r["Tier"] == tier])
        bb12, leans12, card12 = tier_tally12("Best Bet"), tier_tally12("Lean"), tier_tally12("Card")
        if bb12["pending"] or leans12["pending"] or card12["pending"] or tally(week12_rows)["pending"]:
            raise SystemExit("week 12 still has a pending side")
        if (leans12["W"], leans12["L"], leans12["P"]) != (2, 1, 0):
            raise SystemExit(f"week 12 Leans are {leans12['rec']}, expected 2-1-0")
        if (bb12["W"], bb12["L"], bb12["P"]) != (0, 0, 0) or (card12["W"], card12["L"], card12["P"]) != (4, 7, 2):
            raise SystemExit(f"week 12 Card tier is {card12['rec']}, expected 4-7-2, Best Bets 0-0-0")
        if (tally(week12_rows)["W"], tally(week12_rows)["L"], tally(week12_rows)["P"]) != (6, 8, 2):
            raise SystemExit("week 12 full card is not 6-8-2")
        card_path = os.path.join(DATA, "weeks", "2026-w12.json")
        if os.path.exists(card_path):
            card = json.load(open(card_path))
            by_game = {r["Game"]: r for r in week12_rows}
            for g in card.get("games") or []:
                row = by_game.get(g["game"])
                if not row:
                    raise SystemExit(f"week 12 tracker is missing {g['game']}")
                if row["Pick"] != g["pick"].split()[0] or str(row["Line"]) != g["pick"].split()[1]:
                    raise SystemExit(f"week 12 tracker pick for {g['game']} does not match the card")
                if row["Tier"] != g["tier"] or row.get("Our Spread") != g["our"] or str(row["Gap"]) != f"{float(g['gap']):.1f}":
                    raise SystemExit(f"week 12 tracker line for {g['game']} does not match the card")
                if g["westgate"].split()[0] not in g["game"].split("@"):
                    raise SystemExit(f"week 12 Westgate side is not in {g['game']}")
            if card["summary"].get("best_bets"):
                raise SystemExit("week 12 card published a Best Bet")
            if card["summary"].get("leans") != ["LAR -2.5", "ATL +7", "IND +7"]:
                raise SystemExit("week 12 leans are not LAR -2.5, ATL +7, IND +7")
            if card["summary"].get("best_bets_heading") != "Wednesday card: no Best Bets":
                raise SystemExit("week 12 Best Bets heading is not the Wednesday card label")
            if card["summary"].get("best_bets_note") != "The Wednesday card had no Best Bets. Saturday update: SEA +3 at SF is the Best Bet (see Saturday update below).":
                raise SystemExit("week 12 Best Bets note still reads as if Saturday has not posted")
            if (card["summary"].get("flags") or [None])[0] != "Saturday update posted Nov 28.":
                raise SystemExit("week 12 flags still say Updates Saturday")
            model_games = [g["game"] for g in card["games"] if g.get("model_only")]
            if model_games != ["PHI@DAL", "NYJ@MIA"]:
                raise SystemExit(f"week 12 model-only games are {model_games}")
    week13_rows = [r for r in rows if int(r["Week"]) == 13]
    if week13_rows:
        if len(week13_rows) != 14:
            raise SystemExit(f"week 13 tracker has {len(week13_rows)} rows, expected 14")
        week13_ids = {
            "KC@LAR", "LAC@TB", "SF@NYG", "JAX@CHI", "GB@NO", "DET@ATL", "CIN@CLE",
            "WAS@TEN", "MIA@DEN", "PHI@ARI", "BUF@NE", "CAR@MIN", "HOU@PIT", "DAL@SEA",
        }
        if {norm_gid(r["Game"]) for r in week13_rows} != week13_ids:
            raise SystemExit("week 13 tracker games do not match the card or a row is duplicated")
        kc_row = next(r for r in week13_rows if r["Game"] == "KC@LAR")
        if kc_row["_res"] != "L" or (kc_row.get("Final Score") or "") != "KC 17, LAR 10" or str(kc_row.get("Units") or "") != "-1":
            raise SystemExit("week 13 KC@LAR is not a Best Bet loss, KC 17, LAR 10, -1")
        if kc_row["Pick"] != "LAR" or str(kc_row["Line"]) != "+2.5" or kc_row["Tier"] != "Best Bet" or kc_row.get("Our Spread") != "LAR -1.8" or str(kc_row["Gap"]) != "4.3" or kc_row.get("Date") != "2026-12-03":
            raise SystemExit("week 13 KC@LAR Thursday line, pick, Our Spread, gap, tier, or date changed")
        week13_grades = {
            "KC@LAR": ("L", "KC 17, LAR 10", "-1"),
            "LAC@TB": ("L", "LAC 12, TB 20", "-1"),
            "SF@NYG": ("L", "SF 33, NYG 23", "-1"),
            "JAX@CHI": ("L", "JAX 9, CHI 27", "-1"),
            "GB@NO": ("L", "GB 33, NO 20", "-1"),
            "DET@ATL": ("L", "DET 20, ATL 12", "-1"),
            "CIN@CLE": ("L", "CIN 10, CLE 27", "-1"),
            "WAS@TEN": ("W", "WAS 20, TEN 27", "1"),
            "MIA@DEN": ("L", "MIA 10, DEN 41", "-1"),
            "PHI@ARI": ("W", "PHI 38, ARI 39", "1"),
            "BUF@NE": ("W", "BUF 24, NE 26", "1"),
            "CAR@MIN": ("L", "CAR 17, MIN 30", "-1"),
            "HOU@PIT": ("W", "HOU 10, PIT 13", "1"),
            "DAL@SEA": ("W", "DAL 10, SEA 36", "1"),
        }
        for r in week13_rows:
            want = week13_grades.get(r["Game"])
            if not want:
                raise SystemExit(f"week 13 {r['Game']} is not on the graded board")
            if r["_res"] != want[0] or (r.get("Final Score") or "") != want[1] or str(r.get("Units") or "") != want[2]:
                raise SystemExit(f"week 13 {r['Game']} is not {want[0]} {want[1]} {want[2]}")
        def tier_tally13(tier):
            return [r for r in week13_rows if r["Tier"] == tier]
        bets13, leans13, cards13 = tier_tally13("Best Bet"), tier_tally13("Lean"), tier_tally13("Card")
        if len(bets13) != 1 or bets13[0]["Pick"] != "LAR" or str(bets13[0]["Line"]) != "+2.5" or bets13[0]["Game"] != "KC@LAR":
            raise SystemExit("week 13 Best Bet is not LAR +2.5")
        if {r["Game"] for r in leans13} != {"GB@NO", "DET@ATL", "BUF@NE"}:
            raise SystemExit("week 13 Leans are not NO, ATL, and NE")
        if len(cards13) != 10:
            raise SystemExit(f"week 13 Card tier has {len(cards13)} rows, expected 10")
        mia = next(r for r in week13_rows if r["Game"] == "MIA@DEN")
        if mia["Tier"] != "Card" or mia["Pick"] != "MIA" or str(mia["Line"]) != "+16.5":
            raise SystemExit("week 13 MIA row is not Card, MIA +16.5")
        card13_path = os.path.join(DATA, "weeks", "2026-w13.json")
        if not os.path.exists(card13_path):
            raise SystemExit("week 13 tracker rows exist without a card file")
        card13 = json.load(open(card13_path))
        if card13.get("as_of") != "Thu Dec 3, 2026 8:35 AM PT":
            raise SystemExit("week 13 card stamp is not Thu Dec 3, 2026 8:35 AM PT")
        if card13.get("video_url"):
            raise SystemExit("week 13 Thursday Short link must stay empty until a verified id is added")
        if card13["summary"].get("best_bets") != ["LAR +2.5 vs KC (TNF Thu)"]:
            raise SystemExit("week 13 Best Bet list changed")
        if "MIA" in " ".join(card13["summary"].get("best_bets") or []) or "MIA" in " ".join(card13["summary"].get("leans") or []):
            raise SystemExit("week 13 lists MIA as a Best Bet or a Lean")
        by_game = {r["Game"]: r for r in week13_rows}
        for g in card13.get("games") or []:
            row = by_game.get(g["game"])
            if not row:
                raise SystemExit(f"week 13 tracker is missing {g['game']}")
            if row["Pick"] != g["pick"].split()[0] or str(row["Line"]) != g["pick"].split()[1]:
                raise SystemExit(f"week 13 tracker pick for {g['game']} does not match the card")
            if row["Tier"] != g["tier"] or row.get("Our Spread") != g["our"] or str(row["Gap"]) != f"{float(g['gap']):.1f}":
                raise SystemExit(f"week 13 tracker line for {g['game']} does not match the card")
            if g["westgate"].split()[0] not in g["game"].split("@"):
                raise SystemExit(f"week 13 Westgate side is not in {g['game']}")
        model_games = [g["game"] for g in card13["games"] if g.get("model_only")]
        if model_games != ["MIA@DEN"]:
            raise SystemExit(f"week 13 model-only games are {model_games}")
        if (tally(week13_rows)["W"], tally(week13_rows)["L"], tally(week13_rows)["P"], tally(week13_rows)["pending"]) != (5, 9, 0, 0):
            raise SystemExit("week 13 tally is not 5-9-0")
        if (tally(bets13)["W"], tally(bets13)["L"], tally(bets13)["P"]) != (0, 1, 0):
            raise SystemExit("week 13 Best Bets are not 0-1-0")
        if (tally(leans13)["W"], tally(leans13)["L"], tally(leans13)["P"]) != (1, 2, 0):
            raise SystemExit("week 13 Leans are not 1-2-0")
        if (tally(cards13)["W"], tally(cards13)["L"], tally(cards13)["P"]) != (4, 6, 0):
            raise SystemExit("week 13 Card tier is not 4-6-0")
        if "5-9-0" not in (card13.get("final_note") or "") or "Graded rows stay the Thursday card" not in (card13.get("final_note") or ""):
            raise SystemExit("week 13 final note is missing the Thursday card record")
        if (card13.get("saturday_update") or {}).get("week_to_date"):
            raise SystemExit("week 13 Saturday note still has a to-date tally")
    week14_rows = [r for r in rows if int(r["Week"]) == 14]
    if week14_rows:
        week14_ids = {
            "MIN@NE", "HOU@WAS", "TB@BAL", "DEN@NYJ", "NO@CAR", "ATL@CLE", "CHI@MIA",
            "IND@PHI", "TEN@DET", "LAC@LV", "NYG@SEA", "LAR@SF", "KC@CIN", "BUF@GB", "PIT@JAX",
        }
        if len(week14_rows) != 15 or {norm_gid(r["Game"]) for r in week14_rows} != week14_ids:
            raise SystemExit(f"week 14 tracker has {len(week14_rows)} rows, expected 15 unique games")
        week14_grades = {
            "MIN@NE": ("W", "MIN 10, NE 9", "1"),
            "HOU@WAS": ("L", "HOU 19, WAS 22", "-1"),
            "TB@BAL": ("W", "TB 33, BAL 32", "1"),
            "DEN@NYJ": ("L", "DEN 24, NYJ 22", "-1"),
            "NO@CAR": ("L", "NO 35, CAR 52", "-1"),
            "ATL@CLE": ("L", "ATL 13, CLE 27", "-1"),
            "CHI@MIA": ("W", "CHI 29, MIA 23", "1"),
            "IND@PHI": ("W", "IND 27, PHI 0", "1"),
            "TEN@DET": ("L", "TEN 24, DET 31", "-1"),
            "LAC@LV": ("W", "LAC 41, LV 18", "1"),
            "NYG@SEA": ("W", "NYG 10, SEA 38", "1"),
            "LAR@SF": ("L", "LAR 12, SF 27", "-1"),
            "KC@CIN": ("W", "KC 20, CIN 30", "1"),
            "BUF@GB": ("W", "BUF 40, GB 37", "1"),
            "PIT@JAX": ("L", "PIT 9, JAX 27", "-1"),
        }
        for r in week14_rows:
            want = week14_grades.get(r["Game"])
            if not want or r["_res"] != want[0] or (r.get("Final Score") or "") != want[1] or str(r.get("Units") or "") != want[2]:
                raise SystemExit(f"week 14 {r['Game']} is not {want[0] if want else '?'} {want[1] if want else ''} {want[2] if want else ''}")
            if r["Game"] == "MIN@NE" and (r["Pick"] != "NE" or str(r["Line"]) != "+4.5" or r["Tier"] != "Lean" or r.get("Our Spread") != "MIN -0.5" or str(r["Gap"]) != "4.0" or r.get("Date") != "2026-12-10"):
                raise SystemExit("week 14 MIN@NE Thursday line, pick, Our Spread, gap, tier, or date changed")
        card14_path = os.path.join(DATA, "weeks", "2026-w14.json")
        if not os.path.exists(card14_path):
            raise SystemExit("week 14 tracker rows exist without a card file")
        card14 = json.load(open(card14_path))
        if card14.get("as_of") != "Thu Dec 10, 2026 8:30 AM PT":
            raise SystemExit("week 14 card stamp is not Thu Dec 10, 2026 8:30 AM PT")
        if card14.get("video_url") != "https://www.youtube.com/shorts/ODVM4-DEcr4":
            raise SystemExit("week 14 Thursday Short is not https://www.youtube.com/shorts/ODVM4-DEcr4")
        if (card14.get("short") or {}).get("youtube_url") != card14.get("video_url"):
            raise SystemExit("week 14 card short does not match video_url")
        if card14["summary"].get("best_bets") != ["CIN +2.5 vs KC", "LAR +6.5 at SF"]:
            raise SystemExit("week 14 Best Bet list changed")
        if card14["summary"].get("leans") != [
            "NE +4.5 vs MIN (TNF Thu; backup QB DeVito; never a Best Bet)",
            "SEA -7 vs NYG",
        ]:
            raise SystemExit("week 14 Leans are not NE +4.5 and SEA -7")
        joined = " ".join(card14["summary"].get("best_bets") or []) + " " + " ".join(card14["summary"].get("leans") or [])
        if "MIA" in joined:
            raise SystemExit("week 14 lists MIA as a Best Bet or a Lean")
        by_game = {r["Game"]: r for r in week14_rows}
        westgate_lines = {
            "MIN@NE": "MIN -4.5", "HOU@WAS": "HOU -2.5", "TB@BAL": "BAL -2.5", "DEN@NYJ": "DEN -2.5",
            "NO@CAR": "CAR -5.5", "ATL@CLE": "CLE -3.5", "CHI@MIA": "CHI -16.5", "IND@PHI": "PHI -2.5",
            "TEN@DET": "DET -9.5", "LAC@LV": "LV -3", "NYG@SEA": "SEA -7", "LAR@SF": "SF -6.5",
            "KC@CIN": "KC -2.5", "BUF@GB": "BUF -2.5", "PIT@JAX": "JAX -6.5",
        }
        for g in card14.get("games") or []:
            row = by_game.get(g["game"])
            if not row:
                raise SystemExit(f"week 14 tracker is missing {g['game']}")
            if row["Pick"] != g["pick"].split()[0] or str(row["Line"]) != g["pick"].split()[1]:
                raise SystemExit(f"week 14 tracker pick for {g['game']} does not match the card")
            if row["Tier"] != g["tier"] or row.get("Our Spread") != g["our"] or str(row["Gap"]) != f"{float(g['gap']):.1f}":
                raise SystemExit(f"week 14 tracker line for {g['game']} does not match the card")
            if g["westgate"] != westgate_lines[g["game"]]:
                raise SystemExit(f"week 14 {g['game']} contest line is not {westgate_lines[g['game']]}")
            if g["westgate"].split()[0] not in g["game"].split("@"):
                raise SystemExit(f"week 14 contest side is not in {g['game']}")
        model_games = [g["game"] for g in card14["games"] if g.get("model_only")]
        if model_games != ["CHI@MIA"]:
            raise SystemExit(f"week 14 model-only games are {model_games}")
        def tier14(tier):
            return [r for r in week14_rows if r["Tier"] == tier]
        bets14, leans14, cards14 = tier14("Best Bet"), tier14("Lean"), tier14("Card")
        if {r["Game"] for r in bets14} != {"KC@CIN", "LAR@SF"} or len(bets14) != 2:
            raise SystemExit("week 14 Best Bets are not CIN +2.5 and LAR +6.5")
        if {r["Game"] for r in leans14} != {"MIN@NE", "NYG@SEA"} or len(leans14) != 2:
            raise SystemExit("week 14 Leans are not NE and SEA")
        if len(cards14) != 11:
            raise SystemExit(f"week 14 Card tier has {len(cards14)} rows, expected 11")
        mia14 = next(r for r in week14_rows if r["Game"] == "CHI@MIA")
        if mia14["Tier"] != "Card" or mia14["Pick"] != "MIA" or str(mia14["Line"]) != "+16.5":
            raise SystemExit("week 14 MIA row is not Card, MIA +16.5")
        if tally(week14_rows)["pending"] or tally(bets14)["pending"] or tally(leans14)["pending"] or tally(cards14)["pending"]:
            raise SystemExit("week 14 still has a pending side")
        if (tally(week14_rows)["W"], tally(week14_rows)["L"], tally(week14_rows)["P"]) != (8, 7, 0):
            raise SystemExit("week 14 full card is not 8-7-0")
        if (tally(bets14)["W"], tally(bets14)["L"], tally(bets14)["P"]) != (1, 1, 0):
            raise SystemExit("week 14 Best Bets are not 1-1-0")
        if (tally(leans14)["W"], tally(leans14)["L"], tally(leans14)["P"]) != (2, 0, 0):
            raise SystemExit("week 14 Leans are not 2-0-0")
        if (tally(cards14)["W"], tally(cards14)["L"], tally(cards14)["P"]) != (5, 6, 0):
            raise SystemExit("week 14 Card tier is not 5-6-0")
    week15_rows = [r for r in rows if int(r["Week"]) == 15]
    if week15_rows:
        week15_ids = {
            "SF@LAC", "SEA@PHI", "CHI@BUF", "ATL@WAS", "MIA@GB", "CIN@CAR", "CLE@NYG", "JAX@HOU",
            "IND@TEN", "NO@TB", "BAL@PIT", "NYJ@ARI", "DAL@LAR", "DEN@LV", "DET@MIN", "NE@KC",
        }
        if len(week15_rows) != 16 or {norm_gid(r["Game"]) for r in week15_rows} != week15_ids:
            raise SystemExit(f"week 15 tracker has {len(week15_rows)} rows, expected 16 unique games")
        week15_grades = {
            "SF@LAC": ("W", "SF 31, LAC 21", "LAC", "+10.5", "SF -8.3", "2.2", "2026-12-17"),
            "SEA@PHI": ("W", "SEA 25, PHI 17", "PHI", "+11.5", "SEA -9.4", "2.1", "2026-12-19"),
            "CHI@BUF": ("W", "CHI 28, BUF 34", "BUF", "-3", "BUF -4.1", "1.1", "2026-12-19"),
            "ATL@WAS": ("W", "ATL 22, WAS 21", "ATL", "+5.5", "WAS -5.4", "0.1", "2026-12-20"),
            "MIA@GB": ("L", "MIA 7, GB 28", "MIA", "+13.5", "GB -13.0", "0.5", "2026-12-20"),
            "CIN@CAR": ("L", "CIN 20, CAR 45", "CIN", "-3.5", "CIN -4.1", "0.6", "2026-12-20"),
            "CLE@NYG": ("W", "CLE 13, NYG 21", "NYG", "-3", "NYG -3.1", "0.1", "2026-12-20"),
            "JAX@HOU": ("W", "JAX 16, HOU 10", "JAX", "+3.5", "HOU -3.2", "0.3", "2026-12-20"),
            "IND@TEN": ("L", "IND 14, TEN 20", "IND", "+1.5", "TEN -0.6", "0.9", "2026-12-20"),
            "NO@TB": ("L", "NO 32, TB 20", "TB", "-6.5", "TB -7.0", "0.5", "2026-12-20"),
            "BAL@PIT": ("W", "BAL 13, PIT 13", "BAL", "+2.5", "PIT -1.3", "1.2", "2026-12-20"),
            "NYJ@ARI": ("W", "NYJ 35, ARI 14", "NYJ", "-4.5", "NYJ -5.0", "0.5", "2026-12-20"),
            "DAL@LAR": ("L", "DAL 23, LAR 30", "DAL", "+3.5", "LAR -2.3", "1.2", "2026-12-20"),
            "DEN@LV": ("W", "DEN 31, LV 30", "LV", "+7", "DEN -6.2", "0.8", "2026-12-20"),
            "DET@MIN": ("L", "DET 27, MIN 24", "MIN", "-4.5", "MIN -5.0", "0.5", "2026-12-20"),
            "NE@KC": ("W", "NE 23, KC 20", "NE", "+10.5", "KC -9.4", "1.1", "2026-12-21"),
        }
        for r in week15_rows:
            want = week15_grades[r["Game"]]
            units = "1" if want[0] == "W" else "-1"
            if r["_res"] != want[0] or (r.get("Final Score") or "") != want[1] or str(r.get("Units") or "") not in (units, "+" + units if units == "1" else units):
                raise SystemExit(f"week 15 {r['Game']} is not {want[0]} {want[1]}")
            if r["Pick"] != want[2] or str(r["Line"]) != want[3] or r["Tier"] != "Card" or r.get("Our Spread") != want[4] or str(r["Gap"]) != want[5] or r.get("Date") != want[6]:
                raise SystemExit(f"week 15 {r['Game']} Thursday line, pick, Our Spread, gap, tier, or date changed")
        card15_path = os.path.join(DATA, "weeks", "2026-w15.json")
        if not os.path.exists(card15_path):
            raise SystemExit("week 15 tracker rows exist without a card file")
        card15 = json.load(open(card15_path))
        if card15.get("as_of") != "Thu Dec 17, 2026 8:50 AM PT":
            raise SystemExit("week 15 card stamp is not Thu Dec 17, 2026 8:50 AM PT")
        if card15.get("video_url") != "https://www.youtube.com/shorts/0Xcpz2yzVew":
            raise SystemExit("week 15 Thursday Short is not https://www.youtube.com/shorts/0Xcpz2yzVew")
        if (card15.get("short") or {}).get("youtube_url") != card15.get("video_url"):
            raise SystemExit("week 15 card short does not match video_url")
        if card15["summary"].get("best_bets") or card15["summary"].get("leans"):
            raise SystemExit("week 15 published a Best Bet or a Lean")
        by_game15 = {r["Game"]: r for r in week15_rows}
        westgate15 = {
            "SF@LAC": "SF -10.5", "SEA@PHI": "SEA -11.5", "CHI@BUF": "BUF -3", "ATL@WAS": "WAS -5.5",
            "MIA@GB": "GB -13.5", "CIN@CAR": "CIN -3.5", "CLE@NYG": "NYG -3", "JAX@HOU": "HOU -3.5",
            "IND@TEN": "TEN -1.5", "NO@TB": "TB -6.5", "BAL@PIT": "PIT -2.5", "NYJ@ARI": "NYJ -4.5",
            "DAL@LAR": "LAR -3.5", "DEN@LV": "DEN -7", "DET@MIN": "MIN -4.5", "NE@KC": "KC -10.5",
        }
        for g in card15.get("games") or []:
            row = by_game15.get(g["game"])
            if not row:
                raise SystemExit(f"week 15 tracker is missing {g['game']}")
            if row["Pick"] != g["pick"].split()[0] or str(row["Line"]) != g["pick"].split()[1]:
                raise SystemExit(f"week 15 tracker pick for {g['game']} does not match the card")
            if row["Tier"] != g["tier"] or row.get("Our Spread") != g["our"] or str(row["Gap"]) != f"{float(g['gap']):.1f}":
                raise SystemExit(f"week 15 tracker line for {g['game']} does not match the card")
            if g["westgate"] != westgate15[g["game"]]:
                raise SystemExit(f"week 15 {g['game']} contest line is not {westgate15[g['game']]}")
            if g["westgate"].split()[0] not in g["game"].split("@"):
                raise SystemExit(f"week 15 contest side is not in {g['game']}")
        model15 = [g["game"] for g in card15["games"] if g.get("model_only")]
        if model15 != ["SEA@PHI", "MIA@GB"]:
            raise SystemExit(f"week 15 model-only games are {model15}")
        if tally(week15_rows)["pending"] != 0:
            raise SystemExit("week 15 still has a pending side")
        if (tally(week15_rows)["W"], tally(week15_rows)["L"], tally(week15_rows)["P"]) != (10, 6, 0):
            raise SystemExit("week 15 full card is not 10-6-0")
        graded_rows = [r for r in rows if r["_res"] in ("W", "L", "P")]
        if (tally(graded_rows, "Lean")["W"], tally(graded_rows, "Lean")["L"], tally(graded_rows, "Lean")["P"]) != (23, 28, 0):
            raise SystemExit("tracked Leans are not 23-28-0")
        week16_rows = [r for r in rows if int(r["Week"]) == 16]
        week16_graded = [r for r in week16_rows if r["_res"] in ("W", "L", "P")]
        week16_complete = len(week16_graded) == 16
        if week16_complete:
            if (tally(graded_rows, "Best Bet")["W"], tally(graded_rows, "Best Bet")["L"], tally(graded_rows, "Best Bet")["P"]) != (15, 12, 0):
                raise SystemExit("tracked Best Bets are not 15-12-0")
            if (tally(graded_rows, "Card")["W"], tally(graded_rows, "Card")["L"], tally(graded_rows, "Card")["P"]) != (43, 44, 3):
                raise SystemExit("tracked Card tier is not 43-44-3")
            full16 = tally(graded_rows)
            if (full16["W"], full16["L"], full16["P"]) != (82, 85, 3) or full16["units"] != -3:
                raise SystemExit(f"tracked full card is {full16['rec']} {full16['units']}u, expected 82-85-3 and -3u")
        elif week16_graded:
            if (tally(graded_rows, "Best Bet")["W"], tally(graded_rows, "Best Bet")["L"], tally(graded_rows, "Best Bet")["P"]) != (14, 12, 0):
                raise SystemExit("tracked Best Bets are not 14-12-0")
            if (tally(graded_rows, "Card")["W"], tally(graded_rows, "Card")["L"], tally(graded_rows, "Card")["P"]) != (36, 40, 3):
                raise SystemExit("tracked Card tier is not 36-40-3")
            full16 = tally(graded_rows)
            if (full16["W"], full16["L"], full16["P"]) != (73, 81, 3) or full16["units"] != -8:
                raise SystemExit(f"tracked full card is {full16['rec']} {full16['units']}u, expected 73-81-3 and -8u")
        else:
            if (tally(graded_rows, "Best Bet")["W"], tally(graded_rows, "Best Bet")["L"], tally(graded_rows, "Best Bet")["P"]) != (14, 12, 0):
                raise SystemExit("tracked Best Bets are not 14-12-0")
            if (tally(graded_rows, "Card")["W"], tally(graded_rows, "Card")["L"], tally(graded_rows, "Card")["P"]) != (34, 38, 3):
                raise SystemExit("tracked Card tier is not 34-38-3")
            full15 = tally(graded_rows)
            if (full15["W"], full15["L"], full15["P"]) != (71, 79, 3) or full15["units"] != -8:
                raise SystemExit(f"tracked full card is {full15['rec']} {full15['units']}u, expected 71-79-3 and -8u")
        if week16_rows:
            if len(week16_rows) != 16:
                raise SystemExit("week 16 tracker is not 16 rows")
            if sum(1 for r in week16_rows if r["Tier"] == "Best Bet") != 1 or sum(1 for r in week16_rows if r["Tier"] == "Card") != 15:
                raise SystemExit("week 16 tracker tiers are not 1 Best Bet and 15 Card")
            kc16 = next(r for r in week16_rows if r["Game"] == "SF@KC")
            if kc16["Pick"] != "KC" or str(kc16["Line"]) != "+3" or kc16["Tier"] != "Best Bet":
                raise SystemExit("week 16 Best Bet is not KC +3")
            expected16 = {
                "HOU@PHI": ("HOU", "-7", "HOU -8.5", "1.46", "Card", "HOU 17, PHI 13", "L", "-1"),
                "GB@CHI": ("GB", "+3.5", "CHI -2.9", "0.6", "Card", "GB 19, CHI 21", "W", "1"),
                "BUF@DEN": ("DEN", "+3", "BUF -2.1", "0.9", "Card", "BUF 24, DEN 20", "L", "-1"),
                "LAR@SEA": ("SEA", "-3.5", "SEA -5.5", "1.9", "Card", "LAR 13, SEA 20", "W", "1"),
                "CIN@IND": ("CIN", "-7", "CIN -8.3", "1.2", "Card", "CIN 41, IND 23", "W", "1"),
                "WAS@MIN": ("WAS", "+7", "MIN -7.0", "0.0", "Card", "WAS 17, MIN 10", "W", "1"),
                "TB@ATL": ("ATL", "+3", "TB -1.8", "1.2", "Card", "TB 26, ATL 9", "L", "-1"),
                "CAR@PIT": ("PIT", "+3", "PIT -0.2", "3.2", "Card", "CAR 16, PIT 6", "L", "-1"),
                "ARI@NO": ("NO", "-6.5", "NO -9.9", "3.4", "Card", "ARI 16, NO 41", "W", "1"),
                "CLE@BAL": ("BAL", "-2.5", "BAL -4.7", "2.2", "Card", "CLE 20, BAL 23", "W", "1"),
                "LAC@MIA": ("MIA", "+4", "LAC -3.0", "1.0", "Card", "LAC 22, MIA 20", "W", "1"),
                "NE@NYJ": ("NYJ", "-1.5", "NYJ -1.6", "0.1", "Card", "NE 0, NYJ 34", "W", "1"),
                "TEN@LV": ("LV", "-3", "LV -3.4", "0.4", "Card", "TEN 10, LV 16", "W", "1"),
                "SF@KC": ("KC", "+3", "KC -3.0", "6.0", "Best Bet", "SF 9, KC 20", "W", "1"),
                "JAX@DAL": ("DAL", "+3.5", "JAX -0.6", "3.0", "Card", "JAX 30, DAL 24", "L", "-1"),
                "NYG@DET": ("NYG", "+5.5", "DET -5.5", "0.1", "Card", "NYG 10, DET 17", "L", "-1"),
            }
            if week16_complete:
                if tally(week16_rows)["pending"] != 0:
                    raise SystemExit("week 16 still has a pending side")
                if (tally(week16_rows)["W"], tally(week16_rows)["L"], tally(week16_rows)["P"]) != (10, 6, 0):
                    raise SystemExit("week 16 full card is not 10-6-0")
                for game, (pick, line, our, gap, tier, final, res, units) in expected16.items():
                    row = next(r for r in week16_rows if r["Game"] == game)
                    if (row["Pick"], str(row["Line"]), row["Our Spread"], str(row["Gap"]), row["Tier"], row.get("Final Score"), row["_res"], str(row.get("Units"))) != (pick, line, our, gap, tier, final, res, units):
                        raise SystemExit(f"week 16 {game} grade or Wednesday-night values changed")
            elif week16_graded:
                friday = {k: expected16[k] for k in ("HOU@PHI", "GB@CHI", "BUF@DEN", "LAR@SEA")}
                if len(week16_graded) != 4 or tally(week16_rows)["pending"] != 12:
                    raise SystemExit("week 16 is not 4 graded and 12 pending")
                for game, (pick, line, our, gap, tier, final, res, units) in friday.items():
                    row = next(r for r in week16_rows if r["Game"] == game)
                    if (row["Pick"], str(row["Line"]), row["Our Spread"], str(row["Gap"]), row["Tier"], row.get("Final Score"), row["_res"], str(row.get("Units"))) != (pick, line, our, gap, tier, final, res, units):
                        raise SystemExit(f"week 16 {game} grade or Wednesday-night values changed")
                if any(r["_res"] != "pending" for r in week16_rows if r["Game"] not in friday):
                    raise SystemExit("a Week 16 game after Friday was graded")
            else:
                if any(r["_res"] != "pending" for r in week16_rows):
                    raise SystemExit("week 16 tracker is not 16 pending rows")
                if any((r.get("Final Score") or "").strip() or (r.get("Units") or "").strip() for r in week16_rows):
                    raise SystemExit("week 16 tracker has a result or units before a grade")
            want_pending = 0 if week16_complete else (12 if week16_graded else 16)
            week17_rows = [r for r in rows if int(r["Week"]) == 17]
            if week17_rows:
                want_pending += len([r for r in week17_rows if r["_res"] == "pending"])
            if tally(rows)["pending"] != want_pending:
                raise SystemExit("tracked pending count is not the remaining Week 16 or Week 17 rows")
        week17_rows = [r for r in rows if int(r["Week"]) == 17]
        if week17_rows:
            if len(week17_rows) != 16:
                raise SystemExit("week 17 tracker is not 16 rows")
            if sum(1 for r in week17_rows if r["Tier"] == "Best Bet") != 1 or sum(1 for r in week17_rows if r["Tier"] == "Lean") != 1 or sum(1 for r in week17_rows if r["Tier"] == "Card") != 14:
                raise SystemExit("week 17 tracker tiers are not 1 Best Bet, 1 Lean, and 14 Card")
            bal17_now = next(r for r in week17_rows if r["Game"] == "BAL@CIN")
            if bal17_now["_res"] == "pending":
                if any(r["_res"] != "pending" for r in week17_rows):
                    raise SystemExit("week 17 tracker is not 16 pending rows")
                if any((r.get("Final Score") or "").strip() or (r.get("Units") or "").strip() for r in week17_rows):
                    raise SystemExit("week 17 tracker has a result or units before a grade")
            else:
                if bal17_now["_res"] != "W" or (bal17_now.get("Final Score") or "") != "BAL 30, CIN 37 (OT)":
                    raise SystemExit("week 17 BAL@CIN is not BAL 30, CIN 37 (OT), win")
                if str(bal17_now.get("Units") or "") not in ("1", "+1"):
                    raise SystemExit("week 17 BAL@CIN units are not +1")
                if any(r["_res"] != "pending" for r in week17_rows if r["Game"] != "BAL@CIN"):
                    raise SystemExit("a Week 17 game after Thursday was graded")
                if any((r.get("Final Score") or "").strip() or (r.get("Units") or "").strip() for r in week17_rows if r["Game"] != "BAL@CIN"):
                    raise SystemExit("a Week 17 game after Thursday has a score or units")
            dal17 = next(r for r in week17_rows if r["Game"] == "NYG@DAL")
            bal17 = next(r for r in week17_rows if r["Game"] == "BAL@CIN")
            if dal17["Pick"] != "DAL" or str(dal17["Line"]) != "-3" or dal17["Tier"] != "Best Bet":
                raise SystemExit("week 17 Best Bet is not DAL -3")
            if bal17["Pick"] != "BAL" or str(bal17["Line"]) != "+10.5" or bal17["Tier"] != "Lean" or bal17["Date"] != "2026-12-31":
                raise SystemExit("week 17 Lean is not BAL +10.5 on 2026-12-31")
            if any(not str(r["Date"]).startswith("2027-") for r in week17_rows if r["Game"] != "BAL@CIN"):
                raise SystemExit("week 17 tracker dates after Thursday do not cross into 2027")
        card16_final = json.load(open(os.path.join(DATA, "weeks", "2026-w16.json")))
        if week16_complete:
            if "10-6-0" not in (card16_final.get("final_note") or "") or "Graded rows stay the Wednesday-night card" not in (card16_final.get("final_note") or ""):
                raise SystemExit("week 16 final note is missing the Wednesday-night card record")
            if (card16_final.get("saturday_update") or {}).get("week_to_date"):
                raise SystemExit("week 16 Saturday note still has a to-date tally")
            if card16_final["games"][15]["pick"] != "NYG +5.5" or card16_final["games"][13]["pick"] != "KC +3":
                raise SystemExit("Wednesday-night card picks were rewritten")
        card15_final = json.load(open(os.path.join(DATA, "weeks", "2026-w15.json")))
        if "10-6-0" not in (card15_final.get("final_note") or "") or "Graded rows stay the Thursday card" not in (card15_final.get("final_note") or ""):
            raise SystemExit("week 15 final note is missing the Thursday card record")
        if (card15_final.get("saturday_update") or {}).get("week_to_date"):
            raise SystemExit("week 15 Saturday note still has a to-date tally")
        saturday15 = card15.get("saturday_update") or {}
        if saturday15.get("title") != "Saturday update (Dec 19, 2026)":
            raise SystemExit("week 15 Saturday title changed")
        if saturday15.get("best_bets") or saturday15.get("leans"):
            raise SystemExit("week 15 Saturday published a Best Bet or a Lean")
        if "Px97aqAy3ng" not in (saturday15.get("video_url") or ""):
            raise SystemExit("week 15 Saturday Short is not Px97aqAy3ng")
        if "0Xcpz2yzVew" not in (saturday15.get("thursday_video_url") or ""):
            raise SystemExit("week 15 Saturday section dropped the Thursday Short")
        if len(saturday15.get("card") or []) != 16:
            raise SystemExit("week 15 Saturday card is not 16 rows")
    for game in ("NYJ@KC", "LV@SF"):
        passed = next(r for r in rows if int(r["Week"]) == 9 and norm_gid(r["Game"]) == game)
        if not str(passed["Pick"]).startswith("No side") or passed["_res"] != "n/a":
            raise SystemExit(f"{game} was given a retroactive side")
    blocked = set(PRIVATE_VIDEO_IDS) | set(shorts.get("never_embed") or [])
    seen = []
    for s in shorts.get("shorts") or []:
        vid = yt_id(s.get("youtube_url") or "")
        if not vid:
            raise SystemExit(f"short has no YouTube id: {s.get('title')}")
        if vid in blocked:
            raise SystemExit(f"short list embeds blocked video {vid}")
        seen.append(vid)
        for field in ("tiktok_url", "note", "title"):
            if s.get(field) and any(b in str(s.get(field)) for b in blocked):
                raise SystemExit(f"blocked video id in short {field}")
    if len(seen) != len(set(seen)):
        raise SystemExit("duplicate YouTube id in shorts.json")
    if shorts.get("leader_results"):
        grade_leader_block(shorts["leader_results"])
    ledger_path = os.path.join(DATA, "production-ledger.json")
    if os.path.exists(ledger_path):
        ledger = json.load(open(ledger_path))
        ids = []
        for entry in ledger.get("entries") or []:
            ids.extend(entry.get("public_video_ids") or [])
            for vid in entry.get("never_embed") or []:
                if vid in (entry.get("public_video_ids") or []):
                    raise SystemExit(f"ledger publishes blocked video {vid}")
        if len(ids) != len(set(ids)):
            raise SystemExit("production ledger has a duplicate video id")
    print(f"OK sources: calendar week {nfl_week(today_pt())} on {today_pt().isoformat()}, tracker and boards checked")

def game_date_ok(iso, week, season):
    if not iso:
        return False
    try:
        start, end = week_window(week, season)
    except SystemExit:
        return False
    d = date.fromisoformat(iso)
    return start <= d <= end

def scan_built_pages():
    blocked = set(PRIVATE_VIDEO_IDS)
    for dirpath, _, names in os.walk(OUT):
        for name in names:
            if not name.endswith((".html", ".json", ".xml")):
                continue
            text = open(os.path.join(dirpath, name), encoding="utf-8").read()
            for vid in blocked:
                if vid in text:
                    raise SystemExit(f"{name} contains blocked video {vid}")
            hit = public_name_violation(text)
            if hit:
                raise SystemExit(f"{name} names a source that stays off the site: {hit}")
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    week = nfl_week(today_pt())
    if f"Week {week}" not in home:
        # A calendar week with no card file keeps the previous in-progress card.
        prev = week - 1 if week else 0
        if prev < 1 or f"Week {prev}" not in home or f"Week {week} card pending" in home:
            raise SystemExit(f"home is not showing calendar week {week}")
    if "This is not a publish" in home:
        raise SystemExit("home should not claim the build status")

def validate_week9():
    """Current Week 9 pages: Thursday card, DraftKings AI board, graded TNF loss, no private video."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = json.load(open(os.path.join(OUT, "live-spreads.json")))
    for doc, name in ((home, "home"), (card, "card")):
        if "Week 9" not in doc:
            raise SystemExit(f"{name} is not Week 9")
        if "BAL +10" not in doc or "LOSS" not in doc or "JAX 33, BAL 10" not in doc:
            raise SystemExit(f"{name} does not show BAL +10 as a graded loss")
        if "upcoming" in doc.lower():
            raise SystemExit(f"{name} still calls a pick upcoming")
    if "Thu card line" not in card:
        raise SystemExit("Week 9 card column is not labeled as the Thursday card line")
    if "DraftKings" not in ai or "Wednesday Nov 4" not in ai:
        raise SystemExit("Week 9 AI page is not labeled as the Wednesday DraftKings board")
    grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S)
    if not grid or "DraftKings line" not in grid.group(0):
        raise SystemExit("Week 9 AI grid is missing the DraftKings column")
    if "Westgate line" in grid.group(0):
        raise SystemExit("Week 9 AI grid is labeled Westgate")
    thu = re.search(r'<tr><td class="game"><b>JAX @ BAL</b>.*?</tr>', ai, re.S)
    if not thu or "Final: JAX 33, BAL 10" not in thu.group(0) or "res-loss" not in thu.group(0):
        raise SystemExit("JAX @ BAL is not graded as a loss on the AI board")
    if live.get("week") != 9 or live.get("score_week") != 9:
        raise SystemExit(f"live board week is {live.get('week')}, expected 9")
    if "Gaps, not a complete season" not in record:
        raise SystemExit("record page is missing the gap list")
    if "cXnzFQPN7mE" in home + card + ai + record:
        raise SystemExit("private video id was published")
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    if "cXnzFQPN7mE" in shorts or "cXnzFQPN7mE" in home or "cXnzFQPN7mE" in card:
        raise SystemExit("shorts page has the wrong current video")
    for vid in ("4-NrBHuRlUE", "q2OazIWZ5vE", "81Pq1yT8hQQ"):
        if vid not in shorts:
            raise SystemExit(f"shorts page is missing {vid}")
    if shorts.find("4-NrBHuRlUE") > shorts.find("q2OazIWZ5vE"):
        raise SystemExit("Week 9 leaders short is not first on the shorts page")
    for older in ("Week 8 Westgate SuperContest Top 5 Leaders", "Week 4 Westgate SuperContest Top 5 Leaders", "Week 3 NFL AI Picks"):
        if older not in shorts:
            raise SystemExit(f"shorts page dropped {older}")
    if "LAMBDA LAMBDA LAMBDA-1 29-10-1" not in shorts or "RIGGED NFL-1 29-10-1" not in shorts:
        raise SystemExit("shorts page is missing the Week 9 leader records")
    if "Entertainment and opinion only. Not betting advice." not in shorts:
        raise SystemExit("shorts page is missing the entertainment line")
    for needle in (
        'id="week-9-results"',
        "Unofficial.",
        "Not Westgate official standings",
        "until Westgate posts the Week 9 standings",
        "SuperContest top 5",
        "SuperContest Gold top 6",
        "tie for fifth",
        "11-11 with 3 pending",
        "9-16 with 5 pending",
        "THREAD CLOD FOOL-1",
        "JERRYDABEST-1",
        "JUST WIN BABY-1",
        "RJ551155-1",
        "RJ551155-3",
        "JD3-1",
        "MATTLEGEND27-1",
        "BUF@MIN (Monday night) is Pending",
        "Week 9: <b>3-2</b>",
        "Week 9: <b>0-4 with 1 pending</b>",
        "Week 9: <b>1-3 with 1 pending</b>",
        "Week 9: <b>2-3</b>",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing contest result {needle}")
    if shorts.count('res-win">WIN') != 20 or shorts.count('res-loss">LOSS') != 27 or shorts.count('res-pend">Pending') != 8:
        raise SystemExit(
            "contest result badges are "
            f"{shorts.count('res-win\">WIN')} wins, "
            f"{shorts.count('res-loss\">LOSS')} losses, "
            f"{shorts.count('res-pend\">Pending')} pending"
        )
    if "11-11 with 3 pending" not in home or "9-16 with 5 pending" not in home or "shorts.html#week-9-results" not in home:
        raise SystemExit("home is missing the unofficial contest totals")
    results_html = shorts.split('id="week-9-results"', 1)[-1]
    if BANNED_PUBLIC.search(results_html):
        raise SystemExit("paid-source name on the contest results")
    for bad in ("kevin cole", "unexpected points", "walterfootball", "walter football", "dr bob", "dr. bob"):
        if bad in results_html.lower():
            raise SystemExit(f"contest results name a source that stays off the site: {bad}")
    if re.search(r"\b(splash|bman)\b", results_html, re.I):
        raise SystemExit("contest results name another pool")
    if 'data-yt="4-NrBHuRlUE"' not in home:
        raise SystemExit("home is not featuring the Week 9 leaders short")
    if "Week 9 Saturday Update" not in home or "q2OazIWZ5vE" not in home:
        raise SystemExit("home dropped the Week 9 Saturday short")
    if "4-NrBHuRlUE" not in card or "q2OazIWZ5vE" not in card:
        raise SystemExit("Week 9 card is missing a public Short link")
    if "BAL +10" not in card or "Thu card line" not in card:
        raise SystemExit("Week 9 card rows changed while adding the leaders Short")
    blob = (home + card + shorts).lower()
    for bad in ("walterfootball", "walter football", "unexpected points", "oddstrader", "odds trader"):
        if bad in blob:
            raise SystemExit(f"paid-source name on a Week 9 page: {bad}")
    method = open(os.path.join(OUT, "methodology.html"), encoding="utf-8").read()
    if "0.35" not in method or "about 2 points" not in method:
        raise SystemExit("methodology is still missing the v3 blend")
    if re.search(r"current\s*<strong>v2</strong>", method):
        raise SystemExit("methodology still calls v2 the current method")
    low = ai.lower()
    if "all 15 games are pending" in low or "no top 5" in low:
        raise SystemExit("Week 9 AI notes still say the board is ungraded or has no top 5")
    if 'id="vector-top5"' not in ai or "Vector <span class=\"g\">Top 5</span>" not in ai:
        raise SystemExit("Week 9 AI page is missing the Vector Top 5 section")
    if "Westgate SuperContest" not in ai:
        raise SystemExit("Vector Top 5 is not labeled as the Westgate SuperContest card")
    top = ai.split('id="vector-top5"', 1)[-1].split('id="week-10-early"', 1)[0]
    for needle in ("IND +5.5", "WAS +5.5", "ARI +12.5", "CIN \u22123", "MIA +7",
                   "DAL 27, IND 23", "LAR 20, WAS 13", "ARI 3, SEA 17",
                   "CIN 34, ATL 17", "DET 19, MIA 9", ">2-3<",
                   "res-win", "res-loss", "Lower confidence"):
        if needle not in top:
            raise SystemExit(f"Vector Top 5 is missing {needle}")
    if top.count('res-win">WIN') != 2 or top.count('res-loss">LOSS') != 3:
        raise SystemExit("Vector Top 5 should be 2 wins and 3 losses")
    early = ai.split('id="week-10-early"', 1)[-1].split("</section>", 1)[0]
    for needle in ("Week 10 early look \u2014 provisional, lines will move, final card Thursday",
                   "DAL +4.5", "NYJ +8.5", "MIN +3", "NO +1.5", "HOU \u22124.5",
                   "Byes: CHI, DEN, PHI, TB"):
        if needle not in early:
            raise SystemExit(f"Week 10 early look is missing {needle}")
    if re.search(r"SEA\s*@\s*LV", early) or "res-win" in early or "res-loss" in early:
        raise SystemExit("Week 10 early look published a result or SEA@LV")
    buf = re.search(r'<tr><td class="game"><b>BUF @ MIN</b>.*?</tr>', ai, re.S)
    if not buf or "Final: BUF 23, MIN 6" not in buf.group(0) or "res-loss" not in buf.group(0):
        raise SystemExit("BUF @ MIN is not graded on the DraftKings AI board")
    if "Monday night, pending" in buf.group(0):
        raise SystemExit("BUF @ MIN is still marked pending on the DraftKings AI board")
    for label, needles in (
        ("CIN @ ATL", ("Final: CIN 34, ATL 17", "res-win")),
        ("CLE @ NO", ("Final: CLE 22, NO 23 (OT)",)),
        ("DAL @ IND", ("Final: DAL 27, IND 23",)),
        ("TB @ CHI", ("Final: TB 24, CHI 27",)),
        ("GB @ NE", ("Final: GB 45, NE 27",)),
    ):
        row = re.search(rf'<tr><td class="game"><b>{re.escape(label)}</b>.*?</tr>', ai, re.S)
        if not row or any(n not in row.group(0) for n in needles):
            raise SystemExit(f"Week 9 AI board is missing the {label} final")
    for needle in ("49-37-2", "44-42-2", "48-38-2", "33-34-2",
                   "+10U", "+3U", "+9.5U", "+6.25U", "+7.5U",
                   "20-10-0", "15-15-0", "17-13-1", "16-13-1", "6-3-1"):
        if needle not in ai:
            raise SystemExit(f"Week 9 season scoreboard is missing {needle}")
    if "BUF @ MIN not final" in ai or "1 not final" in ai:
        raise SystemExit("Week 9 season scoreboard still treats BUF @ MIN as not final")
    def card_row(label):
        m = re.search(rf'<td class="game"><b>{re.escape(label)}</b>.*?</tr>', card, re.S)
        if not m:
            raise SystemExit(f"Thursday card is missing {label}")
        return m.group(0)
    was = card_row("LAR @ WAS")
    if "WAS +5.5" not in was or "LOSS" not in was or "LAR 20, WAS 13" not in was:
        raise SystemExit("Thursday card WAS +5.5 should be a loss")
    ind = card_row("DAL @ IND")
    if "IND +5.5" not in ind or "WIN" not in ind or "DAL 27, IND 23" not in ind:
        raise SystemExit("Thursday card IND +5.5 should be a win")
    tb = card_row("TB @ CHI")
    if "TB +6.5" not in tb or "WIN" not in tb or "TB 24, CHI 27" not in tb:
        raise SystemExit("Thursday card TB +6.5 should be a win at its own line")
    buf_card = card_row("BUF @ MIN")
    if "LOSS" not in buf_card or "BUF 23, MIN 6" not in buf_card or "MIN +3.5" not in buf_card:
        raise SystemExit("Thursday card MIN +3.5 should be a loss, BUF 23, MIN 6")
    if "PENDING" in buf_card:
        raise SystemExit("Thursday card BUF @ MIN is still pending")
    cle = card_row("CLE @ NO")
    if "CLE 22, NO 23 (OT)" not in cle or "LOSS" not in cle:
        raise SystemExit("Thursday card NO -3 should be an overtime loss")
    print("OK week 9: Thursday card, DraftKings AI board, Sunday grades, Vector Top 5, BUF @ MIN loss")

def validate_week10():
    """Week 10 Westgate card is current. The AI board stays the provisional DraftKings card."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    archive = open(os.path.join(OUT, "ai-picks-2026-w09.html"), encoding="utf-8").read()
    archive_card = open(os.path.join(OUT, "card-2026-w09.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    for needle in (
        "Week 10",
        stamp_pt(today_pt()),
        "Week 9 final 3-10",
        "Best Bets 0-2",
        "Leans 3-8",
        "MIN +3.5 is a loss, BUF 23, MIN 6",
        'id="tnf"',
        "WAS +2.5",
        "Kickoff Thu Nov 12, 5:15 PM PT",
        "DAL +4.5 vs SF",
        "LAC +4.5 at BAL",
        "Lines: Westgate SuperContest Week 10",
        "injury layer is still being reconciled",
        "1 of 14 graded",
        "13 games pending",
        'id="week-10-saturday"',
        "Week 10 Saturday update (Nov 14, 2026)",
        "WAS 24, NYG 21",
        "Kirk Cousins confirmed",
        "fvn8h67Mze0",
        "8cZ7qpdWyvU",
        'data-yt="8cZ7qpdWyvU"',
        "Week 10 Westgate SuperContest Top 5 Leaders",
        "NEOPOLITAN-1 30-14-1",
        "Leaders agree (2+ of 5)",
        "Entertainment only, not betting advice",
        "Entertainment only. Not betting advice. AI-generated voice and opinions.",
        'id="rankings"',
        'id="week-9-recap"',
        'id="westgate-leaders"',
        "Official Westgate standings after Week 9",
        "LAMBDA LAMBDA LAMBDA-1 32-12-1",
        "THREAD CLOD FOOL-1 30-15-0",
        "1cY3MSjjkzE",
        "Vector power rankings entering Week 10",
        "Injury adjustments are provisional this week",
        "Byes: CHI, DEN, PHI, TB",
        "11-9-0",
        "14-20-0",
        "4-5-1",
        "30-35-1",
        "Leans 14-20.",
        "Card tier 4-5-1",
        "Full card 30-35-1",
        "2 pending",
        "5 pending",
        "6 pending",
        "13 pending",
        "<b>1-0</b>",
        "about 2 points of home field",
        "Tracked weeks",
        "Weeks 1 and 2 are not in this tracker",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    for stale_rec in ("Leans 19-23", "Card tier 9-7-1", "Full card 39-39-1", "was not rewritten to the Saturday statement"):
        if stale_rec in home:
            raise SystemExit(f"home still quotes the unaudited tracker ({stale_rec})")
    ranking = home.split('id="rankings"', 1)[-1].split("</section>", 1)[0]
    if ranking.count('<td class="rank">') != 32:
        raise SystemExit("home rankings are not 1 through 32")
    for needle in (
        "<b>JAX</b></td><td>5.9</td><td>1</td><td>0</td>",
        '<b>HOU</b></td><td>4.3</td><td>8</td><td class="pos">+6</td>',
        '<b>SEA</b></td><td>0.4</td><td>5</td><td class="neg">\u22126</td>',
        '<b>ARI</b></td><td>\u22129.2</td><td>31</td><td class="neg">\u22121</td>',
        "<b>DET</b></td><td>\u22120.1</td>",
        "<b>PIT</b></td><td>\u22120.1</td>",
    ):
        if needle not in ranking:
            raise SystemExit(f"rankings row missing {needle}")
    stale = (
        "the Week 10 Vector card publishes after the official contest lines are out",
        "No Week 10 picks, edges, or line comparisons",
        "Week 10 early look",
        "NYJ +8.5",
        "NO +1.5",
        'id="week-10-status"',
    )
    for doc, name in ((home, "home"), (card, "card"), (live, "live"), (record, "record")):
        for bad in stale:
            if bad in doc:
                raise SystemExit(f"{name} still has the pre-card placeholder ({bad})")
        if "upcoming" in doc.lower():
            raise SystemExit(f"{name} still says upcoming")
    if "upcoming" in ai.lower():
        raise SystemExit("ai still says upcoming")
    for needle in (
        "WAS +2.5", "DAL +4.5", "LAC +4.5", "Lines: Westgate SuperContest Week 10",
        "injury layer is still being reconciled", "1cY3MSjjkzE", "fvn8h67Mze0", "8cZ7qpdWyvU", "PENDING",
        "Week 10 Westgate SuperContest Top 5 Leaders", "NEOPOLITAN-1 30-14-1",
        "Leaders agree (2+ of 5)", "Entertainment only, not betting advice",
        "Week 10 Saturday update (Nov 14, 2026)", "WAS 24, NYG 21",
        "Week 9 final 3-10", "Official Westgate standings after Week 9",
        "Kickoff Thu Nov 12, 5:15 PM PT", "NYG \u22122.5",
        "MIN +0.4", "Kirk Cousins confirmed", "Leans 14-20.", "Card tier 4-5-1", "Full card 30-35-1",
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    for stale_rec in ("Leans 19-23", "Card tier 9-7-1", "Full card 39-39-1", "was not rewritten to the Saturday statement"):
        if stale_rec in card:
            raise SystemExit(f"weekly card still quotes the unaudited tracker ({stale_rec})")
    for needle in (
        "Thu card line", "BAL +10", "WAS +5.5", "BUF 23, MIN 6", "No side", "LOSS",
    ):
        if needle not in archive_card:
            raise SystemExit(f"Week 9 archive card is missing {needle}")
    if "1cY3MSjjkzE" in archive_card or "fvn8h67Mze0" in archive_card or "8cZ7qpdWyvU" in archive_card or "Westgate SuperContest Week 10" in archive_card or "WAS +2.5" in archive_card:
        raise SystemExit("Week 9 archive card picked up the Week 10 card")
    if "Week 9 final 3-10" not in card or "BUF 23, MIN 6" not in archive_card:
        raise SystemExit("Week 9 card is missing the Monday night grade")
    was = re.search(r'<td class="game"><b>WAS @ NYG</b>.*?</tr>', card, re.S)
    dal = re.search(r'<td class="game"><b>SF @ DAL</b>.*?</tr>', card, re.S)
    lac = re.search(r'<td class="game"><b>LAC @ BAL</b>.*?</tr>', card, re.S)
    if not was or "WAS +2.5" not in was.group(0) or "WIN" not in was.group(0) or "WAS 24, NYG 21" not in was.group(0) or "PENDING" in was.group(0):
        raise SystemExit("TNF WAS +2.5 is not a win on the Week 10 card")
    if "WAS +0.3" not in was.group(0):
        raise SystemExit("Thursday Our Spread WAS +0.3 was rewritten")
    if not dal or "DAL +4.5" not in dal.group(0) or "Best Bet" not in dal.group(0) or "PENDING" not in dal.group(0):
        raise SystemExit("DAL +4.5 is not a pending Best Bet")
    if not lac or "LAC +4.5" not in lac.group(0) or "Best Bet" not in lac.group(0) or "PENDING" not in lac.group(0):
        raise SystemExit("LAC +4.5 is not a pending Best Bet")
    if card.count("PENDING") != 13:
        raise SystemExit(f"Week 10 card PENDING count is {card.count('PENDING')}, expected 13")
    thu_table = card.split("Full card: Market vs Our Spread", 1)[-1]
    sat = card.split('id="week-10-saturday"', 1)[-1].split("Full card: Market vs Our Spread", 1)[0]
    if "MIN \u22120.5" not in thu_table or "HOU \u22126.6" not in thu_table:
        raise SystemExit("Thursday MIN or HOU number was rewritten")
    if "MIN +0.4" not in sat or "HOU \u22124.9" not in sat or "Best Bet" not in sat:
        raise SystemExit("Saturday card is missing the MIN or HOU update")
    for needle in (
        "Week 9 final 3-10", "MIN +3.5 is a loss, BUF 23, MIN 6", "Tracked weeks",
        "11-9-0", "14-20-0", "4-5-1", "30-35-1", "Gaps, not a complete season",
        "not a full-season total", "Official Westgate standings after Week 9",
        "WAS +2.5", "WAS 24, NYG 21", "PENDING", "Those 13 grade 9-4",
        "The full card also counts Hold and Provisional",
    ):
        if needle not in record:
            raise SystemExit(f"record is missing {needle}")
    for needle in ("Live Board", "assets/live.js", "Week 10", "Scores via ESPN; unofficial, may lag.",
                   "1 of 14", "WAS 24, NYG 21", "WAS +2.5"):
        if needle not in live:
            raise SystemExit(f"live page is missing {needle}")
    spreads = json.load(open(os.path.join(OUT, "live-spreads.json")))
    if spreads.get("week") != 10 or spreads.get("line_source") != "Westgate SuperContest Week 10":
        raise SystemExit("live board is not the Week 10 Westgate card")
    picks = {(g["away_abbr"], g["home_abbr"]): g.get("pick_label") for g in spreads["games"]}
    if picks.get(("WAS", "NYG")) != "WAS +2.5" or picks.get(("SF", "DAL")) != "DAL +4.5" or picks.get(("LAC", "BAL")) != "LAC +4.5":
        raise SystemExit(f"live board picks are {picks.get(('WAS','NYG'))}, {picks.get(('SF','DAL'))}, {picks.get(('LAC','BAL'))}")
    if len(spreads["games"]) != 14:
        raise SystemExit("live board does not have 14 Week 10 games")
    if "Final: BUF 23, MIN 6" not in archive or "Monday night, pending" in archive:
        raise SystemExit("Week 9 AI archive did not grade BUF @ MIN")
    if "Week 9" not in archive:
        raise SystemExit("Week 9 AI archive does not contain Week 9")
    if "DAL +4.5" not in archive or "Week 10 early look" not in archive:
        raise SystemExit("Week 9 AI archive dropped the previously published early look")
    w10 = open(os.path.join(OUT, "ai-picks-2026-w10.html"), encoding="utf-8").read()
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    for slug in ("ai-picks-2026-w10.html", "ai-picks-2026-w09.html", "ai-picks-2026-w08.html",
                 "ai-picks-2026-w07.html", "ai-picks-2026-w05.html", "ai-picks-2026-w04.html",
                 "ai-picks-2026-w03.html"):
        if slug not in ai:
            raise SystemExit(f"AI Picks page missing archive link {slug}")
        if f"https://www.vectorpicks.com/{slug}" not in sitemap:
            raise SystemExit(f"sitemap is missing {slug}")
    def ordered_under(block, heading):
        ol = re.search(rf'<h3>{re.escape(heading)}</h3><ol class="picks">(.*?)</ol>', block, re.S)
        if not ol:
            return None
        items = []
        for raw in re.findall(r'<li[^>]*>(.*?)</li>', ol.group(1), re.S):
            text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', raw)).strip()
            items.append(text)
        return items
    def expect_ranked(doc, panel_name, picks, label):
        block = re.search(rf'<div class="panel[^"]*"><h2>{re.escape(panel_name)}</h2>.*?</div>', doc, re.S)
        if not block:
            raise SystemExit(f"{label} is missing the {panel_name} card")
        html_block = block.group(0)
        bets = re.search(r'<h3>Best Bets</h3><ul class="picks big">(.*?)</ul>', html_block, re.S)
        bet_items = re.findall(r'<li[^>]*>', bets.group(1) if bets else "")
        if panel_name != "Vector" and len(bet_items) != 3:
            raise SystemExit(f"{label} {panel_name} Best Bets has {len(bet_items)} items, expected 3")
        if panel_name == "Vector" and bet_items:
            raise SystemExit(f"{label} Vector Best Bets belong on the Westgate card, not this DraftKings board")
        heading = "Provisional top 5 (not Best Bets)" if panel_name == "Vector" else "Top 5"
        got = ordered_under(html_block, heading)
        if not got or len(got) != len(picks):
            raise SystemExit(f"{label} {panel_name} top 5 missing: {got}")
        for pick, text in zip(picks, got):
            shown = minus(pick)
            if not text.startswith(shown) or text[len(shown):len(shown) + 1].isdigit():
                raise SystemExit(f"{label} {panel_name} top 5 expected {shown}, got {text}")
    top5s = {
        "ChatGPT": ["JAX -10.5", "BUF -8.5", "NYG -2.5", "KC -3.5", "LV +6.5"],
        "Claude": ["NYG -2.5", "CLE +4.5", "ARI +9.5", "LV +6.5", "NYJ +8.5"],
        "Gemini": ["GB -3", "CLE +4.5", "SF -4.5", "KC -3.5", "PIT +3.5"],
        "Grok": ["IND -3.5", "JAX -10.5", "BUF -8.5", "HOU -4.5", "SF -4.5"],
        "Vector": ["DAL +4.5", "MIN +3", "LAC +4.5", "WAS +2.5", "LV +6.5"],
    }
    for doc, label in ((ai, "ai-picks"), (w10, "week 10 archive")):
        if "Week 10" not in doc:
            raise SystemExit(f"{label} is not Week 10")
        if 'id="provisional-board"' not in doc or "PROVISIONAL" not in doc or "Not a Westgate card." not in doc:
            raise SystemExit(f"{label} is missing the provisional DraftKings banner")
        if "DraftKings line" not in doc or "PROVISIONAL BOARD" not in doc:
            raise SystemExit(f"{label} is missing the DraftKings line label or prompt note")
        if "Byes: CHI, DEN, PHI, TB" not in doc or "Munich" not in doc:
            raise SystemExit(f"{label} is missing the Week 10 byes or the Munich site")
        if "Leans (provisional)" not in doc or doc.count("Provisional top 5 (not Best Bets)") < 2:
            raise SystemExit(f"{label} is missing Vector's provisional leans or top 5 label")
        if "undefined" in doc.lower():
            raise SystemExit(f"{label} printed an undefined score")
        grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', doc, re.S)
        if not grid or "DraftKings line" not in grid.group(0) or "Westgate line" in grid.group(0):
            raise SystemExit(f"{label} grid is not labeled DraftKings line")
        if 'data-l="Score"' in grid.group(0) or ">undefined<" in grid.group(0).lower():
            raise SystemExit(f"{label} grid has a score column")
        game_rows = re.findall(r'<tr><td class="game">.*?</tr>', grid.group(0), re.S)
        if len(game_rows) != 14:
            raise SystemExit(f"{label} has {len(game_rows)} games, expected 14")
        for row in game_rows:
            if "WAS @ NYG" in row:
                if "Final: WAS 24, NYG 21" not in row or row.count('res-loss">LOSS') != 4 or 'res-win">WIN' not in row:
                    raise SystemExit(f"{label} did not grade WAS @ NYG at the DraftKings line")
            elif "Final:" in row or "res-win" in row or "res-loss" in row:
                raise SystemExit(f"{label} graded a Week 10 game that is not final")
            cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', row, re.S)
            if not cell or "&mdash;" in cell.group(1) or "<b>" not in cell.group(1):
                raise SystemExit(f"{label} is missing Vector's side on a game")
        for name, picks in top5s.items():
            expect_ranked(doc, name, picks, label)
        hit = public_name_violation(doc)
        if hit:
            raise SystemExit(f"{label} names a source that stays off the site: {hit}")
    for needle in (
        'id="week-9-results"', "11-11 with 3 pending", "BUF@MIN (Monday night) is Pending",
        "4-NrBHuRlUE", "q2OazIWZ5vE", "1cY3MSjjkzE", "fvn8h67Mze0", "8cZ7qpdWyvU",
        "Week 10 Westgate SuperContest Top 5 Leaders",
        "NEOPOLITAN-1 30-14-1",
        "Leaders agree (2+ of 5)",
        "Entertainment only, not betting advice",
        "Week 10 Saturday Update: WAS Covered TNF, MIN Moves Up | Vector Picks",
        "Official Westgate standings after Week 9",
        "Sunday Nov 8, 2026 unofficial snapshot",
        "LAMBDA LAMBDA LAMBDA-1 32-12-1",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing {needle}")
    if (
        shorts.find("8cZ7qpdWyvU") > shorts.find("fvn8h67Mze0")
        or shorts.find("fvn8h67Mze0") > shorts.find("1cY3MSjjkzE")
        or shorts.find("1cY3MSjjkzE") > shorts.find("4-NrBHuRlUE")
        or shorts.find("4-NrBHuRlUE") > shorts.find("q2OazIWZ5vE")
    ):
        raise SystemExit("Week 10 leaders Short is not ahead of the Saturday, Thursday, and Week 9 Shorts")
    week = json.load(open(os.path.join(DATA, "weeks", "2026-w10.json")))
    short_rows = json.load(open(os.path.join(DATA, "shorts.json")))["shorts"]
    listed = next(s for s in short_rows if s.get("youtube_url") == week["short"]["youtube_url"])
    if "1cY3MSjjkzE" not in listed["youtube_url"]:
        raise SystemExit("Week 10 card Short does not match shorts.json")
    if listed["title"] != week["short"]["title"]:
        raise SystemExit("Week 10 Short title does not match the card")
    saturday_short = next(s for s in short_rows if "fvn8h67Mze0" in (s.get("youtube_url") or ""))
    if saturday_short.get("title") != "Week 10 Saturday Update: WAS Covered TNF, MIN Moves Up | Vector Picks":
        raise SystemExit("Week 10 Saturday Short title does not match")
    if saturday_short.get("date") < listed.get("date"):
        raise SystemExit("Week 10 Saturday Short is not dated after the Thursday Short")
    leaders_short = next(s for s in short_rows if "8cZ7qpdWyvU" in (s.get("youtube_url") or ""))
    if leaders_short.get("title") != "Week 10 Westgate SuperContest Top 5 Leaders | Panthers & Steelers 3 of 5":
        raise SystemExit("Week 10 leaders Short title does not match")
    if leaders_short.get("date") < saturday_short.get("date"):
        raise SystemExit("Week 10 leaders Short is not dated after the Saturday Short")
    if week["saturday_update"].get("leaders_video_url") != leaders_short.get("youtube_url"):
        raise SystemExit("Week 10 card is missing the leaders Short link")
    if "NEOPOLITAN-1 30-14-1" not in (leaders_short.get("note") or ""):
        raise SystemExit("Week 10 leaders Short note is missing the supplied records")
    if "Entertainment only, not betting advice" not in (leaders_short.get("note") or ""):
        raise SystemExit("Week 10 leaders Short note is missing the entertainment line")
    thu_game = next(g for g in week["games"] if g["game"] == "WAS@NYG")
    if thu_game["pick"] != "WAS +2.5" or thu_game["our"] != "WAS +0.3" or thu_game["tier"] != "Lean" or thu_game["gap"] != 2.2:
        raise SystemExit("Thursday WAS row was rewritten")
    thu_min = next(g for g in week["games"] if g["game"] == "MIN@GB")
    thu_hou = next(g for g in week["games"] if g["game"] == "HOU@CLE")
    if thu_min["tier"] != "Lean" or thu_min["our"] != "MIN -0.5" or thu_min["pick"] != "MIN +3.5":
        raise SystemExit("Thursday MIN row was rewritten")
    if thu_hou["tier"] != "Lean" or thu_hou["our"] != "HOU -6.6" or thu_hou["pick"] != "HOU -4.5":
        raise SystemExit("Thursday HOU row was rewritten")
    blob = home + card + ai + record + live + shorts + archive
    if "cXnzFQPN7mE" in blob:
        raise SystemExit("private video id was published")
    method = open(os.path.join(OUT, "methodology.html"), encoding="utf-8").read()
    if "about 2 points" not in method or "0.35" not in method:
        raise SystemExit("methodology dropped the public v3 note")
    print("OK week 10: Saturday update separate, TNF WAS +2.5 win, Thursday card unchanged, DraftKings lines unchanged")

def validate_week12():
    """Week 12 card is current and pending. Week 11 stays the graded Thursday archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w11_card = open(os.path.join(OUT, "card-2026-w11.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    w10_ai = open(os.path.join(OUT, "ai-picks-2026-w10.html"), encoding="utf-8").read()
    archive_card = open(os.path.join(OUT, "card-2026-w09.html"), encoding="utf-8").read()
    w10_card = open(os.path.join(OUT, "card-2026-w10.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    leaders_w10 = (
        "Official Westgate Week 10 standings: "
        "SuperContest LAMBDA LAMBDA LAMBDA-1 36-13-1 (Wk10 4-1); AMICI2-1 33-16-1 (Wk10 5-0). "
        "SuperContest Gold THREAD CLOD FOOL-1 33-17-0 (Wk10 3-2); BIG LIB-1 32-17-1 (Wk10 5-0). "
        "The crowd top 5 went 3-2 in the SuperContest and 2-3 in Gold. "
        "These standings are not Vector picks."
    )
    leaders_w11 = (
        "Official Westgate standings thru Week 11: "
        "SuperContest LAMBDA LAMBDA LAMBDA-1 39-15-1 (Wk11 3-2). "
        "Official Westgate Week 10 standings: "
        "SuperContest Gold THREAD CLOD FOOL-1 33-17-0 (Wk10 3-2); BIG LIB-1 32-17-1 (Wk10 5-0). "
        "The crowd top 5 went 3-2 in the SuperContest and 2-3 in Gold. "
        "These standings are not Vector picks."
    )
    for needle in (
        "Week 12",
        stamp_pt(today_pt()),
        'id="highlight"',
        "Saturday Best Bet",
        "SEA @ SF",
        "SEA +3",
        "Sun Nov 29, 1:25 PM PT",
        "Westgate SEA +3 (SF \u22123)",
        "Our Spread SEA \u22123.8",
        "Gap 6.8",
        "Best Bet",
        "Saturday update (Nov 28, 2026)",
        'id="week-12-saturday"',
        "GB @ LAR: LAR \u22122.5 WIN",
        "GB 13, LAR 26",
        "CHI 39, DET 35",
        "PHI 39, DAL 38",
        "KC 10, BUF 13",
        "DEN 5, PIT 27",
        "CHI \u22122.5 at DET (10:00 AM PT, Card, coin flip)",
        "Wednesday card: no Best Bets",
        "The Wednesday card had no Best Bets. Saturday update: SEA +3 at SF is the Best Bet (see Saturday update below).",
        "Saturday update posted Nov 28.",
        "Leans: LAR \u22122.5, ATL +7, IND +7.",
        "Model side only, not a recommendation: PHI +8.5 at DAL, MIA +3.5 vs NYJ.",
        "5 of 16 graded. 11 games pending.",
        "Week 12 so far 3-2 (Leans 1-0; Best Bets 0-0; Card 2-2).",
        "not a fresh fully reconciled rerun",
        "Tiers are confidence labels, not proven probabilities.",
        "Wednesday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        "Week 11 final 6-7 (Best Bets 1-0, Leans 1-1, Card 4-6).",
        "CIN 20, WAS 22",
        "IND 3, HOU 26",
        "Graded rows stay the Thursday card.",
        'id="week-11-recap"',
        leaders_w11,
        'id="rankings"',
        "Vector power rankings entering Week 12",
        "Injury adjustments are built player by player for all 32 teams but remain provisional until midweek practice reports",
        "13-10-0",
        "18-25-0",
        "13-15-1",
        "45-51-1",
        "+3u",
        "-7u",
        "-2u",
        "-6u",
        "0 pending",
        "2 pending",
        "9 pending",
        "11 pending",
        "Tracked weeks",
        "vrJB_xGHe2o",
        'data-yt="vrJB_xGHe2o"',
        "Week 12 Westgate SuperContest Top 5 Leaders",
        "Seahawks &amp; Patriots on 3 of 5",
        "Also this week",
        "TEAM SNOOZE-1 36-19",
        "NEOPOLITAN-1 36-18-1",
        "RIGGED NFL-1 37-17-1",
        "SEA +3 and NE +1.5 (3 of 5 each)",
        "Fourth place is a 2-way tie at 36-19",
        "0NC66TPywiY",
        "Week 12 Saturday Update: Purdy Out, SEA +3 Now a Best Bet | Vector Picks #Shorts",
        "VMwVPQtbbeo",
        "Week 12 NFL AI Picks: LAR -2.5 Tonight (GB @ LAR) | Week 11 Recap",
        "Entertainment only, not betting advice",
        "Entertainment and opinion only. Not betting advice.",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    if "16 games pending. Not graded." in home or "1 of 16 graded. 15 games pending." in home or "17-25-0" in home or "42-49-1" in home or "11-13-1" in home or "43-49-1" in home or "-8u" in home or "16 pending" in home or "15 pending" in home or "13 pending" in home or "12 pending" in home:
        raise SystemExit("home still shows the pre-Saturday Week 12 record")
    if "Wednesday Nov 25, 5:00 PM PT" in home or "Thursday Nov 26, 5:20 PM PT" in home:
        raise SystemExit("home still highlights an early-week game")
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">13-10-0</div><div class=\"rec-sub\">+3u &middot; 0 pending</div>",
        ">18-25-0</div><div class=\"rec-sub\">-7u &middot; 2 pending</div>",
        ">13-15-1</div><div class=\"rec-sub\">-2u &middot; 9 pending</div>",
        ">45-51-1</div><div class=\"rec-sub\">-6u &middot; 11 pending</div>",
    ):
        if needle not in box:
            raise SystemExit(f"home record box is missing {needle}")
    highlight = home.split('id="highlight"', 1)[1].split("</div>", 1)[0]
    if "SEA @ SF" not in highlight or "SEA +3" not in highlight or "Best Bet" not in highlight or "GB @ LAR" in highlight or "PHI" in highlight or "MIA" in highlight or "KC @ BUF" in highlight:
        raise SystemExit("home highlight is not SEA +3 at SF")
    if 'data-yt="vrJB_xGHe2o"' not in home or 'data-yt="0NC66TPywiY"' in home or 'data-yt="VMwVPQtbbeo"' in home or 'data-yt="aXnadwU-Z7U"' in home or 'data-yt="Qd7DWqq_jy8"' in home or 'data-yt="LqjTjbZOWb4"' in home:
        raise SystemExit("home latest Short is not the Week 12 leaders Short")
    if "13 games pending. Not graded." in home or "1 of 13 graded. 12 games pending." in home or "7-7-1" in home or "36-42-1" in home or "10 pending" in home or "12-10-0" in home:
        raise SystemExit("home still shows a pending or pre-grade Week 11 record")
    week_card = home.split('class="panel week-card"', 1)[1].split("</section>", 1)[0]
    if '<ul class="picks big">' in week_card:
        raise SystemExit("Wednesday home card published a Best Bet list")
    leans = home.split("Leans:", 1)[1].split("</p>", 1)[0]
    if "LAR" not in leans or "ATL +7" not in leans or "IND +7" not in leans or "PHI" in leans or "MIA" in leans:
        raise SystemExit("home Leans are not LAR, ATL, and IND")
    if "/shorts/" in week_card or "youtube.com/shorts" in week_card:
        raise SystemExit("home card rendered a Short")
    if "PHI" in highlight or "MIA" in highlight:
        raise SystemExit("home highlight includes a model-only side")
    sat = home.split('id="week-12-saturday"', 1)[1].split("</section>", 1)[0]
    sat_bets = sat.split("<h3>Best Bets</h3>", 1)[1].split("</ul>", 1)[0]
    sat_leans = sat.split("<h3>Leans</h3>", 1)[1].split("</ul>", 1)[0]
    if sat_bets.count("<li>") != 1 or "SEA +3" not in sat_bets or "PHI" in sat_bets or "MIA" in sat_bets:
        raise SystemExit("Saturday Best Bet is not SEA +3 alone")
    if "ATL +7" not in sat_leans or "IND +7" not in sat_leans or "NE +1.5" not in sat_leans or "PHI" in sat_leans or "MIA" in sat_leans:
        raise SystemExit("Saturday Leans are not ATL, IND, and NE")
    if sat.count('<tr class="') != 11:
        raise SystemExit("Saturday table is not 11 rows")
    recap = home.split('id="week-11-recap"', 1)[1].split("</section>", 1)[0]
    for stale in (
        "TB +7 at DET (QB status pending)",
        "Vector numbers are provisional: injury layer still being reconciled",
        "QB status pending",
    ):
        if stale in recap:
            raise SystemExit(f"Week 11 recap still reads as pending ({stale})")
    for stale in (
        "1 of 14 graded",
        "11-9-0",
        "Week 11 card pending",
        "Week 12 card pending",
        "No Week 12 picks, edges, or line comparisons",
        "No Week 11 picks, edges, or line comparisons",
        "Week 11 power rankings are posted. The Week 11 card is not.",
        "Week 12 power rankings are posted. The Week 12 card is not.",
        "Vector power rankings entering Week 11",
        "Vector power rankings entering Week 10",
        "Injury adjustments are provisional this week",
        "No Week 10 picks, edges, or line comparisons",
        "the Week 10 Vector card publishes after the official contest lines are out",
        "upcoming",
    ):
        if stale in home.lower() if stale == "upcoming" else stale in home:
            raise SystemExit(f"home still has a stale marker ({stale})")
    ranking = home.split('id="rankings"', 1)[-1].split("</section>", 1)[0]
    if ranking.count('<td class="rank">') != 32:
        raise SystemExit("home rankings are not 1 through 32")
    for needle in (
        "<b>BUF</b></td><td>5.2</td><td>2</td><td class=\"pos\">+1</td>",
        "<b>KC</b></td><td>5.0</td><td>4</td><td class=\"pos\">+2</td>",
        "<b>SEA</b></td><td>4.3</td><td>10</td><td class=\"pos\">+6</td>",
        "<b>JAX</b></td><td>4.2</td><td>1</td><td class=\"neg\">\u22124</td>",
        "<b>LAR</b></td><td>3.2</td><td>5</td><td class=\"neg\">\u22125</td>",
        "<b>ARI</b></td><td>\u22129.8</td><td>32</td><td>0</td>",
    ):
        if needle not in ranking:
            raise SystemExit(f"rankings row missing {needle}")
    current_card = card
    card = w11_card
    for needle in (
        "Thursday Nov 19, 2026 card",
        "Thu Nov 19, 2026 ~8:45 AM PT",
        'id="tnf"',
        "IND +12.5",
        "HOU \u221212.5",
        "Our Spread IND +11.0",
        "Gap 1.5",
        "Thu Nov 19, 5:15 PM PT",
        "returning players not fully credited",
        "WAS +6.5 vs CIN (Mon)",
        "NO +11.5 at CHI",
        "TB +7 at DET (QB status pending)",
        "Not a recommendation",
        "Model side only, not a recommendation: MIA +16.5 at BUF, PHI +4.5 vs PIT.",
        "Tiers are confidence labels, not proven probabilities.",
        "not a fresh full rerun",
        "Thursday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        "Lines: Westgate SuperContest Week 11 contest card (posted Wed Nov 18, 2026)",
        "Week 10 final 7-7 (Best Bets 1-1, Leans 3-4, Card 3-2).",
        "LAC 23, BAL 20 (LAC +4.5 won)",
        "Graded rows stay the Thursday card.",
        leaders_w10,
        'id="week-10-recap"',
        "Byes: ATL, CLE, GB, LAR, NE, SEA",
        "https://www.youtube.com/shorts/LqjTjbZOWb4",
        "Week 11 NFL AI Picks: IND +12.5 TNF, WAS +6.5 Best Bet | Week 10 Recap",
        "https://www.youtube.com/shorts/aXnadwU-Z7U",
        "Week 11 Westgate SuperContest Top 5 Leaders",
        "MATTLEGEND27-1 34-16",
        "RIGGED NFL-1 33-16-1",
        "RJ551155-3 33-17",
        "TB +7 (4 of 5)",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
        "https://www.youtube.com/shorts/Qd7DWqq_jy8",
        "Week 11 Saturday Update: IND +12.5 Lost TNF, TB +7 Now a Best Bet | Vector Picks",
        "Week 11 Saturday update (Nov 21, 2026)",
        'id="week-11-saturday"',
        "HOU 26, IND 3",
        "BAL +2.5",
        "Friday model build plus Saturday injury-status adjustments",
        "Week 11 final 6-7 (Best Bets 1-0, Leans 1-1, Card 4-6).",
        "CIN 20, WAS 22",
        "Applied, Saturday tiers would read Best Bets 1-1, Leans 1-0, Card 5-5 (full card 7-6).",
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    if "GB @ LAR" in card or "CHI @ DET" in card or "KC @ BUF" in card:
        raise SystemExit("Week 12 slate leaked onto the card")
    if "Qd7DWqq_jy8" not in card or "LqjTjbZOWb4" not in card or "aXnadwU-Z7U" not in card:
        raise SystemExit("Week 11 card is missing the Saturday, Thursday, or leaders Short")
    hero = card.split("<h1>", 1)[1].split('id="tnf"', 1)[0]
    if hero.count("Qd7DWqq_jy8") < 1 or "aXnadwU-Z7U" in hero:
        raise SystemExit("Week 11 card Latest Short is not the Saturday Short")
    sat_block = card.split('id="week-11-saturday"', 1)[1].split("Full card: Market vs Our Spread", 1)[0]
    if "aXnadwU-Z7U" not in sat_block or "MATTLEGEND27-1 34-16" not in sat_block or "Contest-leader rows are not Vector picks" not in sat_block or "TB +7 (4 of 5)" not in sat_block:
        raise SystemExit("Week 11 card is missing the SuperContest leaders section")
    card_bb = card.split('<ul class="picks big">', 1)[1].split("</ul>", 1)[0]
    if card_bb.count("<li>") != 1 or "WAS +6.5" not in card_bb or "MIA" in card_bb or "PHI" in card_bb:
        raise SystemExit("card Best Bets are not WAS +6.5 alone")
    card_leans = card.split('tier-lean">Lean</span> Leans</h2><ul class="picks">', 1)[1].split("</ul>", 1)[0]
    if "NO +11.5" not in card_leans or "TB +7" not in card_leans or "MIA" in card_leans or "PHI" in card_leans:
        raise SystemExit("card Leans picked up a model-only side or dropped a Lean")
    table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if table.count("PENDING") != 0 or table.count('res-win">WIN') != 6 or table.count('res-loss">LOSS') != 7:
        raise SystemExit("Week 11 card table is not 6 wins and 7 losses")
    for game, side, line, our, tier, result, score in (
        ("IND @ HOU", "IND +12.5", "HOU \u221212.5", "HOU \u221211.0", "Card", "LOSS", "IND 3, HOU 26"),
        ("BAL @ CAR", "CAR \u22122.5", "CAR \u22122.5", "CAR \u22122.3", "Card", "LOSS", "BAL 33, CAR 35"),
        ("TB @ DET", "TB +7", "DET \u22127", "DET \u22124.0", "Lean", "LOSS", "TB 21, DET 31"),
        ("JAX @ NYG", "JAX \u22126", "JAX \u22126", "JAX \u22126.7", "Card", "LOSS", "JAX 18, NYG 23"),
        ("NO @ CHI", "NO +11.5", "CHI \u221211.5", "CHI \u22127.4", "Lean", "WIN", "NO 13, CHI 21"),
        ("ARI @ KC", "ARI +16", "KC \u221216", "KC \u221215.2", "Card", "LOSS", "ARI 7, KC 34"),
        ("TEN @ DAL", "DAL \u22128", "DAL \u22128", "DAL \u22129.2", "Card", "WIN", "TEN 30, DAL 51"),
        ("MIA @ BUF", "MIA +16.5", "BUF \u221216.5", "BUF \u221214.6", "Card", "LOSS", "MIA 9, BUF 26"),
        ("NYJ @ LAC", "NYJ +3.5", "LAC \u22123.5", "LAC \u22123.0", "Card", "WIN", "NYJ 27, LAC 24"),
        ("LV @ DEN", "LV +10", "DEN \u221210", "DEN \u22127.9", "Card", "LOSS", "LV 24, DEN 38"),
        ("PIT @ PHI", "PHI +4.5", "PIT \u22124.5", "PIT \u22123.8", "Card", "WIN", "PIT 16, PHI 19"),
        ("MIN @ SF", "SF \u22123", "SF \u22123", "SF \u22124.5", "Card", "WIN", "MIN 10, SF 35"),
        ("CIN @ WAS", "WAS +6.5", "CIN \u22126.5", "CIN \u22121.7", "Best Bet", "WIN", "CIN 20, WAS 22"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if game not in table or side not in row or line not in row or our not in row or tier not in row or result not in row or score not in row:
            raise SystemExit(f"Week 11 card row {game} is missing its Westgate line, side, or result")
    ind_row = table.split("IND @ HOU", 1)[-1].split("</tr>", 1)[0]
    if "IND 3, HOU 26" not in ind_row or "PENDING" in ind_row or "LOSS" not in ind_row:
        raise SystemExit("TNF row is not graded IND 3, HOU 26")
    sat_table = card.split('id="week-11-saturday"', 1)[1].split("Full card: Market vs Our Spread", 1)[0]
    if "BAL +2.5" not in sat_table or "CAR \u22122.5" not in sat_table or "2.45" not in sat_table:
        raise SystemExit("Saturday card dropped the BAL flip or the 2.45 gap")
    for model_game in ("MIA@BUF", "PIT@PHI"):
        row = sat_table.split(model_game, 1)[-1].split("</tr>", 1)[0]
        if "changed" in row or "Model side only, not a recommendation" not in row:
            raise SystemExit(f"Saturday {model_game} is highlighted or missing the model-only note")
    for model_game in ("MIA @ BUF", "PIT @ PHI"):
        row = table.split(model_game, 1)[-1].split("</tr>", 1)[0]
        if "Model side only, not a recommendation" not in row:
            raise SystemExit(f"{model_game} is missing the model-side note")
    card = current_card
    for needle in (
        "Wed 2026-11-25 ~7:15 AM PT",
        "https://www.youtube.com/shorts/VMwVPQtbbeo",
        "https://www.youtube.com/shorts/0NC66TPywiY",
        "Saturday update (Nov 28, 2026)",
        'id="week-12-saturday"',
        'id="highlight"',
        "Saturday Best Bet",
        "SEA +3",
        "Sun Nov 29, 1:25 PM PT",
        "Westgate SEA +3 (SF \u22123)",
        "Our Spread SEA \u22123.8",
        "Thanksgiving night",
        "KC +2.5",
        "Wednesday night",
        "GB @ LAR",
        "LAR \u22122.5",
        "LAR \u22125.6",
        "GB 13, LAR 26",
        "CHI 39, DET 35",
        "PHI 39, DAL 38",
        "KC 10, BUF 13",
        "DEN 5, PIT 27",
        "Wednesday card: no Best Bets",
        "The Wednesday card had no Best Bets. Saturday update: SEA +3 at SF is the Best Bet (see Saturday update below).",
        "Saturday update posted Nov 28.",
        "LAR \u22122.5",
        "ATL +7",
        "IND +7",
        "Model side only, not a recommendation: PHI +8.5 at DAL, MIA +3.5 vs NYJ.",
        "not a fresh fully reconciled rerun",
        "Tiers are confidence labels, not proven probabilities.",
        "Wednesday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        "Week 11 final 6-7 (Best Bets 1-0, Leans 1-1, Card 4-6).",
        "CIN 20, WAS 22",
        leaders_w11,
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    card_highlight = card.split('id="highlight"', 1)[1].split("</div>", 1)[0]
    if "SEA @ SF" not in card_highlight or "SEA +3" not in card_highlight or "Best Bet" not in card_highlight or "GB @ LAR" in card_highlight or "PHI" in card_highlight or "MIA" in card_highlight:
        raise SystemExit("card highlight is not SEA +3 at SF")
    if "Week 12 card pending" in card or "No Week 12 picks, edges, or line comparisons" in card:
        raise SystemExit("weekly card still says Week 12 is pending")
    hero = card.split('id="highlight"', 1)[0]
    if "https://www.youtube.com/shorts/VMwVPQtbbeo" not in hero or "https://www.youtube.com/shorts/0NC66TPywiY" not in hero or 'data-yt="0NC66TPywiY"' not in hero:
        raise SystemExit("Week 12 card is missing the Saturday or Wednesday Short")
    if "vrJB_xGHe2o" in hero:
        raise SystemExit("Week 12 card Latest Short is not the Saturday Short")
    card_leans = card.split('tier-lean">Lean</span> Leans</h2><ul class="picks">', 1)[1].split("</ul>", 1)[0]
    if card_leans.count("<li>") != 3 or "PHI" in card_leans or "MIA" in card_leans or "LAR" not in card_leans:
        raise SystemExit("card Leans are not LAR, ATL, and IND")
    if "<h2>Wednesday card: no Best Bets</h2>" not in card:
        raise SystemExit("card does not label the empty Wednesday Best Bets")
    if "No Best Bets this week so far. Updates Saturday." in card or "No Best Bets this week so far. Updates Saturday." in home:
        raise SystemExit("stale No Best Bets wording is still on the home page or card")
    table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if table.count("PENDING") != 11 or table.count('res-win">WIN') != 3 or table.count('res-loss">LOSS') != 2:
        raise SystemExit("Week 12 card table is not 3 wins, 2 losses, and 11 pending rows")
    for game, side, line, our, tier in (
        ("GB @ LAR", "LAR \u22122.5", "LAR \u22122.5", "LAR \u22125.6", "Lean"),
        ("CHI @ DET", "CHI \u22122.5", "CHI \u22122.5", "CHI \u22122.5", "Card"),
        ("PHI @ DAL", "PHI +8.5", "DAL \u22128.5", "DAL \u22127.1", "Card"),
        ("KC @ BUF", "KC +2.5", "BUF \u22122.5", "BUF \u22122.2", "Card"),
        ("DEN @ PIT", "DEN \u22122.5", "DEN \u22122.5", "DEN \u22123.3", "Card"),
        ("ATL @ MIN", "ATL +7", "MIN \u22127", "MIN \u22122.7", "Lean"),
        ("BAL @ HOU", "HOU \u22126.5", "HOU \u22126.5", "HOU \u22126.8", "Card"),
        ("NO @ CIN", "NO +10", "CIN \u221210", "CIN \u22129.2", "Card"),
        ("NYG @ IND", "IND +7", "NYG \u22127", "NYG \u22121.3", "Lean"),
        ("TEN @ JAX", "TEN +14.5", "JAX \u221214.5", "JAX \u221213.9", "Card"),
        ("NYJ @ MIA", "MIA +3.5", "NYJ \u22123.5", "NYJ \u22122.9", "Card"),
        ("NE @ LAC", "NE +1.5", "LAC \u22121.5", "LAC \u22120.5", "Card"),
        ("WAS @ ARI", "ARI +7.5", "WAS \u22127.5", "WAS \u22125.1", "Card"),
        ("SEA @ SF", "SEA +3", "SF \u22123", "SF \u22121.6", "Card"),
        ("LV @ CLE", "LV +4.5", "CLE \u22124.5", "CLE \u22123.9", "Card"),
        ("CAR @ TB", "TB \u22123", "TB \u22123", "TB \u22123.5", "Card"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        graded = {
            "GB @ LAR": ("WIN", "GB 13, LAR 26"),
            "CHI @ DET": ("WIN", "CHI 39, DET 35"),
            "PHI @ DAL": ("WIN", "PHI 39, DAL 38"),
            "KC @ BUF": ("LOSS", "KC 10, BUF 13"),
            "DEN @ PIT": ("LOSS", "DEN 5, PIT 27"),
        }
        result, score = graded.get(game, ("PENDING", ""))
        if game not in table or side not in row or line not in row or our not in row or tier not in row or result not in row:
            raise SystemExit(f"Week 12 card row {game} is missing its line, side, or {result} result")
        if score and (score not in row or "PENDING" in row):
            raise SystemExit(f"{game} is not graded {result}, {score}")
        if game == "GB @ LAR" and "Wednesday night (5:00 PM PT, Netflix)" not in row:
            raise SystemExit("GB @ LAR why note was rewritten")
        if game != "GB @ LAR" and game in graded and "Best Bet" in row:
            raise SystemExit(f"{game} Wednesday tier was rewritten to Best Bet")
    for model_game in ("PHI @ DAL", "NYJ @ MIA"):
        row = table.split(model_game, 1)[-1].split("</tr>", 1)[0]
        if "Model side only, not a recommendation" not in row or "Best Bet" in row:
            raise SystemExit(f"{model_game} is missing the model-side note")
    sat_block = card.split('id="week-12-saturday"', 1)[1].split("Full card: Market vs Our Spread", 1)[0]
    if "The Wednesday card is preserved unchanged." not in sat_block or "SEA +3 at SF" not in sat_block:
        raise SystemExit("Saturday section is missing the preserved-card line or the Best Bet")
    if "vrJB_xGHe2o" not in sat_block or "TEAM SNOOZE-1 36-19" not in sat_block or "Contest-leader rows are not Vector picks" not in sat_block or "SEA +3 and NE +1.5 (3 of 5 each)" not in sat_block:
        raise SystemExit("Week 12 card is missing the SuperContest leaders section")
    if sat_block.count('<tr class="') != 11:
        raise SystemExit("Saturday table is not 11 rows")
    for needle in (
        "Sun 11/29 10:00 AM PT",
        "Sun 11/29 1:25 PM PT",
        "Mon 11/30 5:15 PM PT",
        "NYJ \u22123.5",
        "CLE \u22124.5",
        "CAR +3",
        "MIA +3.5",
        "LV +4.5",
        "TB \u22123",
        "SEA \u22123.8",
        "6.8",
        "NE +1.5",
        "Brock Purdy is out",
        "Not a fresh full rerun.",
        "Tiers are confidence labels, not proven probabilities.",
    ):
        if needle not in sat_block:
            raise SystemExit(f"Saturday section is missing {needle}")
    sat_bets = sat_block.split("<h3>Best Bets</h3>", 1)[1].split("</ul>", 1)[0]
    sat_leans = sat_block.split("<h3>Leans</h3>", 1)[1].split("</ul>", 1)[0]
    if "SEA +3" not in sat_bets or "PHI" in sat_bets or "MIA" in sat_bets:
        raise SystemExit("Saturday Best Bets include a model-only side or dropped SEA")
    if "PHI" in sat_leans or "MIA" in sat_leans or "ATL +7" not in sat_leans or "IND +7" not in sat_leans or "NE +1.5" not in sat_leans:
        raise SystemExit("Saturday Leans include a model-only side or dropped a Lean")
    if "Week 10 final 7-7" not in w10_card or "WAS +0.3" not in w10_card or "PENDING" in w10_card.split("Full card: Market vs Our Spread", 1)[-1]:
        raise SystemExit("Week 10 archive card is not the graded Thursday card")
    w10_table = w10_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if w10_table.count('res-win">WIN') != 7 or w10_table.count('res-loss">LOSS') != 7:
        raise SystemExit("Week 10 archive table is not 7 wins and 7 losses")
    thu = w10_table.split("WAS @ NYG", 1)[-1].split("</tr>", 1)[0]
    if "WAS +2.5" not in thu or "WIN" not in thu or "WAS +0.3" not in thu or "Lean" not in thu:
        raise SystemExit("Thursday WAS row was rewritten")
    for needle in (
        "Week 10 Saturday update (Nov 14, 2026)",
        "1cY3MSjjkzE",
        "fvn8h67Mze0",
        "8cZ7qpdWyvU",
        "Official Westgate standings after Week 9",
        "Lines: Westgate SuperContest Week 10",
        "NYG \u22122.5",
    ):
        if needle not in w10_card:
            raise SystemExit(f"Week 10 archive card is missing {needle}")
    if "Week 11" in w10_card or "IND +12.5" in w10_card or "WAS +6.5" in w10_card or "aXnadwU-Z7U" in w10_card:
        raise SystemExit("Week 10 archive card picked up the Week 11 card")
    for needle in ("Thu card line", "BAL +10", "BUF 23, MIN 6", "No side"):
        if needle not in archive_card:
            raise SystemExit(f"Week 9 archive card is missing {needle}")
    if "Week 11" in archive_card or "WAS +2.5" in archive_card or "1cY3MSjjkzE" in archive_card or "aXnadwU-Z7U" in archive_card:
        raise SystemExit("Week 9 archive card picked up a later card")
    for needle in (
        "Week 10 final 7-7 (Best Bets 1-1, Leans 3-4, Card 3-2).",
        "Week 9 final 3-10",
        "12-10-0",
        "16-24-0",
        "7-7-1",
        "7-8-1",
        "36-42-1",
        "36-43-1",
        "+2u",
        "-8u",
        "-6u",
        "-7u",
        "Tracked weeks",
        "Gaps, not a complete season",
        "Those 13 grade 9-4",
        "The full card also counts Hold and Provisional",
        "IND +12.5",
        "IND 3, HOU 26",
        "WAS +6.5",
        "CIN 20, WAS 22",
        "Week 11 final 6-7 (Best Bets 1-0, Leans 1-1, Card 4-6).",
        "13-10-0",
        "17-25-0",
        "11-13-1",
        "42-49-1",
        "+3u",
        "-2u",
        "The other 12 Week 11 rows stay pending",
        leaders_w11,
        "18-25-0",
        "43-49-1",
        "13-15-1",
        "45-51-1",
        "CHI 39, DET 35",
        "PHI 39, DAL 38",
        "KC 10, BUF 13",
        "DEN 5, PIT 27",
        "not a full-season total",
    ):
        if needle not in record:
            raise SystemExit(f"record is missing {needle}")
    if "13 Week 10 rows are pending" in record or "1 of 14 graded" in record:
        raise SystemExit("record still says Week 10 is pending")
    rec_box = record.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">13-10-0</div><div class=\"rec-sub\">+3u &middot; 0 pending</div>",
        ">18-25-0</div><div class=\"rec-sub\">-7u &middot; 2 pending</div>",
        ">13-15-1</div><div class=\"rec-sub\">-2u &middot; 9 pending</div>",
        ">45-51-1</div><div class=\"rec-sub\">-6u &middot; 11 pending</div>",
    ):
        if needle not in rec_box:
            raise SystemExit(f"record box is missing {needle}")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    if pending_tbl.count("PENDING") != 11 or "GB@LAR" in pending_tbl or "CHI@DET" in pending_tbl or "PHI@DAL" in pending_tbl or "KC@BUF" in pending_tbl or "DEN@PIT" in pending_tbl or "CAR@TB" not in pending_tbl or "WAS +6.5" in pending_tbl:
        raise SystemExit("record pending table is not the 11 remaining Week 12 rows")
    graded_tbl = record.split("<h2>Graded picks</h2>", 1)[-1].split("<h2>Pending</h2>", 1)[0]
    gb_graded = graded_tbl.split("GB@LAR", 1)[-1].split("</tr>", 1)[0]
    if "GB@LAR" not in graded_tbl or "WIN" not in gb_graded or "GB 13, LAR 26" not in gb_graded or "Lean" not in gb_graded or "LAR \u22122.5" not in gb_graded:
        raise SystemExit("record did not grade GB@LAR as a Lean win")
    for gid, word, score, tier in (
        ("CHI@DET", "WIN", "CHI 39, DET 35", "Card"),
        ("PHI@DAL", "WIN", "PHI 39, DAL 38", "Card"),
        ("KC@BUF", "LOSS", "KC 10, BUF 13", "Card"),
        ("DEN@PIT", "LOSS", "DEN 5, PIT 27", "Card"),
    ):
        graded_row = graded_tbl.split(gid, 1)[-1].split("</tr>", 1)[0]
        if gid not in graded_tbl or word not in graded_row or score not in graded_row or tier not in graded_row:
            raise SystemExit(f"record did not grade {gid} as {word}")
    ind_graded = graded_tbl.split("IND@HOU", 1)[-1].split("</tr>", 1)[0]
    if "IND@HOU" not in graded_tbl or "LOSS" not in ind_graded or "IND 3, HOU 26" not in ind_graded or "Card" not in ind_graded:
        raise SystemExit("record did not grade IND@HOU as a Card loss")
    was_graded = graded_tbl.split("CIN@WAS", 1)[-1].split("</tr>", 1)[0]
    if "CIN 20, WAS 22" not in was_graded or "WIN" not in was_graded or "Best Bet" not in was_graded:
        raise SystemExit("record did not grade WAS +6.5 as a Best Bet win")
    for needle in (
        "Live Board",
        "assets/live.js",
        "Our Spread is the Week 12",
        "Entertainment and opinion only",
    ):
        if needle not in live:
            raise SystemExit(f"live page is missing {needle}")
    if "Week 12 has no card in the repo" in live or "Week 12 card pending" in live or "Our Spread is the Week 11" in live:
        raise SystemExit("live board is still the unpublished Week 12 notice or the Week 11 card")
    spreads = json.load(open(os.path.join(OUT, "live-spreads.json"), encoding="utf-8"))
    if len(spreads.get("games") or []) != 16:
        raise SystemExit("live-spreads.json does not have 16 Week 12 games")
    lar = next(g for g in spreads["games"] if g["away_abbr"] == "GB" and g["home_abbr"] == "LAR")
    if lar.get("pick_label") != "LAR -2.5" or lar.get("tier") != "Lean":
        raise SystemExit("live board highlight is not LAR -2.5 Lean")
    sea = next(g for g in spreads["games"] if g["away_abbr"] == "SEA" and g["home_abbr"] == "SF")
    if sea.get("pick_label") != "SEA +3" or sea.get("tier") != "Card" or sea.get("our_label") != "SF -1.6":
        raise SystemExit("live board folded the Saturday SEA Best Bet into the Wednesday card")
    w11_ai = open(os.path.join(OUT, "ai-picks-2026-w11.html"), encoding="utf-8").read()
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    for slug in ("ai-picks-2026-w12.html", "ai-picks-2026-w11.html", "ai-picks-2026-w10.html", "ai-picks-2026-w09.html",
                 "ai-picks-2026-w08.html", "ai-picks-2026-w07.html", "ai-picks-2026-w05.html",
                 "ai-picks-2026-w04.html", "ai-picks-2026-w03.html"):
        if slug not in ai:
            raise SystemExit(f"AI Picks page missing archive link {slug}")
        if f"https://www.vectorpicks.com/{slug}" not in sitemap:
            raise SystemExit(f"sitemap is missing {slug}")
    if 'href="game.html"' not in ai:
        raise SystemExit("AI page dropped the Week 6 TNF writeup link")
    if "<title>AI Picks Week 12 2026 |" not in ai:
        raise SystemExit("AI page title is not the Week 12 board")
    if "All 16 games are pending." not in ai or "Westgate line" not in ai or "No Best Bets" not in ai:
        raise SystemExit("AI page is not the pending Week 12 Westgate board")
    if "Week 12 AI picks pending" in ai or "No sides were invented." in ai or "Week 12 card pending" in ai:
        raise SystemExit("AI page still says Week 12 picks are unpublished")
    if "1:16 PM PT" in ai or "All 13 games are pending." in ai or "DraftKings line" in ai or "Week 11 AI picks pending" in ai:
        raise SystemExit("current AI page is still the Week 11 board")
    if "Week 10 early look" in ai:
        raise SystemExit("current AI page kept a Week 10 board")
    def ordered_under(block, heading):
        ol = re.search(rf'<h3>{re.escape(heading)}</h3><ol class="picks">(.*?)</ol>', block, re.S)
        if not ol:
            return None
        items = []
        for raw in re.findall(r'<li[^>]*>(.*?)</li>', ol.group(1), re.S):
            text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', raw)).strip()
            items.append(text)
        return items
    def expect_ranked(doc, panel_name, picks, label):
        block = re.search(rf'<div class="panel[^"]*"><h2>{re.escape(panel_name)}</h2>.*?</div>', doc, re.S)
        if not block:
            raise SystemExit(f"{label} is missing the {panel_name} card")
        html_block = block.group(0)
        bets = re.search(r'<h3>Best Bets</h3><ul class="picks big">(.*?)</ul>', html_block, re.S)
        bet_items = re.findall(r'<li[^>]*>', bets.group(1) if bets else "")
        if panel_name != "Vector" and len(bet_items) != 3:
            raise SystemExit(f"{label} {panel_name} Best Bets has {len(bet_items)} items, expected 3")
        if panel_name == "Vector" and bet_items:
            raise SystemExit(f"{label} Vector Best Bets belong on the Westgate card, not this DraftKings board")
        heading = "Provisional top 5 (not Best Bets)" if panel_name == "Vector" else "Top 5"
        got = ordered_under(html_block, heading)
        if not got or len(got) != len(picks):
            raise SystemExit(f"{label} {panel_name} top 5 missing: {got}")
        for pick, text in zip(picks, got):
            shown = minus(pick)
            nxt = text[len(shown):len(shown) + 1]
            if not text.startswith(shown) or nxt.isdigit() or nxt == ".":
                raise SystemExit(f"{label} {panel_name} top 5 expected {shown}, got {text}")
    top5s = {
        "Claude": ["IND +12.5", "PIT -4.5", "NYJ +3", "CAR -2.5", "MIN +3"],
        "Gemini": ["MIA +16.5", "ARI +15.5", "IND +12.5", "NO +11.5", "CAR -2.5"],
        "Grok": ["DET -7", "BUF -16.5", "KC -15.5", "HOU -12.5", "PIT -4.5"],
        "ChatGPT": ["IND +12.5", "ARI +15.5", "CHI -11.5", "DEN -10", "MIN +3"],
        "Vector": ["WAS +6.5", "NO +11.5", "TB +7", "SF -3", "IND +12.5"],
    }
    w12_top5 = {
        "Claude": ["SF -3", "GB +2.5", "MIA +3.5", "BUF -2.5", "DAL -8.5"],
        "Gemini": ["SF -3", "JAX -14.5", "DET +2.5", "HOU -6.5", "TB -3"],
        "Grok": ["DAL -8.5", "HOU -6.5", "TEN +14.5", "DET +2.5", "SF -3"],
        "ChatGPT": ["NE +1.5", "ARI +7.5", "SF -3", "MIA +3.5", "DET +2.5"],
    }
    for name, picks in w12_top5.items():
        block = re.search(rf'<div class="panel"><h2>{name}</h2>.*?</div>', ai, re.S)
        if not block:
            raise SystemExit(f"Week 12 AI page is missing {name}")
        got = ordered_under(block.group(0), "Pick 5")
        if not got or len(got) != len(picks) or any(not text.startswith(minus(pick)) for pick, text in zip(picks, got)):
            raise SystemExit(f"Week 12 {name} Pick 5 is {got}")
    vec_block = re.search(r'<div class="panel vec-card"><h2>Vector</h2>.*?</div>', ai, re.S)
    if not vec_block or "No Best Bets" not in vec_block.group(0):
        raise SystemExit("Week 12 Vector card does not say No Best Bets")
    vec_p5 = ordered_under(vec_block.group(0), "Provisional top 5 (not Best Bets)")
    want_p5 = ("IND +7", "ATL +7", "LAR -2.5", "SEA +3", "NE +1.5")
    if not vec_p5 or len(vec_p5) != len(want_p5) or any(not text.startswith(minus(pick)) for pick, text in zip(want_p5, vec_p5)):
        raise SystemExit(f"Week 12 Vector top 5 is {vec_p5}")
    if any(text.startswith("PHI") or text.startswith("MIA") for text in vec_p5):
        raise SystemExit("Week 12 Vector top 5 includes a model-only side")
    for doc, label in ((w11_ai, "week 11 archive"),):
        if "Week 11" not in doc:
            raise SystemExit(f"{label} is not Week 11")
        if 'id="provisional-board"' not in doc or "PROVISIONAL" not in doc or "Not a Westgate card." not in doc:
            raise SystemExit(f"{label} is missing the provisional DraftKings banner")
        if "DraftKings line" not in doc or "PROVISIONAL BOARD" not in doc or "1:16 PM PT" not in doc:
            raise SystemExit(f"{label} is missing the DraftKings line label or the 1:16 PM PT fetch")
        if "Byes: ATL, CLE, GB, LAR, NE, SEA" not in doc or "Mexico City" not in doc:
            raise SystemExit(f"{label} is missing the Week 11 byes or the Mexico City site")
        if "All 13 games are pending." not in doc:
            raise SystemExit(f"{label} does not say all 13 games are pending")
        if "Leans (provisional)" not in doc or doc.count("Provisional top 5 (not Best Bets)") < 2:
            raise SystemExit(f"{label} is missing Vector's provisional leans or top 5 label")
        if "Wed Nov 18, 2026, 2:50 PM PT" not in doc or "Wed Nov 18, 2026, 2:31 PM PT" not in doc:
            raise SystemExit(f"{label} dropped a receipt timestamp")
        if "Wed Nov 18, 2026, 2:29 PM PT" not in doc or "Wed Nov 18, 2026, 2:30 PM PT" not in doc:
            raise SystemExit(f"{label} dropped a receipt timestamp")
        if "12.5 asks a lot." not in doc:
            raise SystemExit(f"{label} dropped Claude's IND +12.5 reason")
        if "undefined" in doc.lower():
            raise SystemExit(f"{label} printed an undefined score")
        grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', doc, re.S)
        if not grid or "DraftKings line" not in grid.group(0) or "Westgate line" in grid.group(0):
            raise SystemExit(f"{label} grid is not labeled DraftKings line")
        if 'data-l="Score"' in grid.group(0) or ">undefined<" in grid.group(0).lower():
            raise SystemExit(f"{label} grid has a score column")
        game_rows = re.findall(r'<tr><td class="game">.*?</tr>', grid.group(0), re.S)
        if len(game_rows) != 13:
            raise SystemExit(f"{label} has {len(game_rows)} games, expected 13")
        for row in game_rows:
            if "Final:" in row or "res-win" in row or "res-loss" in row:
                raise SystemExit(f"{label} graded a Week 11 game that is not final")
            cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', row, re.S)
            if not cell or "&mdash;" in cell.group(1) or "<b>" not in cell.group(1):
                raise SystemExit(f"{label} is missing Vector's side on a game")
        for name, picks in top5s.items():
            expect_ranked(doc, name, picks, label)
        hit = public_name_violation(doc)
        if hit:
            raise SystemExit(f"{label} names a source that stays off the site: {hit}")
        low = doc.lower()
        for bad in ("lineup field", "pff", "walterfootball", "kevin cole", "unexpected points", "dr. bob", "dr bob"):
            if bad in low:
                raise SystemExit(f"{label} names a source that stays off the site: {bad}")
    if w10_ai.count("Final:") != 14 or "Final: LAC 23, BAL 20" not in w10_ai or "Final: SF 46, DAL 40" not in w10_ai:
        raise SystemExit("Week 10 AI archive did not grade all 14 DraftKings games")
    if "PROVISIONAL" not in w10_ai or "DraftKings line" not in w10_ai or "Not a Westgate card." not in w10_ai:
        raise SystemExit("Week 10 AI archive dropped its DraftKings label")
    if "The other 13 games are pending" in w10_ai:
        raise SystemExit("Week 10 AI archive still says 13 games are pending")
    if "Week 11" in w10_ai and "ai-picks-2026-w11.html" not in w10_ai:
        raise SystemExit("Week 10 AI archive picked up the Week 11 board")
    for needle in (
        "vrJB_xGHe2o", "0NC66TPywiY", "VMwVPQtbbeo", "aXnadwU-Z7U", "Qd7DWqq_jy8", "LqjTjbZOWb4", "8cZ7qpdWyvU", "fvn8h67Mze0", "1cY3MSjjkzE", "4-NrBHuRlUE", "q2OazIWZ5vE",
        "Week 12 Westgate SuperContest Top 5 Leaders",
        "Seahawks &amp; Patriots on 3 of 5",
        "TEAM SNOOZE-1 36-19",
        "NEOPOLITAN-1 36-18-1",
        "RIGGED NFL-1 37-17-1",
        "SEA +3 and NE +1.5 (3 of 5 each)",
        "Fourth place is a 2-way tie at 36-19",
        "Week 12 Saturday Update: Purdy Out, SEA +3 Now a Best Bet | Vector Picks #Shorts",
        "Week 12 NFL AI Picks: LAR -2.5 Tonight (GB @ LAR) | Week 11 Recap",
        "Week 11 Westgate SuperContest Top 5 Leaders",
        "MATTLEGEND27-1 34-16",
        "RJ551155-3 33-17",
        "TB +7 (4 of 5)",
        "Contest-leader rows are not Vector picks",
        "Week 11 Saturday Update: IND +12.5 Lost TNF, TB +7 Now a Best Bet | Vector Picks",
        "Week 11 NFL AI Picks: IND +12.5 TNF, WAS +6.5 Best Bet | Week 10 Recap",
        "Week 10 Westgate SuperContest Top 5 Leaders",
        leaders_w11,
        "Sunday Nov 8, 2026 unofficial snapshot",
        'id="week-9-results"',
        "Entertainment and opinion only. Not betting advice.",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing {needle}")
    if (
        shorts.find("vrJB_xGHe2o") > shorts.find("0NC66TPywiY")
        or shorts.find("0NC66TPywiY") > shorts.find("VMwVPQtbbeo")
        or shorts.find("VMwVPQtbbeo") > shorts.find("aXnadwU-Z7U")
        or shorts.find("aXnadwU-Z7U") > shorts.find("Qd7DWqq_jy8")
        or shorts.find("Qd7DWqq_jy8") > shorts.find("LqjTjbZOWb4")
        or shorts.find("LqjTjbZOWb4") > shorts.find("8cZ7qpdWyvU")
        or shorts.find("8cZ7qpdWyvU") > shorts.find("fvn8h67Mze0")
        or shorts.find("fvn8h67Mze0") > shorts.find("1cY3MSjjkzE")
        or shorts.find("1cY3MSjjkzE") > shorts.find("4-NrBHuRlUE")
    ):
        raise SystemExit("Week 12 leaders Short is not ahead of the Saturday Short, the Wednesday Short, and the older archive")
    week = json.load(open(os.path.join(DATA, "weeks", "2026-w10.json")))
    thu_game = next(g for g in week["games"] if g["game"] == "WAS@NYG")
    if thu_game["pick"] != "WAS +2.5" or thu_game["our"] != "WAS +0.3" or thu_game["tier"] != "Lean" or thu_game["gap"] != 2.2:
        raise SystemExit("Thursday WAS row was rewritten")
    thu_min = next(g for g in week["games"] if g["game"] == "MIN@GB")
    thu_hou = next(g for g in week["games"] if g["game"] == "HOU@CLE")
    if thu_min["tier"] != "Lean" or thu_min["our"] != "MIN -0.5" or thu_min["pick"] != "MIN +3.5":
        raise SystemExit("Thursday MIN row was rewritten")
    if thu_hou["tier"] != "Lean" or thu_hou["our"] != "HOU -6.6" or thu_hou["pick"] != "HOU -4.5":
        raise SystemExit("Thursday HOU row was rewritten")
    sat_min = next(row for row in week["saturday_update"]["card"] if row[0] == "MIN@GB")
    sat_hou = next(row for row in week["saturday_update"]["card"] if row[0] == "HOU@CLE")
    if sat_min[5] != "Best Bet" or sat_hou[5] != "Card":
        raise SystemExit("Saturday MIN or HOU tier note was rewritten")
    week_path = os.path.join(DATA, "weeks", "2026-w11.json")
    if not os.path.exists(week_path):
        raise SystemExit("Week 11 Westgate card file is missing")
    week11 = json.load(open(week_path))
    short_url = "https://www.youtube.com/shorts/LqjTjbZOWb4"
    short_title = "Week 11 NFL AI Picks: IND +12.5 TNF, WAS +6.5 Best Bet | Week 10 Recap"
    if week11.get("video_url") != short_url or (week11.get("short") or {}).get("youtube_url") != short_url:
        raise SystemExit("Week 11 Thursday Short is not the verified public URL")
    if (week11.get("short") or {}).get("title") != short_title:
        raise SystemExit("Week 11 Thursday Short title does not match")
    listed_short = next(s for s in json.load(open(os.path.join(DATA, "shorts.json")))["shorts"] if "LqjTjbZOWb4" in (s.get("youtube_url") or ""))
    if listed_short.get("title") != short_title or listed_short.get("date") != "2026-11-19" or int(listed_short.get("week") or 0) != 11:
        raise SystemExit("shorts.json Week 11 Thursday Short does not match the card")
    shorts_data = json.load(open(os.path.join(DATA, "shorts.json")))
    latest_short = (shorts_data.get("shorts") or [None])[0] or {}
    leaders_title_w12 = "Week 12 Westgate SuperContest Top 5 Leaders | Seahawks & Patriots on 3 of 5 #Shorts"
    if "vrJB_xGHe2o" not in (latest_short.get("youtube_url") or "") or latest_short.get("date") != "2026-11-29" or int(latest_short.get("week") or 0) != 12:
        raise SystemExit("shorts.json latest Short is not the Week 12 leaders Short")
    if latest_short.get("title") != leaders_title_w12:
        raise SystemExit("Week 12 leaders Short title does not match")
    leaders_note = latest_short.get("note") or ""
    for needle in (
        "TEAM SNOOZE-1 36-19",
        "MATTLEGEND27-1 36-19",
        "NEOPOLITAN-1 36-18-1",
        "RIGGED NFL-1 37-17-1",
        "LAMBDA LAMBDA LAMBDA-1 39-15-1",
        "SEA +3 and NE +1.5 (3 of 5 each)",
        "NO +10 and GB +2.5 (2 of 5 each)",
        "Fourth place is a 2-way tie at 36-19",
        "LAR 26, GB 13",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
    ):
        if needle not in leaders_note:
            raise SystemExit(f"Week 12 leaders Short note is missing {needle}")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "splash", "bman"):
        if bad in leaders_note.lower():
            raise SystemExit(f"Week 12 leaders Short note names a source that stays off the site: {bad}")
    saturday_w12_short = next(s for s in shorts_data["shorts"] if "0NC66TPywiY" in (s.get("youtube_url") or ""))
    if saturday_w12_short.get("date") != "2026-11-28" or int(saturday_w12_short.get("week") or 0) != 12:
        raise SystemExit("Week 12 Saturday Short was moved")
    if saturday_w12_short.get("title") != "Week 12 Saturday Update: Purdy Out, SEA +3 Now a Best Bet | Vector Picks #Shorts":
        raise SystemExit("Week 12 Saturday Short title does not match")
    if shorts_data["shorts"][1].get("youtube_url") != saturday_w12_short.get("youtube_url"):
        raise SystemExit("Week 12 Saturday Short is not second")
    if latest_short.get("date") <= saturday_w12_short.get("date"):
        raise SystemExit("Week 12 leaders Short is not dated after the Saturday Short")
    wednesday_short = next(s for s in shorts_data["shorts"] if "VMwVPQtbbeo" in (s.get("youtube_url") or ""))
    if wednesday_short.get("date") != "2026-11-25" or wednesday_short.get("title") != "Week 12 NFL AI Picks: LAR -2.5 Tonight (GB @ LAR) | Week 11 Recap":
        raise SystemExit("Week 12 Wednesday Short was changed")
    if shorts_data["shorts"][2].get("youtube_url") != wednesday_short.get("youtube_url"):
        raise SystemExit("Week 12 Wednesday Short is not third")
    week12_card = json.load(open(os.path.join(DATA, "weeks", "2026-w12.json")))
    saturday12 = week12_card.get("saturday_update") or {}
    if saturday12.get("leaders_video_url") != latest_short.get("youtube_url") or saturday12.get("leaders_video_title") != leaders_title_w12:
        raise SystemExit("Week 12 card is missing the leaders Short link")
    if "TEAM SNOOZE-1 36-19" not in (saturday12.get("leaders_video_note") or "") or "Contest-leader rows are not Vector picks" not in (saturday12.get("leaders_video_note") or "") or "Entertainment only, not betting advice" not in (saturday12.get("leaders_video_note") or ""):
        raise SystemExit("Week 12 leaders note is missing the supplied records")
    if saturday12.get("folded_into_grades") or not saturday12.get("latest_on_card"):
        raise SystemExit("Saturday update must stay separate and be the card's latest Short")
    leaders_short = next(s for s in shorts_data["shorts"] if "aXnadwU-Z7U" in (s.get("youtube_url") or ""))
    leaders_title = "Week 11 Westgate SuperContest Top 5 Leaders | Bucs +7 on 4 of 5 #Shorts"
    if leaders_short.get("date") != "2026-11-22" or int(leaders_short.get("week") or 0) != 11:
        raise SystemExit("Week 11 leaders Short was moved")
    if leaders_short.get("title") != leaders_title:
        raise SystemExit("Week 11 leaders Short title does not match")
    if "MATTLEGEND27-1 34-16" not in (leaders_short.get("note") or "") or "RJ551155-3 33-17" not in (leaders_short.get("note") or ""):
        raise SystemExit("Week 11 leaders Short note is missing the supplied records")
    if "Contest-leader rows are not Vector picks" not in (leaders_short.get("note") or "") or "Entertainment only, not betting advice" not in (leaders_short.get("note") or ""):
        raise SystemExit("Week 11 leaders Short note is missing the entertainment line")
    saturday_short = next(s for s in shorts_data["shorts"] if "Qd7DWqq_jy8" in (s.get("youtube_url") or ""))
    if saturday_short.get("title") != "Week 11 Saturday Update: IND +12.5 Lost TNF, TB +7 Now a Best Bet | Vector Picks" or saturday_short.get("date") != "2026-11-21":
        raise SystemExit("Week 11 Saturday Short was changed")
    if leaders_short.get("date") <= saturday_short.get("date"):
        raise SystemExit("Week 11 leaders Short is not dated after the Saturday Short")
    saturday = week11.get("saturday_update") or {}
    if saturday.get("leaders_video_url") != leaders_short.get("youtube_url") or saturday.get("leaders_video_title") != leaders_title:
        raise SystemExit("Week 11 card is missing the leaders Short link")
    if saturday.get("folded_into_grades") or not saturday.get("latest_on_card"):
        raise SystemExit("Saturday update must stay separate and be the card's latest Short")
    if saturday.get("title") != "Week 11 Saturday update (Nov 21, 2026)":
        raise SystemExit("Saturday update title changed")
    if saturday.get("best_bets") != ["TB +7 at DET", "WAS +6.5 vs CIN (Mon)"]:
        raise SystemExit("Saturday Best Bets changed")
    if saturday.get("leans") != ["NO +11.5 at CHI"]:
        raise SystemExit("Saturday Leans changed")
    if saturday.get("model_only_not_recommended") != ["MIA +16.5 at BUF", "PHI +4.5 vs PIT"]:
        raise SystemExit("Saturday model-only sides changed")
    if (saturday.get("tnf_result") or {}).get("result") != "LOSS" or (saturday.get("tnf_result") or {}).get("final") != "HOU 26, IND 3":
        raise SystemExit("Saturday TNF result is not a loss, HOU 26, IND 3")
    if "Qd7DWqq_jy8" not in (saturday.get("video_url") or "") or "LqjTjbZOWb4" not in (saturday.get("thursday_video_url") or ""):
        raise SystemExit("Saturday update video links changed")
    bal = next(row for row in saturday["card"] if row[0] == "BAL@CAR")
    tb = next(row for row in saturday["card"] if row[0] == "TB@DET")
    if bal[3] != "BAL +2.5" or bal[5] != "Card" or bal[6] != "CAR -2.5" or bal[7] != "Card":
        raise SystemExit("Saturday BAL row is not BAL +2.5 replacing CAR -2.5")
    if tb[3] != "TB +7" or tb[5] != "Best Bet" or tb[7] != "Lean":
        raise SystemExit("Saturday TB row is not TB +7 moved from Lean to Best Bet")
    min_row = next(row for row in saturday["card"] if str(row[0]).startswith("MIN@SF"))
    if float(min_row[4]) != 2.45:
        raise SystemExit("Saturday MIN gap was rounded")
    games = {g["game"]: g for g in week11["games"]}
    if games["IND@HOU"]["pick"] != "IND +12.5" or games["IND@HOU"]["our"] != "HOU -11.0" or games["IND@HOU"]["tier"] != "Card" or games["IND@HOU"]["gap"] != 1.5:
        raise SystemExit("Thursday IND row was rewritten")
    if games["BAL@CAR"]["pick"] != "CAR -2.5" or games["BAL@CAR"]["our"] != "CAR -2.3" or games["BAL@CAR"]["tier"] != "Card":
        raise SystemExit("Thursday BAL row was rewritten")
    if games["TB@DET"]["pick"] != "TB +7" or games["TB@DET"]["our"] != "DET -4.0" or games["TB@DET"]["tier"] != "Lean":
        raise SystemExit("Thursday TB row was rewritten")
    if week11.get("line_source") != "Westgate SuperContest Week 11 contest card (posted Wed Nov 18, 2026)":
        raise SystemExit("Week 11 line of record is not the Westgate SuperContest card")
    if week11.get("as_of") != "Thu Nov 19, 2026 ~8:45 AM PT":
        raise SystemExit("Week 11 card stamp changed")
    tnf = week11.get("tnf") or {}
    if tnf.get("pick") != "IND +12.5" or tnf.get("westgate") != "HOU -12.5" or tnf.get("our_spread") != "IND +11.0" or tnf.get("gap") != 1.5 or tnf.get("tier") != "Card":
        raise SystemExit("Week 11 TNF is not IND +12.5, Card, Our Spread IND +11.0")
    if week11["summary"]["best_bets"] != ["WAS +6.5 vs CIN (Mon)"]:
        raise SystemExit("Week 11 Best Bet is not WAS +6.5")
    if week11["summary"]["leans"] != ["NO +11.5 at CHI", "TB +7 at DET (QB status pending)"]:
        raise SystemExit("Week 11 Leans changed")
    if week11["summary"].get("model_only") != ["MIA +16.5 at BUF", "PHI +4.5 vs PIT"]:
        raise SystemExit("Week 11 model-only sides changed")
    if len(week11.get("games") or []) != 13:
        raise SystemExit("Week 11 card does not have 13 games")
    rankings = json.load(open(os.path.join(DATA, "rankings", "2026-w11.json")))
    if int(rankings.get("week") or 0) != 11 or rankings["rows"][0]["team"] != "JAX" or rankings["rows"][-1]["team"] != "ARI":
        raise SystemExit("Week 11 rankings file is not JAX through ARI")
    if rankings["rows"][0]["rating"] != 5.2 or rankings["rows"][-1]["rating"] != -10.5:
        raise SystemExit("Week 11 rankings ratings were rewritten")
    week12 = json.load(open(os.path.join(DATA, "rankings", "2026-w12.json")))
    if int(week12.get("week") or 0) != 12 or week12["rows"][0]["team"] != "BUF" or week12["rows"][-1]["team"] != "ARI":
        raise SystemExit("Week 12 rankings file is not BUF through ARI")
    if week12["rows"][0]["rating"] != 5.2 or week12["rows"][-1]["rating"] != -9.8:
        raise SystemExit("Week 12 rankings ratings were rewritten")
    if (week12.get("status") or "").strip():
        raise SystemExit("Week 12 rankings status still says the card is unpublished")
    if (week11.get("final_note") or "").find("Graded rows stay the Thursday card") < 0:
        raise SystemExit("Week 11 final note dropped the Thursday card rule")
    blob = home + card + ai + record + live + shorts + w10_ai
    if "cXnzFQPN7mE" in blob:
        raise SystemExit("private video id was published")
    print("OK week 12: early games are 3-2, 11 pending, Saturday Best Bet is SEA +3, Wednesday card stays, AI board stays pending")

def validate_week13():
    """Week 13 Thursday card is current. Week 12 stays the graded Wednesday archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w12_card = open(os.path.join(OUT, "card-2026-w12.html"), encoding="utf-8").read()
    w11_card = open(os.path.join(OUT, "card-2026-w11.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    w12_ai = open(os.path.join(OUT, "ai-picks-2026-w12.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    final = "Week 12 final 6-8-2 (Best Bets 0-0-0, Leans 2-1-0, Card 4-7-2)."
    stamp = "Thu Dec 3, 2026 8:35 AM PT"
    for needle in (
        "Week 13",
        stamp_pt(today_pt()),
        stamp,
        "Thursday Dec 3, 2026 card",
        'id="tnf"',
        "LAR +2.5",
        "Best Bet",
        "KC @ LAR",
        "Thu Dec 3, 5:15 PM PT",
        "KC \u22122.5",
        "Our Spread LAR \u22121.8",
        "Gap 4.3",
        "Tuesday Dec 1 provisional market board: LAR +2.5, Card, gap 2.8",
        "Jaylon Moore",
        'id="changes-since-tuesday"',
        "Westgate SuperContest Week 13 selection sheet",
        "10:43 AM PT",
        "PROVISIONAL market board",
        "ATL +5.5",
        "NO +6.5",
        "NE +9.5",
        "MIA +16.5",
        "Model side only, not a recommendation",
        "1 of 14 graded. 13 games pending.",
        "Saturday update (Dec 5, 2026)",
        "No Saturday Best Bet - 4 Leans",
        "KC 17, LAR 10",
        "Thursday card",
        "CAR +6.5 at MIN (new)",
        "Byes: BAL, IND, LV, NYJ.",
        "Tiers are confidence labels, not proven probabilities.",
        "Not a fully reconciled rerun.",
        "Thursday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        'id="week-12-recap"',
        final,
        "CAR 38, TB 20",
        "TB -3 lost",
        "Wednesday Nov 25 card of record",
        "Graded rows stay the Wednesday card.",
        "LAMBDA LAMBDA LAMBDA-1",
        "41-16-3",
        "Wk12 2-1-2",
        "BIG LIB-1",
        "36-22-2",
        "took the lead",
        "THREAD CLOD FOOL-1",
        "1-1-2 (GB +2.5 L, NO +10 P, NE +1.5 W, SEA +3 P)",
        "13-11-0",
        "19-26-0",
        "15-20-3",
        "48-58-3",
        "+2u",
        "-7u",
        "-5u",
        "-10u",
        "&middot; 0 pending",
        "3 pending",
        "10 pending",
        "13 pending",
        'id="rankings"',
        "Vector power rankings entering Week 13",
        "Injury adjustments are built player by player but remain provisional until Week 13 practice reports",
        "<b>BUF</b></td><td>5.6</td><td>1</td><td>0</td>",
        "<b>SEA</b></td><td>5.2</td><td>4</td><td class=\"pos\">+2</td>",
        "<b>NE</b></td><td>\u22120.6</td><td>24</td><td class=\"pos\">+7</td>",
        "<b>MIA</b></td><td>\u221210.6</td><td>31</td><td class=\"neg\">\u22121</td>",
        'data-yt="5N802Ns-7fI"',
        "Week 13 Westgate SuperContest Top 5 Leaders",
        "Texans &amp; Packers on 3 of 5",
        "Week 13 Saturday Update: Purdy &amp; Penix Questionable, 4 Leans | Vector Picks #Shorts",
        "HAWAIIAN HAMMAH-2 39-19-2",
        "NEOPOLITAN-1 39-20-1",
        "MATTLEGEND27-1 38-20-2",
        "HOU -2.5 and GB -6.5 (3 of 5 each)",
        "5th is alone at 38-20-2",
        "6th is 37-21-2",
        "CHI -3.5 vs JAX +3.5 is a 2-2 split",
        "KC 17-10",
        "Contest-leader rows are not Vector picks",
        "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks",
        "Entertainment only, not betting advice.",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    for stale in (
        "5 of 16 graded",
        "11 games pending",
        "Week 12 to date",
        "Week 12 so far",
        "through Friday",
        "18-25-0",
        "13-15-1",
        "45-51-1",
        "14 games pending. Not graded.",
        "13-10-0",
        "48-57-3",
        "+3u",
        "-9u",
        "Vector power rankings entering Week 12",
        "Week 13 power rankings are posted. The Week 13 card is not.",
        "Week 13 card pending",
        "No Week 13 picks, edges, or line comparisons",
        "Vector numbers are provisional: injury layer still being reconciled",
        "TB +7 at DET (QB status pending)",
        "Week 12 card pending",
        "No Week 12 picks, edges, or line comparisons",
        "1 of 16 graded",
        "16 games pending",
        "~9:00 AM PT",
    ):
        if stale in home:
            raise SystemExit(f"home still has a stale marker ({stale})")
    ranking = home.split('id="rankings"', 1)[-1].split("</section>", 1)[0]
    if ranking.count('<td class="rank">') != 32:
        raise SystemExit("home rankings are not 1 through 32")
    if 'data-yt="5N802Ns-7fI"' not in home or 'data-yt="YyUakGWw4LM"' in home or 'data-yt="Mpd8tQDqli0"' in home or 'data-yt="LsvJ61LLLmY"' in home or 'data-yt="vrJB_xGHe2o"' in home or 'data-yt="0NC66TPywiY"' in home or 'data-yt="VMwVPQtbbeo"' in home:
        raise SystemExit("home latest Short is not the Week 13 leaders Short")
    short_panel = home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    caption = short_panel.split('<p class="muted">', 1)[1].split("</p>", 1)[0]
    if caption != "Week 13 Westgate SuperContest Top 5 Leaders | Texans &amp; Packers on 3 of 5 #Shorts":
        raise SystemExit("home Latest Short title is not the Week 13 leaders Short")
    for bad in ("spread", "odds", "vegas", "best bet", "21+"):
        if bad in caption.lower():
            raise SystemExit(f"leaders Short title includes {bad}")
    if "Also this week" not in short_panel or "https://www.youtube.com/shorts/YyUakGWw4LM" not in short_panel or "https://www.youtube.com/shorts/LsvJ61LLLmY" not in short_panel or "https://www.youtube.com/shorts/Mpd8tQDqli0" not in short_panel:
        raise SystemExit("home dropped the Saturday Short, the Thursday Short, or the predictions Short")
    also = short_panel.split("Also this week", 1)[1]
    if also.find("YyUakGWw4LM") > also.find("Mpd8tQDqli0") or also.find("Mpd8tQDqli0") > also.find("LsvJ61LLLmY"):
        raise SystemExit("Also this week is not the Saturday Short, then the predictions Short, then the Thursday Short")
    tnf = home.split('id="tnf"', 1)[1].split("</div>", 1)[0]
    if "LAR +2.5" not in tnf or "Best Bet" not in tnf or "KC @ LAR" not in tnf or "LOSS" not in tnf or "KC 17, LAR 10" not in tnf or "MIA" in tnf or "ATL" in tnf:
        raise SystemExit("home TNF is not graded LAR +2.5 Best Bet loss")
    week_card = home.split('class="panel week-card"', 1)[1].split("</section>", 1)[0]
    bets = week_card.split('<ul class="picks big">', 1)[1].split("</ul>", 1)[0]
    if bets.count("<li>") != 1 or "LAR +2.5" not in bets or "MIA" in bets:
        raise SystemExit("home Best Bet is not LAR +2.5 alone")
    leans = week_card.split("Leans:", 1)[1].split("</p>", 1)[0]
    if "ATL +5.5" not in leans or "NO +6.5" not in leans or "NE +9.5" not in leans or "MIA" in leans:
        raise SystemExit("home Leans are not ATL, NO, and NE")
    for needle in (
        stamp,
        "Thursday Dec 3, 2026 card",
        'id="card-as-of"',
        'id="tnf"',
        "LAR +2.5",
        "KC \u22122.5",
        "Our Spread LAR \u22121.8",
        "Gap 4.3",
        "Tuesday Dec 1 provisional market board: LAR +2.5, Card, gap 2.8",
        'id="changes-since-tuesday"',
        "Westgate SuperContest Week 13 selection sheet",
        "PROVISIONAL market board",
        "ATL +5.5 vs DET",
        "NO +6.5 vs GB",
        "NE +9.5 vs BUF",
        "Model side only, not a recommendation: MIA +16.5 at DEN.",
        "Not a fully reconciled rerun.",
        "Thursday picks, Saturday update.",
        "Byes: BAL, IND, LV, NYJ.",
        final,
        "CAR 38, TB 20",
        "TB -3 lost",
        "LAMBDA LAMBDA LAMBDA-1",
        "41-16-3",
        "BIG LIB-1 took the lead from THREAD CLOD FOOL-1.",
        "Entertainment only, not betting advice.",
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    if "Week 13 card pending" in card or "No Week 13 picks, edges, or line comparisons" in card:
        raise SystemExit("Week 13 card still says the card is pending")
    if "YyUakGWw4LM" not in card or "LsvJ61LLLmY" not in card or "5N802Ns-7fI" not in card or "Mpd8tQDqli0" in card:
        raise SystemExit("Week 13 card Shorts are not the Saturday Short, the Thursday Short, and the leaders Short")
    if "5N802Ns-7fI" in card.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 13 card Latest Short is not the Saturday Short")
    if 'id="thursday-card"' not in card or "Thursday card. Preserved unchanged." not in card:
        raise SystemExit("Week 13 card does not label the preserved Thursday card")
    card_bets = card.split('<ul class="picks big">', 1)[1].split("</ul>", 1)[0]
    if "MIA" in card_bets or "LAR +2.5" not in card_bets:
        raise SystemExit("card Best Bet list is not LAR +2.5 without MIA")
    table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if table.count("PENDING") != 13 or table.count('res-loss">LOSS') != 1 or 'res-win">WIN' in table or 'res-push">PUSH' in table:
        raise SystemExit("Week 13 card table is not 13 pending rows and one loss")
    for game, side, tier, result in (
        ("KC @ LAR", "LAR +2.5", "Best Bet", "LOSS"),
        ("LAC @ TB", "LAC +7", "Card", "PENDING"),
        ("SF @ NYG", "NYG +6.5", "Card", "PENDING"),
        ("JAX @ CHI", "JAX +3.5", "Card", "PENDING"),
        ("GB @ NO", "NO +6.5", "Lean", "PENDING"),
        ("DET @ ATL", "ATL +5.5", "Lean", "PENDING"),
        ("CIN @ CLE", "CIN \u22126.5", "Card", "PENDING"),
        ("WAS @ TEN", "TEN +4.5", "Card", "PENDING"),
        ("MIA @ DEN", "MIA +16.5", "Card", "PENDING"),
        ("PHI @ ARI", "ARI +4.5", "Card", "PENDING"),
        ("BUF @ NE", "NE +9.5", "Lean", "PENDING"),
        ("CAR @ MIN", "CAR +6.5", "Card", "PENDING"),
        ("HOU @ PIT", "PIT +2.5", "Card", "PENDING"),
        ("DAL @ SEA", "SEA \u22126.5", "Card", "PENDING"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if side not in row or tier not in row or result not in row:
            raise SystemExit(f"Week 13 card row {game} is missing {side}, {tier}, or {result}")
    kc_row = table.split("KC @ LAR", 1)[-1].split("</tr>", 1)[0]
    if "KC 17, LAR 10" not in kc_row or "PENDING" in kc_row:
        raise SystemExit("Thursday KC @ LAR row is not graded KC 17, LAR 10")
    sat13 = card.split('id="week-13-saturday"', 1)[1].split("Full card: Market vs Our Spread", 1)[0]
    if "No Saturday Best Bet - 4 Leans" not in sat13 or "Saturday update (Dec 5, 2026)" not in sat13:
        raise SystemExit("Saturday section is missing its heading")
    if "5N802Ns-7fI" not in sat13 or "HAWAIIAN HAMMAH-2 39-19-2" not in sat13 or "MATTLEGEND27-1 38-20-2" not in sat13 or "NEOPOLITAN-1 39-20-1" not in sat13 or "HOU -2.5 and GB -6.5 (3 of 5 each)" not in sat13 or "5th is alone at 38-20-2" not in sat13 or "Contest-leader rows are not Vector picks" not in sat13 or "Entertainment only, not betting advice" not in sat13:
        raise SystemExit("Week 13 card is missing the SuperContest leaders section")
    if sat13.count('<tr class="') != 13:
        raise SystemExit("Saturday table is not 13 rows")
    sat_leans = sat13.split("<h3>Leans</h3>", 1)[1].split("</ul>", 1)[0]
    if sat_leans.count("<li>") != 4 or "MIA" in sat_leans or "PHI" in sat_leans or "CAR +6.5" not in sat_leans:
        raise SystemExit("Saturday Leans are not the four named sides")
    sat_table = sat13.split("<h3>Saturday card</h3>", 1)[-1]
    for game, pick in (
        ("LAC @ TB", "LAC +7"),
        ("SF @ NYG", "NYG +6.5"),
        ("JAX @ CHI", "CHI \u22123.5"),
        ("GB @ NO", "NO +6.5"),
        ("DET @ ATL", "ATL +5.5"),
        ("CIN @ CLE", "CLE +6.5"),
        ("WAS @ TEN", "WAS \u22124.5"),
        ("MIA @ DEN", "MIA +16.5"),
        ("PHI @ ARI", "ARI +4.5"),
        ("BUF @ NE", "NE +9.5"),
        ("CAR @ MIN", "CAR +6.5"),
        ("HOU @ PIT", "PIT +2.5"),
        ("DAL @ SEA", "DAL +6.5"),
    ):
        row = sat_table.split(game, 1)[-1].split("</tr>", 1)[0]
        if pick not in row:
            raise SystemExit(f"Saturday row {game} is missing {pick}")
    mia_row = table.split("MIA @ DEN", 1)[-1].split("</tr>", 1)[0]
    if "Model side only, not a recommendation" not in mia_row:
        raise SystemExit("MIA row is missing the model-side note")
    w12_table = w12_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if w12_table.count("PENDING") or w12_table.count('res-win">WIN') != 6 or w12_table.count('res-loss">LOSS') != 8 or w12_table.count('res-push">PUSH') != 2:
        raise SystemExit("Week 12 card table is not 6 wins, 8 losses, and 2 pushes")
    table = w12_table
    for game, side, result, score in (
        ("GB @ LAR", "LAR \u22122.5", "WIN", "GB 13, LAR 26"),
        ("ATL @ MIN", "ATL +7", "LOSS", "ATL 14, MIN 28"),
        ("BAL @ HOU", "HOU \u22126.5", "LOSS", "BAL 23, HOU 26"),
        ("NO @ CIN", "NO +10", "PUSH", "NO 9, CIN 19"),
        ("NYG @ IND", "IND +7", "WIN", "NYG 34, IND 30"),
        ("TEN @ JAX", "TEN +14.5", "LOSS", "TEN 20, JAX 37"),
        ("NYJ @ MIA", "MIA +3.5", "LOSS", "NYJ 23, MIA 12"),
        ("NE @ LAC", "NE +1.5", "WIN", "NE 35, LAC 10"),
        ("WAS @ ARI", "ARI +7.5", "LOSS", "WAS 27, ARI 17"),
        ("SEA @ SF", "SEA +3", "PUSH", "SEA 17, SF 20"),
        ("LV @ CLE", "LV +4.5", "WIN", "LV 16, CLE 13"),
        ("CAR @ TB", "TB \u22123", "LOSS", "CAR 38, TB 20"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if side not in row or result not in row or score not in row:
            raise SystemExit(f"Week 12 card row {game} is missing {side}, {result}, or {score}")
    for model_game in ("PHI @ DAL", "NYJ @ MIA"):
        row = table.split(model_game, 1)[-1].split("</tr>", 1)[0]
        if "Model side only, not a recommendation" not in row:
            raise SystemExit(f"{model_game} is missing the model-side note")
    sea_row = table.split("SEA @ SF", 1)[-1].split("</tr>", 1)[0]
    if "Best Bet" in sea_row:
        raise SystemExit("Wednesday SEA row was rewritten to Best Bet")
    sat = w12_card.split('id="week-12-saturday"', 1)[1].split("Full card: Market vs Our Spread", 1)[0]
    if sat.count('<tr class="') != 11:
        raise SystemExit("Saturday table is not 11 rows")
    sat_table = sat.split("<h3>Saturday card</h3>", 1)[-1]
    for game, result in (
        ("NYJ @ MIA", "WIN"),
        ("LV @ CLE", "LOSS"),
        ("CAR @ TB", "WIN"),
        ("SEA @ SF", "PUSH"),
        ("NE @ LAC", "WIN"),
    ):
        row = sat_table.split(game, 1)[-1].split("</tr>", 1)[0]
        if result not in row:
            raise SystemExit(f"Saturday {game} is missing {result}")
    if "Week 13" in w12_card:
        raise SystemExit("Week 12 archive card picked up the Week 13 status")
    if final not in w12_card or w12_card.split("Full card: Market vs Our Spread", 1)[-1].count('res-win">WIN') != 6:
        raise SystemExit("Week 12 archive card is not the graded Wednesday card")
    if w11_card.split("Full card: Market vs Our Spread", 1)[-1].count('res-win">WIN') != 6 or "CIN 20, WAS 22" not in w11_card:
        raise SystemExit("Week 11 archive card is not the graded Thursday card")
    if "GB @ LAR" in w11_card:
        raise SystemExit("Week 12 slate leaked onto the Week 11 card")
    for needle in (
        final,
        "13-11-0",
        "19-26-0",
        "15-20-3",
        "48-58-3",
        "+2u",
        "-7u",
        "-5u",
        "-10u",
        "13-10-0",
        "48-57-3",
        stamp,
        "3 pending",
        "10 pending",
        "13 pending",
        "KC 17, LAR 10",
        "CAR 38, TB 20",
        "KC@LAR",
        "LAR +2.5",
        "MIA +16.5",
        "Week 12 is complete, 16 of 16",
        "Gaps, not a complete season",
        "not a full-season total",
    ):
        if needle not in record:
            raise SystemExit(f"record is missing {needle}")
    record_box_html = record.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in ("13-11-0", "+2u", "19-26-0", "-7u", "15-20-3", "-5u", "48-58-3", "-10u",
                   "&middot; 0 pending", "&middot; 3 pending", "&middot; 10 pending", "&middot; 13 pending"):
        if needle not in record_box_html:
            raise SystemExit(f"record box is missing {needle}")
    if "&middot; 14 pending" in record_box_html or "&middot; 1 pending" in record_box_html:
        raise SystemExit("record box still counts the graded Thursday game as pending")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    graded_tbl = record.split("<h2>Graded picks</h2>", 1)[-1].split("<h2>Pending</h2>", 1)[0]
    if pending_tbl.count("PENDING") != 13 or "KC@LAR" in pending_tbl or "Week 12" in pending_tbl:
        raise SystemExit("record pending table is not the 13 remaining Week 13 rows")
    kc_graded = graded_tbl.split("KC@LAR", 1)[-1].split("</tr>", 1)[0]
    if "KC@LAR" not in graded_tbl or "LOSS" not in kc_graded or "KC 17, LAR 10" not in kc_graded or "-1" not in kc_graded:
        raise SystemExit("record graded table is missing the KC@LAR loss")
    if "Week 13 has no card in the repo" in live or "assets/live.js" not in live or "Our Spread is the Week 13" not in live:
        raise SystemExit("live board is not the Week 13 card")
    if final in live:
        raise SystemExit("live board is still showing the Week 12 final in place of the Week 13 card")
    if "<title>AI Picks Week 13 2026 |" not in ai or "<title>AI Picks Week 13 2026 archive |" in ai:
        raise SystemExit("AI page title is not the Week 13 board")
    if "AI Picks Week 13 pending" in ai or "No sides were invented." in ai or "Week 13 card pending" in ai:
        raise SystemExit("AI page still says Week 13 picks are unpublished")
    if "All 16 games are pending." in ai or "GB @ LAR" in ai or "Same prompt, four AIs, and us." in ai or "four chatbots" in ai:
        raise SystemExit("current AI page is still the Week 12 board or says four AIs answered")
    if "No answer this week" in home or "No answer this week" in card or "Partial board." in record or "Partial board." in live:
        raise SystemExit("Week 13 AI notice leaked off the AI picks page")
    for needle in (
        "Wed Dec 2, 2026",
        "Westgate line",
        "Westgate SuperContest Week 13",
        "Partial board.",
        "Grok did not answer. Nothing was filled in.",
        "Grok: No answer this week.",
        "No answer: Expert mode requires a paid plan on this account; two Fast-mode tries failed with &#x27;Something went wrong&#x27; (Wed Dec 2, 2:23-2:55 PM PT).",
        "GROK IS MISSING THIS WEEK",
        "three of four AIs (Grok missing this week)",
        "three chatbots who answered",
        "As written by ChatGPT: &quot;KC +2.5&quot;.",
        "That number is not on this board",
        "Provisional top 5 (not Best Bets)",
        "Leans (provisional)",
        "No Best Bets",
        "All 14 games are pending.",
        "Entertainment only.",
        'id="missing-grok"',
        'id="missing-ais"',
        "Claude vs Gemini vs ChatGPT (Grok: no answer), plus Vector",
        "ai-picks-2026-w13.html",
        "ai-picks-2026-w12.html",
        'href="game.html"',
    ):
        if needle not in ai:
            raise SystemExit(f"AI page is missing {needle}")
    if "Final:" in ai.split('id="scoreboard"', 1)[0]:
        raise SystemExit("Week 13 AI board graded a game that is not final")
    grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S)
    if not grid or "Westgate line" not in grid.group(0):
        raise SystemExit("Week 13 AI grid is missing")
    game_rows = re.findall(r'<tr><td class="game">.*?</tr>', grid.group(0), re.S)
    if len(game_rows) != 14:
        raise SystemExit(f"Week 13 AI grid has {len(game_rows)} games, expected 14")
    header = grid.group(0).split("</tr>", 1)[0]
    for name in ("Claude", "Gemini", "Grok", "ChatGPT", "Vector"):
        if name not in header:
            raise SystemExit(f"Week 13 grid header is missing {name}")
    if not (header.find("Claude") < header.find("Gemini") < header.find("Grok") < header.find("ChatGPT") < header.find("Vector")):
        raise SystemExit("Week 13 grid is not Claude, Gemini, Grok, ChatGPT, Vector")
    if "no answer" not in header.split("Grok", 1)[1].split("</th>", 1)[0]:
        raise SystemExit("Grok column header does not say no answer")
    kc = next(row for row in game_rows if "KC @ LAR" in row)
    grok_cell = re.search(r'<td data-l="Grok"[^>]*>(.*?)</td>', kc, re.S)
    if not grok_cell or "No answer this week" not in grok_cell.group(1) or "+2.5" in grok_cell.group(1) or "LAR" in grok_cell.group(1):
        raise SystemExit("Grok KC cell is not an empty no-answer cell")
    cgpt = re.search(r'<td data-l="ChatGPT"[^>]*>(.*?)</td>', kc, re.S)
    if not cgpt or "<b>KC +2.5</b>" not in cgpt.group(1) or "As written by ChatGPT" not in cgpt.group(1):
        raise SystemExit("ChatGPT KC pick was corrected or the note was dropped")
    if "KC \u22122.5" not in kc:
        raise SystemExit("KC @ LAR Westgate line is not KC −2.5")
    vec_kc = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', kc, re.S)
    if not vec_kc or "LAR +2.5" not in vec_kc.group(1):
        raise SystemExit("Vector KC side is not LAR +2.5")
    for label, side in (("DET @ ATL", "ATL +5.5"), ("GB @ NO", "NO +6.5"), ("SF @ NYG", "NYG +6.5"), ("CAR @ MIN", "CAR +6.5")):
        body_row = next(row for row in game_rows if label in row)
        cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', body_row, re.S)
        if not cell or side not in cell.group(1):
            raise SystemExit(f"Vector {label} is not {side}")
    for row in game_rows:
        cell = re.search(r'<td data-l="Grok"[^>]*>(.*?)</td>', row, re.S)
        text = re.sub(r"<[^>]+>", " ", cell.group(1) if cell else "")
        if not cell or "No answer this week" not in cell.group(1) or re.search(r"\b[A-Z]{2,3}\s+[+\u2212-]\d", text):
            raise SystemExit("A Grok cell was hidden or filled in with a pick")
    grok_card = re.search(r'<div class="panel" id="missing-grok">.*?</div>', ai, re.S)
    if not grok_card or "No answer this week" not in grok_card.group(0) or "<ol" in grok_card.group(0) or "Best bets" in grok_card.group(0):
        raise SystemExit("Grok card is missing or lists picks")
    vec_block = re.search(r'<div class="panel vec-card"><h2>Vector</h2>.*?</div>', ai, re.S)
    if not vec_block or "No Best Bets" not in vec_block.group(0):
        raise SystemExit("Vector card does not say No Best Bets")
    ol = re.search(r'Provisional top 5 \(not Best Bets\)</h3><ol class="picks">(.*?)</ol>', vec_block.group(0), re.S)
    got = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)).strip() for raw in re.findall(r"<li[^>]*>(.*?)</li>", ol.group(1) if ol else "", re.S)]
    want = ["LAR +2.5", "ATL +5.5", "CAR +6.5", "NO +6.5", "NYG +6.5"]
    if got != want:
        raise SystemExit(f"Vector provisional top 5 is {got}")
    if ai.count("Provisional top 5 (not Best Bets)") < 2:
        raise SystemExit("Vector provisional top 5 label is missing from the card or the summary")
    if "<b>Grok</b>" not in ai.split('id="scoreboard"', 1)[-1]:
        raise SystemExit("season scoreboard dropped Grok")
    board = json.load(open(os.path.join(DATA, "ai-picks", "2026-w13.json"), encoding="utf-8"))
    if board.get("partial") is not True or (board.get("missing_ais") or [{}])[0].get("id") != "grok":
        raise SystemExit("Week 13 file is not the partial Grok-missing board")
    if [a.get("id") for a in board.get("ais") or []] != ["claude", "gemini", "chatgpt"]:
        raise SystemExit("Week 13 answers are not Claude, Gemini, and ChatGPT only")
    if "grok" in (board.get("grades") or {}):
        raise SystemExit("Week 13 graded Grok without an answer")
    kc_pick = board["ais"][2]["sides"]["KC@LAR"]
    if kc_pick.get("pick") != "KC +2.5" or not str(kc_pick.get("note") or "").startswith("As written by ChatGPT"):
        raise SystemExit("ChatGPT KC +2.5 note was rewritten")
    if board["vector"].get("best_bets") or board["vector"].get("pick5_label") != "Provisional top 5 (not Best Bets)":
        raise SystemExit("Vector Best Bets or top 5 label was rewritten")
    if board["vector"].get("pick5") != want:
        raise SystemExit("Vector top 5 picks were rewritten")
    low = ai.lower().replace("webmanifest", "")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "lineup field", "splash", "bman"):
        if bad in low:
            raise SystemExit(f"AI page names a source that stays off the site: {bad}")
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    if "https://www.vectorpicks.com/ai-picks-2026-w13.html" not in sitemap:
        raise SystemExit("sitemap is missing the Week 13 AI archive")
    if "All 16 games are pending." not in w12_ai or "Westgate line" not in w12_ai or "Final:" in w12_ai:
        raise SystemExit("Week 12 AI archive was graded or dropped")
    if "Partial board" in w12_ai or "No answer this week" in w12_ai or "Wed Dec 2, 2026" in w12_ai:
        raise SystemExit("Week 12 AI archive picked up the Week 13 board")
    for vid in ("5N802Ns-7fI", "YyUakGWw4LM", "Mpd8tQDqli0", "LsvJ61LLLmY", "vrJB_xGHe2o", "0NC66TPywiY", "VMwVPQtbbeo", "aXnadwU-Z7U", "Qd7DWqq_jy8", "LqjTjbZOWb4", "8cZ7qpdWyvU", "fvn8h67Mze0", "1cY3MSjjkzE", "4-NrBHuRlUE"):
        if vid not in shorts:
            raise SystemExit(f"shorts page dropped {vid}")
    for needle in (
        "Week 13 Westgate SuperContest Top 5 Leaders",
        "Texans &amp; Packers on 3 of 5",
        "HAWAIIAN HAMMAH-2 39-19-2",
        "NEOPOLITAN-1 39-20-1",
        "MATTLEGEND27-1 38-20-2",
        "HOU -2.5 and GB -6.5 (3 of 5 each)",
        "5th is alone at 38-20-2",
        "6th is 37-21-2",
        "CHI -3.5 vs JAX +3.5 is a 2-2 split",
        "KC 17-10",
        "Sunday Nov 8, 2026 unofficial snapshot",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing {needle}")
    if shorts.find("5N802Ns-7fI") > shorts.find("YyUakGWw4LM") or shorts.find("YyUakGWw4LM") > shorts.find("Mpd8tQDqli0") or shorts.find("Mpd8tQDqli0") > shorts.find("LsvJ61LLLmY") or shorts.find("LsvJ61LLLmY") > shorts.find("vrJB_xGHe2o") or shorts.find("vrJB_xGHe2o") > shorts.find("0NC66TPywiY") or shorts.find("0NC66TPywiY") > shorts.find("VMwVPQtbbeo"):
        raise SystemExit("Week 13 leaders Short is not ahead of the Saturday Short, the predictions Short, the Thursday Short, and the Week 12 archive")
    pred_card = shorts.split("youtube-nocookie.com/embed/Mpd8tQDqli0", 1)[1].split('<div class="short">', 1)[0]
    if "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks" not in pred_card or "7715226960770731278" not in pred_card:
        raise SystemExit("predictions Short embed or TikTok link is missing")
    for bad in ("spread", "odds", "vegas", "westgate", "best bet", "21+"):
        if bad in pred_card.lower():
            raise SystemExit(f"predictions Short caption includes {bad}")
    if "Mpd8tQDqli0" in card:
        raise SystemExit("Week 13 card picked up the predictions Short")
    listed = json.load(open(os.path.join(DATA, "shorts.json")))["shorts"]
    leaders_title_w13 = "Week 13 Westgate SuperContest Top 5 Leaders | Texans & Packers on 3 of 5 #Shorts"
    if "5N802Ns-7fI" not in (listed[0].get("youtube_url") or "") or "YyUakGWw4LM" not in (listed[1].get("youtube_url") or "") or "Mpd8tQDqli0" not in (listed[2].get("youtube_url") or "") or "LsvJ61LLLmY" not in (listed[3].get("youtube_url") or ""):
        raise SystemExit("shorts.json order is not the leaders Short, then the Saturday Short, then the predictions Short, then the Thursday Short")
    if listed[0].get("title") != leaders_title_w13 or listed[0].get("date") != "2026-12-06" or int(listed[0].get("week") or 0) != 13:
        raise SystemExit("Week 13 leaders Short title, date, or week does not match")
    leaders_note = listed[0].get("note") or ""
    for needle in (
        "HAWAIIAN HAMMAH-2 39-19-2",
        "NEOPOLITAN-1 39-20-1",
        "MATTLEGEND27-1 38-20-2",
        "RIGGED NFL-1 39-19-2",
        "LAMBDA LAMBDA LAMBDA-1 41-16-3",
        "HOU -2.5 and GB -6.5 (3 of 5 each)",
        "DET -5.5, TEN +4.5, ARI +4.5 (2 of 5 each)",
        "CHI -3.5 vs JAX +3.5 is a 2-2 split",
        "5th is alone at 38-20-2",
        "6th is 37-21-2",
        "KC 17-10",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
    ):
        if needle not in leaders_note:
            raise SystemExit(f"Week 13 leaders Short note is missing {needle}")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "splash", "bman"):
        if bad in leaders_note.lower():
            raise SystemExit(f"Week 13 leaders Short note names a source that stays off the site: {bad}")
    if listed[1].get("title") != "Week 13 Saturday Update: Purdy & Penix Questionable, 4 Leans | Vector Picks #Shorts":
        raise SystemExit("Saturday Short title does not match the public video")
    if listed[1].get("date") != "2026-12-05" or int(listed[1].get("week") or 0) != 13:
        raise SystemExit("Saturday Short date or week is wrong")
    if listed[0].get("date") <= listed[1].get("date"):
        raise SystemExit("Week 13 leaders Short is not dated after the Saturday Short")
    pred_row = listed[2]
    if pred_row.get("title") != "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks":
        raise SystemExit("predictions Short title does not match the public video")
    if pred_row.get("tiktok_url") != "https://www.tiktok.com/@vector_picks/video/7715226960770731278":
        raise SystemExit("predictions Short TikTok link does not match")
    if pred_row.get("date") != "2026-12-03" or int(pred_row.get("week") or 0) != 13:
        raise SystemExit("predictions Short date or week is wrong")
    label = (pred_row.get("title") or "") + " " + (pred_row.get("note") or "")
    for bad in ("spread", "odds", "vegas", "westgate", "best bet", "21+"):
        if bad in label.lower():
            raise SystemExit(f"predictions Short label includes {bad}")
    if "NO +10 pushed, NO 9, CIN 19" not in shorts or "cXnzFQPN7mE" in home + card + shorts:
        raise SystemExit("leaders note was not graded, or a private video was published")
    week12 = json.load(open(os.path.join(DATA, "rankings", "2026-w12.json")))
    if week12["rows"][0]["team"] != "BUF" or week12["rows"][0]["rating"] != 5.2 or week12["rows"][-1]["team"] != "ARI":
        raise SystemExit("Week 12 rankings archive was rewritten")
    week13 = json.load(open(os.path.join(DATA, "rankings", "2026-w13.json")))
    if week13["rows"][0]["rating"] != 5.6 or week13["rows"][-1]["team"] != "MIA" or week13["rows"][-1]["rating"] != -10.6:
        raise SystemExit("Week 13 rankings are not BUF 5.6 through MIA -10.6")
    card_json = json.load(open(os.path.join(DATA, "weeks", "2026-w12.json")))
    games = {g["game"]: g for g in card_json["games"]}
    if games["GB@LAR"]["pick"] != "LAR -2.5" or games["GB@LAR"]["tier"] != "Lean" or games["SEA@SF"]["pick"] != "SEA +3" or games["SEA@SF"]["tier"] != "Card" or games["CAR@TB"]["pick"] != "TB -3":
        raise SystemExit("Wednesday Week 12 picks were rewritten")
    if card_json.get("final_note", "").find("Graded rows stay the Wednesday card") < 0:
        raise SystemExit("Week 12 final note dropped the Wednesday card rule")
    if "Tue Dec 1, 2026 8:59 AM PT" not in (week13.get("status") or "") or week13["rows"][0]["team"] != "BUF":
        raise SystemExit("Week 13 rankings lost the Tuesday board or its timestamp")
    w13 = json.load(open(os.path.join(DATA, "weeks", "2026-w13.json")))
    if w13.get("as_of") != "Thu Dec 3, 2026 8:35 AM PT" or w13.get("video_url"):
        raise SystemExit("Week 13 card stamp or empty video slot changed")
    if (w13.get("tnf") or {}).get("pick") != "LAR +2.5" or (w13.get("tnf") or {}).get("tier") != "Best Bet" or (w13.get("tnf") or {}).get("gap") != 4.3:
        raise SystemExit("Week 13 TNF is not LAR +2.5, Best Bet, gap 4.3")
    if len(w13.get("games") or []) != 14:
        raise SystemExit("Week 13 card does not have 14 games")
    saturday = w13.get("saturday_update") or {}
    if saturday.get("best_bets") or saturday.get("title") != "Saturday update (Dec 5, 2026)":
        raise SystemExit("Week 13 Saturday update is missing or invented a Best Bet")
    if len(saturday.get("card") or []) != 13 or len(saturday.get("leans") or []) != 4:
        raise SystemExit("Week 13 Saturday card is not 13 rows with 4 Leans")
    if "MIA" in " ".join(saturday.get("best_bets") or []) or "MIA" in " ".join(saturday.get("leans") or []) or "PHI" in " ".join(saturday.get("leans") or []):
        raise SystemExit("Week 13 Saturday highlights include MIA or PHI")
    if saturday.get("leaders_video_url") != listed[0].get("youtube_url") or saturday.get("leaders_video_title") != leaders_title_w13:
        raise SystemExit("Week 13 card is missing the leaders Short link")
    if saturday.get("folded_into_grades") or not saturday.get("latest_on_card"):
        raise SystemExit("Saturday update must stay separate and be the card's latest Short")
    if "HAWAIIAN HAMMAH-2 39-19-2" not in (saturday.get("leaders_video_note") or "") or "Contest-leader rows are not Vector picks" not in (saturday.get("leaders_video_note") or "") or "Entertainment only, not betting advice" not in (saturday.get("leaders_video_note") or ""):
        raise SystemExit("Week 13 leaders note is missing the supplied records")
    if "YyUakGWw4LM" not in (saturday.get("video_url") or ""):
        raise SystemExit("Week 13 card Latest Short is not the Saturday Short")
    print("OK week 13: leaders Short is first, Thursday card LAR +2.5 loss, Saturday update has no Best Bet, tracked 13-11 / 19-26 / 15-20-3 / 48-58-3, 13 pending")


def validate_week15():
    """Week 15 Thursday card is current. Week 14 stays the graded Thursday archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w14 = open(os.path.join(OUT, "card-2026-w14.html"), encoding="utf-8").read()
    w13_card = open(os.path.join(OUT, "card-2026-w13.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    stamp = "Thu Dec 17, 2026 8:50 AM PT"
    recap = "Week 14 final 8-7-0 (Best Bets 1-1-0, Leans 2-0-0, Card 5-6-0)."
    for needle in (
        "Week 15",
        stamp_pt(today_pt()),
        stamp,
        "Thursday Dec 17, 2026 card",
        'id="tnf"',
        "LAC +10.5",
        "SF @ LAC",
        "Thu Dec 17, 5:15 PM PT",
        "SF \u221210.5",
        "Our Spread SF \u22128.3",
        "Gap 2.2",
        "Card star",
        "Tuesday Dec 15 provisional market board: LAC +10.5, gap 2.0",
        "WIN",
        "SF 31, LAC 21",
        "No Best Bets this week",
        "Thursday card: No Leans this week.",
        "Saturday update (Dec 19, 2026)",
        "Saturday update: no Best Bets, no Leans - top plays NYJ -4.5, BUF -3, HOU -3.5",
        "PHI +11.5",
        "MIA +13.5",
        "Model side only, not a recommendation",
        "BUF \u22123",
        "ATL +5.5",
        "CIN \u22123.5",
        "NYG \u22123",
        "JAX +3.5",
        "IND +1.5",
        "TB \u22126.5",
        "BAL +2.5",
        "NYJ \u22124.5",
        "DAL +3.5",
        "LV +7",
        "MIN \u22124.5",
        "NE +10.5",
        "HOU \u22123.5",
        "TEN \u22121.5",
        "CLE +3",
        "WAS \u22125.5",
        "NO +6.5",
        "1 of 16 graded. 15 games pending.",
        'id="week-14-recap"',
        recap,
        "PIT 9, JAX 27",
        "PIT +6.5 lost",
        "KC 20, CIN 30",
        "LAR 12, SF 27",
        "NYG 10, SEA 38",
        "MIN 10, NE 9",
        'id="changes-since-tuesday"',
        "Westgate SuperContest Week 15 selection sheet",
        "10:18 AM PT",
        "PROVISIONAL market board",
        "LAMBDA LAMBDA LAMBDA-1",
        "48-19-3",
        "JJ &amp; JF-1",
        "42-27-1",
        "DAWGS-1",
        "BIG LIB-1",
        "JERRYDABEST-1",
        "tied for 2nd",
        "Tiers are confidence labels, not proven probabilities.",
        "Thursday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        "14-12-0",
        "22-28-0",
        "25-32-3",
        "62-73-3",
        "+2u",
        "-6u",
        "-7u",
        "-11u",
        "15 pending",
        'data-yt="BQ5B6eK55KQ"',
        "Week 15 Westgate SuperContest Top 5 Leaders",
        "Bears on 3 of 5, Browns vs Giants split",
        "HIPPOBOY320-1 43-25-2",
        "NEOPOLITAN-1 43-26-1",
        "5th place Hippoboy320-1 43-25-2 stands alone",
        "3rd is a two-way tie at 44-24-2",
        "CHI +3 (3 of 5)",
        "CIN -3.5, CLE +3, NYG -3, LV +7 and KC -10.5 (2 of 5 each)",
        "CLE +3 vs NYG -3 is a 2-2 split",
        "Vector BUF -3, Card star",
        "Contest-leader rows are not Vector picks",
        "Week 15 Saturday Update: TNF LAC +10.5 Covered, No Best Bets | Vector Picks #Shorts",
        "Also this week",
        "0Xcpz2yzVew",
        "https://www.youtube.com/shorts/Px97aqAy3ng",
        "https://www.youtube.com/shorts/0Xcpz2yzVew",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    for stale in (
        "Week 15 power rankings are posted",
        'id="rankings"',
        "No Best Bets this week so far. Updates Saturday.",
        "1 of 15 graded. 14 games pending.",
        "Week 14 so far 1-0",
        "13-11-0",
        "21-28-0",
        "19-26-3",
        "54-66-3",
        "Vector power rankings entering Week 14",
        "Week 14 card pending",
        "No Week 15 picks, edges, or line comparisons",
    ):
        if stale in home:
            raise SystemExit(f"home still has a stale marker ({stale})")
    if 'data-yt="BQ5B6eK55KQ"' not in home or 'data-yt="Px97aqAy3ng"' in home or 'data-yt="0Xcpz2yzVew"' in home or 'data-yt="K7FP7elGkwE"' in home or 'data-yt="b57SmSZGz0M"' in home or 'data-yt="ODVM4-DEcr4"' in home:
        raise SystemExit("home latest Short is not the Week 15 leaders Short")
    short_panel = home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    caption = short_panel.split('<p class="muted">', 1)[1].split("</p>", 1)[0]
    if caption != "Week 15 Westgate SuperContest Top 5 Leaders | Bears on 3 of 5, Browns vs Giants split #Shorts":
        raise SystemExit("home Latest Short title is not the Week 15 leaders Short")
    for bad in ("spread", "odds", "vegas", "best bet", "21+"):
        if bad in caption.lower():
            raise SystemExit(f"leaders Short title includes {bad}")
    if "Also this week" not in short_panel or "https://www.youtube.com/shorts/Px97aqAy3ng" not in short_panel or "https://www.youtube.com/shorts/0Xcpz2yzVew" not in short_panel:
        raise SystemExit("home dropped the Saturday Short or the Thursday Short")
    also = short_panel.split("Also this week", 1)[1]
    if also.find("Px97aqAy3ng") > also.find("0Xcpz2yzVew"):
        raise SystemExit("Also this week is not the Saturday Short, then the Thursday Short")
    tnf = home.split('id="tnf"', 1)[1].split("</div>", 1)[0]
    if "LAC +10.5" not in tnf or "tier-card" not in tnf or "SF @ LAC" not in tnf or "WIN" not in tnf or "SF 31, LAC 21" not in tnf or "PENDING" in tnf:
        raise SystemExit("home TNF is not LAC +10.5 Card, WIN, SF 31, LAC 21")
    if "PHI" in tnf or "MIA" in tnf or "tier-bestbet" in tnf or "tier-lean" in tnf:
        raise SystemExit("home TNF highlight includes a model-only side or another tier")
    week_card = home.split('class="panel week-card"', 1)[1].split("</section>", 1)[0]
    if "<ul class=\"picks big\">" in week_card:
        raise SystemExit("home published a Best Bet list")
    if "No Best Bets this week" not in week_card or "No Leans this week." not in week_card:
        raise SystemExit("home does not say there are no Best Bets and no Leans")
    if "Saturday update: no Best Bets, no Leans - top plays NYJ -4.5, BUF -3, HOU -3.5" not in home:
        raise SystemExit("home is missing the Saturday headline")
    if "PHI +11.5" not in week_card.split("Model side only", 1)[-1]:
        raise SystemExit("home model-only note dropped PHI")
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">14-12-0</div><div class=\"rec-sub\">+2u &middot; 0 pending</div>",
        ">22-28-0</div><div class=\"rec-sub\">-6u &middot; 0 pending</div>",
        ">25-32-3</div><div class=\"rec-sub\">-7u &middot; 15 pending</div>",
        ">62-73-3</div><div class=\"rec-sub\">-11u &middot; 15 pending</div>",
    ):
        if needle not in box:
            raise SystemExit(f"home record box is missing {needle}")
    for needle in (
        stamp,
        "Thursday Dec 17, 2026 card",
        'id="card-as-of"',
        'id="tnf"',
        "LAC +10.5",
        "SF @ LAC",
        "SF \u221210.5",
        "Our Spread SF \u22128.3",
        "Gap 2.2",
        "Tuesday Dec 15 provisional market board: LAC +10.5, gap 2.0",
        "No Best Bets this week",
        "Thursday card: No Leans this week.",
        "Saturday update (Dec 19, 2026)",
        "Saturday update: no Best Bets, no Leans - top plays NYJ -4.5, BUF -3, HOU -3.5",
        "Thursday card. Preserved unchanged.",
        "PHI +11.5",
        "MIA +13.5",
        "Model side only, not a recommendation",
        recap,
        "PIT 9, JAX 27",
        "48-19-3",
        "JJ &amp; JF-1",
        "tied for 2nd",
        "Westgate SuperContest Week 15 selection sheet",
        "Tiers are confidence labels, not proven probabilities.",
        "Thursday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        "SF 31, LAC 21",
        "HOU \u22123.5",
        "Covered by 0.5.",
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    hero = card.split('id="tnf"', 1)[0]
    if "https://www.youtube.com/shorts/Px97aqAy3ng" not in hero or "Px97aqAy3ng" not in hero:
        raise SystemExit("Week 15 card hero is missing the Saturday Short")
    if "https://www.youtube.com/shorts/0Xcpz2yzVew" not in hero or "0Xcpz2yzVew" not in hero:
        raise SystemExit("Week 15 card hero dropped the Thursday Short")
    if "BQ5B6eK55KQ" in hero or "K7FP7elGkwE" in hero or "b57SmSZGz0M" in hero or "ODVM4-DEcr4" in hero:
        raise SystemExit("Week 15 card hero is showing a Short other than the Saturday Short")
    if "BQ5B6eK55KQ" not in card or "HIPPOBOY320-1 43-25-2" not in card or "NEOPOLITAN-1 43-26-1" not in card or "Contest-leader rows are not Vector picks" not in card:
        raise SystemExit("Week 15 card is missing the leaders Short")
    if 'id="week-15-saturday"' not in card:
        raise SystemExit("Week 15 card is missing the Saturday section")
    table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if table.count("PENDING") != 15 or table.count('res-win">WIN') != 1 or "LOSS" in table:
        raise SystemExit("Week 15 card table is not 15 pending rows plus the graded TNF win")
    for game, line, side, result in (
        ("SF @ LAC", "SF \u221210.5", "LAC +10.5", "WIN"),
        ("SEA @ PHI", "SEA \u221211.5", "PHI +11.5", "PENDING"),
        ("CHI @ BUF", "BUF \u22123", "BUF \u22123", "PENDING"),
        ("ATL @ WAS", "WAS \u22125.5", "ATL +5.5", "PENDING"),
        ("MIA @ GB", "GB \u221213.5", "MIA +13.5", "PENDING"),
        ("CIN @ CAR", "CIN \u22123.5", "CIN \u22123.5", "PENDING"),
        ("CLE @ NYG", "NYG \u22123", "NYG \u22123", "PENDING"),
        ("JAX @ HOU", "HOU \u22123.5", "JAX +3.5", "PENDING"),
        ("IND @ TEN", "TEN \u22121.5", "IND +1.5", "PENDING"),
        ("NO @ TB", "TB \u22126.5", "TB \u22126.5", "PENDING"),
        ("BAL @ PIT", "PIT \u22122.5", "BAL +2.5", "PENDING"),
        ("NYJ @ ARI", "NYJ \u22124.5", "NYJ \u22124.5", "PENDING"),
        ("DAL @ LAR", "LAR \u22123.5", "DAL +3.5", "PENDING"),
        ("DEN @ LV", "DEN \u22127", "LV +7", "PENDING"),
        ("DET @ MIN", "MIN \u22124.5", "MIN \u22124.5", "PENDING"),
        ("NE @ KC", "KC \u221210.5", "NE +10.5", "PENDING"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if line not in row or side not in row or "Card" not in row or result not in row:
            raise SystemExit(f"Week 15 card row {game} is missing {line}, {side}, Card, or {result}")
    phi_row = table.split("SEA @ PHI", 1)[-1].split("</tr>", 1)[0]
    mia_row = table.split("MIA @ GB", 1)[-1].split("</tr>", 1)[0]
    if "Model side only, not a recommendation" not in phi_row or "Model side only, not a recommendation" not in mia_row:
        raise SystemExit("PHI or MIA row is missing the model-side note")
    lac_row = table.split("SF @ LAC", 1)[-1].split("</tr>", 1)[0]
    if "Card star" not in lac_row:
        raise SystemExit("LAC row is missing the Card star note")
    bets_panel = card.split("Thursday card</h2>", 1)[1].split("</div>", 1)[0]
    if "PHI" in bets_panel or "MIA" in bets_panel:
        raise SystemExit("Best Bets panel lists a side")
    if "No Best Bets this week" not in bets_panel:
        raise SystemExit("Thursday card panel dropped the no Best Bets note")
    if "Week 15" in w14.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 14 archive hero picked up the Week 15 card")
    if "Thu Dec 10, 2026 8:30 AM PT" not in w14 or "Thursday Dec 10, 2026 card" not in w14:
        raise SystemExit("Week 14 archive lost the Thursday stamp")
    w14_table = w14.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if w14_table.count("PENDING") != 0 or w14_table.count('res-win">WIN') != 8 or w14_table.count('res-loss">LOSS') != 7:
        raise SystemExit("Week 14 archive table is not 8 wins and 7 losses")
    for game, side, result, score in (
        ("MIN @ NE", "NE +4.5", "WIN", "MIN 10, NE 9"),
        ("KC @ CIN", "CIN +2.5", "WIN", "KC 20, CIN 30"),
        ("LAR @ SF", "LAR +6.5", "LOSS", "LAR 12, SF 27"),
        ("NYG @ SEA", "SEA \u22127", "WIN", "NYG 10, SEA 38"),
        ("PIT @ JAX", "PIT +6.5", "LOSS", "PIT 9, JAX 27"),
        ("CHI @ MIA", "MIA +16.5", "WIN", "CHI 29, MIA 23"),
    ):
        row = w14_table.split(game, 1)[-1].split("</tr>", 1)[0]
        if side not in row or result not in row or score not in row:
            raise SystemExit(f"Week 14 archive row {game} is not {side} {result} {score}")
    if "Saturday update (Dec 12, 2026)" not in w14 or "WAS +2.5" not in w14 or "ODVM4-DEcr4" not in w14:
        raise SystemExit("Week 14 archive lost the Saturday update or the Thursday Short")
    if "Week 13 final 5-9-0" not in w14 or "45-17-3" not in w14:
        raise SystemExit("Week 14 archive lost the Week 13 recap or its leaders")
    if "Week 14" in w13_card:
        raise SystemExit("Week 13 archive card picked up a later week")
    if recap not in record or "PIT 9, JAX 27" not in record or "14-12-0" not in record or "62-73-3" not in record:
        raise SystemExit("record is missing the Week 14 final or the tracked totals")
    if "Week 15 card as of Thu Dec 17, 2026 8:50 AM PT" not in record or "48-19-3" not in record:
        raise SystemExit("record is missing the Week 15 stamp or the Week 14 leaders")
    graded_tbl = record.split("<h2>Graded picks</h2>", 1)[-1].split("<h2>Pending</h2>", 1)[0]
    if "SF@LAC" not in graded_tbl or "SF 31, LAC 21" not in graded_tbl or "WIN" not in graded_tbl.split("SF@LAC", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("record graded table is missing the SF@LAC win")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    if pending_tbl.count("PENDING") != 15 or "SF@LAC" in pending_tbl or "SEA@PHI" not in pending_tbl or "MIN@NE" in pending_tbl or "PIT@JAX" in pending_tbl:
        raise SystemExit("record pending table is not the 15 remaining Week 15 rows")
    if "Our Spread is the Week 15" not in live or "assets/live.js" not in live:
        raise SystemExit("live board is not the Week 15 card")
    spreads = json.load(open(os.path.join(OUT, "live-spreads.json"), encoding="utf-8"))
    if spreads.get("week") != 15 or len(spreads.get("games") or []) != 16:
        raise SystemExit("live-spreads.json is not the 16-game Week 15 card")
    by_mu = {(g["away_abbr"], g["home_abbr"]): g for g in spreads["games"]}
    if by_mu[("SF", "LAC")]["pick_label"] != "LAC +10.5" or by_mu[("SF", "LAC")]["tier"] != "Card":
        raise SystemExit("live board TNF is not LAC +10.5 Card")
    if by_mu[("SEA", "PHI")]["pick_label"] != "PHI +11.5" or by_mu[("MIA", "GB")]["pick_label"] != "MIA +13.5":
        raise SystemExit("live board dropped a model-only card side")
    if by_mu[("CHI", "BUF")]["pick_label"] != "BUF -3" or by_mu[("NE", "KC")]["pick_label"] != "NE +10.5":
        raise SystemExit("live board dropped BUF -3 or NE +10.5")
    saturday = card.split('id="week-15-saturday"', 1)[-1].split("</section>", 1)[0]
    sat_body = saturday.split("<tbody>", 1)[-1].split("</tbody>", 1)[0]
    if sat_body.count("<tr") != 16:
        raise SystemExit("Saturday card is not 16 rows")
    hou_sat = sat_body.split("JAX @ HOU", 1)[-1].split("</tr>", 1)[0]
    if "HOU \u22123.5" not in hou_sat or "JAX +3.5" not in hou_sat:
        raise SystemExit("Saturday HOU row is not HOU -3.5 against the Thursday JAX +3.5")
    lac_sat = sat_body.split("SF @ LAC", 1)[-1].split("</tr>", 1)[0]
    if "WIN" not in lac_sat or "SF 31, LAC 21" not in lac_sat or "LAC +10.5" not in lac_sat:
        raise SystemExit("Saturday SF row is not the graded LAC +10.5 win")
    print("OK week 15: Saturday update separate, TNF LAC +10.5 win, Thursday card unchanged, 15 pending, tracked 14-12 / 22-28 / 25-32-3 / 62-73-3")

def validate_week17():
    """Week 17 Thursday card is current. Week 16 stays the graded Wednesday-night archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w17 = open(os.path.join(OUT, "card-2026-w17.html"), encoding="utf-8").read()
    w16 = open(os.path.join(OUT, "card-2026-w16.html"), encoding="utf-8").read()
    w15 = open(os.path.join(OUT, "card-2026-w15.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    pending_gone = (
        "Week 17 card pending: the Week 17 contest selection sheet was not posted as of Tue Dec 29, 2026 morning PT.",
        "Week 17 power rankings are posted. The Week 17 card is not.",
        "No Week 17 picks, edges, or line comparisons are published here.",
        "Week 17 has no card in the repo",
    )
    for doc, name in ((home, "home"), (card, "card"), (live, "live"), (record, "record"), (w17, "week 17 archive")):
        for stale in pending_gone:
            if stale in doc:
                raise SystemExit(f"{name} still has {stale}")
    recap16 = "Week 16 final 16/16 at original Westgate lines, Wednesday Dec 23 card of record: full card 10-6-0, Best Bets 1-0-0 (KC +3 won, SF 9, KC 20), Leans 0-0-0, Card 9-6-0."
    provenance = "Westgate SuperContest Week 17 sheet, PDF created Wed Dec 30 11:36 AM PT"
    model_note = "Tuesday Dec 29 model with Wednesday Dec 30 injury and line estimates"
    for needle in (
        "Week 17",
        stamp_pt(today_pt()),
        "Thu Dec 31, 2026 morning PT",
        provenance,
        "BAL +10.5",
        "BAL @ CIN",
        "Thu Dec 31, 5:15 PM PT",
        "CIN -10.5",
        "Lean (downgraded)",
        "DAL -3",
        "HOU +3.5",
        "ATL +2.5",
        "DEN -2.5",
        "TEN +2.5",
        "ARI +5.5",
        "PHI +17",
        "model side only, never recommended",
        recap16,
        "NYG 10, DET 17",
        "NYG +5.5 lost",
        "11-5-0",
        "81-85-3",
        "82-85-3",
        "15-12-0",
        "22-28-0",
        "23-28-0",
        "43-44-3",
        "OFFICIAL Week 16 leader results",
        "LAMBDA LAMBDA LAMBDA-1",
        "52-25-3",
        "53.50 points",
        "JJ &amp; JF-1",
        "48-31-1",
        "48.50 points",
        "jeLX5LlkPlI",
        "Week 17 NFL AI Picks: BAL +10.5 Thursday (BAL @ CIN) | Week 16 Recap 10-6 #Shorts",
        model_note,
        "Entertainment only, not betting advice.",
        "Vector power rankings entering Week 17 (2026)",
        'id="rankings"',
        'id="tnf"',
        "Chidobe Awuzie",
        "Swayze Bozeman",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
        if needle not in card and needle not in ("Vector power rankings entering Week 17 (2026)", 'id="rankings"', stamp_pt(today_pt())):
            raise SystemExit(f"card is missing {needle}")
    if "card-2026-w16.html" not in card:
        raise SystemExit("Week 17 card does not link the Week 16 archive")
    if "Week 16 card pending" in home or "The Week 16 card is not." in home:
        raise SystemExit("home still says the Week 16 card is pending")
    tnf = home.split('id="tnf"', 1)[-1].split("</div>", 1)[0]
    if "BAL +10.5" not in tnf or "BAL @ CIN" not in tnf or "Lean (downgraded)" not in tnf or "approximately" not in tnf:
        raise SystemExit("home TNF block is not the BAL +10.5 Lean")
    if "WIN" not in tnf or "BAL 30, CIN 37" not in tnf:
        raise SystemExit("home TNF block is not the graded BAL +10.5 win")
    if "DAL -3" not in home or "Best Bet" not in home:
        raise SystemExit("home is missing the DAL -3 Best Bet")
    top = home.split('id="week-17-top5"', 1)[-1].split("</ol>", 1)[0]
    if "DAL" not in top or "HOU +3.5" not in top or "ATL +2.5" not in top or "DEN" not in top:
        raise SystemExit("home top picks are not DAL -3, HOU +3.5, ATL +2.5, DEN -2.5")
    if "MIN" in top or "PHI" in top or "TEN" in top or "ARI" in top:
        raise SystemExit("home top picks recommend a side that stays off the highlight list")
    table = home.split('id="week-17-card-table"', 1)[-1].split("</section>", 1)[0]
    if table.count("<tr") != 17:
        raise SystemExit("home Week 17 card table is not 16 games")
    if "Predicted score" in table and any(score in table for score in ("BAL 17", "CIN 24", "DAL 27")):
        raise SystemExit("Week 17 card invented a predicted score")
    for game, pick in (
        ("BAL @ CIN", "BAL +10.5"),
        ("WAS @ JAX", "WAS +6.5"),
        ("KC @ LAC", "KC"),
        ("NYG @ DAL", "DAL"),
        ("PHI @ SF", "PHI +17"),
        ("HOU @ GB", "HOU +3.5"),
        ("PIT @ TEN", "TEN +2.5"),
        ("LV @ ARI", "ARI +5.5"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if pick not in row and pick.replace("-", "\u2212") not in row and pick.replace("+", "+") not in row:
            raise SystemExit(f"Week 17 table is missing {pick} for {game}")
    phi_row = table.split("PHI @ SF", 1)[-1].split("</tr>", 1)[0]
    if "never recommended" not in phi_row:
        raise SystemExit("PHI +17 is not labeled never recommended")
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">15-12-0</div><div class=\"rec-sub\">+3u &middot; 1 pending</div>",
        ">23-28-0</div><div class=\"rec-sub\">-5u &middot; 0 pending</div>",
        ">43-44-3</div><div class=\"rec-sub\">-1u &middot; 14 pending</div>",
        ">82-85-3</div><div class=\"rec-sub\">-3u &middot; 15 pending</div>",
    ):
        if needle not in box:
            raise SystemExit(f"home record box is missing {needle}")
    if "Week 17 pending: 15 (1 Best Bet, 0 Lean, 14 Card)" not in home or "Week 17 pending: 15 (1 Best Bet, 0 Lean, 14 Card)" not in record:
        raise SystemExit("Week 17 pending count is missing")
    for doc, name in ((home, "home"), (card, "card"), (w17, "week 17 archive")):
        if "Saturday update (Jan 2, 2027)" not in doc or "Thursday Dec 31 card of record" not in doc:
            raise SystemExit(f"{name} is missing the Saturday update or the Thursday card of record label")
        sat = doc.split('id="week-17-saturday"', 1)[-1].split("</section>", 1)[0]
        sat_body = sat.split("<tbody>", 1)[-1].split("</tbody>", 1)[0]
        if sat_body.count("<tr") != 16:
            raise SystemExit(f"{name} Saturday card is not 16 rows")
        if "JAX -6.5" not in sat_body and "JAX \u22126.5" not in sat_body:
            raise SystemExit(f"{name} Saturday card is missing the JAX -6.5 side change")
        if "LAR -3.5" not in sat_body and "LAR \u22123.5" not in sat_body:
            raise SystemExit(f"{name} Saturday card is missing LAR -3.5")
        if "MIA +16.5" not in sat or "PHI +17" not in sat or "never recommended" not in sat:
            raise SystemExit(f"{name} Saturday card dropped a never-recommended model side")
        top_sat = sat.split("Top plays", 1)[-1].split("</ul>", 1)[0] if "Top plays" in sat else ""
        if "PHI" in top_sat or "MIA" in top_sat or "ARI" in top_sat:
            raise SystemExit(f"{name} Saturday top 5 recommends a model-only side")
    if "gHK5NDh6XWg" not in home or "gHK5NDh6XWg" not in card or "gHK5NDh6XWg" not in shorts:
        raise SystemExit("Week 17 Saturday Short is missing")
    if "Week 17 Saturday Short coming soon" in home or "Week 17 Saturday Short coming soon" in card or "Week 17 Saturday Short coming soon" in shorts:
        raise SystemExit("Week 17 Saturday Short placeholder is still on a current page")
    if "BAL 30, CIN 37" not in record or "82-85-3" not in record or "23-28-0" not in record:
        raise SystemExit("record is missing the BAL final or the updated tracked totals")
    if provenance not in card or "Thu Dec 31, 2026 morning PT" not in card:
        raise SystemExit("weekly card lost the Thursday stamp or the line provenance")
    if "yyVF0iTj6NE" in card.split('id="tnf"', 1)[0] or "0jJNacTcdY0" in card.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 17 card presents a Week 16 video as the Week 17 video")
    if "jeLX5LlkPlI" not in card or "Week 17 Thursday Short coming soon" in card:
        raise SystemExit("Week 17 card is missing the Thursday Short or still shows the placeholder")
    if "jeLX5LlkPlI" not in w17 or "Week 17 Thursday Short coming soon" in w17:
        raise SystemExit("Week 17 archive is missing the Thursday Short or still shows the placeholder")
    if "card-2026-w16.html" not in card:
        raise SystemExit("Week 17 card does not link the Week 16 archive")
    if "Wed Dec 23, 2026 ~9:00 PM PT" not in w16 or "10-6-0" not in w16 or "NYG 10, DET 17" not in w16:
        raise SystemExit("Week 16 archive lost the Wednesday-night stamp or the Monday final")
    if "Unofficial: Week 15 result" not in w16:
        raise SystemExit("Week 16 archive lost the unofficial Week 15 leader note")
    if "Week 17" in w16.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 16 archive hero picked up the Week 17 package")
    if "Thu Dec 17, 2026 8:50 AM PT" not in w15 or "NE 23, KC 20" not in w15:
        raise SystemExit("Week 15 archive lost the Thursday stamp or the Monday final")
    if recap16 not in record or "81-85-3" not in record or "43-44-3" not in record:
        raise SystemExit("record is missing the Week 16 recap or the tracked totals")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    if pending_tbl.count("PENDING") != 15 or "BAL@CIN" in pending_tbl or "HOU@GB" not in pending_tbl:
        raise SystemExit("record pending table is not the 15 remaining Week 17 rows")
    if "NYG@DET" in pending_tbl:
        raise SystemExit("record pending table still lists a Week 16 row")
    if "Our Spread is the Week 17" not in live or "assets/live.js" not in live:
        raise SystemExit("live board is not the Week 17 card")
    rank = json.load(open(os.path.join(DATA, "rankings", "2026-w17.json")))
    if rank.get("status"):
        raise SystemExit("Week 17 rankings still carry a pending status")
    if rank["rows"][0]["team"] != "BUF" or rank["rows"][-1]["team"] != "ARI":
        raise SystemExit("Week 17 rankings were rewritten")
    card17 = json.load(open(os.path.join(DATA, "weeks", "2026-w17.json"), encoding="utf-8"))
    if card17.get("as_of") != "Thu Dec 31, 2026 morning PT" or card17.get("line_source") != provenance:
        raise SystemExit("Week 17 card stamp or line provenance changed")
    if card17.get("video_url") != "https://www.youtube.com/shorts/jeLX5LlkPlI":
        raise SystemExit("Week 17 card video slot is not the Thursday Short")
    if (card17.get("short") or {}).get("youtube_url") != "https://www.youtube.com/shorts/jeLX5LlkPlI":
        raise SystemExit("Week 17 card Short title slot is not the Thursday Short")
    if card17.get("short_placeholder"):
        raise SystemExit("Week 17 Short placeholder is still set")
    saturday = card17.get("saturday_update") or {}
    if saturday.get("title") != "Saturday update (Jan 2, 2027)" or saturday.get("video_url") != "https://www.youtube.com/shorts/gHK5NDh6XWg" or saturday.get("video_placeholder"):
        raise SystemExit("Week 17 Saturday update title or Saturday Short changed")
    if [g["pick"] for g in card17["games"]] != ["BAL +10.5", "WAS +6.5", "KC -7.5", "TB +3.5", "MIN -4.5", "TEN +2.5", "DAL -3", "BUF -16.5", "CLE -4.5", "ATL +2.5", "SEA -3.5", "ARI +5.5", "DET +5.5", "PHI +17", "DEN -2.5", "HOU +3.5"]:
        raise SystemExit("Week 17 Thursday picks were rewritten")
    if len(card17.get("games") or []) != 16 or any(g.get("predicted_score") for g in card17["games"]):
        raise SystemExit("Week 17 card is not 16 games or invented a predicted score")
    if [g["pick"] for g in card17["games"] if g.get("tier") == "Best Bet"] != ["DAL -3"]:
        raise SystemExit("Week 17 Best Bet is not DAL -3")
    if card17["games"][0]["pick"] != "BAL +10.5" or card17["games"][0]["tier"] != "Lean (downgraded)":
        raise SystemExit("Week 17 TNF is not BAL +10.5 Lean (downgraded)")
    if [g.get("date") for g in card17["games"] if str(g.get("date") or "").startswith("2027-")] != [
        "2027-01-02", "2027-01-02", "2027-01-03", "2027-01-03", "2027-01-03", "2027-01-03",
        "2027-01-03", "2027-01-03", "2027-01-03", "2027-01-03", "2027-01-03", "2027-01-03",
        "2027-01-03", "2027-01-03", "2027-01-04",
    ]:
        raise SystemExit("Week 17 game dates do not cross into 2027")
    if "<title>AI Picks Week 17 2026 |" not in ai or "Grok: No answer this week." not in ai:
        raise SystemExit("AI page is not the Week 17 board")
    if "All 16 games are pending." not in ai or "Final:" in ai.split('id="scoreboard"', 1)[0]:
        raise SystemExit("Week 17 AI board was graded")
    grok_reason = "Grok was given the identical prompt (free Fast mode; its Auto, Expert and Heavy modes require a paid plan on this account). The first attempt stopped after about 11 minutes with no answer. On the one retry it answered but declined to pick any game, saying it could not verify the data the method needs. No Grok picks are shown or graded for Week 17."
    if grok_reason not in ai:
        raise SystemExit("AI page hid the Grok-missing notice")
    board = json.load(open(os.path.join(DATA, "ai-picks", "2026-w17.json"), encoding="utf-8"))
    if board.get("partial") is not True or board.get("week") != 17:
        raise SystemExit("Week 17 AI file was rewritten")
    if (board.get("vector") or {}).get("pick5") != ["DAL -3", "HOU +3.5", "ATL +2.5", "MIN -4.5", "DEN -2.5"]:
        raise SystemExit("Vector Week 17 AI top 5 was rewritten")
    w17_ai = open(os.path.join(OUT, "ai-picks-2026-w17.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 17 2026 archive |" not in w17_ai or "All 16 games are pending." not in w17_ai:
        raise SystemExit("Week 17 AI archive was not written")
    w16_ai = open(os.path.join(OUT, "ai-picks-2026-w16.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 16 2026 archive |" not in w16_ai or "Gemini: No answer this week." not in w16_ai:
        raise SystemExit("Week 16 AI archive was rewritten")
    for vid in ("jeLX5LlkPlI", "04Y_tiJnsbM", "yyVF0iTj6NE", "0jJNacTcdY0", "BQ5B6eK55KQ", "Px97aqAy3ng", "0Xcpz2yzVew"):
        if vid not in shorts:
            raise SystemExit(f"shorts page dropped {vid}")
    if shorts.find("gHK5NDh6XWg") > shorts.find("jeLX5LlkPlI") or shorts.find("jeLX5LlkPlI") > shorts.find("04Y_tiJnsbM") or shorts.find("04Y_tiJnsbM") > shorts.find("yyVF0iTj6NE") or shorts.find("yyVF0iTj6NE") > shorts.find("0jJNacTcdY0"):
        raise SystemExit("Week 17 Saturday Short is not ahead of the Thursday Short and the Week 16 Shorts")
    if 'data-yt="gHK5NDh6XWg"' not in home or 'data-yt="jeLX5LlkPlI"' in home or 'data-yt="04Y_tiJnsbM"' in home:
        raise SystemExit("home Latest Short is not the Week 17 Saturday Short")
    if "Week 17 Thursday Short coming soon" in home or "Week 17 Thursday Short coming soon" in card or "Week 17 Thursday Short coming soon" in shorts:
        raise SystemExit("Week 17 Short placeholder is still on a current page")
    listed = json.load(open(os.path.join(DATA, "shorts.json"), encoding="utf-8"))["shorts"]
    if "gHK5NDh6XWg" not in (listed[0].get("youtube_url") or "") or listed[0].get("date") != "2027-01-02" or int(listed[0].get("week") or 0) != 17:
        raise SystemExit("shorts.json does not lead with the Week 17 Saturday Short")
    if "jeLX5LlkPlI" not in (listed[1].get("youtube_url") or "") or listed[1].get("date") != "2026-12-31":
        raise SystemExit("shorts.json dropped the Week 17 Thursday Short")
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    if "https://www.vectorpicks.com/card-2026-w17.html" not in sitemap or "https://www.vectorpicks.com/card-2026-w16.html" not in sitemap:
        raise SystemExit("sitemap is missing a Week 17 or Week 16 card archive")
    card16 = json.load(open(os.path.join(DATA, "weeks", "2026-w16.json"), encoding="utf-8"))
    if card16["games"][15]["pick"] != "NYG +5.5" or card16["games"][13]["tier"] != "Best Bet":
        raise SystemExit("Wednesday-night card picks or tiers were rewritten")
    if "Unofficial: Week 15 result" not in ((card16.get("westgate_leaders") or {}).get("status") or ""):
        raise SystemExit("Week 16 card lost the unofficial Week 15 leader note")
    low = (home + card + ai + shorts).lower().replace("webmanifest", "")
    for bad in ("draftkings", "fanduel", "betmgm", "bet365", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "lineup field", "splash", "bman"):
        if bad in low:
            raise SystemExit(f"a current page names a source or phrase that stays off the site: {bad}")
    print("OK week 17: Saturday update separate, TNF BAL +10.5 win, Thursday card unchanged, 15 pending, tracked 15-12 / 23-28 / 43-44-3 / 82-85-3")


def validate_week16():
    """Week 16 Wednesday-night card is current. Week 15 stays the graded Thursday archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w16 = open(os.path.join(OUT, "card-2026-w16.html"), encoding="utf-8").read()
    w15 = open(os.path.join(OUT, "card-2026-w15.html"), encoding="utf-8").read()
    w14 = open(os.path.join(OUT, "card-2026-w14.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    pending_gone = (
        "Week 16 card pending: the Westgate SuperContest Week 16 selection sheet was not posted as of Tue Dec 22, 2026 9:05 AM PT.",
        "The Week 16 card is not.",
        "Week 16 power rankings are posted. The Week 16 card is not.",
        "No Week 16 picks, edges, or line comparisons are published here.",
        "{{YOUTUBE_SHORT_URL}}",
        "{{TIKTOK_URL}}",
    )
    for doc, name in ((home, "home"), (card, "card"), (live, "live"), (record, "record"), (ai, "ai"), (shorts, "shorts"), (w16, "week 16 archive")):
        for stale in pending_gone:
            if stale in doc:
                raise SystemExit(f"{name} still has {stale}")
    for needle in (
        "Week 16",
        stamp_pt(today_pt()),
        "Wed Dec 23, 2026 ~9:00 PM PT",
        "HOU -7",
        "KC +3",
        "NO \u22126.5",
        "PIT +3",
        "BAL \u22122.5",
        "SEA \u22123.5",
        "model side only, never recommended",
        "MIA +4",
        "DAL +3.5",
        "Week 15 final 10-6-0 (no Best Bets)",
        "NE 23, KC 20",
        "NE +10.5 won",
        "Unofficial",
        "Vector power rankings entering Week 16 (2026)",
        "movement vs. Week 15 Tuesday",
        'id="rankings"',
        "No byes in Week 16.",
        "14-12-0",
        "22-28-0",
        "36-40-3",
        "73-81-3",
        "Week 16 pending: 12 (1 Best Bet, 11 Card)",
        "Saturday update (Dec 26, 2026)",
        "Saturday update: Best Bet KC +3; Picks NO -6.5, PIT +3, LV -3, BAL -2.5, CIN -7",
        "HOU 17, PHI 13",
        "Wednesday-night card",
        "NYG +5.5",
        "DET -5.5",
        "04Y_tiJnsbM",
        "Week 16 Westgate SuperContest Top 5 Leaders",
        "Steelers and Raiders on 3 of 5",
        "NEOPOLITAN-1 (46-28-1)",
        "PIT +3 and LV -3 (3 of 5 each)",
        "Contest-leader rows are not Vector picks",
        "yyVF0iTj6NE",
        "Also this week",
        "https://www.youtube.com/shorts/yyVF0iTj6NE",
        "https://www.youtube.com/shorts/0jJNacTcdY0",
        "Entertainment only, not betting advice.",
        "Westgate line",
        "Predicted score",
        "HOU 22, PHI 14",
        "SF 22, KC 26",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    if 'id="week-16-status"' in home or "Schedule, no sides" in home:
        raise SystemExit("home still shows the Week 16 pending status block")
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">14-12-0</div><div class=\"rec-sub\">+2u &middot; 1 pending</div>",
        ">22-28-0</div><div class=\"rec-sub\">-6u &middot; 0 pending</div>",
        ">36-40-3</div><div class=\"rec-sub\">-4u &middot; 11 pending</div>",
        ">73-81-3</div><div class=\"rec-sub\">-8u &middot; 12 pending</div>",
    ):
        if needle not in box:
            raise SystemExit(f"home record box is missing {needle}")
    rank = json.load(open(os.path.join(DATA, "rankings", "2026-w16.json")))
    if rank["rows"][0]["team"] != "SEA" or rank["rows"][0]["rating"] != 6.2 or rank["rows"][-1]["team"] != "ARI" or rank["rows"][-1]["rating"] != -13.0:
        raise SystemExit("Week 16 rankings are not SEA 6.2 through ARI -13.0")
    if rank.get("byes") != [] or len(rank.get("games") or []) != 16:
        raise SystemExit("Week 16 schedule or byes changed")
    if rank.get("status"):
        raise SystemExit("Week 16 rankings still carry a pending status")
    table = home.split('id="week-16-card-table"', 1)[-1].split("</section>", 1)[0]
    if table.count("<tr") != 17:
        raise SystemExit("home Week 16 card table is not 16 games")
    for game, line, our, pick, edge, score in (
        ("HOU @ PHI", "HOU \u22127", "HOU \u22128.5", "HOU \u22127", "1.46", "HOU 22, PHI 14"),
        ("GB @ CHI", "CHI \u22123.5", "CHI \u22122.9", "GB +3.5", "0.6", "GB 23, CHI 26"),
        ("BUF @ DEN", "BUF \u22123", "BUF \u22122.1", "DEN +3", "0.9", "BUF 27, DEN 25"),
        ("LAR @ SEA", "SEA \u22123.5", "SEA \u22125.5", "SEA \u22123.5", "1.9", "LAR 18, SEA 23"),
        ("CIN @ IND", "CIN \u22127", "CIN \u22128.3", "CIN \u22127", "1.2", "CIN 31, IND 23"),
        ("WAS @ MIN", "MIN \u22127", "MIN \u22127.0", "WAS +7", "0.0", "WAS 18, MIN 24"),
        ("TB @ ATL", "TB \u22123", "TB \u22121.8", "ATL +3", "1.2", "TB 22, ATL 20"),
        ("CAR @ PIT", "CAR \u22123", "PIT \u22120.2", "PIT +3", "3.2", "CAR 21, PIT 22"),
        ("ARI @ NO", "NO \u22126.5", "NO \u22129.9", "NO \u22126.5", "3.4", "ARI 17, NO 27"),
        ("CLE @ BAL", "BAL \u22122.5", "BAL \u22124.7", "BAL \u22122.5", "2.2", "CLE 18, BAL 23"),
        ("LAC @ MIA", "LAC \u22124", "LAC \u22123.0", "MIA +4", "1.0", "LAC 22, MIA 19"),
        ("NE @ NYJ", "NYJ \u22121.5", "NYJ \u22121.6", "NYJ \u22121.5", "0.1", "NE 20, NYJ 22"),
        ("TEN @ LV", "LV \u22123", "LV \u22123.4", "LV \u22123", "0.4", "TEN 24, LV 28"),
        ("SF @ KC", "SF \u22123", "KC \u22123.0", "KC +3", "6.0", "SF 22, KC 26"),
        ("JAX @ DAL", "JAX \u22123.5", "JAX \u22120.6", "DAL +3.5", "3.0", "JAX 28, DAL 27"),
        ("NYG @ DET", "DET \u22125.5", "DET \u22125.5", "NYG +5.5", "0.1", "NYG 23, DET 28"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if line not in row or our not in row or pick not in row or edge not in row or score not in row:
            raise SystemExit(f"home Week 16 row {game} is missing {line}, {our}, {pick}, {edge}, or {score}")
    mia_row = table.split("LAC @ MIA", 1)[-1].split("</tr>", 1)[0]
    dal_row = table.split("JAX @ DAL", 1)[-1].split("</tr>", 1)[0]
    if "model side only, never recommended" not in mia_row or "model side only, never recommended" not in dal_row:
        raise SystemExit("MIA or DAL row is missing the model-side label")
    kc_row = table.split("SF @ KC", 1)[-1].split("</tr>", 1)[0]
    if "Best Bet" not in kc_row:
        raise SystemExit("KC +3 is not the Best Bet")
    card_table = card.split('id="week-16-card-table"', 1)[-1].split("</section>", 1)[0]
    if card_table.count("<tr") != 17 or "HOU \u22127" not in card_table or "KC +3" not in card_table:
        raise SystemExit("weekly card is not the Week 16 Wednesday-night card")
    if "yyVF0iTj6NE" not in card or "Latest Short" not in card:
        raise SystemExit("weekly card is missing the Week 16 Saturday Short")
    if "0jJNacTcdY0" not in card:
        raise SystemExit("weekly card dropped the Wednesday-night Short")
    hero = card.split('id="tnf"', 1)[0]
    if "04Y_tiJnsbM" in hero or "BQ5B6eK55KQ" in hero:
        raise SystemExit("Week 16 card hero is showing a Short other than the Saturday Short")
    if "04Y_tiJnsbM" not in card or "NEOPOLITAN-1 (46-28-1)" not in card or "Contest-leader rows are not Vector picks" not in card:
        raise SystemExit("Week 16 card is missing the leaders Short")
    if 'data-yt="04Y_tiJnsbM"' not in home or 'data-yt="yyVF0iTj6NE"' in home or 'data-yt="0jJNacTcdY0"' in home or 'data-yt="BQ5B6eK55KQ"' in home:
        raise SystemExit("home latest Short is not the Week 16 leaders Short")
    short_panel = home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    caption = short_panel.split('<p class="muted">', 1)[1].split("</p>", 1)[0]
    if caption != "Week 16 Westgate SuperContest Top 5 Leaders | Steelers and Raiders on 3 of 5 #Shorts":
        raise SystemExit("home Latest Short title is not the Week 16 leaders Short")
    for bad in ("spread", "odds", "vegas", "best bet", "21+"):
        if bad in caption.lower():
            raise SystemExit(f"leaders Short title includes {bad}")
    if "Also this week" not in short_panel or "https://www.youtube.com/shorts/yyVF0iTj6NE" not in short_panel or "https://www.youtube.com/shorts/0jJNacTcdY0" not in short_panel:
        raise SystemExit("home dropped the Saturday Short or the Wednesday-night Short")
    also = short_panel.split("Also this week", 1)[1]
    if also.find("yyVF0iTj6NE") > also.find("0jJNacTcdY0"):
        raise SystemExit("Also this week is not the Saturday Short, then the Wednesday-night Short")
    if "Saturday update (Dec 26, 2026)" not in card or "Wednesday-night card" not in card:
        raise SystemExit("weekly card is missing the Saturday update or the Wednesday-night card label")
    if "NYG +5.5" not in card.split('id="week-16-card-table"', 1)[-1]:
        raise SystemExit("Wednesday-night card lost NYG +5.5")
    if "Thu Dec 17, 2026 8:50 AM PT" not in w15 or "NE 23, KC 20" not in w15 or "10-6-0" not in w15:
        raise SystemExit("Week 15 archive lost the Thursday stamp or the Monday final")
    if "Week 16" in w15.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 15 archive hero picked up the Week 16 package")
    w15_table = w15.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if w15_table.count('res-win">WIN') != 10 or w15_table.count('res-loss">LOSS') != 6:
        raise SystemExit("Week 15 archive table is not 10 wins and 6 losses")
    if "Week 15" in w14.split('id="tnf"', 1)[0]:
        raise SystemExit("Week 14 archive hero picked up the Week 15 card")
    if "Week 15 final 10-6" not in record or "NE 23, KC 20" not in record or "73-81-3" not in record or "36-40-3" not in record:
        raise SystemExit("record is missing the Week 15 final or the tracked totals")
    if "Week 16 pending: 12 (1 Best Bet, 11 Card)" not in record:
        raise SystemExit("record is missing the Week 16 pending line")
    graded_tbl = record.split("<h2>Graded picks</h2>", 1)[-1].split("<h2>Pending</h2>", 1)[0]
    if "NE@KC" not in graded_tbl or "NE 23, KC 20" not in graded_tbl or "WIN" not in graded_tbl.split("NE@KC", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("record graded table is missing the NE@KC win")
    for game, score, mark in (("HOU@PHI", "HOU 17, PHI 13", "LOSS"), ("GB@CHI", "GB 19, CHI 21", "WIN"), ("BUF@DEN", "BUF 24, DEN 20", "LOSS"), ("LAR@SEA", "LAR 13, SEA 20", "WIN")):
        row = graded_tbl.split(game, 1)[-1].split("</tr>", 1)[0]
        if score not in row or mark not in row:
            raise SystemExit(f"record graded table is missing {game} {mark}")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    if pending_tbl.count("PENDING") != 12 or "HOU@PHI" in pending_tbl or "SF@KC" not in pending_tbl or "KC +3" not in pending_tbl:
        raise SystemExit("record pending table is not the 12 remaining Week 16 rows")
    if "Best Bet" not in pending_tbl.split("SF@KC", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("record pending KC row is not the Best Bet")
    if "Our Spread is the Week 16" not in live or "assets/live.js" not in live:
        raise SystemExit("live board is not the Week 16 card")
    if "Week 16 has no card in the repo" in live:
        raise SystemExit("live board is still the Week 16 gap page")
    if "<title>AI Picks Week 16 2026 |" not in ai or "<title>AI Picks Week 16 2026 archive |" in ai:
        raise SystemExit("AI page title is not the Week 16 board")
    for needle in (
        "Wed Dec 23, 2026",
        "Westgate line",
        "Westgate SuperContest Week 16",
        "Partial board.",
        "Gemini, Grok did not answer. Nothing was filled in.",
        "Gemini: No answer this week.",
        "Grok: No answer this week.",
        "currently supported in your country",
        "finish responding",
        "two of four AIs with usable picks",
        "2 chatbots who answered",
        "All 16 games are pending.",
        "Every-game sides (Wednesday-night card)",
        "Wednesday-night card top 5 (KC +3 Best Bet; DAL +3.5 and MIA +4 model sides only, excluded)",
        "KC +3",
        "NO \u22126.5",
        "PIT +3",
        "BAL \u22122.5",
        "SEA \u22123.5",
        "NYJ \u22121.5",
        "ai-picks-2026-w16.html",
        "ai-picks-2026-w15.html",
    ):
        if needle not in ai:
            raise SystemExit(f"AI page is missing {needle}")
    if "Every-game sides (provisional)" in ai or "Provisional top 5 (KC +3 provisional Best Bet" in ai:
        raise SystemExit("AI page still calls the Vector card provisional")
    if "Final:" in ai.split('id="scoreboard"', 1)[0]:
        raise SystemExit("Week 16 AI board graded a game that is not final")
    grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S)
    if not grid or "Westgate line" not in grid.group(0):
        raise SystemExit("Week 16 AI grid is missing")
    game_rows = re.findall(r'<tr><td class="game">.*?</tr>', grid.group(0), re.S)
    if len(game_rows) != 16:
        raise SystemExit(f"Week 16 AI grid has {len(game_rows)} games, expected 16")
    nyj = next(row for row in game_rows if "NE @ NYJ" in row)
    vec_cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', nyj, re.S)
    if not vec_cell or "NYJ" not in vec_cell.group(1) or "NE +1.5" in vec_cell.group(1):
        raise SystemExit("AI Vector side for NE @ NYJ is not NYJ -1.5")
    claude_cell = re.search(r'<td data-l="Claude"[^>]*>(.*?)</td>', nyj, re.S)
    chat_cell = re.search(r'<td data-l="ChatGPT"[^>]*>(.*?)</td>', nyj, re.S)
    if not claude_cell or "NE +1.5" not in claude_cell.group(1) or not chat_cell or "NE +1.5" not in chat_cell.group(1):
        raise SystemExit("AI chatbot sides for NE @ NYJ were changed")
    for row in game_rows:
        for missing_name, reason_bit in (("Gemini", "regional availability block"), ("Grok", "finish responding")):
            cell = re.search(rf'<td data-l="{missing_name}"[^>]*>(.*?)</td>', row, re.S)
            bold = re.search(r"<b>(.*?)</b>", cell.group(1) if cell else "", re.S)
            bold_text = re.sub(r"<[^>]+>", "", bold.group(1) if bold else "").strip()
            if not cell or bold_text != "No answer this week" or reason_bit not in cell.group(1):
                raise SystemExit(f"A {missing_name} cell was hidden or filled in with a pick")
    board = json.load(open(os.path.join(DATA, "ai-picks", "2026-w16.json"), encoding="utf-8"))
    if board.get("partial") is not True or [a.get("id") for a in board.get("ais") or []] != ["claude", "chatgpt"]:
        raise SystemExit("Week 16 AI board is not the Claude and ChatGPT partial board")
    if [m.get("id") for m in (board.get("missing_ais") or [])] != ["gemini", "grok"]:
        raise SystemExit("Week 16 file is not the Gemini-and-Grok missing board")
    if board["ais"][0]["sides"]["NE@NYJ"].get("pick") != "NE +1.5" or board["ais"][1]["sides"]["NE@NYJ"].get("pick") != "NE +1.5":
        raise SystemExit("A Week 16 chatbot side was rewritten")
    if board["ais"][0].get("pick5") != ["ATL +3", "MIA +4", "HOU -7", "IND +7", "MIN -7"]:
        raise SystemExit("Claude top 5 was rewritten")
    if board["ais"][1].get("pick5") != ["MIA +4", "CLE +2.5", "ATL +3", "ARI +6.5", "DEN +3"]:
        raise SystemExit("ChatGPT top 5 was rewritten")
    vec = board.get("vector") or {}
    if vec.get("sides", {}).get("NE@NYJ") != "NYJ -1.5" or vec.get("pick5") != ["KC +3", "NO -6.5", "PIT +3", "BAL -2.5", "SEA -3.5"]:
        raise SystemExit("Vector Week 16 side or top 5 was not updated")
    if "provisional" in (vec.get("lean_label") or "").lower() or "provisional" in (vec.get("pick5_label") or "").lower():
        raise SystemExit("Vector labels are still provisional")
    if board.get("graded") is not False or board.get("results"):
        raise SystemExit("Week 16 stored a result before any game is final")
    card16 = json.load(open(os.path.join(DATA, "weeks", "2026-w16.json"), encoding="utf-8"))
    if card16.get("video_url") != "https://www.youtube.com/shorts/0jJNacTcdY0":
        raise SystemExit("Week 16 card video is not the public Short")
    if card16.get("tiktok_url"):
        raise SystemExit("Week 16 card has a TikTok URL before the video is public")
    low = (home + card + ai + shorts).lower().replace("webmanifest", "")
    for bad in ("draftkings", "fanduel", "betmgm", "bet365", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "lineup field", "splash", "bman", "bottom-5"):
        if bad in low:
            raise SystemExit(f"a current page names a source or phrase that stays off the site: {bad}")
    w16_ai = open(os.path.join(OUT, "ai-picks-2026-w16.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 16 2026 archive |" not in w16_ai or "All 16 games are pending." not in w16_ai or "Gemini: No answer this week." not in w16_ai or "Grok: No answer this week." not in w16_ai:
        raise SystemExit("Week 16 AI archive was not written")
    if "NYJ" not in w16_ai.split("NE @ NYJ", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("Week 16 AI archive Vector side is not NYJ -1.5")
    w15_ai = open(os.path.join(OUT, "ai-picks-2026-w15.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 15 2026 archive |" not in w15_ai or "All 16 games are pending." not in w15_ai or "Grok: No answer this week." not in w15_ai:
        raise SystemExit("Week 15 AI archive was rewritten")
    if "Final:" in w15_ai:
        raise SystemExit("Week 15 AI archive was graded from this package")
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    if "https://www.vectorpicks.com/ai-picks-2026-w16.html" not in sitemap or "https://www.vectorpicks.com/card-2026-w16.html" not in sitemap:
        raise SystemExit("sitemap is missing a Week 16 archive")
    for vid in ("04Y_tiJnsbM", "yyVF0iTj6NE", "0jJNacTcdY0", "BQ5B6eK55KQ", "Px97aqAy3ng", "0Xcpz2yzVew", "K7FP7elGkwE", "b57SmSZGz0M", "ODVM4-DEcr4"):
        if vid not in shorts:
            raise SystemExit(f"shorts page dropped {vid}")
    if shorts.find("04Y_tiJnsbM") > shorts.find("yyVF0iTj6NE"):
        raise SystemExit("Week 16 leaders Short is not ahead of the Saturday Short")
    if shorts.find("yyVF0iTj6NE") > shorts.find("0jJNacTcdY0"):
        raise SystemExit("Week 16 Saturday Short is not ahead of the Wednesday-night Short")
    if shorts.find("0jJNacTcdY0") > shorts.find("BQ5B6eK55KQ"):
        raise SystemExit("Week 16 Wednesday-night Short is not ahead of the Week 15 leaders Short")
    if "tiktok.com" in shorts.split("0jJNacTcdY0", 1)[-1].split("BQ5B6eK55KQ", 1)[0].lower():
        raise SystemExit("Week 16 Short block linked TikTok before the video is public")
    for needle in (
        "Week 16 Westgate SuperContest Top 5 Leaders",
        "Steelers and Raiders on 3 of 5",
        "NEOPOLITAN-1 (46-28-1)",
        "LAMBDA LAMBDA LAMBDA-1 49-23-3",
        "WAGS45-4 46-27-2",
        "RIGGED NFL-1 46-27-2",
        "PIT +3 and LV -3 (3 of 5 each)",
        "BUF -3 (2 of 5, won Friday)",
        "WAS 17-10",
        "CHI 21-19",
        "Sunday Nov 8, 2026 unofficial snapshot",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing {needle}")
    listed = json.load(open(os.path.join(DATA, "shorts.json")))["shorts"]
    leaders_title_w16 = "Week 16 Westgate SuperContest Top 5 Leaders | Steelers and Raiders on 3 of 5 #Shorts"
    if "04Y_tiJnsbM" not in (listed[0].get("youtube_url") or "") or listed[0].get("date") != "2026-12-27" or int(listed[0].get("week") or 0) != 16:
        raise SystemExit("shorts.json does not lead with the Week 16 leaders Short")
    if listed[0].get("title") != leaders_title_w16:
        raise SystemExit("Week 16 leaders Short title does not match")
    leaders_note_w16 = listed[0].get("note") or ""
    for needle in (
        "NEOPOLITAN-1 (46-28-1)",
        "LAMBDA LAMBDA LAMBDA-1 49-23-3",
        "HAWAIIAN HAMMAH-2 47-26-2",
        "ALL NEVADA TRENDS-1 47-26-2",
        "WAGS45-4 46-27-2",
        "RIGGED NFL-1 46-27-2",
        "PIT +3 and LV -3 (3 of 5 each)",
        "CLE +2.5 and NYJ -1.5 (2 of 5 each)",
        "Vector DEN +3, Card",
        "Vector BAL -2.5, Pick",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
    ):
        if needle not in leaders_note_w16:
            raise SystemExit(f"Week 16 leaders Short note is missing {needle}")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "oddstrader", "splash", "bman"):
        if bad in leaders_note_w16.lower() or bad in leaders_title_w16.lower():
            raise SystemExit(f"Week 16 leaders Short names a source that stays off the site: {bad}")
    if "yyVF0iTj6NE" not in (listed[1].get("youtube_url") or "") or listed[1].get("date") != "2026-12-26" or int(listed[1].get("week") or 0) != 16:
        raise SystemExit("shorts.json Week 16 Saturday Short is not second")
    if "0jJNacTcdY0" not in (listed[2].get("youtube_url") or "") or listed[2].get("date") != "2026-12-23" or int(listed[2].get("week") or 0) != 16:
        raise SystemExit("shorts.json Week 16 Wednesday-night Short is not third")
    if listed[0].get("date") <= listed[1].get("date"):
        raise SystemExit("Week 16 leaders Short is not dated after the Saturday Short")
    sat = card16.get("saturday_update") or {}
    if sat.get("title") != "Saturday update (Dec 26, 2026)" or len(sat.get("card") or []) != 16:
        raise SystemExit("Week 16 Saturday update is missing or is not 16 rows")
    if "yyVF0iTj6NE" not in (sat.get("video_url") or ""):
        raise SystemExit("Week 16 Saturday Short is not yyVF0iTj6NE")
    if sat.get("leaders_video_url") != listed[0].get("youtube_url") or sat.get("leaders_video_title") != leaders_title_w16:
        raise SystemExit("Week 16 card is missing the leaders Short link")
    if "NEOPOLITAN-1 (46-28-1)" not in (sat.get("leaders_video_note") or "") or "Contest-leader rows are not Vector picks" not in (sat.get("leaders_video_note") or "") or "Entertainment only, not betting advice" not in (sat.get("leaders_video_note") or ""):
        raise SystemExit("Week 16 leaders note is missing the supplied records")
    if card16["games"][15]["pick"] != "NYG +5.5" or card16["games"][4]["tier"] != "Card":
        raise SystemExit("Wednesday-night card picks or tiers were rewritten")
    print("OK week 16: leaders Short is first, Saturday update separate, 2-2 through Friday, Wednesday-night card unchanged, 12 pending, tracked 14-12 / 22-28 / 36-40-3 / 73-81-3")


def validate_week14():
    """Week 15 Thursday card is current. Week 14 stays the graded Thursday archive."""
    if int(nfl_week(today_pt()) or 0) >= 15:
        validate_week15()
    else:
        _validate_week14_pages()
    _validate_ai_shorts_rankings()

def _validate_week14_pages():
    """Week 14 Thursday card is current. Week 13 stays the graded Thursday archive."""
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    w13_card = open(os.path.join(OUT, "card-2026-w13.html"), encoding="utf-8").read()
    w12_card = open(os.path.join(OUT, "card-2026-w12.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    w13_ai = open(os.path.join(OUT, "ai-picks-2026-w13.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    final13 = "Week 13 final 5-9 (Best Bets 0-1, Leans 1-2, Card 4-6)."
    explicit = "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0)."
    stamp = "Thu Dec 10, 2026 8:30 AM PT"
    status = "Week 14 card pending: the Westgate SuperContest Week 14 sheet was not posted as of Tue Dec 8, 2026 8:55 AM PT."
    for needle in (
        "Week 14",
        stamp_pt(today_pt()),
        stamp,
        "Thursday Dec 10, 2026 card",
        'id="tnf"',
        "NE +4.5",
        "Lean",
        "MIN @ NE",
        "Thu Dec 10, 5:15 PM PT",
        "MIN \u22124.5",
        "Our Spread MIN \u22120.5",
        "Gap 4.0",
        "never a Best Bet",
        "Tommy DeVito",
        "Tuesday Dec 8 provisional market board: NE +4.5, Lean, gap 3.1",
        'id="changes-since-tuesday"',
        "Westgate SuperContest Week 14 selection sheet",
        "10:09 AM PT",
        "PROVISIONAL market board",
        "CIN +2.5",
        "LAR +6.5",
        "SEA \u22127",
        "MIA +16.5",
        "Model side only, not a recommendation",
        "1 of 15 graded. 14 games pending. Week 14 so far 1-0 (Leans 1-0; Best Bets 0-0; Card 0-0).",
        "Saturday update (Dec 12, 2026)",
        "Saturday: 2 Best Bets (CIN +2.5, LAR +6.5) - no Leans",
        "No Saturday Lean",
        "Covered by 3.5.",
        "MIN 10, NE 9",
        "WAS +2.5",
        "Card star",
        "Thursday card preserved",
        "Byes: ARI, DAL.",
        "Tiers are confidence labels, not proven probabilities.",
        "Not a fully reconciled rerun.",
        "Thursday picks, Saturday update.",
        "Entertainment only, not betting advice.",
        'id="week-13-recap"',
        explicit,
        "KC 17, LAR 10",
        "DAL 10, SEA 36",
        "SEA -6.5 won",
        "Graded rows stay the Thursday card.",
        "LAMBDA LAMBDA LAMBDA-1",
        "45-17-3",
        "Wk13 4-1",
        "JERRYDABEST-1",
        "39-24-2",
        "new leader",
        "BIG LIB-1",
        "fell to 3rd",
        "5-2 (GB, CHI, DET, TEN, ARI won; HOU, JAX lost)",
        "13-11-0",
        "21-28-0",
        "19-26-3",
        "54-66-3",
        "+2u",
        "-7u",
        "-12u",
        "&middot; 2 pending",
        "&middot; 1 pending",
        "&middot; 11 pending",
        "&middot; 14 pending",
        'id="rankings"',
        "Vector power rankings entering Week 14",
        "Injury adjustments are built player by player but remain provisional until Week 14 practice reports",
        "<b>BUF</b></td><td>6.5</td><td>1</td><td>0</td>",
        "<b>SF</b></td><td>5.5</td><td>9</td><td class=\"pos\">+7</td>",
        "<b>SEA</b></td><td>5.3</td><td>2</td><td class=\"neg\">\u22121</td>",
        "<b>MIA</b></td><td>\u221210.0</td><td>32</td><td>0</td>",
        'data-yt="K7FP7elGkwE"',
        "Week 14 Westgate SuperContest Top 5 Leaders",
        "Bengals, Rams, Ravens &amp; Falcons on 3 of 5",
        "HIPPOBOY320-1 41-22-2",
        "ALL NEVADA TRENDS-1 41-22-2",
        "three entries tied for 4th at 41-22-2",
        "Rigged NFL-1 went 2-3 and is out",
        "CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each)",
        "BUF -2.5 and LAC +3 (2 of 5 each)",
        "Vector TB +2.5, Card",
        "Contest-leader rows are not Vector picks",
        "Week 14 Saturday Update: TNF Lean Covered, CIN &amp; LAR Best Bets Stay | Vector Picks #Shorts",
        "Also this week",
        "Week 14 NFL AI Picks: NE +4.5 Lean Tonight (MIN @ NE) | Week 13 Recap",
        "https://www.youtube.com/shorts/ODVM4-DEcr4",
        "https://www.youtube.com/shorts/b57SmSZGz0M",
        "Entertainment only, not betting advice.",
    ):
        if needle not in home:
            raise SystemExit(f"home is missing {needle}")
    for stale in (
        status,
        "Week 14 power rankings are posted. The Week 14 card is not.",
        'id="week-14-status"',
        "No Week 14 picks, edges, or line comparisons",
        "1 of 14 graded",
        "13 games pending",
        "Week 13 to date",
        "13 pending",
        "Monday provisional",
        "Vector numbers are provisional: injury layer still being reconciled",
        "Vector power rankings entering Week 13",
        "Week 13 card pending",
        "48-58-3",
        "15-20-3",
        "19-26-0",
        "20-28-0",
        "53-66-3",
        "15 games pending. Not graded.",
        "-10u",
        "-8u",
        "-13u",
        "&middot; 0 pending",
        "&middot; 3 pending",
        "&middot; 10 pending",
        "&middot; 13 pending",
        "&middot; 15 pending",
        'data-yt="b57SmSZGz0M"',
        'data-yt="ODVM4-DEcr4"',
        'data-yt="5N802Ns-7fI"',
    ):
        if stale in home:
            raise SystemExit(f"home still has a stale marker ({stale})")
    if 'data-yt="K7FP7elGkwE"' not in home or 'data-yt="b57SmSZGz0M"' in home or 'data-yt="ODVM4-DEcr4"' in home or 'data-yt="5N802Ns-7fI"' in home or 'data-yt="YyUakGWw4LM"' in home or 'data-yt="Mpd8tQDqli0"' in home or 'data-yt="LsvJ61LLLmY"' in home:
        raise SystemExit("home latest Short is not the Week 14 leaders Short")
    short_panel = home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    caption = short_panel.split('<p class="muted">', 1)[1].split("</p>", 1)[0]
    if caption != "Week 14 Westgate SuperContest Top 5 Leaders | Bengals, Rams, Ravens &amp; Falcons on 3 of 5 #Shorts":
        raise SystemExit("home Latest Short title is not the Week 14 leaders Short")
    for bad in ("spread", "odds", "vegas", "best bet", "21+"):
        if bad in caption.lower():
            raise SystemExit(f"leaders Short title includes {bad}")
    if "Also this week" not in short_panel or "https://www.youtube.com/shorts/b57SmSZGz0M" not in short_panel or "https://www.youtube.com/shorts/ODVM4-DEcr4" not in short_panel:
        raise SystemExit("home dropped the Saturday Short or the Thursday Short")
    also = short_panel.split("Also this week", 1)[1]
    if also.find("b57SmSZGz0M") > also.find("ODVM4-DEcr4"):
        raise SystemExit("Also this week is not the Saturday Short, then the Thursday Short")
    ranking = home.split('id="rankings"', 1)[-1].split("</section>", 1)[0]
    if ranking.count('<td class="rank">') != 32:
        raise SystemExit("home rankings are not 1 through 32")
    tnf = home.split('id="tnf"', 1)[1].split("</div>", 1)[0]
    if "NE +4.5" not in tnf or "tier-lean" not in tnf or "MIN @ NE" not in tnf or "tier-bestbet" in tnf or "MIA" in tnf:
        raise SystemExit("home TNF is not NE +4.5 Lean")
    if "WIN" not in tnf or "MIN 10, NE 9" not in tnf or "PENDING" in tnf or "LOSS" in tnf:
        raise SystemExit("home TNF is not graded NE +4.5 WIN, MIN 10, NE 9")
    week_card = home.split('class="panel week-card"', 1)[1].split("</section>", 1)[0]
    bets = week_card.split('<ul class="picks big">', 1)[-1].split("</ul>", 1)[0]
    if bets.count("<li>") != 2 or "CIN +2.5" not in bets or "LAR +6.5" not in bets or "MIA" in bets or "NE +4.5" in bets:
        raise SystemExit("home Best Bets are not CIN +2.5 and LAR +6.5")
    leans = week_card.split("Leans:", 1)[-1].split("</p>", 1)[0]
    if "NE +4.5" not in leans or "SEA \u22127" not in leans or "MIA" in leans:
        raise SystemExit("home Leans are not NE and SEA")
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    for needle in (
        ">13-11-0</div><div class=\"rec-sub\">+2u &middot; 2 pending</div>",
        ">21-28-0</div><div class=\"rec-sub\">-7u &middot; 1 pending</div>",
        ">19-26-3</div><div class=\"rec-sub\">-7u &middot; 11 pending</div>",
        ">54-66-3</div><div class=\"rec-sub\">-12u &middot; 14 pending</div>",
    ):
        if needle not in box:
            raise SystemExit(f"home record box is missing {needle}")
    for needle in (
        stamp,
        "Thursday Dec 10, 2026 card",
        'id="card-as-of"',
        'id="tnf"',
        "NE +4.5",
        "MIN @ NE",
        "Thu Dec 10, 5:15 PM PT",
        "MIN \u22124.5",
        "Our Spread MIN \u22120.5",
        "Gap 4.0",
        "Tuesday Dec 8 provisional market board: NE +4.5, Lean, gap 3.1",
        'id="changes-since-tuesday"',
        "CIN +2.5",
        "LAR +6.5",
        "SEA \u22127",
        "Byes: ARI, DAL.",
        explicit,
        "DAL 10, SEA 36",
        "MIA +16.5",
        "Model side only, not a recommendation",
        "Tiers are confidence labels, not proven probabilities.",
        "Thursday picks, Saturday update.",
        "Saturday update (Dec 12, 2026)",
        "Saturday: 2 Best Bets (CIN +2.5, LAR +6.5) - no Leans",
        "Thursday card. Preserved unchanged.",
        "No Saturday Lean",
        "WAS +2.5",
        "Covered by 3.5.",
        "MIN 10, NE 9",
        "Westgate SuperContest Week 14 selection sheet",
        "10:09 AM PT",
        "2:16 PM PT",
        "JERRYDABEST-1",
        "45-17-3",
        "Entertainment only, not betting advice.",
    ):
        if needle not in card:
            raise SystemExit(f"weekly card is missing {needle}")
    if status in card or "No Week 14 picks, edges, or line comparisons" in card:
        raise SystemExit("Week 14 card still says the card is pending")
    hero = card.split('id="tnf"', 1)[0]
    if "https://www.youtube.com/shorts/ODVM4-DEcr4" not in hero or "ODVM4-DEcr4" not in hero:
        raise SystemExit("Week 14 card hero is missing the Thursday Short")
    if "https://www.youtube.com/shorts/b57SmSZGz0M" not in hero or 'data-yt="b57SmSZGz0M"' not in hero:
        raise SystemExit("Week 14 card hero is missing the Saturday Short")
    if "K7FP7elGkwE" in hero or "5N802Ns-7fI" in hero or "YyUakGWw4LM" in hero or "LsvJ61LLLmY" in hero or "Mpd8tQDqli0" in hero:
        raise SystemExit("Week 14 card hero is showing a Short other than the Saturday Short")
    if "K7FP7elGkwE" not in card or "HIPPOBOY320-1 41-22-2" not in card or "ALL NEVADA TRENDS-1 41-22-2" not in card or "Contest-leader rows are not Vector picks" not in card:
        raise SystemExit("Week 14 card is missing the leaders Short")
    table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    if table.count("PENDING") != 14 or table.count('res-win">WIN') != 1 or 'res-loss">LOSS' in table:
        raise SystemExit("Week 14 card table is not 14 pending rows plus the graded TNF win")
    for game, line, side, tier, result in (
        ("MIN @ NE", "MIN \u22124.5", "NE +4.5", "Lean", "WIN"),
        ("HOU @ WAS", "HOU \u22122.5", "HOU \u22122.5", "Card", "PENDING"),
        ("TB @ BAL", "BAL \u22122.5", "TB +2.5", "Card", "PENDING"),
        ("DEN @ NYJ", "DEN \u22122.5", "DEN \u22122.5", "Card", "PENDING"),
        ("NO @ CAR", "CAR \u22125.5", "NO +5.5", "Card", "PENDING"),
        ("ATL @ CLE", "CLE \u22123.5", "ATL +3.5", "Card", "PENDING"),
        ("CHI @ MIA", "CHI \u221216.5", "MIA +16.5", "Card", "PENDING"),
        ("IND @ PHI", "PHI \u22122.5", "IND +2.5", "Card", "PENDING"),
        ("TEN @ DET", "DET \u22129.5", "DET \u22129.5", "Card", "PENDING"),
        ("LAC @ LV", "LV \u22123", "LAC +3", "Card", "PENDING"),
        ("NYG @ SEA", "SEA \u22127", "SEA \u22127", "Lean", "PENDING"),
        ("LAR @ SF", "SF \u22126.5", "LAR +6.5", "Best Bet", "PENDING"),
        ("KC @ CIN", "KC \u22122.5", "CIN +2.5", "Best Bet", "PENDING"),
        ("BUF @ GB", "BUF \u22122.5", "BUF \u22122.5", "Card", "PENDING"),
        ("PIT @ JAX", "JAX \u22126.5", "PIT +6.5", "Card", "PENDING"),
    ):
        row = table.split(game, 1)[-1].split("</tr>", 1)[0]
        if line not in row or side not in row or tier not in row or result not in row:
            raise SystemExit(f"Week 14 card row {game} is missing {line}, {side}, {tier}, or {result}")
    mia_row = table.split("CHI @ MIA", 1)[-1].split("</tr>", 1)[0]
    if "Model side only, not a recommendation" not in mia_row:
        raise SystemExit("MIA row is missing the model-side note")
    saturday = card.split('id="week-14-saturday"', 1)[-1].split("</section>", 1)[0]
    sat_body = saturday.split("<tbody>", 1)[-1].split("</tbody>", 1)[0]
    if sat_body.count("<tr") != 14:
        raise SystemExit("Saturday card is not 14 rows")
    sea_sat = sat_body.split("NYG @ SEA", 1)[-1].split("</tr>", 1)[0]
    if "Card star" not in sea_sat or "tier-lean" not in sea_sat or "SEA \u22127" not in sea_sat:
        raise SystemExit("Saturday SEA row is not Card star beside the Thursday Lean")
    hou_sat = sat_body.split("HOU @ WAS", 1)[-1].split("</tr>", 1)[0]
    if "WAS +2.5" not in hou_sat or "HOU \u22122.5" not in hou_sat:
        raise SystemExit("Saturday HOU row is not WAS +2.5 against the Thursday HOU -2.5")
    if "ATL +3.5" not in sat_body.split("ATL @ CLE", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("Saturday ATL row dropped ATL +3.5")
    bets_panel = card.split("Best Bets</h2>", 1)[1].split("</div>", 1)[0]
    leans_panel = card.split("Leans</h2>", 1)[1].split("</div>", 1)[0]
    if "MIA" in bets_panel or "MIA" in leans_panel or "CIN +2.5" not in bets_panel or "LAR +6.5" not in bets_panel:
        raise SystemExit("MIA is in Best Bets or Leans, or a Best Bet is missing")
    if "Week 14" in w13_card:
        raise SystemExit("Week 13 archive card picked up the Week 14 status")
    if final13 not in w13_card or explicit not in w13_card or "PENDING" in w13_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]:
        raise SystemExit("Week 13 archive card is not the graded Thursday card")
    if "Thu Dec 3, 2026 8:35 AM PT" not in w13_card or "Saturday update (Dec 5, 2026)" not in w13_card or "DAL 10, SEA 36" not in w13_card:
        raise SystemExit("Week 13 archive lost the Thursday stamp, Saturday note, or Monday score")
    if "Week 13" in w12_card or "Week 14" in w12_card:
        raise SystemExit("Week 12 archive card picked up a later week")
    for needle in (
        final13,
        explicit,
        stamp,
        'id="card-as-of"',
        "13-11-0",
        "20-28-0",
        "21-28-0",
        "19-26-3",
        "53-66-3",
        "54-66-3",
        "+2u",
        "-8u",
        "-7u",
        "-12u",
        "-13u",
        "&middot; 1 pending",
        "&middot; 2 pending",
        "&middot; 11 pending",
        "&middot; 14 pending",
        "MIN 10, NE 9",
        "DAL 10, SEA 36",
        "KC 17, LAR 10",
        "Week 12 final 6-8-2",
        "Gaps, not a complete season",
        "not a full-season total",
        "MIN@NE",
        "NE +4.5",
        "45-17-3",
        "JERRYDABEST-1",
    ):
        if needle not in record:
            raise SystemExit(f"record is missing {needle}")
    record_box_html = record.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    if "&middot; 0 pending" in record_box_html or "&middot; 15 pending" in record_box_html or record_box_html.count("&middot; 2 pending") != 1 or "&middot; 1 pending" not in record_box_html or "&middot; 14 pending" not in record_box_html:
        raise SystemExit("record box pending counts are not the Week 14 Saturday grade")
    graded_tbl = record.split("<h2>Graded picks</h2>", 1)[-1].split("<h2>Pending</h2>", 1)[0]
    if "MIN@NE" not in graded_tbl or "MIN 10, NE 9" not in graded_tbl or "WIN" not in graded_tbl.split("MIN@NE", 1)[-1].split("</tr>", 1)[0]:
        raise SystemExit("record graded table is missing the MIN@NE win")
    pending_tbl = record.split("<h2>Pending</h2>", 1)[-1].split("</section>", 1)[0]
    if pending_tbl.count("PENDING") != 14 or "LAC@TB" in pending_tbl or "DAL@SEA" in pending_tbl or "MIN@NE" in pending_tbl or "PIT@JAX" not in pending_tbl:
        raise SystemExit("record pending table is not the 14 remaining Week 14 rows")
    if "Week 14 has no card in the repo" in live or "assets/live.js" not in live or "Our Spread is the Week 14" not in live:
        raise SystemExit("live board is not the Week 14 card")
    spreads = json.load(open(os.path.join(OUT, "live-spreads.json"), encoding="utf-8"))
    if spreads.get("week") != 14 or len(spreads.get("games") or []) != 15:
        raise SystemExit("live-spreads.json is not the 15-game Week 14 card")
    by_mu = {(g["away_abbr"], g["home_abbr"]): g for g in spreads["games"]}
    if by_mu[("MIN", "NE")]["pick_label"] != "NE +4.5" or by_mu[("MIN", "NE")]["tier"] != "Lean":
        raise SystemExit("live board TNF is not NE +4.5 Lean")
    if by_mu[("KC", "CIN")]["pick_label"] != "CIN +2.5" or by_mu[("LAR", "SF")]["pick_label"] != "LAR +6.5":
        raise SystemExit("live board Best Bets are not CIN +2.5 and LAR +6.5")
    if by_mu[("CHI", "MIA")]["pick_label"] != "MIA +16.5" or by_mu[("CHI", "MIA")]["tier"] != "Card":
        raise SystemExit("live board dropped the MIA card side")

def _validate_ai_shorts_rankings():
    home = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    card = open(os.path.join(OUT, "card.html"), encoding="utf-8").read()
    record = open(os.path.join(OUT, "record.html"), encoding="utf-8").read()
    live = open(os.path.join(OUT, "live.html"), encoding="utf-8").read()
    ai = open(os.path.join(OUT, "ai-picks.html"), encoding="utf-8").read()
    w13_ai = open(os.path.join(OUT, "ai-picks-2026-w13.html"), encoding="utf-8").read()
    shorts = open(os.path.join(OUT, "shorts.html"), encoding="utf-8").read()
    status = "Week 14 card pending: the Westgate SuperContest Week 14 sheet was not posted as of Tue Dec 8, 2026 8:55 AM PT."
    if "<title>AI Picks Week 15 2026 |" not in ai or "<title>AI Picks Week 15 2026 archive |" in ai:
        raise SystemExit("AI page title is not the Week 15 board")
    if "AI Picks Week 15 pending" in ai or "AI Picks Week 14 pending" in ai or "No sides were invented." in ai or status in ai or "Week 14 card pending" in ai or "Week 15 card pending" in ai:
        raise SystemExit("AI page still says picks are unpublished")
    if "All 14 games are pending." in ai or "All 15 games are pending." in ai or "Same prompt, four AIs, and us." in ai or "four chatbots" in ai:
        raise SystemExit("current AI page is still an older board or says four AIs answered")
    if "No answer this week" in home or "Partial board." in home or "No answer this week" in card or "Partial board." in record or "Partial board." in live:
        raise SystemExit("Week 15 AI notice leaked off the AI picks page")
    for needle in (
        "Wed Dec 16, 2026",
        "Westgate line",
        "Westgate SuperContest Week 15",
        "Partial board.",
        "Grok did not answer. Nothing was filled in.",
        "Grok: No answer this week.",
        "could not be matched to the Westgate lines",
        "SF +10.5",
        "GROK IS NOT SHOWN THIS WEEK",
        "three of four AIs with usable picks",
        "three chatbots who answered",
        "All 16 games are pending.",
        "Entertainment only.",
        'id="missing-grok"',
        'id="missing-ais"',
        "Claude vs Gemini vs ChatGPT (Grok: no answer), plus Vector",
        "Every-game sides (provisional)",
        "Provisional top 5 (no Best Bet this week)",
        "No Best Bets",
        "ai-picks-2026-w15.html",
        "ai-picks-2026-w14.html",
        "ai-picks-2026-w13.html",
        'href="game.html"',
    ):
        if needle not in ai:
            raise SystemExit(f"AI page is missing {needle}")
    if "Provisional top 5 (not Best Bets)" in ai or "three of four AIs (Grok missing this week)" in ai:
        raise SystemExit("Week 15 AI page still uses an older week's label")
    if "Final:" in ai.split('id="scoreboard"', 1)[0]:
        raise SystemExit("Week 15 AI board graded a game that is not final")
    grid = re.search(r'<table class="rec-table ai-grid">.*?</table>', ai, re.S)
    if not grid or "Westgate line" not in grid.group(0):
        raise SystemExit("Week 15 AI grid is missing")
    game_rows = re.findall(r'<tr><td class="game">.*?</tr>', grid.group(0), re.S)
    if len(game_rows) != 16:
        raise SystemExit(f"Week 15 AI grid has {len(game_rows)} games, expected 16")
    header = grid.group(0).split("</tr>", 1)[0]
    for name in ("Claude", "Gemini", "Grok", "ChatGPT", "Vector"):
        if name not in header:
            raise SystemExit(f"Week 15 grid header is missing {name}")
    if not (header.find("Claude") < header.find("Gemini") < header.find("Grok") < header.find("ChatGPT") < header.find("Vector")):
        raise SystemExit("Week 15 grid is not Claude, Gemini, Grok, ChatGPT, Vector")
    if "no answer" not in header.split("Grok", 1)[1].split("</th>", 1)[0]:
        raise SystemExit("Grok column header does not say no answer")
    for row in game_rows:
        cell = re.search(r'<td data-l="Grok"[^>]*>(.*?)</td>', row, re.S)
        bold = re.search(r"<b>(.*?)</b>", cell.group(1) if cell else "", re.S)
        bold_text = re.sub(r"<[^>]+>", "", bold.group(1) if bold else "").strip()
        if not cell or bold_text != "No answer this week" or "could not be matched" not in cell.group(1):
            raise SystemExit("A Grok cell was hidden or filled in with a pick")
        if "tier-bestbet" in row:
            raise SystemExit("Vector Best Bet badge is on a Week 15 game")
    thu = next(row for row in game_rows if "SF @ LAC" in row)
    if "Thu" not in thu or "SF \u221210.5" not in thu:
        raise SystemExit("SF @ LAC is not Thursday at SF −10.5")
    sat_rows = [row for row in game_rows if ">Sat " in row or "Sat 12/" in row]
    if len(sat_rows) != 2 or not any("SEA @ PHI" in row for row in sat_rows) or not any("CHI @ BUF" in row for row in sat_rows):
        raise SystemExit("Week 15 grid does not have two Saturday games")
    for label, side in (
        ("SF @ LAC", "LAC +10.5"),
        ("SEA @ PHI", "PHI +11.5"),
        ("CHI @ BUF", "BUF \u22123"),
        ("ATL @ WAS", "WAS \u22125.5"),
        ("MIA @ GB", "GB \u221213.5"),
        ("CIN @ CAR", "CAR +3.5"),
        ("CLE @ NYG", "CLE +3"),
        ("JAX @ HOU", "JAX +3.5"),
        ("IND @ TEN", "IND +1.5"),
        ("NO @ TB", "NO +6.5"),
        ("BAL @ PIT", "BAL +2.5"),
        ("NYJ @ ARI", "NYJ \u22124.5"),
        ("DAL @ LAR", "DAL +3.5"),
        ("DEN @ LV", "LV +7"),
        ("DET @ MIN", "MIN \u22124.5"),
        ("NE @ KC", "NE +10.5"),
    ):
        body_row = next(row for row in game_rows if label in row)
        cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', body_row, re.S)
        if not cell or side not in cell.group(1):
            raise SystemExit(f"Vector {label} is not {side}")
    grok_card = re.search(r'<div class="panel" id="missing-grok">.*?</div>', ai, re.S)
    if not grok_card or "No answer this week" not in grok_card.group(0) or "could not be matched" not in grok_card.group(0) or "<ol" in grok_card.group(0) or "Best bets" in grok_card.group(0):
        raise SystemExit("Grok card is missing, hides the reason, or lists picks")
    vec_card = re.search(r'<div class="panel vec-card"><h2>Vector</h2>.*?</div>', ai, re.S)
    if not vec_card or "<li>No Best Bets</li>" not in vec_card.group(0):
        raise SystemExit("Vector card does not say there is no Best Bet")
    ol = re.search(r'Provisional top 5 \(no Best Bet this week\)</h3><ol class="picks">(.*?)</ol>', vec_card.group(0), re.S)
    got = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)).strip() for raw in re.findall(r"<li[^>]*>(.*?)</li>", ol.group(1) if ol else "", re.S)]
    want = ["LAC +10.5", "JAX +3.5", "NYJ \u22124.5", "NE +10.5", "BUF \u22123"]
    if got != want:
        raise SystemExit(f"Vector provisional top 5 is {got}")
    if any("PHI" in item or "MIA" in item for item in got):
        raise SystemExit("Vector top 5 recommends PHI or MIA")
    phi_row = next(row for row in game_rows if "SEA @ PHI" in row)
    phi_cell = re.search(r'<td data-l="Vector"[^>]*>(.*?)</td>', phi_row, re.S)
    if not phi_cell or "PHI +11.5" not in phi_cell.group(1) or "model side only, never recommended" not in phi_cell.group(1):
        raise SystemExit("SEA @ PHI is not labeled model side only, never recommended")
    nyj = next(row for row in game_rows if "NYJ @ ARI" in row)
    nyj_line = re.search(r'data-l="Westgate line"[^>]*>(.*?)</td>', nyj, re.S)
    if not nyj_line or "NYJ \u22124.5" not in nyj_line.group(1):
        raise SystemExit("NYJ @ ARI Westgate number is not NYJ −4.5")
    buf = next(row for row in game_rows if "CHI @ BUF" in row)
    buf_line = re.search(r'data-l="Westgate line"[^>]*>(.*?)</td>', buf, re.S)
    if not buf_line or "BUF \u22123" not in buf_line.group(1):
        raise SystemExit("CHI @ BUF Westgate number is not BUF −3")
    if ai.count("Provisional top 5 (no Best Bet this week)</h3>") < 2:
        raise SystemExit("Vector provisional top 5 label is missing from the card or the summary")
    lean_lists = re.findall(r'Every-game sides \(provisional\)</h3><ul class="picks">(.*?)</ul>', ai, re.S)
    if len(lean_lists) < 2:
        raise SystemExit("Vector every-game sides list is missing")
    for raw in lean_lists:
        items = re.findall(r"<li[^>]*>(.*?)</li>", raw, re.S)
        if len(items) != 16:
            raise SystemExit("Vector leans must be all 16 sides")
    if "<b>Grok</b>" not in ai.split('id="scoreboard"', 1)[-1]:
        raise SystemExit("season scoreboard dropped Grok")
    board = json.load(open(os.path.join(DATA, "ai-picks", "2026-w15.json"), encoding="utf-8"))
    if board.get("partial") is not True or board.get("week") != 15 or board.get("as_of") != "Wed Dec 16, 2026":
        raise SystemExit("Week 15 file is not the Wednesday partial board")
    if (board.get("missing_ais") or [{}])[0].get("id") != "grok":
        raise SystemExit("Week 15 file is not the partial Grok-missing board")
    if "could not be matched to the Westgate lines" not in (board["missing_ais"][0].get("reason") or ""):
        raise SystemExit("Week 15 Grok reason was rewritten")
    if [a.get("id") for a in board.get("ais") or []] != ["claude", "gemini", "chatgpt"]:
        raise SystemExit("Week 15 answers are not Claude, Gemini, and ChatGPT only")
    if "grok" in (board.get("grades") or {}):
        raise SystemExit("Week 15 graded Grok without an answer")
    if len(board.get("games") or []) != 16 or board.get("ungraded_games") != [g["game"] for g in board["games"]]:
        raise SystemExit("Week 15 is not 16 ungraded games")
    if board.get("graded") is not False or board.get("results"):
        raise SystemExit("Week 15 stored a result before any game is final")
    if [g.get("day") for g in board["games"]].count("Sat") != 2:
        raise SystemExit("Week 15 does not have two Saturday games")
    vec = board.get("vector") or {}
    if vec.get("pick5_label") != "Provisional top 5 (no Best Bet this week)" or vec.get("lean_label") != "Every-game sides (provisional)":
        raise SystemExit("Vector top 5 or leans label was rewritten")
    if vec.get("best_bets") != [] or vec.get("pick5") != ["LAC +10.5", "JAX +3.5", "NYJ -4.5", "NE +10.5", "BUF -3"]:
        raise SystemExit("Vector Best Bet or top 5 picks were rewritten")
    phi_side = vec.get("sides", {}).get("SEA@PHI")
    if not isinstance(phi_side, dict) or phi_side.get("pick") != "PHI +11.5" or phi_side.get("note") != "model side only, never recommended":
        raise SystemExit("PHI side is not kept as a model side only")
    if "PHI" in " ".join(vec.get("pick5") or []) or "MIA" in " ".join(vec.get("pick5") or []):
        raise SystemExit("Vector top 5 recommends PHI or MIA")
    if len(vec.get("leans") or []) != 16 or len(vec.get("sides") or {}) != 16:
        raise SystemExit("Vector does not have 16 sides and 16 leans")
    if board["vector"]["sides"].get("SF@LAC") != "LAC +10.5" or board["ais"][0]["sides"]["BAL@PIT"].get("pick") != "PIT -2.5":
        raise SystemExit("A Week 15 side was rewritten")
    if board["ais"][0].get("tiebreaker") != 41 or board["ais"][1].get("tiebreaker") != 37 or board["ais"][2].get("tiebreaker") != 40:
        raise SystemExit("A Week 15 tiebreaker was rewritten")
    week14_board = json.load(open(os.path.join(DATA, "ai-picks", "2026-w14.json"), encoding="utf-8"))
    if week14_board.get("partial") is not True or week14_board.get("week") != 14 or week14_board.get("as_of") != "Wed Dec 9, 2026":
        raise SystemExit("Week 14 file is not the Wednesday partial board")
    if (week14_board.get("missing_ais") or [{}])[0].get("id") != "grok" or "paid modes require a paid plan" not in (week14_board["missing_ais"][0].get("reason") or ""):
        raise SystemExit("Week 14 Grok reason was rewritten")
    if [b.get("pick") for b in (week14_board.get("vector") or {}).get("best_bets") or []] != ["CIN +2.5"]:
        raise SystemExit("Week 14 Vector Best Bet was rewritten")
    low = ai.lower().replace("webmanifest", "")
    for bad in ("draftkings", "fanduel", "betmgm", "bet365", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "lineup field", "splash", "bman"):
        if bad in low:
            raise SystemExit(f"AI page names a source that stays off the site: {bad}")
    if re.search(r"\bsharp\b", low):
        raise SystemExit("AI page names a source that stays off the site: sharp")
    w15_ai = open(os.path.join(OUT, "ai-picks-2026-w15.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 15 2026 archive |" not in w15_ai or "All 16 games are pending." not in w15_ai or "Grok: No answer this week." not in w15_ai or "No Best Bets" not in w15_ai:
        raise SystemExit("Week 15 AI archive was not written")
    w14_ai = open(os.path.join(OUT, "ai-picks-2026-w14.html"), encoding="utf-8").read()
    if "<title>AI Picks Week 14 2026 archive |" not in w14_ai or "All 15 games are pending." not in w14_ai or "Grok: No answer this week." not in w14_ai or "CIN +2.5" not in w14_ai:
        raise SystemExit("Week 14 AI archive was not written")
    if "Wed Dec 16, 2026" in w14_ai or "All 16 games are pending." in w14_ai or "SF @ LAC" in w14_ai or "No Best Bets" in w14_ai:
        raise SystemExit("Week 14 AI archive picked up the Week 15 board")
    if "All 14 games are pending." not in w13_ai or "Partial board." not in w13_ai or "Grok: No answer this week." not in w13_ai:
        raise SystemExit("Week 13 AI archive was rewritten")
    if "Wed Dec 9, 2026" in w13_ai or "Wed Dec 16, 2026" in w13_ai or "All 15 games are pending." in w13_ai or "All 16 games are pending." in w13_ai or "MIN @ NE" in w13_ai:
        raise SystemExit("Week 13 AI archive picked up a later board")
    sitemap = open(os.path.join(OUT, "sitemap.xml"), encoding="utf-8").read()
    if "https://www.vectorpicks.com/ai-picks-2026-w15.html" not in sitemap or "https://www.vectorpicks.com/ai-picks-2026-w14.html" not in sitemap or "https://www.vectorpicks.com/ai-picks-2026-w13.html" not in sitemap:
        raise SystemExit("sitemap is missing a Week 15, Week 14, or Week 13 AI archive")
    for vid in ("BQ5B6eK55KQ", "Px97aqAy3ng", "0Xcpz2yzVew", "K7FP7elGkwE", "b57SmSZGz0M", "ODVM4-DEcr4", "5N802Ns-7fI", "YyUakGWw4LM", "Mpd8tQDqli0", "LsvJ61LLLmY", "vrJB_xGHe2o", "0NC66TPywiY", "VMwVPQtbbeo"):
        if vid not in shorts:
            raise SystemExit(f"shorts page dropped {vid}")
    for needle in (
        "Week 15 Westgate SuperContest Top 5 Leaders",
        "Bears on 3 of 5, Browns vs Giants split",
        "HIPPOBOY320-1 43-25-2",
        "NEOPOLITAN-1 43-26-1",
        "5th place Hippoboy320-1 43-25-2 stands alone",
        "3rd is a two-way tie at 44-24-2",
        "CHI +3 (3 of 5)",
        "CIN -3.5, CLE +3, NYG -3, LV +7 and KC -10.5 (2 of 5 each)",
        "CLE +3 vs NYG -3 is a 2-2 split",
        "CHI 28-34",
        "SEA 25-17",
        "Week 14 Westgate SuperContest Top 5 Leaders",
        "Bengals, Rams, Ravens &amp; Falcons on 3 of 5",
        "HIPPOBOY320-1 41-22-2",
        "ALL NEVADA TRENDS-1 41-22-2",
        "three entries tied for 4th at 41-22-2",
        "Rigged NFL-1 went 2-3 and is out",
        "CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each)",
        "BUF -2.5 and LAC +3 (2 of 5 each)",
        "MIN 10-9",
        "Sunday Nov 8, 2026 unofficial snapshot",
    ):
        if needle not in shorts:
            raise SystemExit(f"shorts page is missing {needle}")
    if shorts.find("BQ5B6eK55KQ") > shorts.find("Px97aqAy3ng") or shorts.find("Px97aqAy3ng") > shorts.find("0Xcpz2yzVew") or shorts.find("0Xcpz2yzVew") > shorts.find("K7FP7elGkwE") or shorts.find("K7FP7elGkwE") > shorts.find("b57SmSZGz0M") or shorts.find("b57SmSZGz0M") > shorts.find("ODVM4-DEcr4") or shorts.find("ODVM4-DEcr4") > shorts.find("5N802Ns-7fI"):
        raise SystemExit("Week 15 leaders Short is not ahead of the Saturday Short, the Thursday Short, and the Week 14 Shorts")
    listed = json.load(open(os.path.join(DATA, "shorts.json")))["shorts"]
    leaders_title_w15 = "Week 15 Westgate SuperContest Top 5 Leaders | Bears on 3 of 5, Browns vs Giants split #Shorts"
    sat_title_w15 = "Week 15 Saturday Update: TNF LAC +10.5 Covered, No Best Bets | Vector Picks #Shorts"
    thu_title_w15 = "Week 15 NFL AI Picks: LAC +10.5 Tonight (SF @ LAC) | Week 14 Recap"
    if "BQ5B6eK55KQ" not in (listed[0].get("youtube_url") or "") or listed[0].get("date") != "2026-12-20" or int(listed[0].get("week") or 0) != 15:
        raise SystemExit("shorts.json does not lead with the Week 15 leaders Short")
    if listed[0].get("title") != leaders_title_w15:
        raise SystemExit("Week 15 leaders Short title does not match")
    leaders_note_w15 = listed[0].get("note") or ""
    for needle in (
        "HIPPOBOY320-1 43-25-2",
        "NEOPOLITAN-1 43-26-1",
        "LAMBDA LAMBDA LAMBDA-1 48-19-3",
        "HAWAIIAN HAMMAH-2 45-23-2",
        "RIGGED NFL-1 44-24-2",
        "ALL NEVADA TRENDS-1 44-24-2",
        "5th place Hippoboy320-1 43-25-2 stands alone",
        "3rd is a two-way tie at 44-24-2",
        "CHI +3 (3 of 5)",
        "CIN -3.5, CLE +3, NYG -3, LV +7 and KC -10.5 (2 of 5 each)",
        "CLE +3 vs NYG -3 is a 2-2 split",
        "CHI 28-34",
        "SEA 25-17",
        "Vector BUF -3, Card star",
        "Vector CLE +3, Card",
        "Vector NE +10.5, Card",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
    ):
        if needle not in leaders_note_w15:
            raise SystemExit(f"Week 15 leaders Short note is missing {needle}")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "oddstrader", "splash", "bman"):
        if bad in leaders_note_w15.lower() or bad in leaders_title_w15.lower():
            raise SystemExit(f"Week 15 leaders Short names a source that stays off the site: {bad}")
    if "Px97aqAy3ng" not in (listed[1].get("youtube_url") or "") or listed[1].get("date") != "2026-12-19" or int(listed[1].get("week") or 0) != 15:
        raise SystemExit("shorts.json Week 15 Saturday Short is not second")
    if listed[1].get("title") != sat_title_w15:
        raise SystemExit("Week 15 Saturday Short title does not match")
    if "0Xcpz2yzVew" not in (listed[2].get("youtube_url") or "") or listed[2].get("date") != "2026-12-17" or int(listed[2].get("week") or 0) != 15:
        raise SystemExit("shorts.json Week 15 Thursday Short is not third")
    if listed[2].get("title") != thu_title_w15:
        raise SystemExit("Week 15 Thursday Short title does not match")
    leaders_title_w14 = "Week 14 Westgate SuperContest Top 5 Leaders | Bengals, Rams, Ravens & Falcons on 3 of 5 #Shorts"
    if "K7FP7elGkwE" not in (listed[3].get("youtube_url") or "") or listed[3].get("date") != "2026-12-13" or int(listed[3].get("week") or 0) != 14:
        raise SystemExit("shorts.json Week 14 leaders Short is not fourth")
    if listed[3].get("title") != leaders_title_w14:
        raise SystemExit("Week 14 leaders Short title does not match")
    leaders_note = listed[3].get("note") or ""
    for needle in (
        "HIPPOBOY320-1 41-22-2",
        "ALL NEVADA TRENDS-1 41-22-2",
        "LAMBDA LAMBDA LAMBDA-1 45-17-3",
        "MATTLEGEND27-1 42-21-2",
        "HAWAIIAN HAMMAH-2 42-21-2",
        "three entries tied for 4th at 41-22-2",
        "2nd is a 2-way tie at 42-21-2",
        "Rigged NFL-1 went 2-3 and is out",
        "CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each)",
        "BUF -2.5 and LAC +3 (2 of 5 each)",
        "MIN 10-9",
        "Vector TB +2.5, Card",
        "Contest-leader rows are not Vector picks",
        "Entertainment only, not betting advice",
    ):
        if needle not in leaders_note:
            raise SystemExit(f"Week 14 leaders Short note is missing {needle}")
    for bad in ("draftkings", "fanduel", "betmgm", "pff", "walter", "dr. bob", "dr bob", "unexpected points", "kevin cole", "sharp", "oddstrader", "splash", "bman"):
        if bad in leaders_note.lower() or bad in leaders_title_w14.lower():
            raise SystemExit(f"Week 14 leaders Short names a source that stays off the site: {bad}")
    if "b57SmSZGz0M" not in (listed[4].get("youtube_url") or "") or listed[4].get("date") != "2026-12-12" or int(listed[4].get("week") or 0) != 14:
        raise SystemExit("Week 14 Saturday Short is not fifth in shorts.json")
    if "ODVM4-DEcr4" not in (listed[5].get("youtube_url") or "") or listed[5].get("date") != "2026-12-10":
        raise SystemExit("Week 14 Thursday Short is not sixth in shorts.json")
    if listed[0].get("date") <= listed[1].get("date"):
        raise SystemExit("Week 15 leaders Short is not dated after the Saturday Short")
    week15_card = json.load(open(os.path.join(DATA, "weeks", "2026-w15.json")))
    saturday15 = week15_card.get("saturday_update") or {}
    if saturday15.get("leaders_video_url") != listed[0].get("youtube_url") or saturday15.get("leaders_video_title") != leaders_title_w15:
        raise SystemExit("Week 15 card is missing the leaders Short link")
    if "HIPPOBOY320-1 43-25-2" not in (saturday15.get("leaders_video_note") or "") or "Contest-leader rows are not Vector picks" not in (saturday15.get("leaders_video_note") or "") or "Entertainment only, not betting advice" not in (saturday15.get("leaders_video_note") or ""):
        raise SystemExit("Week 15 leaders note is missing the supplied records")
    if saturday15.get("best_bets") or saturday15.get("leans"):
        raise SystemExit("Week 15 Saturday Best Bets or Leans changed")
    if (saturday15.get("week_to_date") or {}).get("full_card"):
        raise SystemExit("Week 15 Saturday note still has a to-date tally")
    if "Px97aqAy3ng" not in (saturday15.get("video_url") or ""):
        raise SystemExit("Week 15 card Latest Short is not the Saturday Short")
    week14_card = json.load(open(os.path.join(DATA, "weeks", "2026-w14.json")))
    saturday14 = week14_card.get("saturday_update") or {}
    if saturday14.get("leaders_video_url") != listed[3].get("youtube_url") or saturday14.get("leaders_video_title") != leaders_title_w14:
        raise SystemExit("Week 14 card is missing the leaders Short link")
    if "HIPPOBOY320-1 41-22-2" not in (saturday14.get("leaders_video_note") or "") or "Contest-leader rows are not Vector picks" not in (saturday14.get("leaders_video_note") or "") or "Entertainment only, not betting advice" not in (saturday14.get("leaders_video_note") or ""):
        raise SystemExit("Week 14 leaders note is missing the supplied records")
    if saturday14.get("best_bets") != ["CIN +2.5 vs KC", "LAR +6.5 at SF"] or saturday14.get("leans"):
        raise SystemExit("Week 14 Saturday Best Bets or Leans changed")
    if (saturday14.get("week_to_date") or {}).get("full_card") != "1-0":
        raise SystemExit("Week 14 to date changed")
    if "b57SmSZGz0M" not in (saturday14.get("video_url") or ""):
        raise SystemExit("Week 14 card Latest Short is not the Saturday Short")
    week13 = json.load(open(os.path.join(DATA, "rankings", "2026-w13.json")))
    if week13["rows"][0]["team"] != "BUF" or week13["rows"][0]["rating"] != 5.6 or week13["rows"][-1]["rating"] != -10.6:
        raise SystemExit("Week 13 rankings archive was rewritten")
    if "Tue Dec 1, 2026 8:59 AM PT" not in (week13.get("status") or ""):
        raise SystemExit("Week 13 rankings lost the Tuesday timestamp")
    week14 = json.load(open(os.path.join(DATA, "rankings", "2026-w14.json")))
    if week14["rows"][0]["team"] != "BUF" or week14["rows"][0]["rating"] != 6.5 or week14["rows"][1]["team"] != "SF" or week14["rows"][-1]["team"] != "MIA" or week14["rows"][-1]["rating"] != -10.0:
        raise SystemExit("Week 14 rankings are not BUF 6.5 through MIA -10.0")
    if week14.get("byes") != ["ARI", "DAL"] or len(week14.get("games") or []) != 15:
        raise SystemExit("Week 14 schedule or byes changed")
    print("OK preserved: Week 15 leaders Short is first, Saturday Short and Thursday Short stay, Week 14 Saturday update unchanged, Week 15 AI board unchanged, tracked weeks 14-12 / 22-28 / 25-32-3 / 62-73-3 with 15 Week 15 pending")
    print("OK week 15 AI: partial board, Grok not shown, 16 pending games, no Vector Best Bet, PHI model side only, provisional top 5 LAC +10.5, JAX +3.5, NYJ -4.5, NE +10.5, BUF -3")


def main():
    global WEEKS, AI_WEEKS
    subset_fonts()
    convert_webp()
    recompress_pngs()
    # public/ is fully generated; keep episodes/ (mp3s you drop in) between builds
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        p = os.path.join(OUT, name)
        if name == "episodes":
            continue
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(OUT, "assets"))
    os.makedirs(os.path.join(OUT, "episodes"), exist_ok=True)
    drop_unreferenced_fonts()
    write_public_css()
    generate_icons()
    index_assets()
    flag_large_assets()
    today = today_pt()
    current = nfl_week(today)
    if current is None:
        raise SystemExit(f"{today.isoformat()} is outside the 2026 NFL regular-season calendar")
    WEEKS = load_weeks()
    rows = load_tracker()
    tidx = tracker_index(rows)
    eps = load_episodes()
    sh = load("shorts.json")
    validate_sources(WEEKS, rows, sh)
    rankings = load_rankings(current)
    featured = next((w for w in WEEKS if int(w["season"]) == 2026 and int(w["week"]) == current), None)
    if featured is None and rankings is None:
        prev = prior_week(WEEKS, current)
        prev_rows = [r for r in rows if r["Season"] == prev["season"] and int(r["Week"]) == int(prev["week"])]
        if tally(prev_rows)["pending"]:
            # This week has an AI board and no card yet. The previous card still
            # has games pending, so it stays the home, card, live board, and record.
            featured = prev
            rankings = load_rankings(int(prev["week"]))
    leader_week = featured if featured is not None else prior_week(WEEKS, current)
    for w in WEEKS:
        build_card(w, tidx, w["slug"] + ".html")
    if featured is None and rankings is not None:
        prev = prior_week(WEEKS, current)
        build_gap_home(current, today, WEEKS, rows, eps, sh, prev, rankings)
        build_card(prev, tidx, "card.html", preface=week_status_html(rankings))
        with open(os.path.join(OUT, "card.html")) as f:
            doc = f.read()
        doc = doc.replace("</main>", build_week_index(WEEKS) + "\n</main>")
        open(os.path.join(OUT, "card.html"), "w").write(doc)
    elif featured is None:
        pending_home(current, today, WEEKS)
        page("card.html", f"Week {current} card pending",
             f'<section class="hero hero-sm"><h1>Week {current} card pending</h1><p class="note">No card file is in the repo for this week. Archived cards are linked from the weeks that exist. This is not a made-up card.</p></section>' + build_week_index(WEEKS),
             desc=f"Week {current} Vector card is not published yet.", active="card.html")
    else:
        build_card(featured, tidx, "card.html")
        with open(os.path.join(OUT, "card.html")) as f:
            doc = f.read()
        doc = doc.replace("</main>", build_week_index(WEEKS) + "\n</main>")
        open(os.path.join(OUT, "card.html"), "w").write(doc)
    record_extra = leaders_html(leader_week) if leader_week else ""
    if featured is not None and (featured.get("as_of") or ""):
        record_extra = (
            f'<p class="note" id="card-as-of">Week {int(featured["week"])} card as of {e(featured["as_of"])}.</p>\n'
            + record_extra
        )
    recap = ((featured or {}).get("prior_recap") or {}) if featured is not None else {}
    if recap.get("text"):
        record_extra = (
            f'<p class="note" id="week-{int(recap.get("week") or 0)}-recap">{e(recap.get("text") or "")}</p>\n'
            + record_extra
        )
    build_record(rows, tidx, extra=record_extra)
    AI_WEEKS = load_ai_weeks()
    for aw in AI_WEEKS:
        build_ai_picks(aw, AI_WEEKS, aw["slug"] + ".html")
    ai_featured = next((w for w in AI_WEEKS if int(w["season"]) == 2026 and int(w["week"]) == current), None)
    if ai_featured:
        build_ai_picks(ai_featured, AI_WEEKS, "ai-picks.html")
    else:
        links = "".join(f'<li><a href="{w["slug"]}.html">Week {w["week"]} &middot; {w["season"]}</a></li>' for w in reversed(AI_WEEKS))
        status = week_status_html(rankings) if rankings else ""
        page("ai-picks.html", f"AI Picks Week {current} pending",
             status + f'<section class="hero hero-sm"><h1>Week {current} AI picks pending</h1><p class="note">No AI board is in the repo for this week. Older boards stay archived. No sides were invented.</p><p class="note"><a href="game.html">Week 6 TNF writeup (SEA @ DEN)</a> stays on its own page.</p><ul class="weeklist">{links}</ul></section>',
             desc=f"Week {current} AI picks are not published yet.", active="ai-picks.html")
    build_game_page(load_game())
    build_episodes(eps)
    official_note = ""
    if leader_week and leaders_text(leader_week):
        official_note = leaders_text(leader_week) + " The contest block below is the Sunday Nov 8, 2026 unofficial snapshot and was not rewritten."
        prior_leaders = prior_week(WEEKS, int(leader_week["week"])) if int(leader_week.get("week") or 0) > 3 else None
        if prior_leaders and leaders_text(prior_leaders) and leaders_text(prior_leaders) not in official_note:
            official_note += " History, original label kept: " + leaders_text(prior_leaders)
    build_shorts(sh, official_note=official_note)
    if featured is None and rankings is not None:
        build_gap_live(current, rows, prior_week(WEEKS, current), rankings)
    elif featured is None:
        page("live.html", "Live Board",
             f'<section class="hero hero-sm"><h1>Live Board</h1><p class="note">Week {current} has no Our Spread card in the repo, so this board is not showing an older week as if it were current.</p></section>',
             desc="Live board is waiting on this week's card.", active="live.html")
    else:
        build_home(WEEKS, rows, tidx, eps, sh, featured, today, rankings)
        write_live_spreads(featured)
        build_live(featured)
    build_methodology()
    build_feed(eps, os.path.join(OUT, "feed.xml"))
    build_misc()
    scan_built_pages()
    shown = f"Week {current}" if featured is None else f"Week {featured['week']} {featured['season']}"
    print(f"Built {len(os.listdir(OUT))} entries in public/ ({shown}; "
          f"{len(rows)} tracker rows; {len(eps)} episodes). Build finished. This is not a publish.")
    if "--validate" in sys.argv:
        validate_feed(os.path.join(OUT, "feed.xml"), expect_items=len(eps))
        if featured is not None:
            validate_live(featured)
        validate_week5()
        validate_week7()
        if current == 9:
            validate_week9()
        if current == 10:
            validate_week10()
        if current == 13:
            validate_week13()
        if current in (14, 15):
            validate_week14()
        if current == 16:
            validate_week16()
        if current == 17:
            validate_week17()
        validate_game()
        validate_analytics()
        validate_seo()
        test_out = os.path.join(ROOT, "tests", "feed.test.xml")
        build_feed(load_episodes(os.path.join(ROOT, "tests", "sample_episodes.json")), test_out)
        validate_feed(test_out, expect_items=1)

if __name__ == "__main__":
    main()
