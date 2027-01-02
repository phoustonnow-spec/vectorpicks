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
    assert build.nfl_week(date(2026, 12, 21)) == 15
    assert build.nfl_week(date(2026, 12, 22)) == 16
    assert build.nfl_week(date(2026, 12, 24)) == 16
    assert build.nfl_week(date(2026, 12, 28)) == 16
    assert build.nfl_week(date(2026, 12, 29)) == 17
    assert build.nfl_week(date(2026, 12, 30)) == 17
    assert build.nfl_week(date(2026, 12, 31)) == 17
    assert build.nfl_week(date(2027, 1, 2)) == 17
    assert build.nfl_week(date(2027, 1, 4)) == 17
    assert build.nfl_week(date(2026, 11, 4)) == 9  # gap day belongs to the next week
    assert build.nfl_week(date(2026, 11, 2)) == 8
    assert build.nfl_week(date(2026, 10, 8)) == 5
    assert build.nfl_week(date(2026, 9, 9)) == 1
    assert build.game_date_ok("2026-11-05", 9, 2026)
    assert not build.game_date_ok("2026-10-08", 9, 2026)
    assert not build.game_date_ok("2026-11-04", 9, 2026)
    assert build.game_date_ok("2026-12-31", 17, 2026)
    assert build.game_date_ok("2027-01-02", 17, 2026)
    assert build.game_date_ok("2027-01-03", 17, 2026)
    assert build.game_date_ok("2027-01-04", 17, 2026)
    assert not build.game_date_ok("2027-01-05", 17, 2026)
    assert not build.game_date_ok("2026-12-30", 17, 2026)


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
    assert build.nfl_week(build.today_pt()) == 17
    assert "Week 17" in home and build.stamp_pt(build.today_pt()) in home
    assert "Week 17 power rankings are posted. The Week 17 card is not." not in home
    assert 'id="rankings"' in home
    assert "Week 17 card pending: the Week 17 contest selection sheet was not posted as of Tue Dec 29, 2026 morning PT." not in home
    assert "No Week 17 picks, edges, or line comparisons" not in home
    assert "Vector power rankings entering Week 17 (2026)" in home
    assert "movement vs. Week 16 Tuesday" in home
    assert "BAL @ CIN" in home and "HOU @ GB" in home
    assert "No byes in Week 17." in home
    assert "Thu Dec 31, 2026 morning PT" in home
    assert "Westgate SuperContest Week 17 sheet, PDF created Wed Dec 30 11:36 AM PT" in home
    assert "BAL +10.5" in home and "Lean (downgraded)" in home
    assert "DAL -3" in home and "Best Bet" in home
    assert "HOU +3.5" in home and "ATL +2.5" in home and "DEN -2.5" in home
    assert "TEN +2.5" in home and "ARI +5.5" in home and "PHI +17" in home
    assert "model side only, never recommended" in home
    assert "Week 16 final 16/16 at original Westgate lines, Wednesday Dec 23 card of record: full card 10-6-0, Best Bets 1-0-0 (KC +3 won, SF 9, KC 20), Leans 0-0-0, Card 9-6-0." in home
    assert "NYG 10, DET 17" in home and "NYG +5.5 lost" in home
    assert "11-5-0" in home
    assert "Week 17 Thursday Short coming soon" not in home
    assert "gHK5NDh6XWg" in home and 'data-yt="gHK5NDh6XWg"' in home
    assert "jeLX5LlkPlI" in home and 'data-yt="jeLX5LlkPlI"' not in home
    assert "Week 17 Saturday Update: BAL +10.5 Covered, Best Bet DAL -3 | Vector Picks #Shorts" in home
    assert "Week 17 NFL AI Picks: BAL +10.5 Thursday (BAL @ CIN) | Week 16 Recap 10-6 #Shorts" in home
    assert "{{YOUTUBE_SHORT_URL}}" not in home and "{{TIKTOK_URL}}" not in home
    box = home.split('class="panel record-box"', 1)[1].split("</section>", 1)[0]
    assert "15-12-0" in box and "23-28-0" in box and "43-44-3" in box and "82-85-3" in box
    assert "22-28-0" not in box and "81-85-3" not in box
    assert "14-12-0" not in box and "36-40-3" not in box and "73-81-3" not in box
    assert "34-38-3" not in box and "71-79-3" not in box
    assert "+3u" in box and "-5u" in box and "-1u" in box and "-3u" in box
    assert "-8u" not in box and "+2u" not in box and "-6u" not in box and "-4u" not in box
    assert "&middot; 15 pending" in box
    assert "Week 17 pending: 15 (1 Best Bet, 0 Lean, 14 Card)" in home
    assert "Saturday update (Jan 2, 2027)" in home
    assert "Thursday Dec 31 card of record" in home
    assert "BAL 30, CIN 37" in home
    assert "Week 17 Saturday Short coming soon" not in home
    assert "OFFICIAL Week 16 leader results" in home
    assert "52-25-3" in home and "48-31-1" in home
    assert "SF 9, KC 20" in home
    assert "Vector power rankings entering Week 16" not in home
    assert "Vector power rankings entering Week 15" not in home
    assert "Vector power rankings entering Week 14" not in home
    shorts = open(os.path.join(root, "shorts.html"), encoding="utf-8").read()
    assert "04Y_tiJnsbM" not in home and 'data-yt="04Y_tiJnsbM"' not in home
    assert "yyVF0iTj6NE" not in home and 'data-yt="yyVF0iTj6NE"' not in home
    assert "0jJNacTcdY0" not in home
    assert 'data-yt="0jJNacTcdY0"' not in home
    assert 'data-yt="BQ5B6eK55KQ"' not in home and 'data-yt="Px97aqAy3ng"' not in home and 'data-yt="0Xcpz2yzVew"' not in home
    assert "Contest-leader rows are not Vector picks" in home
    assert "tiktok.com" not in home.lower()
    assert 'data-yt="5N802Ns-7fI"' not in home and 'data-yt="YyUakGWw4LM"' not in home and 'data-yt="Mpd8tQDqli0"' not in home and 'data-yt="LsvJ61LLLmY"' not in home
    assert "LAMBDA LAMBDA LAMBDA-1" in home
    assert "JJ &amp; JF-1" in home
    assert "These standings are not Vector picks." in home
    assert "Week 17" in home.split('class="panel home-short"', 1)[1].split("</section>", 1)[0]
    assert "Week 17 Saturday Short coming soon" not in shorts
    assert "gHK5NDh6XWg" in shorts and shorts.find("gHK5NDh6XWg") < shorts.find("jeLX5LlkPlI")
    assert "youtube-nocookie.com/embed/gHK5NDh6XWg" in shorts
    assert "jeLX5LlkPlI" in shorts and shorts.find("jeLX5LlkPlI") < shorts.find("04Y_tiJnsbM")
    assert "youtube-nocookie.com/embed/jeLX5LlkPlI" in shorts
    assert "Week 17 NFL AI Picks: BAL +10.5 Thursday (BAL @ CIN) | Week 16 Recap 10-6 #Shorts" in shorts
    assert 'data-yt="vrJB_xGHe2o"' not in home and 'data-yt="0NC66TPywiY"' not in home and 'data-yt="VMwVPQtbbeo"' not in home
    assert 'data-yt="aXnadwU-Z7U"' not in home and 'data-yt="Qd7DWqq_jy8"' not in home
    assert "Entertainment only, not betting advice" in home
    assert "MATTLEGEND27-1 34-16" in shorts and "RJ551155-3 33-17" in shorts and "TB +7 (4 of 5)" in shorts
    assert "Contest-leader rows are not Vector picks" in shorts
    assert "04Y_tiJnsbM" in shorts and shorts.find("04Y_tiJnsbM") < shorts.find("yyVF0iTj6NE")
    assert "youtube-nocookie.com/embed/04Y_tiJnsbM" in shorts
    assert "NEOPOLITAN-1 (46-28-1)" in shorts and "PIT +3 and LV -3 (3 of 5 each)" in shorts
    assert "yyVF0iTj6NE" in shorts and shorts.find("yyVF0iTj6NE") < shorts.find("0jJNacTcdY0")
    assert "youtube-nocookie.com/embed/yyVF0iTj6NE" in shorts
    assert "Week 16 Saturday Update: 2-2 Start, Best Bet KC +3 | Vector Picks #Shorts" in shorts
    assert "0jJNacTcdY0" in shorts and shorts.find("0jJNacTcdY0") < shorts.find("BQ5B6eK55KQ")
    assert "youtube-nocookie.com/embed/0jJNacTcdY0" in shorts
    assert "Week 16 NFL AI Picks: HOU -7 Thursday (HOU @ PHI) | Week 15 Recap 10-6 #Shorts" in shorts
    week16_short = shorts.split("0jJNacTcdY0", 1)[-1].split("BQ5B6eK55KQ", 1)[0]
    assert "tiktok.com" not in week16_short.lower()
    assert "{{TIKTOK_URL}}" not in shorts and "{{YOUTUBE_SHORT_URL}}" not in shorts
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
    assert "Saturday update (Dec 19, 2026)" not in card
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
    assert "Unofficial" in shorts and "LAMBDA LAMBDA LAMBDA-1 49-23-3" in shorts and "JJ &amp; JF-1 45-29-1" in shorts
    assert "LAMBDA LAMBDA LAMBDA-1 45-17-3" in shorts and "JJ &amp; JF-1" in shorts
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
    assert "Week 17 card pending: the Week 17 contest selection sheet was not posted as of Tue Dec 29, 2026 morning PT." not in card
    assert "Thu Dec 31, 2026 morning PT" in card
    assert 'id="tnf"' in card and "BAL +10.5" in card and "BAL @ CIN" in card
    assert "DAL -3" in card and "Best Bet" in card
    assert "model side only, never recommended" in card
    assert "Week 16 final 16/16" in card
    assert "Week 13 card pending" not in card and "No Week 13 picks, edges, or line comparisons" not in card
    assert "Week 13 to date" not in card and "13 games pending" not in card
    assert "Week 12 card pending" not in card and "No Week 12 picks, edges, or line comparisons" not in card
    card_table = card.split('id="week-17-card-table"', 1)[-1].split("</section>", 1)[0]
    assert card_table.count("<tr") == 17
    bal_row = card_table.split("BAL @ CIN", 1)[-1].split("</tr>", 1)[0]
    assert "BAL +10.5" in bal_row and "Lean (downgraded)" in bal_row
    dal_row = card_table.split("NYG @ DAL", 1)[-1].split("</tr>", 1)[0]
    assert "DAL" in dal_row and "Best Bet" in dal_row
    phi_row = card_table.split("PHI @ SF", 1)[-1].split("</tr>", 1)[0]
    assert "PHI +17" in phi_row and "never recommended" in phi_row
    assert "card-2026-w16.html" in card
    assert "Week 17 Thursday Short coming soon" not in card
    assert "Week 17 Saturday Short coming soon" not in card
    assert "gHK5NDh6XWg" in card
    assert "Saturday update (Jan 2, 2027)" in card
    assert "Thursday Dec 31 card of record" in card
    assert "jeLX5LlkPlI" in card
    assert "https://www.youtube.com/shorts/jeLX5LlkPlI" in card
    sat = card.split('id="week-17-saturday"', 1)[-1].split("</section>", 1)[0]
    assert sat.split("<tbody>", 1)[-1].split("</tbody>", 1)[0].count("<tr") == 16
    assert "WAS +6.5" in card
    assert "yyVF0iTj6NE" not in card.split('id="tnf"', 1)[0]
    w16_card = open(os.path.join(root, "card-2026-w16.html"), encoding="utf-8").read()
    assert "Wed Dec 23, 2026 ~9:00 PM PT" in w16_card and "Saturday update (Dec 26, 2026)" in w16_card
    assert "NYG +5.5" in w16_card and "10-6-0" in w16_card and "NYG 10, DET 17" in w16_card
    assert "Week 17" not in w16_card.split('id="tnf"', 1)[0]
    w15_card = open(os.path.join(root, "card-2026-w15.html"), encoding="utf-8").read()
    assert "Thu Dec 17, 2026 8:50 AM PT" in w15_card and "Saturday update (Dec 19, 2026)" in w15_card
    w15_table = w15_card.split("Full card: Market vs Our Spread", 1)[-1].split("</section>", 1)[0]
    assert w15_table.count('res-win">WIN') == 10 and w15_table.count('res-loss">LOSS') == 6
    assert "NE +10.5" in w15_table and "NE 23, KC 20" in w15_table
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
    assert "model side only, never recommended" in card
    hero = card.split('id="tnf"', 1)[0]
    assert "Thu Dec 31, 2026 morning PT" in hero
    assert "gHK5NDh6XWg" in hero
    assert "jeLX5LlkPlI" in hero
    assert "yyVF0iTj6NE" not in hero and "0jJNacTcdY0" not in hero and "04Y_tiJnsbM" not in hero
    w17_card = open(os.path.join(root, "card-2026-w17.html"), encoding="utf-8").read()
    assert "jeLX5LlkPlI" in w17_card and "Week 17 Thursday Short coming soon" not in w17_card
    assert "Week 17 Saturday Short coming soon" not in w17_card
    assert "gHK5NDh6XWg" in w17_card
    assert "Saturday update (Jan 2, 2027)" in w17_card
    assert "LAMBDA LAMBDA LAMBDA-1" in card and "OFFICIAL Week 16 leader results" in card
    assert "Contest-leader rows are not Vector picks" in card
    assert "K7FP7elGkwE" in w14_card and "HIPPOBOY320-1 41-22-2" in w14_card and "45-17-3" in w14_card
    w13_hero = w13_card.split('id="tnf"', 1)[0]
    assert "YyUakGWw4LM" in w13_hero and "Thu Dec 3, 2026 8:35 AM PT" in w13_hero
    assert "LAMBDA LAMBDA LAMBDA-1" in w13_card and "41-16-3" in w13_card
    w11 = open(os.path.join(root, "ai-picks-2026-w11.html"), encoding="utf-8").read()
    assert "cXnzFQPN7mE" not in home + ai + card + shorts + archive + w11
    assert "<title>AI Picks Week 17 2026 |" in ai
    assert "Wed Dec 30, 2026" in ai and "Westgate SuperContest Week 17" in ai
    assert "Partial board." in ai and "Grok: No answer this week." in ai
    assert "declined to pick any game" in ai and "No Grok picks are shown or graded for Week 17." in ai
    assert "three of four AIs with usable picks" in ai and "Gemini" in ai and "ChatGPT" in ai and "Claude" in ai
    assert "DAL -3" in ai or "DAL \u22123" in ai
    assert "Every-game sides (provisional)" in ai
    assert "Provisional top 5 (DAL -3 provisional Best Bet; TEN +2.5 and ARI +5.5 model sides only, excluded" in ai
    vec_top5 = ai.split("Provisional top 5 (DAL -3 provisional Best Bet;", 1)[-1].split("<ol class=\"picks\">", 1)[-1].split("</ol>", 1)[0]
    assert "MIN" in vec_top5 and "PHI" not in vec_top5 and "MIA" not in vec_top5
    phi_row = ai.split("PHI @ SF", 1)[-1].split("</tr>", 1)[0]
    assert "PHI +17" in phi_row and "model side only, never recommended" in phi_row
    mia_row = ai.split("BUF @ MIA", 1)[-1].split("</tr>", 1)[0]
    assert "BUF" in mia_row and "MIA +16.5" not in mia_row.split('data-l="Vector"', 1)[-1]
    assert "All 16 games are pending." in ai
    assert "Sat 01/02" in ai and "Sun 01/03" in ai and "Mon 01/04" in ai
    assert "ai-picks-2026-w17.html" in ai and "ai-picks-2026-w16.html" in ai and "ai-picks-2026-w15.html" in ai and "ai-picks-2026-w14.html" in ai
    assert "AI Picks Week 17 pending" not in ai and "No sides were invented." not in ai
    assert "Gemini: No answer this week." not in ai
    w17_ai = open(os.path.join(root, "ai-picks-2026-w17.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 17 2026 archive |" in w17_ai
    assert "Grok: No answer this week." in w17_ai and "declined to pick any game" in w17_ai
    assert "All 16 games are pending." in w17_ai and "Final:" not in w17_ai
    w16_ai = open(os.path.join(root, "ai-picks-2026-w16.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 16 2026 archive |" in w16_ai
    assert "Gemini: No answer this week." in w16_ai and "Grok: No answer this week." in w16_ai
    assert "Wed Dec 30, 2026" not in w16_ai and "BAL @ CIN" not in w16_ai
    w15_ai = open(os.path.join(root, "ai-picks-2026-w15.html"), encoding="utf-8").read()
    assert "<title>AI Picks Week 15 2026 archive |" in w15_ai
    assert "All 16 games are pending." in w15_ai and "Grok: No answer this week." in w15_ai and "No Best Bets" in w15_ai
    assert "Wed Dec 23, 2026" not in w15_ai and "HOU @ PHI" not in w15_ai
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
