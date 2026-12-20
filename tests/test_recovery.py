#!/usr/bin/env python3
"""Guards for the Week 9 recovery. No network.

  python3 tests/test_recovery.py
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build


def test_calendar():
    assert build.nfl_week(date(2026, 11, 7)) == 9
    assert build.nfl_week(date(2026, 11, 5)) == 9
    assert build.nfl_week(date(2026, 11, 9)) == 9
    assert build.nfl_week(date(2026, 11, 10)) == 10
    assert build.nfl_week(date(2026, 11, 11)) == 10
    assert build.nfl_week(date(2026, 11, 12)) == 10
    assert build.nfl_week(date(2026, 11, 16)) == 10
    assert build.nfl_week(date(2026, 11, 17)) == 11
    assert build.nfl_week(date(2026, 11, 18)) == 11
    assert build.nfl_week(date(2026, 11, 19)) == 11
    assert build.nfl_week(date(2026, 11, 23)) == 11
    assert build.nfl_week(date(2026, 11, 24)) == 12
    assert build.nfl_week(date(2026, 11, 25)) == 12
    assert build.nfl_week(date(2026, 11, 30)) == 12
    assert build.nfl_week(date(2026, 12, 1)) == 13
    assert build.nfl_week(date(2026, 12, 3)) == 13
    assert build.nfl_week(date(2026, 12, 7)) == 13
    assert build.nfl_week(date(2026, 12, 8)) == 14
    assert build.nfl_week(date(2026, 12, 9)) == 14
    assert build.nfl_week(date(2026, 12, 10)) == 14
    assert build.nfl_week(date(2026, 12, 14)) == 14
    assert build.nfl_week(date(2026, 12, 15)) == 15
    assert build.nfl_week(date(2026, 12, 16)) == 15
    assert build.nfl_week(date(2026, 12, 17)) == 15
    assert build.nfl_week(date(2026, 11, 4)) == 9  # gap day belongs to the next week
    assert build.nfl_week(date(2026, 11, 2)) == 8
    assert build.nfl_week(date(2026, 10, 8)) == 5
    assert build.nfl_week(date(2026, 9, 9)) == 1
    assert build.game_date_ok("2026-11-05", 9, 2026)
    assert not build.game_date_ok("2026-10-08", 9, 2026)
    assert not build.game_date_ok("2026-11-04", 9, 2026)


def test_tnf_grade():
    game = {"game": "JAX@BAL", "score": {"away": 33, "home": 10, "status": "final"}}
    assert build.grade_ats("BAL +10", game) == "L"
    assert build.grade_ats("JAX -10", game) == "W"
    assert build.grade_ats("BAL +10", {"game": "JAX@BAL"}) is None


def test_names_and_private_video():
    assert build.BANNED_PUBLIC.search("Walter Nolen is out") is None
    assert build.public_name_violation("Walter Nolen is out") is None
    assert build.public_name_violation("WalterFootball")
    assert build.public_name_violation("See Walter for the card")
    assert build.public_name_violation("SportsLine")
    assert build.BANNED_PUBLIC.search("walter football")
    assert build.BANNED_PUBLIC.search("Kevin Cole")
    try:
        build.assert_public_video("cXnzFQPN7mE", "test")
    except SystemExit as err:
        assert "cXnzFQPN7mE" in str(err)
    else:
        raise AssertionError("private video was allowed")


def test_built_pages():
    root = build.OUT
    home = open(os.path.join(root, "index.html"), encoding="utf-8").read()
    ai = open(os.path.join(root, "ai-picks.html"), encoding="utf-8").read()
    card = open(os.path.join(root, "card.html"), encoding="utf-8").read()
    archive_card = open(os.path.join(root, "card-2026-w09.html"), encoding="utf-8").read()
    assert build.nfl_week(build.today_pt()) == 15
    assert "Week 15" in home and build.stamp_pt(build.today_pt()) in home
    assert "Thu Dec 17, 2026 8:50 AM PT" in home and "Thursday Dec 17, 2026 card" in home
    assert "Week 14 power rankings are posted. The Week 14 card is not." not in home
    assert 'id="week-14-status"' not in home and 'id="rankings"' not in home
    assert "Week 15 card pending" not in home
    assert "No Week 15 picks, edges, or line comparisons" not in home
    assert 'id="tnf"' in home and "LAC +10.5" in home and "SF @ LAC" in home
    assert "Thu Dec 17, 5:15 PM PT" in home and "SF \u221210.5" in home and "Gap 2.2" in home
    assert "Tuesday Dec 15 provisional market board: LAC +10.5, gap 2.0" in home
    assert "No Best Bets this week" in home and "No Leans this week." in home
    assert "Saturday update (Dec 19, 2026)" in home
    assert "Saturday update: no Best Bets, no Leans - top plays NYJ -4.5, BUF -3, HOU -3.5" in home
    assert "SF 31, LAC 21" in home and "WIN" in home
    assert "1 of 16 graded. 15 games pending." in home
    assert "16 games pending. Not graded." not in home
    assert "PHI +11.5" in home and "MIA +13.5" in home
    assert "Model side only, not a recommendation" in home
    assert 'id="week-14-recap"' in home
    assert "Week 14 final 8-7-0 (Best Bets 1-1-0, Leans 2-0-0, Card 5-6-0)." in home
    assert "PIT 9, JAX 27" in home and "PIT +6.5 lost" in home
    assert "KC 20, CIN 30" in home and "LAR 12, SF 27" in home and "NYG 10, SEA 38" in home and "MIN 10, NE 9" in home
    assert "1 of 14 graded. 13 games pending." not in home
    assert "14 games pending. Not graded." not in home
    assert "Week 13 to date" not in home and "13 games pending" not in home and "13 pending" not in home
    assert "1 of 15 graded" not in home and "Week 14 so far" not in home
    assert "Thursday card" in home
    assert "LAMBDA LAMBDA LAMBDA-1" in home and "48-19-3" in home
    assert "JJ &amp; JF-1" in home and "42-27-1" in home and "tied for 2nd" in home
    assert "DAWGS-1" in home and "BIG LIB-1" in home and "JERRYDABEST-1" in home
    assert "No Best Bets this week so far. Updates Saturday." not in home
    assert "5 of 16 graded. 11 games pending." not in home
    assert "Week 12 so far" not in home and "Week 12 to date" not in home and "through Friday" not in home
    assert "Week 15 so far 1-0" in home or "1-0" in home
    assert "TB +7 at DET (QB status pending)" not in home
    assert "Vector numbers are provisional: injury layer still being reconciled" not in home
    assert "1 of 13 graded. 12 games pending." not in home
    assert "Week 12 card pending" not in home and "No Week 12 picks, edges, or line comparisons" not in home
    assert "Week 13 card pending" not in home and "No Week 13 picks, edges, or line comparisons" not in home
    assert "Thursday picks, Saturday update." in home
    assert "Week 11 card pending" not in home and "No Week 11 picks, edges, or line comparisons" not in home
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    assert "14-12-0" in box and "22-28-0" in box and "25-32-3" in box and "62-73-3" in box
    assert "24-32-3" not in box and "61-73-3" not in box
    assert "13-11-0" not in box and "21-28-0" not in box and "19-26-3" not in box and "54-66-3" not in box
    assert "20-28-0" not in box and "53-66-3" not in box
    assert "13-10-0" not in box and "48-57-3" not in box and "48-58-3" not in box
    assert "19-26-0" not in box and "15-20-3" not in box
    assert "18-25-0" not in home and "13-15-1" not in home and "45-51-1" not in home
    assert "11-13-1" not in home and "43-49-1" not in home
    assert "17-25-0" not in home and "42-49-1" not in home
    assert "+2u" in box and "-6u" in box and "-7u" in box and "-11u" in box
    assert "-8u" not in box and "-12u" not in box and "-13u" not in box
    assert "+3u" not in box and "-9u" not in box and "-10u" not in box and "-5u" not in box
    assert "-2u" not in home
    assert "7-7-1" not in home and "36-42-1" not in home and "12-10-0" not in home
    assert box.count("&middot; 0 pending") == 2 and box.count("&middot; 15 pending") == 2
    assert "&middot; 2 pending" not in box and "&middot; 1 pending" not in box and "&middot; 11 pending" not in box and "&middot; 14 pending" not in box
    assert "&middot; 16 pending" not in box
    assert "&middot; 3 pending" not in box
    assert "&middot; 10 pending" not in box and "&middot; 13 pending" not in box
    assert "9 pending" not in home and "12 pending" not in home
    assert "Vector power rankings entering Week 15" not in home
    assert "Vector power rankings entering Week 14" not in home
    assert "Vector power rankings entering Week 13" not in home
    assert "Vector power rankings entering Week 12" not in home
    assert "11-9-0" not in home
    assert "NYJ +8.5" not in home and "Week 10 early look" not in home
    assert "Vector power rankings entering Week 10" not in home
    assert "Vector power rankings entering Week 11" not in home
    shorts = open(os.path.join(root, "shorts.html"), encoding="utf-8").read()
    assert "BQ5B6eK55KQ" in home and 'data-yt="BQ5B6eK55KQ"' in home
    assert "Week 15 Westgate SuperContest Top 5 Leaders | Bears on 3 of 5, Browns vs Giants split #Shorts" in home
    assert "Px97aqAy3ng" in home and 'data-yt="Px97aqAy3ng"' not in home
    assert "Week 15 Saturday Update: TNF LAC +10.5 Covered, No Best Bets | Vector Picks #Shorts" in home
    assert "0Xcpz2yzVew" in home
    assert "Also this week" in home and "https://www.youtube.com/shorts/Px97aqAy3ng" in home and "https://www.youtube.com/shorts/0Xcpz2yzVew" in home
    assert 'data-yt="0Xcpz2yzVew"' not in home and 'data-yt="K7FP7elGkwE"' not in home and 'data-yt="b57SmSZGz0M"' not in home and 'data-yt="ODVM4-DEcr4"' not in home
    short_panel = home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    also = short_panel.split("Also this week", 1)[1]
    assert also.find("Px97aqAy3ng") < also.find("0Xcpz2yzVew")
    assert "HIPPOBOY320-1 43-25-2" in home and "NEOPOLITAN-1 43-26-1" in home
    assert "CHI +3 (3 of 5)" in home and "CLE +3 vs NYG -3 is a 2-2 split" in home
    assert "5th place Hippoboy320-1 43-25-2 stands alone" in home and "Contest-leader rows are not Vector picks" in home
    assert 'data-yt="5N802Ns-7fI"' not in home and 'data-yt="YyUakGWw4LM"' not in home and 'data-yt="Mpd8tQDqli0"' not in home and 'data-yt="LsvJ61LLLmY"' not in home
    assert "HIPPOBOY320-1" in home and "43-25-2" in home and "ALL NEVADA TRENDS-1" in home
    assert "48-19-3" in home and "HAWAIIAN HAMMAH-2" in home and "45-23-2" in home
    assert "These standings are not Vector picks." in home
    assert 'data-yt="vrJB_xGHe2o"' not in home and 'data-yt="0NC66TPywiY"' not in home and 'data-yt="VMwVPQtbbeo"' not in home
    assert 'data-yt="aXnadwU-Z7U"' not in home and 'data-yt="Qd7DWqq_jy8"' not in home
    assert "Entertainment only, not betting advice" in home
    assert "MATTLEGEND27-1 34-16" in shorts and "RJ551155-3 33-17" in shorts and "TB +7 (4 of 5)" in shorts
    assert "Contest-leader rows are not Vector picks" in shorts
    assert "BQ5B6eK55KQ" in shorts and shorts.find("BQ5B6eK55KQ") < shorts.find("Px97aqAy3ng")
    assert "youtube-nocookie.com/embed/BQ5B6eK55KQ" in shorts
    assert "HIPPOBOY320-1 43-25-2" in shorts and "NEOPOLITAN-1 43-26-1" in shorts and "5th place Hippoboy320-1 43-25-2 stands alone" in shorts
    assert "Px97aqAy3ng" in shorts and shorts.find("Px97aqAy3ng") < shorts.find("0Xcpz2yzVew")
    assert "youtube-nocookie.com/embed/Px97aqAy3ng" in shorts
    assert "0Xcpz2yzVew" in shorts and shorts.find("0Xcpz2yzVew") < shorts.find("K7FP7elGkwE")
    assert "youtube-nocookie.com/embed/0Xcpz2yzVew" in shorts
    assert "K7FP7elGkwE" in shorts and shorts.find("K7FP7elGkwE") < shorts.find("b57SmSZGz0M")
    assert "youtube-nocookie.com/embed/K7FP7elGkwE" in shorts
    assert "HIPPOBOY320-1 41-22-2" in shorts and "ALL NEVADA TRENDS-1 41-22-2" in shorts and "three entries tied for 4th at 41-22-2" in shorts
    assert "b57SmSZGz0M" in shorts and shorts.find("b57SmSZGz0M") < shorts.find("ODVM4-DEcr4")
    assert "youtube-nocookie.com/embed/b57SmSZGz0M" in shorts
    assert "ODVM4-DEcr4" in shorts and shorts.find("ODVM4-DEcr4") < shorts.find("5N802Ns-7fI")
    assert "youtube-nocookie.com/embed/ODVM4-DEcr4" in shorts
    assert "5N802Ns-7fI" in shorts and shorts.find("5N802Ns-7fI") < shorts.find("YyUakGWw4LM")
    assert "youtube-nocookie.com/embed/5N802Ns-7fI" in shorts
    assert "HAWAIIAN HAMMAH-2 39-19-2" in shorts and "MATTLEGEND27-1 38-20-2" in shorts and "5th is alone at 38-20-2" in shorts
    assert "YyUakGWw4LM" in shorts and shorts.find("YyUakGWw4LM") < shorts.find("Mpd8tQDqli0")
    assert "youtube-nocookie.com/embed/YyUakGWw4LM" in shorts
    assert "Mpd8tQDqli0" in shorts and shorts.find("Mpd8tQDqli0") < shorts.find("LsvJ61LLLmY")
    assert "youtube-nocookie.com/embed/Mpd8tQDqli0" in shorts
    assert "https://www.tiktok.com/@vector_picks/video/7715226960770731278" in shorts
    assert "AI predicts TNF: Rams 23, Chiefs 21 | Vector Picks" in shorts
    pred_card = shorts.split("youtube-nocookie.com/embed/Mpd8tQDqli0", 1)[1].split('<div class="short">', 1)[0]
    for bad in ("spread", "odds", "vegas", "westgate", "best bet", "21+"):
        assert bad not in pred_card.lower()
    assert "Mpd8tQDqli0" not in card
    assert "https://www.youtube.com/shorts/Px97aqAy3ng" in card.split('id="tnf"', 1)[0]
    assert "https://www.youtube.com/shorts/0Xcpz2yzVew" in card.split('id="tnf"', 1)[0]
    assert "Saturday update (Dec 19, 2026)" in card and "Thursday card. Preserved unchanged." in card
    w13_card = open(os.path.join(root, "card-2026-w13.html"), encoding="utf-8").read()
    assert "5N802Ns-7fI" in w13_card and "YyUakGWw4LM" in w13_card and "LsvJ61LLLmY" in w13_card
    assert "HAWAIIAN HAMMAH-2 39-19-2" in w13_card and "Contest-leader rows are not Vector picks" in w13_card
    assert "Saturday update (Dec 5, 2026)" in w13_card and "No Saturday Best Bet - 4 Leans" in w13_card
    assert 'id="thursday-card"' in w13_card and "Thursday card. Preserved unchanged." in w13_card
    assert "LsvJ61LLLmY" in shorts and shorts.find("LsvJ61LLLmY") < shorts.find("vrJB_xGHe2o")
    assert "Week 13 NFL AI Picks: LAR +2.5 Best Bet Tonight (KC @ LAR) | Week 12 Recap" in shorts
    assert "vrJB_xGHe2o" in shorts and shorts.find("vrJB_xGHe2o") < shorts.find("0NC66TPywiY")
    assert "TEAM SNOOZE-1 36-19" in shorts and "NEOPOLITAN-1 36-18-1" in shorts and "RIGGED NFL-1 37-17-1" in shorts
    assert "SEA +3 and NE +1.5 (3 of 5 each)" in shorts
    assert "Fourth place is a 2-way tie at 36-19" in shorts
    assert "0NC66TPywiY" in shorts and shorts.find("0NC66TPywiY") < shorts.find("VMwVPQtbbeo")
    assert "VMwVPQtbbeo" in shorts and shorts.find("VMwVPQtbbeo") < shorts.find("aXnadwU-Z7U")
    assert "aXnadwU-Z7U" in shorts and shorts.find("aXnadwU-Z7U") < shorts.find("Qd7DWqq_jy8")
    assert "Qd7DWqq_jy8" in shorts and shorts.find("Qd7DWqq_jy8") < shorts.find("LqjTjbZOWb4")
    assert "LqjTjbZOWb4" in shorts and shorts.find("LqjTjbZOWb4") < shorts.find("8cZ7qpdWyvU")
    assert "8cZ7qpdWyvU" in shorts and shorts.find("8cZ7qpdWyvU") < shorts.find("fvn8h67Mze0")
    assert "fvn8h67Mze0" in shorts and shorts.find("fvn8h67Mze0") < shorts.find("1cY3MSjjkzE")
    assert "1cY3MSjjkzE" in shorts and shorts.find("1cY3MSjjkzE") < shorts.find("4-NrBHuRlUE")
    assert "Week 10 Westgate SuperContest Top 5 Leaders" in shorts
    assert "NEOPOLITAN-1 30-14-1" in shorts and "Entertainment only, not betting advice" in shorts
    assert "Week 10 Saturday Update: WAS Covered TNF, MIN Moves Up | Vector Picks" in shorts
    assert "4-NrBHuRlUE" in shorts and shorts.find("4-NrBHuRlUE") < shorts.find("q2OazIWZ5vE")
    assert "Week 9 Saturday Update" in shorts
    assert "81Pq1yT8hQQ" in shorts and "Week 4 Westgate SuperContest Top 5 Leaders" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 29-10-1" in shorts and "RIGGED NFL-1 29-10-1" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 32-12-1" in shorts
    assert "Entertainment and opinion only. Not betting advice." in shorts
    assert 'id="week-9-results"' in shorts
    assert "Unofficial." in shorts and "Not Westgate official standings" in shorts
    assert "11-11 with 3 pending" in shorts and "9-16 with 5 pending" in shorts
    assert "tie for fifth" in shorts and "JD3-1" in shorts and "THREAD CLOD FOOL-1" in shorts
    assert "BUF@MIN (Monday night) is Pending" in shorts
    assert shorts.count('res-win">WIN') == 20
    assert shorts.count('res-loss">LOSS') == 27
    assert shorts.count('res-pend">Pending') == 8
    assert "Official Westgate Week 14 standings" in shorts and "LAMBDA LAMBDA LAMBDA-1 48-19-3" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 45-17-3" in shorts and "JJ &amp; JF-1" in shorts and "tied for 2nd" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 41-16-3" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 39-15-1" in shorts and "LAMBDA LAMBDA LAMBDA-1 36-13-1" in shorts
    assert "Sunday Nov 8, 2026 unofficial snapshot" in shorts
    lowered = shorts.lower()
    for bad in ("kevin cole", "unexpected points", "walterfootball", "walter football", "dr bob", "dr. bob"):
        assert bad not in lowered
    assert "splash" not in lowered and "bman" not in lowered.split("webmanifest")[-1]
    archive = open(os.path.join(root, "ai-picks-2026-w09.html"), encoding="utf-8").read()
    w10 = open(os.path.join(root, "ai-picks-2026-w10.html"), encoding="utf-8").read()
    assert "4-NrBHuRlUE" in archive_card and "q2OazIWZ5vE" in archive_card and "Thu card line" in archive_card
    assert "BUF 23, MIN 6" in archive_card and "MIN +3.5" in archive_card and "No side" in archive_card
    assert "WAS +2.5" not in archive_card and "1cY3MSjjkzE" not in archive_card and "fvn8h67Mze0" not in archive_card and "8cZ7qpdWyvU" not in archive_card
    assert "Week 11" not in archive_card
    w10_card = open(os.path.join(root, "card-2026-w10.html"), encoding="utf-8").read()
    assert "WAS +2.5" in w10_card and "DAL +4.5" in w10_card and "LAC +4.5" in w10_card
    assert "Week 10 final 7-7" in w10_card and "PENDING" not in w10_card.split("Full card: Market vs Our Spread", 1)[-1]
    assert "Week 10 early look" not in w10_card and "Thu card line" not in w10_card
    assert "1cY3MSjjkzE" in w10_card and "fvn8h67Mze0" in w10_card and "8cZ7qpdWyvU" in w10_card
    assert "Week 10 Saturday update (Nov 14, 2026)" in w10_card
    assert "WAS 24, NYG 21" in w10_card and "WAS +0.3" in w10_card
    assert "Week 11" not in w10_card and "IND +12.5" not in w10_card and "WAS +6.5" not in w10_card and "LqjTjbZOWb4" not in w10_card and "aXnadwU-Z7U" not in w10_card
    assert "Thu Dec 17, 2026 8:50 AM PT" in card and "Thursday Dec 17, 2026 card" in card
    assert 'id="tnf"' in card and "LAC +10.5" in card and "SF @ LAC" in card
    assert "No Best Bets this week so far. Updates Saturday." not in card
    assert "No Best Bets this week" in card and "No Leans this week." in card
    assert "HOU" in card and "Saturday update: no Best Bets, no Leans" in card
    assert "Week 15 card pending" not in card and "No Week 15 picks, edges, or line comparisons" not in card
    assert "Week 13 card pending" not in card and "No Week 13 picks, edges, or line comparisons" not in card
    assert "Week 13 to date" not in card and "13 games pending" not in card
    assert "Week 12 card pending" not in card and "No Week 12 picks, edges, or line comparisons" not in card
    card_table = card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    assert card_table.count("PENDING") == 15
    assert card_table.count('res-win">WIN') == 1 and 'res-loss">LOSS' not in card_table
    lac_row = card_table.split("SF @ LAC", 1)[-1].split("</tr>", 1)[0]
    assert "LAC +10.5" in lac_row and "WIN" in lac_row and "SF 31, LAC 21" in lac_row and "SF \u221210.5" in lac_row and "Card star" in lac_row
    phi_row = card_table.split("SEA @ PHI", 1)[-1].split("</tr>", 1)[0]
    assert "PHI +11.5" in phi_row and "Model side only, not a recommendation" in phi_row and "PENDING" in phi_row
    mia_row = card_table.split("MIA @ GB", 1)[-1].split("</tr>", 1)[0]
    assert "MIA +13.5" in mia_row and "Model side only, not a recommendation" in mia_row and "PENDING" in mia_row
    assert "Week 14 final 8-7-0" in card and "PIT 9, JAX 27" in card
    w14_card = open(os.path.join(root, "card-2026-w14.html"), encoding="utf-8").read()
    assert "Thu Dec 10, 2026 8:30 AM PT" in w14_card and "Thursday Dec 10, 2026 card" in w14_card
    assert "Saturday update (Dec 12, 2026)" in w14_card and "b57SmSZGz0M" in w14_card and "WAS +2.5" in w14_card
    w14_table = w14_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    assert w14_table.count("PENDING") == 0
    assert w14_table.count('res-win">WIN') == 8 and w14_table.count('res-loss">LOSS') == 7
    ne_row = w14_table.split("MIN @ NE", 1)[-1].split("</tr>", 1)[0]
    assert "NE +4.5" in ne_row and "WIN" in ne_row and "MIN 10, NE 9" in ne_row
    assert "Week 13 final 5-9-0" in w14_card and "DAL 10, SEA 36" in w14_card
    assert "Thu Dec 3, 2026 8:35 AM PT" in w13_card and "Thursday Dec 3, 2026 card" in w13_card
    w13_table = w13_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    assert w13_table.count("PENDING") == 0
    assert w13_table.count('res-loss">LOSS') == 9 and w13_table.count('res-win">WIN') == 5
    kc_row = w13_table.split("KC @ LAR", 1)[-1].split("</tr>", 1)[0]
    assert "LAR +2.5" in kc_row and "LOSS" in kc_row and "KC 17, LAR 10" in kc_row
    old_mia = w13_table.split("MIA @ DEN", 1)[-1].split("</tr>", 1)[0]
    assert "MIA +16.5" in old_mia and "Model side only, not a recommendation" in old_mia and "LOSS" in old_mia
    sea_row = w13_table.split("DAL @ SEA", 1)[-1].split("</tr>", 1)[0]
    assert "SEA \u22126.5" in sea_row and "WIN" in sea_row and "DAL 10, SEA 36" in sea_row
    assert "Week 12 final 6-8-2" in w13_card and "CAR 38, TB 20" in w13_card
    assert "Week 14" not in w13_card
    w12_archive = open(os.path.join(root, "card-2026-w12.html"), encoding="utf-8").read()
    assert "GB @ LAR" in w12_archive and "Wednesday card: no Best Bets" in w12_archive and "LAR \u22122.5" in w12_archive
    assert "Saturday update posted Nov 28." in w12_archive
    assert "Week 13" not in w12_archive
    w12_table = w12_archive.split("Full card: Market vs Our Spread", 1)[-1]
    assert w12_table.count("PENDING") == 0
    assert w12_table.count('res-win">WIN') == 6
    assert w12_table.count('res-loss">LOSS') == 8
    assert w12_table.count('res-push">PUSH') == 2
    gb_row = w12_table.split("GB @ LAR", 1)[-1].split("</tr>", 1)[0]
    assert "WIN" in gb_row and "GB 13, LAR 26" in gb_row and "PENDING" not in gb_row
    assert "Saturday update (Nov 28, 2026)" in w12_archive and "0NC66TPywiY" in w12_archive
    assert "Model side only, not a recommendation" in w12_table.split("PHI @ DAL", 1)[-1].split("</tr>", 1)[0]
    assert "Model side only, not a recommendation" in w12_table.split("NYJ @ MIA", 1)[-1].split("</tr>", 1)[0]
    w11_card = open(os.path.join(root, "card-2026-w11.html"), encoding="utf-8").read()
    assert "IND +12.5" in w11_card and "WAS +6.5" in w11_card and "HOU \u221212.5" in w11_card
    w11_table = w11_card.split("Full card: Market vs Our Spread", 1)[-1]
    assert w11_table.count("PENDING") == 0
    assert w11_table.count('res-win">WIN') == 6 and w11_table.count('res-loss">LOSS') == 7
    assert "IND 3, HOU 26" in w11_card and "Week 11 Saturday update (Nov 21, 2026)" in w11_card
    assert "CIN 20, WAS 22" in w11_card
    assert "Week 10 early look" not in card and "Thu card line" not in card
    assert "https://www.youtube.com/shorts/Qd7DWqq_jy8" in w11_card
    assert "https://www.youtube.com/shorts/LqjTjbZOWb4" in w11_card
    assert "https://www.youtube.com/shorts/aXnadwU-Z7U" in w11_card
    assert "MATTLEGEND27-1 34-16" in w11_card and "Contest-leader rows are not Vector picks" in w11_card
    hero = w11_card.split("<h1>", 1)[1].split('id="tnf"', 1)[0]
    assert "Qd7DWqq_jy8" in hero and "aXnadwU-Z7U" not in hero
    assert "Model side only, not a recommendation" in card
    hero = card.split('id="tnf"', 1)[0]
    assert "Thu Dec 17, 2026 8:50 AM PT" in hero and "Px97aqAy3ng" in hero and "0Xcpz2yzVew" in hero and "BQ5B6eK55KQ" not in hero and "K7FP7elGkwE" not in hero and "ODVM4-DEcr4" not in hero and "b57SmSZGz0M" not in hero
    assert "BQ5B6eK55KQ" in card and "HIPPOBOY320-1 43-25-2" in card and "Contest-leader rows are not Vector picks" in card
    assert "K7FP7elGkwE" not in card and "HIPPOBOY320-1 41-22-2" not in card
    assert "vrJB_xGHe2o" not in card and "0NC66TPywiY" not in card and "5N802Ns-7fI" not in card
    assert "LAMBDA LAMBDA LAMBDA-1" in card and "48-19-3" in card
    assert "K7FP7elGkwE" in w14_card and "HIPPOBOY320-1 41-22-2" in w14_card and "45-17-3" in w14_card
    w13_hero = w13_card.split('id="tnf"', 1)[0]
    assert "YyUakGWw4LM" in w13_hero and "Thu Dec 3, 2026 8:35 AM PT" in w13_hero
    assert "LAMBDA LAMBDA LAMBDA-1" in w13_card and "41-16-3" in w13_card
    w11 = open(os.path.join(root, "ai-picks-2026-w11.html"), encoding="utf-8").read()
    assert "cXnzFQPN7mE" not in home + ai + card + shorts + archive + w11
    assert "<title>AI Picks Week 15 2026 |" in ai and "<title>AI Picks Week 15 2026 archive |" not in ai
    assert "AI Picks Week 15 pending" not in ai and "AI Picks Week 14 pending" not in ai and "No sides were invented." not in ai and "Week 14 card pending" not in ai
    assert "AI Picks Week 13 pending" not in ai and "Week 13 card pending" not in ai
    assert "Wed Dec 16, 2026" in ai and "Westgate line" in ai and "Partial board." in ai
    assert "Grok: No answer this week." in ai and "could not be matched to the Westgate lines" in ai
    assert "three of four AIs with usable picks" in ai and "three chatbots who answered" in ai and "four chatbots" not in ai
    assert "All 16 games are pending." in ai and "All 15 games are pending." not in ai and "All 14 games are pending." not in ai
    assert "PHI +11.5" in ai and "model side only, never recommended" in ai
    assert "LAC +10.5" in ai and "JAX +3.5" in ai and "NYJ \u22124.5" in ai and "NE +10.5" in ai and "BUF \u22123" in ai
    top5 = ai.split("Provisional top 5 (no Best Bet this week)</h3><ol class=\"picks\">", 1)[1].split("</ol>", 1)[0]
    assert "PHI" not in top5 and "MIA" not in top5 and "BUF" in top5 and "NYJ" in top5
    assert "Provisional top 5 (no Best Bet this week)" in ai and "Every-game sides (provisional)" in ai and "No Best Bets" in ai
    assert "ai-picks-2026-w15.html" in ai and "ai-picks-2026-w14.html" in ai
    w15_ai = open(os.path.join(root, "ai-picks-2026-w15.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 15 2026 archive |" in w15_ai
    assert "All 16 games are pending." in w15_ai and "Grok: No answer this week." in w15_ai and "No Best Bets" in w15_ai
    w14_ai = open(os.path.join(root, "ai-picks-2026-w14.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 14 2026 archive |" in w14_ai
    assert "All 15 games are pending." in w14_ai and "Grok: No answer this week." in w14_ai and "CIN +2.5" in w14_ai
    assert "Wed Dec 16, 2026" not in w14_ai and "All 16 games are pending." not in w14_ai and "SF @ LAC" not in w14_ai
    w13_ai = open(os.path.join(root, "ai-picks-2026-w13.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 13 2026 archive |" in w13_ai
    assert "All 16 games are pending." not in w13_ai and "GB @ LAR" not in w13_ai and "four chatbots" not in w13_ai
    assert "Wed Dec 2, 2026" in w13_ai and "Westgate line" in w13_ai and "Partial board." in w13_ai
    assert "Grok: No answer this week." in w13_ai and "No answer this week" in w13_ai
    assert "Expert mode requires a paid plan on this account" in w13_ai
    assert "three of four AIs (Grok missing this week)" in w13_ai and "three chatbots who answered" in w13_ai
    assert "KC +2.5" in w13_ai and "As written by ChatGPT" in w13_ai and "LAR +2.5" in w13_ai
    assert "Provisional top 5 (not Best Bets)" in w13_ai and "No Best Bets" in w13_ai
    assert "ATL +5.5" in w13_ai and "CAR +6.5" in w13_ai and "NO +6.5" in w13_ai and "NYG +6.5" in w13_ai
    assert "No answer this week" not in home and "Partial board." not in card
    w12_ai = open(os.path.join(root, "ai-picks-2026-w12.html"), encoding="utf-8").read()
    assert "All 16 games are pending." in w12_ai and "Westgate line" in w12_ai and "No Best Bets" in w12_ai
    assert "Final:" not in w12_ai and "No answer this week" not in w12_ai and "Wed Dec 2, 2026" not in w12_ai
    assert "PROVISIONAL" in w11 and "DraftKings line" in w11 and "Not a Westgate card." in w11
    assert "IND +12.5" in w11 and "Final:" not in w11
    assert "PROVISIONAL" in w10 and "DraftKings line" in w10 and "Not a Westgate card." in w10
    assert "Final: LAC 23, BAL 20" in w10 and "Final: SF 46, DAL 40" in w10
    assert w10.count("Final:") == 14
    assert "1:16 PM PT" not in w10 and "IND @ HOU" not in w10
    assert "ai-picks-2026-w13.html" in ai and "ai-picks-2026-w12.html" in ai and "ai-picks-2026-w11.html" in ai and "ai-picks-2026-w10.html" in ai and "Week 9" in archive
    assert "DraftKings line" in archive and "Westgate line" not in archive.split("ai-grid", 1)[-1][:500]
    assert 'id="vector-top5"' in archive and "Vector Top 5" in archive and "Westgate SuperContest" in archive
    assert "ARI +12.5" in archive and ">2-3<" in archive
    assert "Week 10 early look" in archive and "DAL +4.5" in archive and "Byes: CHI, DEN, PHI, TB" in archive
    assert "SEA@LV" not in archive and "SEA @ LV" not in archive
    assert "all 15 games are pending" not in archive.lower() and "no top 5" not in archive.lower()
    assert "Monday night, pending" not in archive and "BUF @ MIN not final" not in archive
    assert "Final: BUF 23, MIN 6" in archive
    assert "Final: CIN 34, ATL 17" in archive and "Final: CLE 22, NO 23 (OT)" in archive
    assert "49-37-2" in archive and "48-38-2" in archive and "33-34-2" in archive
    assert "Thu card line" in archive_card
    assert "This is not a publish" not in home
    text = open(os.path.join(build.ROOT, "build.py"), encoding="utf-8").read()
    assert "This is not a publish." in text
    assert "Published successfully" not in text


def test_week9_leader_grades():
    import json
    sh = json.load(open(os.path.join(build.DATA, "shorts.json"), encoding="utf-8"))
    graded = build.grade_leader_block(sh["leader_results"])
    cards = {}
    for contest in graded["contests"]:
        for ent in contest["entries"]:
            cards[(contest["id"], ent["name"])] = [row["result"] for row in ent["results"]]
            assert len(ent["picks"]) == 5
    assert cards[("supercontest", "LAMBDA LAMBDA LAMBDA-1")] == ["W", "W", "W", "L", "L"]
    assert cards[("supercontest", "RIGGED NFL-1")] == ["L", "L", "W", "W", "pending"]
    assert cards[("supercontest", "MATTLEGEND27-1")] == ["L", "W", "W", "W", "L"]
    assert cards[("supercontest", "JJ & JF-1")] == ["L", "L", "L", "W", "pending"]
    assert cards[("supercontest", "RJ551155-3")] == ["L", "W", "W", "L", "pending"]
    assert cards[("gold", "JJ & JF-1")] == cards[("supercontest", "JJ & JF-1")]
    assert cards[("gold", "THREAD CLOD FOOL-1")] == ["W", "L", "W", "L", "pending"]
    assert cards[("gold", "JERRYDABEST-1")] == ["L", "L", "W", "W", "pending"]
    assert cards[("gold", "JUST WIN BABY-1")] == ["L", "W", "L", "L", "W"]
    assert cards[("gold", "RJ551155-1")] == cards[("supercontest", "RJ551155-3")]
    assert cards[("gold", "JD3-1")] == ["L", "L", "L", "L", "pending"]
    by_id = {c["id"]: c for c in graded["contests"]}
    assert (by_id["supercontest"]["wins"], by_id["supercontest"]["losses"], by_id["supercontest"]["pending"]) == (11, 11, 3)
    assert (by_id["gold"]["wins"], by_id["gold"]["losses"], by_id["gold"]["pending"]) == (9, 16, 5)
    assert len(by_id["supercontest"]["entries"]) == 5
    assert len(by_id["gold"]["entries"]) == 6
    pending = [row for c in graded["contests"] for ent in c["entries"] for row in ent["results"] if row["result"] == "pending"]
    assert pending and all(row["game"] == "BUF@MIN" for row in pending)
    assert len(pending) == 8


def test_full_card_rule_rejects_a_pass():
    weeks = [{
        "season": 2026,
        "week": 10,
        "line_column": "Posted line",
        "line_source": "example",
        "pass_policy": "full",
        "games": [{
            "game": "NYJ@KC",
            "date": "2026-11-15",
            "tier": "Pass",
            "pick": "No side",
        }],
    }]
    try:
        build.validate_sources(weeks, [], {"shorts": [], "never_embed": ["cXnzFQPN7mE"]})
    except SystemExit as err:
        assert "side on every game" in str(err)
    else:
        raise AssertionError("a Week 10 pass was accepted")


def main():
    test_calendar()
    test_tnf_grade()
    test_names_and_private_video()
    test_built_pages()
    test_week9_leader_grades()
    test_full_card_rule_rejects_a_pass()
    print("OK recovery guards")


if __name__ == "__main__":
    main()
