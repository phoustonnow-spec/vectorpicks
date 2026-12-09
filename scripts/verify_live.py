#!/usr/bin/env python3
"""Check the live site after a merge. A local build is not a publish.

Exit 0 only when https://www.vectorpicks.com serves the Wednesday Dec 9 package:
Week 14 AI board (15 games, Grok missing, Vector Best Bet CIN +2.5),
Week 14 power rankings and a pending card (no card picks or lines),
Week 13 Thursday card final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0),
tracked weeks 13-11 / 20-28 / 19-26-3 / 53-66-3,
and the Week 13 Shorts still posted.
Exit 1 when production is still an older card or is missing a marker.

  python3 scripts/verify_live.py
"""
import re
import sys
import urllib.request
from datetime import datetime, timezone

HOME_URL = "https://www.vectorpicks.com/"
SHORTS_URL = "https://www.vectorpicks.com/shorts.html"
CARD_URL = "https://www.vectorpicks.com/card.html"
RECORD_URL = "https://www.vectorpicks.com/record.html"
LIVE_URL = "https://www.vectorpicks.com/live.html"
AI_URL = "https://www.vectorpicks.com/ai-picks.html"
W9_CARD_URL = "https://www.vectorpicks.com/card-2026-w09.html"
W10_CARD_URL = "https://www.vectorpicks.com/card-2026-w10.html"
LIVE_MARKERS = (
    "Live Board",
    "Week 14 has no card in the repo",
    "Week 13 final 5-9 (Best Bets 0-1, Leans 1-2, Card 4-6).",
    "Week 14 card pending",
    "No Week 14 picks, edges, or line comparisons",
    "Entertainment and opinion only",
)
HOME_MARKERS = (
    "Week 14",
    "Wednesday, Dec 9, 2026 PT",
    "Week 14 power rankings are posted. The Week 14 card is not.",
    'id="week-14-status"',
    "Week 14 card pending: the Westgate SuperContest Week 14 sheet was not posted as of Tue Dec 8, 2026 8:55 AM PT.",
    "Byes: ARI, DAL.",
    "MIN @ NE (TNF Thu Dec 10)",
    "PIT @ JAX (MNF Mon Dec 14)",
    "No Week 14 picks, edges, or line comparisons are published here.",
    'id="week-13-final"',
    "Week 13 final 5-9 (Best Bets 0-1, Leans 1-2, Card 4-6).",
    "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0).",
    'id="tnf"',
    "LAR +2.5",
    "Best Bet",
    "KC @ LAR",
    "Thu Dec 3, 5:15 PM PT",
    "KC \u22122.5",
    "Our Spread LAR \u22121.8",
    "Gap 4.3",
    "LOSS",
    "ATL +5.5",
    "NO +6.5",
    "NE +9.5",
    "MIA +16.5",
    "Model side only, not a recommendation",
    "Saturday update (Dec 5, 2026)",
    "No Saturday Best Bet - 4 Leans",
    "KC 17, LAR 10",
    "DAL 10, SEA 36",
    "Thursday card",
    "CAR +6.5 at MIN (new)",
    "Tiers are confidence labels, not proven probabilities.",
    "Thursday picks, Saturday update.",
    "Week 12 final 6-8-2 (Best Bets 0-0-0, Leans 2-1-0, Card 4-7-2).",
    "CAR 38, TB 20",
    "TB -3 lost",
    "Graded rows stay the Wednesday card.",
    'id="week-12-recap"',
    "LAMBDA LAMBDA LAMBDA-1",
    "41-16-3",
    "Wk12 2-1-2",
    "BIG LIB-1",
    "36-22-2",
    "took the lead",
    "THREAD CLOD FOOL-1",
    'id="rankings"',
    "Vector power rankings entering Week 14",
    "Injury adjustments are built player by player but remain provisional until Week 14 practice reports",
    "<b>BUF</b></td><td>6.5</td>",
    "<b>SF</b></td><td>5.5</td>",
    "<b>MIA</b></td><td>\u221210.0</td>",
    "13-11-0",
    "20-28-0",
    "19-26-3",
    "53-66-3",
    "+2u",
    "-8u",
    "-7u",
    "-13u",
    "&middot; 0 pending",
    "Tracked weeks",
    "5N802Ns-7fI",
    'data-yt="5N802Ns-7fI"',
    "Week 13 Westgate SuperContest Top 5 Leaders",
    "Texans &amp; Packers on 3 of 5",
    "HAWAIIAN HAMMAH-2 39-19-2",
    "MATTLEGEND27-1 38-20-2",
    "HOU -2.5 and GB -6.5 (3 of 5 each)",
    "5th is alone at 38-20-2",
    "YyUakGWw4LM",
    "Week 13 Saturday Update: Purdy &amp; Penix Questionable, 4 Leans | Vector Picks #Shorts",
    "Mpd8tQDqli0",
    "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks",
    "Also this week",
    "LsvJ61LLLmY",
    "Week 13 NFL AI Picks: LAR +2.5 Best Bet Tonight (KC @ LAR) | Week 12 Recap",
    "Entertainment only, not betting advice",
    "Entertainment and opinion only. Not betting advice.",
)
SHORTS_MARKERS = (
    "5N802Ns-7fI",
    "youtube-nocookie.com/embed/5N802Ns-7fI",
    "Week 13 Westgate SuperContest Top 5 Leaders",
    "Texans &amp; Packers on 3 of 5",
    "HAWAIIAN HAMMAH-2 39-19-2",
    "MATTLEGEND27-1 38-20-2",
    "NEOPOLITAN-1 39-20-1",
    "HOU -2.5 and GB -6.5 (3 of 5 each)",
    "5th is alone at 38-20-2",
    "6th is 37-21-2",
    "CHI -3.5 vs JAX +3.5 is a 2-2 split",
    "KC 17-10",
    "YyUakGWw4LM",
    "youtube-nocookie.com/embed/YyUakGWw4LM",
    "Week 13 Saturday Update: Purdy &amp; Penix Questionable, 4 Leans | Vector Picks #Shorts",
    "Mpd8tQDqli0",
    "youtube-nocookie.com/embed/Mpd8tQDqli0",
    "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks",
    "https://www.tiktok.com/@vector_picks/video/7715226960770731278",
    "LsvJ61LLLmY",
    "Week 13 NFL AI Picks: LAR +2.5 Best Bet Tonight (KC @ LAR) | Week 12 Recap",
    "vrJB_xGHe2o",
    "Week 12 Westgate SuperContest Top 5 Leaders",
    "Seahawks &amp; Patriots on 3 of 5",
    "TEAM SNOOZE-1 36-19",
    "NEOPOLITAN-1 36-18-1",
    "RIGGED NFL-1 37-17-1",
    "SEA +3 and NE +1.5 (3 of 5 each)",
    "Fourth place is a 2-way tie at 36-19",
    "0NC66TPywiY",
    "Week 12 Saturday Update: Purdy Out, SEA +3 Now a Best Bet | Vector Picks #Shorts",
    "VMwVPQtbbeo",
    "Week 12 NFL AI Picks: LAR -2.5 Tonight (GB @ LAR) | Week 11 Recap",
    "aXnadwU-Z7U",
    "Week 11 Westgate SuperContest Top 5 Leaders",
    "MATTLEGEND27-1 34-16",
    "RJ551155-3 33-17",
    "TB +7 (4 of 5)",
    "Contest-leader rows are not Vector picks",
    "Entertainment only, not betting advice",
    "Qd7DWqq_jy8",
    "Week 11 Saturday Update: IND +12.5 Lost TNF, TB +7 Now a Best Bet | Vector Picks",
    "LqjTjbZOWb4",
    "Week 11 NFL AI Picks: IND +12.5 TNF, WAS +6.5 Best Bet | Week 10 Recap",
    "8cZ7qpdWyvU",
    "Week 10 Westgate SuperContest Top 5 Leaders",
    "NEOPOLITAN-1 30-14-1",
    "Leaders agree (2+ of 5)",
    "Entertainment only, not betting advice",
    "fvn8h67Mze0",
    "Week 10 Saturday Update: WAS Covered TNF, MIN Moves Up | Vector Picks",
    "1cY3MSjjkzE",
    "Week 10 NFL AI Picks: WAS +2.5 TNF, DAL",
    "4-NrBHuRlUE",
    "q2OazIWZ5vE",
    "81Pq1yT8hQQ",
    "Week 8 Westgate SuperContest Top 5 Leaders",
    "Week 4 Westgate SuperContest Top 5 Leaders",
    "LAMBDA LAMBDA LAMBDA-1 29-10-1",
    "LAMBDA LAMBDA LAMBDA-1 32-12-1",
    "Official Westgate Week 12 standings",
    "LAMBDA LAMBDA LAMBDA-1 41-16-3",
    "LAMBDA LAMBDA LAMBDA-1 39-15-1",
    "LAMBDA LAMBDA LAMBDA-1 36-13-1",
    "Sunday Nov 8, 2026 unofficial snapshot",
    "Entertainment and opinion only. Not betting advice.",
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
    "JD3-1",
    "BUF@MIN (Monday night) is Pending",
)
CARD_MARKERS = (
    "Week 14 card pending",
    "No Week 14 picks, edges, or line comparisons",
    "Byes: ARI, DAL.",
    "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0).",
    "DAL 10, SEA 36",
    "Thu Dec 3, 2026 8:35 AM PT",
    "Thursday Dec 3, 2026 card",
    'id="card-as-of"',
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
    "ATL +5.5",
    "NO +6.5",
    "NE +9.5",
    "MIA +16.5",
    "Model side only, not a recommendation",
    "Not a fully reconciled rerun.",
    "Tiers are confidence labels, not proven probabilities.",
    "Thursday picks, Saturday update.",
    "Entertainment only, not betting advice.",
    "Saturday update (Dec 5, 2026)",
    "No Saturday Best Bet - 4 Leans",
    "Thursday card. Preserved unchanged.",
    "YyUakGWw4LM",
    "LsvJ61LLLmY",
    "5N802Ns-7fI",
    "HAWAIIAN HAMMAH-2 39-19-2",
    "Contest-leader rows are not Vector picks",
    "KC 17, LAR 10",
    "Week 12 final 6-8-2 (Best Bets 0-0-0, Leans 2-1-0, Card 4-7-2).",
    "CAR 38, TB 20",
    "TB -3 lost",
    "LAMBDA LAMBDA LAMBDA-1",
    "41-16-3",
    "BIG LIB-1",
    "took the lead",
    "WIN",
    "LOSS",
)
AI_MARKERS = (
    "AI Picks Week 14 2026",
    "Wed Dec 9, 2026",
    "Westgate line",
    "Westgate SuperContest Week 14",
    "Partial board.",
    "Grok did not answer. Nothing was filled in.",
    "Grok: No answer this week.",
    "paid modes require a paid plan on this account",
    "two free Fast-mode tries",
    "Something went wrong",
    "GROK IS MISSING THIS WEEK",
    "three of four AIs (Grok missing this week)",
    "three chatbots who answered",
    "All 15 games are pending.",
    "Claude vs Gemini vs ChatGPT (Grok: no answer), plus Vector",
    "Every-game sides (provisional)",
    "Provisional top 5",
    "CIN +2.5",
    "SEA \u22127",
    "NE +4.5",
    "DEN \u22122.5",
    "LAR +6.5",
    "MIN @ NE",
    "Entertainment only.",
    "ai-picks-2026-w14.html",
    "ai-picks-2026-w13.html",
    "game.html",
)
AI_ARCHIVE_MARKERS = (
    "AI Picks Week 13 2026 archive",
    "Wed Dec 2, 2026",
    "Westgate line",
    "Westgate SuperContest Week 13",
    "Partial board.",
    "Grok did not answer. Nothing was filled in.",
    "Grok: No answer this week.",
    "No answer: Expert mode requires a paid plan on this account",
    "three of four AIs (Grok missing this week)",
    "three chatbots who answered",
    "GROK IS MISSING THIS WEEK",
    "As written by ChatGPT",
    "KC +2.5",
    "LAR +2.5",
    "ATL +5.5",
    "CAR +6.5",
    "NO +6.5",
    "NYG +6.5",
    "Provisional top 5 (not Best Bets)",
    "Leans (provisional)",
    "No Best Bets",
    "All 14 games are pending.",
    "Claude vs Gemini vs ChatGPT (Grok: no answer), plus Vector",
    "Entertainment only.",
    "game.html",
    "ai-picks-2026-w13.html",
    "ai-picks-2026-w12.html",
    "ai-picks-2026-w11.html",
    "ai-picks-2026-w10.html",
    "ai-picks-2026-w09.html",
)
RECORD_MARKERS = (
    "Week 10 final 7-7 (Best Bets 1-1, Leans 3-4, Card 3-2).",
    "Week 9 final 3-10",
    "Best Bets 0-2",
    "Leans 3-8",
    "MIN +3.5 is a loss, BUF 23, MIN 6",
    "Tracked weeks",
    "not a full-season total",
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
    "Those 13 grade 9-4",
    "The full card also counts Hold and Provisional",
    "WAS +2.5",
    "WAS 24, NYG 21",
    "LAC 23, BAL 20",
    "IND +12.5",
    "IND 3, HOU 26",
    "WAS +6.5",
    "CIN 20, WAS 22",
    "Week 11 final 6-7 (Best Bets 1-0, Leans 1-1, Card 4-6).",
    "13-10-0",
    "17-25-0",
    "18-25-0",
    "11-13-1",
    "42-49-1",
    "43-49-1",
    "13-15-1",
    "45-51-1",
    "+3u",
    "-2u",
    "-6u",
    "The other 12 Week 11 rows stay pending",
    "Official Westgate Week 12 standings",
    "LAMBDA LAMBDA LAMBDA-1 41-16-3",
    "Gaps, not a complete season",
    "Saturday tier changes are not folded in.",
    "GB@LAR",
    "GB 13, LAR 26",
    "CHI@DET",
    "CHI 39, DET 35",
    "PHI@DAL",
    "PHI 39, DAL 38",
    "KC@BUF",
    "KC 10, BUF 13",
    "DEN@PIT",
    "DEN 5, PIT 27",
    "15 games pending",
    "Week 12 final 6-8-2 (Best Bets 0-0-0, Leans 2-1-0, Card 4-7-2).",
    "19-26-0",
    "15-20-3",
    "48-57-3",
    "48-58-3",
    "13-11-0",
    "20-28-0",
    "19-26-3",
    "53-66-3",
    "Week 13 final 5-9 (Best Bets 0-1, Leans 1-2, Card 4-6).",
    "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0).",
    "+2u",
    "-8u",
    "-13u",
    "-10u",
    "KC 17, LAR 10",
    "DAL 10, SEA 36",
    "-5u",
    "-9u",
    "CAR 38, TB 20",
    "ATL 14, MIN 28",
    "Week 12 is complete, 16 of 16",
    "Thu Dec 3, 2026 8:35 AM PT",
    "KC@LAR",
    "LAR +2.5",
    "MIA +16.5",
    "&middot; 0 pending",
    "None yet.",
    "41-16-3",
    "BIG LIB-1",
)
W11_URL = "https://www.vectorpicks.com/ai-picks-2026-w11.html"
W11_MARKERS = (
    "Week 11",
    "archive",
    "PROVISIONAL",
    "DraftKings line",
    "Not a Westgate card.",
    "1:16 PM PT",
    "All 13 games are pending.",
    "IND +12.5",
    "PIT \u22124.5",
    "NYJ +3",
    "CAR \u22122.5",
    "MIN +3",
    "Claude",
    "Gemini",
    "Grok",
    "ChatGPT",
)
W10_URL = "https://www.vectorpicks.com/ai-picks-2026-w10.html"
W9_URL = "https://www.vectorpicks.com/ai-picks-2026-w09.html"
W10_MARKERS = (
    "Week 10",
    "PROVISIONAL",
    "DraftKings line",
    "Not a Westgate card.",
    "Final: WAS 24, NYG 21",
    "Final: LAC 23, BAL 20",
    "Final: SF 46, DAL 40",
    "JAX −10.5",
    "DAL +4.5",
    "LV +6.5",
)
W9_MARKERS = (
    "Week 9",
    "DraftKings line",
    "Final: BUF 23, MIN 6",
    "Week 10 early look",
    "DAL +4.5",
)
W10_CARD_MARKERS = (
    "Week 10",
    "Week 10 final 7-7",
    "WAS +2.5",
    "WAS +0.3",
    "NYG \u22122.5",
    "DAL +4.5",
    "LAC +4.5",
    "SF 46, DAL 40",
    "LAC 23, BAL 20",
    "1cY3MSjjkzE",
    "fvn8h67Mze0",
    "8cZ7qpdWyvU",
    "Week 10 Saturday update (Nov 14, 2026)",
    "Official Westgate standings after Week 9",
    "Lines: Westgate SuperContest Week 10",
)
W9_CARD_MARKERS = (
    "Thu card line",
    "BAL +10",
    "WAS +5.5",
    "BUF 23, MIN 6",
    "JAX 33, BAL 10",
    "No side",
)
FORBIDDEN = (
    "cXnzFQPN7mE",
    "walterfootball",
    "walter football",
    "unexpected points",
    "kevin cole",
    "dr bob",
    "dr. bob",
    "oddstrader",
    "all 15 games are pending",
    "no top 5",
)
STALE = (
    "the Week 10 Vector card publishes after the official contest lines are out",
    "No Week 10 picks, edges, or line comparisons",
    "Week 10 Westgate card not posted yet",
    "Vector power rankings entering Week 10",
    "11-9-0",
)


def fetch(url):
    bust = url + ("&" if "?" in url else "?") + "cb=20261208tue"
    request = urllib.request.Request(bust, headers={
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "User-Agent": "vectorpicks-verify-live",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8", "replace")
        print(
            f"{url} status {response.status} last-modified {response.headers.get('last-modified')} "
            f"bytes {len(body)} fetched {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        return response.status, body


def check(name, status, body, markers):
    missing = [m for m in markers if m not in body]
    # "bman" is a substring of the manifest filename, not the source name.
    scanned = body.lower().replace("webmanifest", "")
    present = [m for m in FORBIDDEN if m.lower() in scanned]
    if name in ("homepage", "live"):
        for edge in STALE + ("NYJ +8.5", "Week 10 early look", "Week 11 card pending", "No Week 11 picks, edges, or line comparisons"):
            if edge in body:
                present.append(edge)
    if name == "homepage":
        week_card = body.split('class="panel week-card"', 1)[-1].split("</section>", 1)[0]
        bets = week_card.split('<ul class="picks big">', 1)[-1].split("</ul>", 1)[0] if '<ul class="picks big">' in week_card else ""
        if bets.count("<li>") != 1 or "LAR +2.5" not in bets or "MIA" in bets:
            present.append("home Best Bet is not LAR +2.5 alone")
        leans = body.split("Leans:", 1)[-1].split("</p>", 1)[0]
        if "ATL +5.5" not in leans or "NO +6.5" not in leans or "NE +9.5" not in leans or "MIA" in leans:
            present.append("home Leans are not ATL, NO, and NE")
        if "13 games pending. Not graded." in body or "1 of 13 graded. 12 games pending." in body or "7-7-1" in body or "36-42-1" in body or "12-10-0" in body:
            present.append("home still shows a pending or pre-grade Week 11 record")
        if "16 games pending. Not graded." in body or "1 of 16 graded. 15 games pending." in body or "5 of 16 graded" in body or "Week 12 so far" in body or "Week 12 to date" in body or "through Friday" in body or "18-25-0" in body or "45-51-1" in body:
            present.append("home still shows an in-progress Week 12 record")
        tnf = body.split('id="tnf"', 1)[-1].split("</div>", 1)[0]
        if "LAR +2.5" not in tnf or "Best Bet" not in tnf or "KC @ LAR" not in tnf or "LOSS" not in tnf or "KC 17, LAR 10" not in tnf or "MIA" in tnf:
            present.append("home TNF is not graded LAR +2.5 Best Bet loss")
        if "TB +7 at DET (QB status pending)" in body or "Vector numbers are provisional: injury layer still being reconciled" in body:
            present.append("home Week 11 block still reads as pending or provisional")
        if "Week 12 card pending" in body or "No Week 12 picks, edges, or line comparisons" in body or "Week 13 card pending" in body:
            present.append("home still says an older card is unpublished")
        if "Week 13 to date" in body or "1 of 14 graded" in body or "13 games pending" in body or "13 pending" in body:
            present.append("home still shows Week 13 in progress")
        if "Vector power rankings entering Week 13" in body:
            present.append("home is still on the Week 13 rankings")
    card_table = body.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0] if name == "card" else ""
    if name == "card" and (
        "PENDING" in card_table
        or card_table.count('res-loss">LOSS') != 9
        or card_table.count('res-win">WIN') != 5
        or "Model side only, not a recommendation" not in card_table
        or "LAR +2.5" not in card_table
        or "MIA +16.5" not in card_table
        or "KC 17, LAR 10" not in card_table
        or "DAL 10, SEA 36" not in card_table
        or "JAX +3.5" not in card_table
        or "CIN \u22126.5" not in card_table
        or "TEN +4.5" not in card_table
        or "SEA \u22126.5" not in card_table
        or "NYG +6.5" not in card_table
        or "Week 13 to date" in body
        or "13 games pending" in body
    ):
        present.append("Week 13 Thursday card table is not the final 5-9")
    if name == "homepage" and ('data-yt="5N802Ns-7fI"' not in body or 'data-yt="YyUakGWw4LM"' in body or 'data-yt="Mpd8tQDqli0"' in body or 'data-yt="LsvJ61LLLmY"' in body or 'data-yt="vrJB_xGHe2o"' in body or 'data-yt="0NC66TPywiY"' in body or 'data-yt="VMwVPQtbbeo"' in body or 'data-yt="aXnadwU-Z7U"' in body or 'data-yt="Qd7DWqq_jy8"' in body):
        present.append("home latest Short is not the Week 13 leaders Short")
    if name == "card":
        hero = body.split('id="tnf"', 1)[0]
        if "YyUakGWw4LM" not in body or "LsvJ61LLLmY" not in body or "5N802Ns-7fI" not in body or "Mpd8tQDqli0" in body or "YyUakGWw4LM" not in hero or "5N802Ns-7fI" in hero:
            present.append("Week 13 card Shorts are not the Saturday Short, the Thursday Short, and the leaders Short")
    if name == "live" and ("assets/live.js" in body or "Our Spread is the Week 13" in body or "Week 14 has no card in the repo" not in body or "Week 13 final 5-9" not in body):
        present.append("live board is still showing a card as current")
    if name in ("card", "record"):
        for edge in (
            "the Week 10 Vector card publishes after the official contest lines are out",
            "No Week 10 picks, edges, or line comparisons",
            "Week 10 early look",
            "NYJ +8.5",
            "13 Week 10 rows are pending",
        ):
            if edge in body:
                present.append(edge)
    if name in ("homepage", "card") and "No Best Bets this week so far. Updates Saturday." in body:
        present.append("stale No Best Bets wording")
    if name in ("homepage", "card"):
        for edge in ("Leans 19-23", "Card tier 9-7-1", "Full card 39-39-1"):
            if edge in body:
                present.append(edge)
    if name == "ai-picks":
        for edge in (
            "Week 10 early look",
            "Week 11 AI picks pending",
            "All 16 games are pending.",
            "All 14 games are pending.",
            "1:16 PM PT",
            "DraftKings line",
            "GB @ LAR",
            "AI Picks Week 14 pending",
            "AI Picks Week 13 pending",
            "Week 14 card pending",
            "Week 13 card pending",
            "No sides were invented.",
            "No Best Bets",
            "Same prompt, four AIs, and us.",
            "four chatbots",
            "LAR +2.5",
        ):
            if edge in body:
                present.append(edge)
        if "Grok: No answer this week." not in body or "id=\"missing-grok\"" not in body:
            present.append("Grok missing notice is hidden")
    if name == "ai-picks-w11":
        for edge in (
            "Week 10 early look",
            "Week 11 AI picks pending",
            "No sides were invented.",
            "AI picks are not published yet",
        ):
            if edge in body:
                present.append(edge)
        claude = body.split("<h2>Claude</h2>", 1)[-1].split("<h2>", 1)[0]
        order = ["IND +12.5", "PIT \u22124.5", "NYJ +3", "CAR \u22122.5", "MIN +3"]
        pos = [claude.find(p) for p in order]
        if any(i < 0 for i in pos) or pos != sorted(pos):
            present.append("Claude top 5 is not IND +12.5, PIT -4.5, NYJ +3, CAR -2.5, MIN +3")
    if name == "week9-card" and ("WAS +2.5" in body or "1cY3MSjjkzE" in body or "fvn8h67Mze0" in body or "8cZ7qpdWyvU" in body or "Westgate SuperContest Week 10" in body):
        present.append("week 10 card leaked into the week 9 archive")
    if name == "week10-card" and ("Week 11" in body or "IND +12.5" in body or "WAS +6.5" in body or "LqjTjbZOWb4" in body or "aXnadwU-Z7U" in body):
        present.append("week 11 card leaked into the week 10 archive")
    order_bad = name == "shorts" and (
        body.find("5N802Ns-7fI") > body.find("YyUakGWw4LM")
        or body.find("YyUakGWw4LM") > body.find("Mpd8tQDqli0")
        or body.find("Mpd8tQDqli0") > body.find("LsvJ61LLLmY")
        or body.find("LsvJ61LLLmY") > body.find("vrJB_xGHe2o")
        or body.find("vrJB_xGHe2o") > body.find("0NC66TPywiY")
        or body.find("0NC66TPywiY") > body.find("VMwVPQtbbeo")
        or body.find("VMwVPQtbbeo") > body.find("aXnadwU-Z7U")
        or body.find("aXnadwU-Z7U") > body.find("Qd7DWqq_jy8")
        or body.find("Qd7DWqq_jy8") > body.find("LqjTjbZOWb4")
        or body.find("LqjTjbZOWb4") > body.find("8cZ7qpdWyvU")
        or body.find("8cZ7qpdWyvU") > body.find("fvn8h67Mze0")
        or body.find("fvn8h67Mze0") > body.find("1cY3MSjjkzE")
        or body.find("1cY3MSjjkzE") > body.find("4-NrBHuRlUE")
        or body.find("4-NrBHuRlUE") > body.find("q2OazIWZ5vE")
    )
    if status != 200 or missing or present or order_bad:
        print(f"Live {name} does not match this build.")
        if status != 200:
            print(f"status {status}")
        if missing:
            print("missing: " + ", ".join(missing))
        if present:
            print("forbidden: " + ", ".join(present))
        if order_bad:
            print("TNF predictions Short is not before the Thursday Short and the older Shorts")
        return False
    print(f"Live {name} contains the expected markers.")
    return True


def main():
    ok = True
    for name, url, markers in (
        ("homepage", HOME_URL, HOME_MARKERS),
        ("shorts", SHORTS_URL, SHORTS_MARKERS),
        ("live", LIVE_URL, LIVE_MARKERS),
        ("card", CARD_URL, CARD_MARKERS),
        ("record", RECORD_URL, RECORD_MARKERS),
        ("ai-picks", AI_URL, AI_MARKERS),
        ("ai-picks-w13", "https://www.vectorpicks.com/ai-picks-2026-w13.html", AI_ARCHIVE_MARKERS),
        ("ai-picks-w11", W11_URL, W11_MARKERS),
        ("ai-picks-w10", W10_URL, W10_MARKERS),
        ("ai-picks-w09", W9_URL, W9_MARKERS),
        ("week10-card", W10_CARD_URL, W10_CARD_MARKERS),
        ("week9-card", W9_CARD_URL, W9_CARD_MARKERS),
    ):
        status, body = fetch(url)
        ok = check(name, status, body, markers) and ok
    if not ok:
        print("WEBSITE NOT UPDATED")
        print("A green local build is not a publish. Merge to main, wait for Vercel, then run this again.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
