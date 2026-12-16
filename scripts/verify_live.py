#!/usr/bin/env python3
"""Check the live site after a merge. A local build is not a publish.

Exit 0 only when https://www.vectorpicks.com serves the Wednesday Dec 16 package:
Week 14 Thursday card preserved (15 games, contest lines, NE +4.5 Lean graded WIN),
Saturday update with 2 Best Bets and no Leans, Week 13 final 5-9-0,
tracked weeks 13-11 / 21-28 / 19-26-3 / 54-66-3 with 14 Week 14 rows pending,
the Week 14 leaders Short first, the Saturday Short and the Thursday Short still listed,
and the Week 15 AI board current (Grok not shown, 16 games pending, no Vector Best Bet).
The home date line is Wednesday, Dec 16, 2026 PT because that is the pinned build date.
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
    "assets/live.js",
    "Our Spread is the Week 14",
    "NE +4.5",
    "Entertainment and opinion only",
)
HOME_MARKERS = (
    "Week 14",
    "Wednesday, Dec 16, 2026 PT",
    "Thu Dec 10, 2026 8:30 AM PT",
    "Thursday Dec 10, 2026 card",
    "Byes: ARI, DAL.",
    "1 of 15 graded. 14 games pending. Week 14 so far 1-0 (Leans 1-0; Best Bets 0-0; Card 0-0).",
    "Saturday update (Dec 12, 2026)",
    "Saturday: 2 Best Bets (CIN +2.5, LAR +6.5) - no Leans",
    "No Saturday Lean",
    "Covered by 3.5.",
    "MIN 10, NE 9",
    "WAS +2.5",
    'id="week-13-recap"',
    "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0).",
    'id="tnf"',
    "NE +4.5",
    "Lean",
    "MIN @ NE",
    "Thu Dec 10, 5:15 PM PT",
    "MIN \u22124.5",
    "Our Spread MIN \u22120.5",
    "Gap 4.0",
    "Tuesday Dec 8 provisional market board: NE +4.5, Lean, gap 3.1",
    "never a Best Bet",
    "CIN +2.5",
    "LAR +6.5",
    "SEA \u22127",
    "MIA +16.5",
    "Model side only, not a recommendation",
    "KC 17, LAR 10",
    "DAL 10, SEA 36",
    "SEA -6.5 won",
    "Thursday card",
    "Tiers are confidence labels, not proven probabilities.",
    "Thursday picks, Saturday update.",
    "Graded rows stay the Thursday card.",
    'id="week-13-recap"',
    "LAMBDA LAMBDA LAMBDA-1",
    "45-17-3",
    "Wk13 4-1",
    "JERRYDABEST-1",
    "39-24-2",
    "new leader",
    "BIG LIB-1",
    "fell to 3rd",
    'id="rankings"',
    "Vector power rankings entering Week 14",
    "Injury adjustments are built player by player but remain provisional until Week 14 practice reports",
    "<b>BUF</b></td><td>6.5</td>",
    "<b>SF</b></td><td>5.5</td>",
    "<b>MIA</b></td><td>\u221210.0</td>",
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
    "Tracked weeks",
    "K7FP7elGkwE",
    'data-yt="K7FP7elGkwE"',
    "Week 14 Westgate SuperContest Top 5 Leaders",
    "Bengals, Rams, Ravens &amp; Falcons on 3 of 5",
    "HIPPOBOY320-1 41-22-2",
    "ALL NEVADA TRENDS-1 41-22-2",
    "three entries tied for 4th at 41-22-2",
    "CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each)",
    "b57SmSZGz0M",
    "Week 14 Saturday Update: TNF Lean Covered, CIN &amp; LAR Best Bets Stay | Vector Picks #Shorts",
    "ODVM4-DEcr4",
    "Week 14 NFL AI Picks: NE +4.5 Lean Tonight (MIN @ NE) | Week 13 Recap",
    "HAWAIIAN HAMMAH-2 42-21-2",
    "Entertainment only, not betting advice",
    "Entertainment and opinion only. Not betting advice.",
)
SHORTS_MARKERS = (
    "K7FP7elGkwE",
    "youtube-nocookie.com/embed/K7FP7elGkwE",
    "Week 14 Westgate SuperContest Top 5 Leaders",
    "Bengals, Rams, Ravens &amp; Falcons on 3 of 5",
    "HIPPOBOY320-1 41-22-2",
    "ALL NEVADA TRENDS-1 41-22-2",
    "three entries tied for 4th at 41-22-2",
    "Rigged NFL-1 went 2-3 and is out",
    "2nd is a 2-way tie at 42-21-2",
    "CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each)",
    "BUF -2.5 and LAC +3 (2 of 5 each)",
    "MIN 10-9",
    "b57SmSZGz0M",
    "youtube-nocookie.com/embed/b57SmSZGz0M",
    "Week 14 Saturday Update: TNF Lean Covered, CIN &amp; LAR Best Bets Stay | Vector Picks #Shorts",
    "ODVM4-DEcr4",
    "youtube-nocookie.com/embed/ODVM4-DEcr4",
    "Week 14 NFL AI Picks: NE +4.5 Lean Tonight (MIN @ NE) | Week 13 Recap",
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
    "LAMBDA LAMBDA LAMBDA-1 41-16-3",
    "LAMBDA LAMBDA LAMBDA-1 39-15-1",
    "LAMBDA LAMBDA LAMBDA-1 36-13-1",
    "Sunday Nov 8, 2026 unofficial snapshot",
    "Entertainment and opinion only. Not betting advice.",
    'id="week-9-results"',
    "Unofficial.",
    "Not Westgate official standings",
    "until Westgate posts the Week 9 standings",
    "Official Westgate Week 13 standings",
    "LAMBDA LAMBDA LAMBDA-1 45-17-3",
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
    "Thu Dec 10, 2026 8:30 AM PT",
    "Thursday Dec 10, 2026 card",
    "b57SmSZGz0M",
    "https://www.youtube.com/shorts/b57SmSZGz0M",
    "K7FP7elGkwE",
    "https://www.youtube.com/shorts/K7FP7elGkwE",
    "HIPPOBOY320-1 41-22-2",
    "ALL NEVADA TRENDS-1 41-22-2",
    "Contest-leader rows are not Vector picks",
    "Saturday update (Dec 12, 2026)",
    "Saturday: 2 Best Bets (CIN +2.5, LAR +6.5) - no Leans",
    "Thursday card. Preserved unchanged.",
    "ODVM4-DEcr4",
    "https://www.youtube.com/shorts/ODVM4-DEcr4",
    "Byes: ARI, DAL.",
    "Week 13 final 5-9-0 (Best Bets 0-1-0, Leans 1-2-0, Card 4-6-0).",
    "DAL 10, SEA 36",
    "SEA -6.5 won",
    'id="card-as-of"',
    'id="tnf"',
    "NE +4.5",
    "Lean",
    "MIN @ NE",
    "Thu Dec 10, 5:15 PM PT",
    "MIN \u22124.5",
    "Our Spread MIN \u22120.5",
    "Gap 4.0",
    "Tuesday Dec 8 provisional market board: NE +4.5, Lean, gap 3.1",
    "Tommy DeVito",
    'id="changes-since-tuesday"',
    "CIN +2.5",
    "LAR +6.5",
    "SEA \u22127",
    "HOU \u22122.5",
    "BAL \u22122.5",
    "DEN \u22122.5",
    "CAR \u22125.5",
    "CLE \u22123.5",
    "CHI \u221216.5",
    "PHI \u22122.5",
    "DET \u22129.5",
    "LV \u22123",
    "SF \u22126.5",
    "KC \u22122.5",
    "BUF \u22122.5",
    "JAX \u22126.5",
    "MIA +16.5",
    "Model side only, not a recommendation",
    "Not a fully reconciled rerun.",
    "Tiers are confidence labels, not proven probabilities.",
    "Thursday picks, Saturday update.",
    "45-17-3",
    "JERRYDABEST-1",
    "Westgate SuperContest Week 14 selection sheet",
    "Entertainment only, not betting advice.",
    "KC 17, LAR 10",
    "LAMBDA LAMBDA LAMBDA-1",
    "BIG LIB-1",
    "fell to 3rd",
    "PENDING",
)
AI_MARKERS = (
    "AI Picks Week 15 2026",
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
    "Claude vs Gemini vs ChatGPT (Grok: no answer), plus Vector",
    "Every-game sides (provisional)",
    "Provisional top 5 (no Best Bet this week)",
    "No Best Bets",
    "PHI +11.5",
    "LAC +10.5",
    "JAX +3.5",
    "NYJ \u22124.5",
    "NE +10.5",
    "BUF \u22123",
    "model side only, never recommended",
    "SF @ LAC",
    "Entertainment only.",
    "ai-picks-2026-w15.html",
    "ai-picks-2026-w14.html",
    "game.html",
)
AI_W14_ARCHIVE_MARKERS = (
    "AI Picks Week 14 2026 archive",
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
    "Entertainment only.",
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
    "ai-picks-2026-w13.html",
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
    "Official Westgate Week 13 standings",
    "LAMBDA LAMBDA LAMBDA-1 45-17-3",
    "JERRYDABEST-1",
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
    "21-28-0",
    "20-28-0",
    "19-26-3",
    "54-66-3",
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
    "&middot; 2 pending",
    "&middot; 1 pending",
    "&middot; 11 pending",
    "&middot; 14 pending",
    "MIN 10, NE 9",
    "MIN@NE",
    "NE +4.5",
    "Thu Dec 10, 2026 8:30 AM PT",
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
    bust = url + ("&" if "?" in url else "?") + "cb=20261216w15"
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
        if bets.count("<li>") != 2 or "CIN +2.5" not in bets or "LAR +6.5" not in bets or "MIA" in bets or "NE +4.5" in bets:
            present.append("home Best Bets are not CIN +2.5 and LAR +6.5")
        leans = body.split("Leans:", 1)[-1].split("</p>", 1)[0]
        if "NE +4.5" not in leans or "SEA \u22127" not in leans or "MIA" in leans:
            present.append("home Leans are not NE and SEA")
        if "13 games pending. Not graded." in body or "1 of 13 graded. 12 games pending." in body or "7-7-1" in body or "36-42-1" in body or "12-10-0" in body:
            present.append("home still shows a pending or pre-grade Week 11 record")
        if "16 games pending. Not graded." in body or "1 of 16 graded. 15 games pending." in body or "5 of 16 graded" in body or "Week 12 so far" in body or "Week 12 to date" in body or "through Friday" in body or "18-25-0" in body or "45-51-1" in body:
            present.append("home still shows an in-progress Week 12 record")
        tnf = body.split('id="tnf"', 1)[-1].split("</div>", 1)[0]
        if "NE +4.5" not in tnf or "tier-lean" not in tnf or "MIN @ NE" not in tnf or "tier-bestbet" in tnf or "MIA" in tnf or "LOSS" in tnf or "WIN" not in tnf or "MIN 10, NE 9" not in tnf or "PENDING" in tnf:
            present.append("home TNF is not graded NE +4.5 Lean WIN")
        if "Week 14 card pending" in body or "No Week 14 picks, edges, or line comparisons" in body:
            present.append("home still says the Week 14 card is pending")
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
        card_table.count("PENDING") != 14
        or card_table.count('res-win">WIN') != 1
        or 'res-loss">LOSS' in card_table
        or "Model side only, not a recommendation" not in card_table
        or "NE +4.5" not in card_table
        or "CIN +2.5" not in card_table
        or "LAR +6.5" not in card_table
        or "MIA +16.5" not in card_table
        or "MIN \u22124.5" not in card_table
        or "CHI \u221216.5" not in card_table
        or "JAX \u22126.5" not in card_table
        or "Week 14 card pending" in body
        or "No Week 14 picks, edges, or line comparisons" in body
        or "Week 13 to date" in body
        or "13 games pending" in body
    ):
        present.append("Week 14 Thursday card table is not 14 pending rows plus the graded TNF win")
    if name == "homepage" and ('data-yt="K7FP7elGkwE"' not in body or 'data-yt="b57SmSZGz0M"' in body or 'data-yt="ODVM4-DEcr4"' in body or 'data-yt="5N802Ns-7fI"' in body or 'data-yt="YyUakGWw4LM"' in body or 'data-yt="Mpd8tQDqli0"' in body or 'data-yt="LsvJ61LLLmY"' in body or 'data-yt="vrJB_xGHe2o"' in body or 'data-yt="0NC66TPywiY"' in body or 'data-yt="VMwVPQtbbeo"' in body or 'data-yt="aXnadwU-Z7U"' in body or 'data-yt="Qd7DWqq_jy8"' in body):
        present.append("home latest Short is not the Week 14 leaders Short")
    if name == "card":
        hero = body.split('id="tnf"', 1)[0]
        if "ODVM4-DEcr4" not in hero or "b57SmSZGz0M" not in hero or "K7FP7elGkwE" in hero or "Thu Dec 10, 2026 8:30 AM PT" not in hero or "K7FP7elGkwE" not in body:
            present.append("Week 14 card Shorts are not the Saturday Short in the hero plus the leaders Short")
    if name == "live" and ("assets/live.js" not in body or "Our Spread is the Week 14" not in body or "Week 14 has no card in the repo" in body or "Week 14 card pending" in body):
        present.append("live board is not the Week 14 card")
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
    if name == "ai-picks-w14":
        for edge in ("Wed Dec 16, 2026", "All 16 games are pending.", "SF @ LAC", "No Best Bets"):
            if edge in body:
                present.append(edge)
    if name == "ai-picks":
        top5 = ""
        if "Provisional top 5 (no Best Bet this week)</h3><ol class=\"picks\">" in body:
            top5 = body.split("Provisional top 5 (no Best Bet this week)</h3><ol class=\"picks\">", 1)[1].split("</ol>", 1)[0]
        if "PHI" in top5 or "MIA" in top5 or "BUF" not in top5 or "NYJ" not in top5:
            present.append("Vector top 5 still recommends PHI or MIA, or dropped BUF or NYJ")
        for edge in (
            "Week 10 early look",
            "Week 11 AI picks pending",
            "All 15 games are pending.",
            "All 14 games are pending.",
            "1:16 PM PT",
            "DraftKings line",
            "GB @ LAR",
            "AI Picks Week 15 pending",
            "AI Picks Week 14 pending",
            "AI Picks Week 13 pending",
            "Week 15 card pending",
            "Week 14 card pending",
            "Week 13 card pending",
            "No sides were invented.",
            "Provisional top 5 (not Best Bets)",
            "Same prompt, four AIs, and us.",
            "four chatbots",
            "LAR +2.5",
            "CIN +2.5",
        ):
            if edge in body:
                present.append(edge)
        if "Grok: No answer this week." not in body or "id=\"missing-grok\"" not in body:
            present.append("Grok missing notice is hidden")
    if name == "ai-picks-w09" and "all 15 games are pending" in body.lower():
        present.append("all 15 games are pending")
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
        body.find("K7FP7elGkwE") > body.find("b57SmSZGz0M")
        or body.find("b57SmSZGz0M") > body.find("ODVM4-DEcr4")
        or body.find("ODVM4-DEcr4") > body.find("5N802Ns-7fI")
        or body.find("5N802Ns-7fI") > body.find("YyUakGWw4LM")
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
        ("ai-picks-w14", "https://www.vectorpicks.com/ai-picks-2026-w14.html", AI_W14_ARCHIVE_MARKERS),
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
