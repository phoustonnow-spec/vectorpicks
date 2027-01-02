# Publishing VectorPicks

The live site is this GitHub repo. Vercel serves the committed `public/` directory from `main`. It does not run `build.py`. A file on another machine, including anything under `/workspace/site` or `/workspace/shorts`, is not a publish.

Checked on Nov 7, 2026: `https://www.vectorpicks.com/` matched `public/index.html` at `3f67cc5` byte for byte, and the last GitHub production deployment of that commit was Oct 23, 2026. Newer cards had never been pushed here.

## Source

1. Add or edit files in `data/`. Do not invent a line, score, injury, or model rerun.
2. Name the board. A DraftKings week stays labeled DraftKings. Do not regrade it with another book's number.
3. Keep the original card. A Saturday change goes in `saturday_update` and is not folded into the graded rows unless that note is explicitly the pre-kickoff card and is shown as its own card.
4. From Week 10 on, Vector has a side on every game. Confidence and Best Bet are separate from the side. There is no validated Best Bet probability.
5. The public method is v3: market + 0.35 × (healthy v2 − market), then injuries, home field about 2 points, 0 at a neutral site. Do not put private coefficients in this repo.
6. Grade from a saved public scoreboard snapshot. A final with no W, L, or P fails the build. A game that has not been played stays `pending`.
7. Add a row to `data/production-ledger.json` for the week. Video ids must be unique. `cXnzFQPN7mE` is private and is never an embed.
8. Do not put paid-source names, account identifiers, secrets, or private pool entries in `data/` or `public/`.

## Build

```bash
python3 build.py --validate
python3 tests/test_recovery.py
node tests/test_live_board.js
node tests/test_scores_api.js
node tests/test_odds_api.js
```

The build prints `This is not a publish.` That line is required. `VECTORPICKS_TODAY=YYYY-MM-DD` is for tests only. A normal build uses the Pacific calendar.

## Pull request

Commit the `data/` inputs and the regenerated `public/` on a branch. Open a pull request into `main`. GitHub Actions runs the same build and tests. Do not skip or disable that check.

## Merge and deploy

Merging to `main` is what Vercel deploys. The GitHub deployments API records a production deployment for that commit. This repo does not change DNS, the domain, or billing.

## Live check

After Vercel finishes:

```bash
python3 scripts/verify_live.py
```

Exit 0 means the live homepage contains the current week's markers. Exit 1 means production is still older. A green local build does not change that result. Also confirm the deployment SHA matches the merge commit.

## Backup

Keep the week's source files in the repo. A copy in Google Drive is a backup, not the site. If Drive and `main` disagree, `main` is what the site can publish, and the disagreement is reported on the pull request rather than silently copied in.

## What failed this week

Report it in the pull request. For Jan 2, 2027 the Saturday update is separate from the Thursday Dec 31 Week 17 card of record. ESPN final checked Sat Jan 2, 2027 morning PT: BAL 30, CIN 37 (OT). BAL +10.5 wins, Lean. Week 17 to date is 1-0-0 with 15 pending. Tracked weeks are Best Bets 15-12-0, Leans 23-28-0, Card 43-44-3, full card 82-85-3. Saturday Best Bet: DAL -3. Saturday Picks: HOU +3.5, DET +5.5, ATL +2.5, DEN -2.5, LAR -3.5. Saturday side and tier changes are not folded into the graded rows. PHI +17 and MIA +16.5 stay model side only, never recommended. The Week 17 Saturday Short is https://www.youtube.com/shorts/gHK5NDh6XWg. The Thursday Short https://www.youtube.com/shorts/jeLX5LlkPlI stays labeled Thursday. Entertainment only, not betting advice. Open gaps:

- The Week 17 Saturday Short is the Saturday update and is not a line change.
- Saturday card is not folded into the graded rows.
- PHI +17 and MIA +16.5 stay model side only, never recommended. ARI +5.5 stays model side only.
- The Week 17 AI board stays its own board and is not graded from this card.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 31, 2026 the Thursday card is the Week 17 card of record on the Westgate SuperContest Week 17 sheet (PDF created Wed Dec 30 11:36 AM PT). No official Wednesday card was published. Stamp: Thu Dec 31, 2026 morning PT. 16 games, all pending. Every game has a side; no passes. Only Best Bet: DAL -3. Thursday Lean (downgraded): BAL +10.5, BAL @ CIN, Thu Dec 31, 5:15 PM PT. Top picks: DAL -3, HOU +3.5, ATL +2.5, DEN -2.5. TEN +2.5 and ARI +5.5 are model sides only. PHI +17 is a model side only, never recommended. Every edge under 1.0 is a coin flip / model side, not a recommendation. Thursday card uses Vector's Tuesday Dec 29 model with Wednesday Dec 30 injury and line estimates; Thursday morning checked the NFL.com and public injury reports. This is not a fresh fully reconciled numerical run. Approximate values are marked. Saturday Jan 2 update to follow. Week 16 stays the Wednesday Dec 23 card of record, final 10-6-0, Best Bets 1-0-0, Leans 0-0-0, Card 9-6-0. Monday night is NYG 10, DET 17 (NYG +5.5 lost). Tracked weeks stay Best Bets 15-12-0, Leans 22-28-0, Card 43-44-3, full card 81-85-3. Week 17 pending: 16 (1 Best Bet, 1 Lean, 14 Card). Official Week 16 contest-leader results are posted and are not Vector picks. The Week 17 Thursday Short is https://www.youtube.com/shorts/jeLX5LlkPlI. It is on the home Latest Short, the Week 17 card, and the Shorts page. It is not a line change. The Week 17 AI board stays its own board. Entertainment only, not betting advice. Open gaps:

- The Week 17 Thursday Short is https://www.youtube.com/shorts/jeLX5LlkPlI. It is the published Thursday card and is not a line change.
- Thursday card uses Vector's Tuesday Dec 29 model with Wednesday Dec 30 injury and line estimates. Not a fresh fully reconciled numerical run.
- TEN +2.5 and ARI +5.5 are model sides only. PHI +17 is a model side only, never recommended.
- The Week 17 AI board stays its own board and is not graded from this card.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 30, 2026 the Wednesday AI board is the Westgate SuperContest Week 17 selection sheet (PDF created Wed Dec 30, 11:36 AM PT). 16 games, all pending. Games run Thursday, Saturday, Sunday, and Monday, including dates in 2027. Claude, ChatGPT, and Gemini each answered all 16 games, three Best Bets, and a ranked top 5. Grok is not shown: the first attempt stopped without an answer, and the retry declined to pick. Nothing was filled in for Grok. Vector has one provisional Best Bet, DAL -3. Vector's provisional top 5 is DAL -3, HOU +3.5, ATL +2.5, MIN -4.5, DEN -2.5. PHI +17 is a model side only, never recommended, and stays out of Best Bets and the top 5. Vector's BUF @ MIA side is BUF -16.5, not MIA. TEN +2.5 and ARI +5.5 are model sides only and stay out of Best Bets and the top 5. The weekly card, the record, the rankings, and the home card stay the Tuesday Dec 29 package: Week 17 rankings posted, Week 17 card pending, Week 16 final 10-6-0. Entertainment only, not betting advice. Open gaps:

- No Week 17 card, edges, or lines. The card still waits on that sheet. The AI board is its own board and is not graded from the card.
- Grok has no Week 17 picks on the board. Nothing was filled in.
- Vector's TEN and ARI sides are model sides only and stay out of its top 5.
- Injury adjustments on the Week 17 rankings are provisional until Week 17 practice reports. No byes in Week 17. Not a fresh full rerun.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 16 AI board stays archived and is not graded from this package.
- Entertainment only, not betting advice.

For Dec 29, 2026 the Tuesday package grades Week 16 complete and posts Week 17 power rankings. Week 16 is 16 of 16 at the Wednesday Dec 23 night contest lines: full card 10-6-0, Best Bets 1-0-0, Leans 0-0-0, Card 9-6-0. Monday night is NYG 10, DET 17 (NYG +5.5 lost). The only Best Bet, KC +3, won (SF 9, KC 20). Tracked weeks are Best Bets 15-12-0 (+3u), Leans 22-28-0 (−6u), Card tier 43-44-3 (−1u), full card 81-85-3 (−4u), including the Week 5 Hold 1-0 and Provisional 0-1. The Week 17 contest sheet was not posted as of Tue Dec 29, 2026 morning PT, so there is no Week 17 card and no Week 17 line. Saturday side change stays a note. Applied, the Saturday card would be 11-5-0 vs the Wednesday night card of record 10-6-0. Graded rows stay the Wednesday-night card. MIA +4 and DAL +3.5 stay model side only, never recommended. The Wednesday-night, Saturday, and leaders Shorts stay listed. Open gaps:

- No Week 17 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 17 rankings are provisional until Week 17 practice reports. No byes in Week 17. Not a fresh full rerun.
- Saturday Week 16 side and tier changes stay a note. Graded rows stay the Wednesday-night card.
- MIA +4 and DAL +3.5 stay model side only, never recommended. They are on the full card.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 16 AI board stays its own board and is not graded from this package.
- Contest-leader rows are not Vector picks and were not added to the tracker.
- Entertainment only, not betting advice.

For Dec 27, 2026 the public Short is https://www.youtube.com/shorts/04Y_tiJnsbM (Week 16 Westgate SuperContest Top 5 Leaders | Steelers and Raiders on 3 of 5). It lists the supplied top 5 Week 16 picks at the Westgate SuperContest Week 16 contest lines, using standings through Week 15. No tie at the cut: the two entries tied for 4th (46-27-2) are both in the top five, and 6th place NEOPOLITAN-1 (46-28-1) is half a point back. Second place is a two-way tie at 47-26-2, and fourth place is a two-way tie at 46-27-2. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/yyVF0iTj6NE and the Wednesday-night Short https://www.youtube.com/shorts/0jJNacTcdY0 stay listed. Shared sides: PIT +3 and LV -3 (3 of 5 each); BUF -3 (2 of 5, won Friday), CLE +2.5 and NYJ -1.5 (2 of 5 each). No game has two or more leaders on each side. Opposite-side splits: BUF -3 (2) vs DEN +3 (1); CHI -3.5 (1) vs GB +3.5 (1); DET -5.5 (1) vs NYG +5.5 (1); SF -3 (1) vs KC +3 (1). DEN +3 already lost Friday, BUF 24-20. GB +3.5 already won Friday, GB 19-21; Packers covered. CHI -3.5 already lost Friday, CHI 21-19; Bears won by 2, short of 3.5. BUF -3 already won Friday, BUF 24-20. LAR +3.5 already lost Friday, LAR 13-20. WAS +7 already won Saturday, WAS 17-10. The Saturday card agrees on PIT +3 (Pick), LV -3 (Pick), and NYJ -1.5 (Card), and goes the other way on BUF -3 (Vector DEN +3, Card, lost Friday) and CLE +2.5 (Vector BAL -2.5, Pick). Contest-leader rows are not Vector picks. No Sunday games were graded. Saturday games CIN at IND and WAS at MIN stay ungraded. Week 16 to date stays 2-2-0. Tracked weeks stay Best Bets 14-12-0 (+2u), Leans 22-28-0 (-6u), Card tier 36-40-3 (-4u), full card 73-81-3 (-8u), with 12 pending. The Shorts contest-leader block is still the Sunday Nov 8, 2026 unofficial snapshot. Entertainment only, not betting advice. Open gaps:

- No Sunday games were graded from this Short.
- Saturday games CIN at IND and WAS at MIN stay ungraded.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, the same as the Week 15 leaders publish. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. Thursday/Friday stay graded at the Wednesday-night line.
- 12 Week 16 games are still pending.
- Entertainment only, not betting advice.

For Dec 26, 2026 the Saturday update grades the four Thursday/Friday Week 16 games at the Wednesday-night card and posts a separate Saturday section. ESPN finals checked 9:26 AM PT: HOU 17, PHI 13 (HOU -7 loss); GB 19, CHI 21 (GB +3.5 win); BUF 24, DEN 20 (DEN +3 loss); LAR 13, SEA 20 (SEA -3.5 win). Week 16 to date is 2-2-0 with 12 pending. Tracked weeks are Best Bets 14-12-0, Leans 22-28-0, Card tier 36-40-3, full card 73-81-3. Saturday Best Bet KC +3. Saturday Picks NO -6.5, PIT +3, LV -3, BAL -2.5, CIN -7. DET -5.5 replaces NYG +5.5 on the Saturday card only. The Wednesday-night card stays the card of record. The Saturday Short is https://www.youtube.com/shorts/yyVF0iTj6NE. The Wednesday-night Short stays listed. The public JSON for JAX @ DAL and NYG @ DET Saturday Our Spreads was truncated after SF @ KC; those two Saturday rows keep the Wednesday-night Our Spreads and say so. Entertainment only, not betting advice. Open gaps:

- 12 Week 16 games are still pending.
- Saturday sides and tiers are not folded into the graded rows.
- JAX @ DAL and NYG @ DET Saturday Our Spreads were not in the recovered public JSON.
- MIA +4 and DAL +3.5 are model side only, never recommended.
- The Week 16 AI board stays its own board and is not graded here.
- Entertainment only, not betting advice.

For Dec 23, 2026 night the Wednesday-night card is the Vector card of record for Week 16 on the Westgate SuperContest Week 16 selection sheet (official PDF created Wed Dec 23, 2026 9:42 AM PT; re-read Wed Dec 23 ~8:40 PM PT). Stamp: Wed Dec 23, 2026 ~9:00 PM PT. 16 games, all pending. Every game has a side; no passes. Best Bet: KC +3. Thursday Card: HOU -7, kickoff Thu Dec 24, 5:15 PM PT. Ranked top 5: KC +3, NO -6.5, PIT +3, BAL -2.5, SEA -3.5. MIA +4 and DAL +3.5 are model side only, never recommended. Week 15 stays the Thursday Dec 17 card of record, final 10-6-0, no Best Bets. Monday night is NE 23, KC 20 (NE +10.5 won). Tracked weeks stay Best Bets 14-12-0, Leans 22-28-0, Card 34-38-3, full card 71-79-3. Week 16 pending: 16 (1 Best Bet, 15 Card). The Week 16 Short is https://www.youtube.com/shorts/0jJNacTcdY0. TikTok is not publicly viewable yet, so no TikTok link is shown. The Week 16 AI board stays its own board; Vector's column now matches this Wednesday-night card, including NYJ -1.5. Entertainment only, not betting advice. Open gaps:

- TikTok is not publicly viewable yet. No TikTok link is shown.
- Wednesday-night injury update uses the official NFL.com Week 16 report. NYG/DET reports not posted yet; TB/ATL Wednesday reports not posted on NFL.com. Not a fully reconciled rerun.
- MIA +4 and DAL +3.5 are model side only, never recommended.
- Gemini and Grok have no Week 16 picks on the AI board. Nothing was filled in.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 23, 2026 the Wednesday AI board is the Westgate SuperContest Week 16 selection sheet (PDF created Wed Dec 23, 9:42 AM PT). 16 games, all pending. Games run Thursday, Friday (Christmas Day, three games), Saturday, Sunday, and Monday. Claude and ChatGPT each answered all 16 games, three Best Bets, and a ranked top 5. Gemini is not shown: the browser session hit a regional availability block and no prompt was submitted. Grok is not shown: it timed out twice and returned no picks. Nothing was filled in for either missing AI. Vector has one provisional Best Bet, KC +3. Vector's provisional top 5 is KC +3, PIT +3, NO -6.5, HOU -7, CIN -7. DAL +3.5 and MIA +4 are model sides only and stay out of Best Bets and the top 5. The weekly card, the record, the rankings, and the home card stay the Tuesday Dec 22 package: Week 16 rankings posted, Week 16 card pending, Week 15 final 10-6-0. Entertainment only, not betting advice. Open gaps:

- No Week 16 card, edges, or lines. The card still waits on Thursday. The AI board is its own board and is not graded from the card.
- Gemini and Grok have no Week 16 picks on the board. Nothing was filled in.
- Vector's DAL and MIA sides are model sides only and stay out of its top 5.
- Injury adjustments on the Week 16 rankings are provisional until Week 16 practice reports. No byes in Week 16. Not a fresh full rerun.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 15 AI board stays archived and is not graded from this package.
- Entertainment only, not betting advice.

For Dec 22, 2026 the Tuesday package grades Week 15 complete and posts Week 16 power rankings. Week 15 is 16 of 16 at the Thursday Dec 17 contest lines: full card 10-6-0, Best Bets 0-0-0, Leans 0-0-0, Card 10-6-0. Monday night is NE 23, KC 20 (NE +10.5 won). Tracked weeks are Best Bets 14-12-0 (+2u), Leans 22-28-0 (−6u), Card tier 34-38-3 (−4u), full card 71-79-3 (−8u), including the Week 5 Hold 1-0 and Provisional 0-1. The Week 16 contest sheet was not posted as of Tue Dec 22, 2026 9:05 AM PT, so there is no Week 16 card and no Week 16 line. Saturday side and tier changes stay a note. Applied, the Saturday card would be 9-7-0 vs the Thursday card of record 10-6-0. Graded rows stay the Thursday card. PHI +11.5 and MIA +13.5 stay model side only, not a recommendation. The Thursday, Saturday, and leaders Shorts stay listed. Open gaps:

- No Week 16 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 16 rankings are provisional until Week 16 practice reports. No byes in Week 16. Not a fresh full rerun.
- Saturday Week 15 side and tier changes stay a note. Graded rows stay the Thursday card.
- PHI +11.5 and MIA +13.5 stay model side only, not a recommendation. They are on the full card.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 15 AI board stays its own board and is not graded from this package.
- Contest-leader rows are not Vector picks and were not added to the tracker.
- Entertainment only, not betting advice.

For Dec 20, 2026 the public Short is https://www.youtube.com/shorts/BQ5B6eK55KQ (Week 15 Westgate SuperContest Top 5 Leaders | Bears on 3 of 5, Browns vs Giants split). It lists the supplied top 5 Week 15 picks at the Westgate SuperContest Week 15 contest lines, using standings through Week 14. No tie at the cut: 5th place Hippoboy320-1 43-25-2 stands alone, half a point ahead of 6th NEOPOLITAN-1 43-26-1. 3rd is a two-way tie at 44-24-2. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/Px97aqAy3ng and the Thursday Short https://www.youtube.com/shorts/0Xcpz2yzVew stay listed. Shared sides: CHI +3 (3 of 5); CIN -3.5, CLE +3, NYG -3, LV +7 and KC -10.5 (2 of 5 each). CLE +3 vs NYG -3 is a 2-2 split. CHI +3 already lost Saturday, CHI 28-34. SEA -11.5 already lost Saturday, SEA 25-17. LAC +10.5 already won Thursday, SF 31-21; LAC covered by 0.5. The Saturday card agrees on CIN -3.5 (Card), CLE +3 (Card), and LV +7 (Card), and goes the other way on CHI +3 (Vector BUF -3, Card star), NYG -3 (Vector CLE +3, Card), and KC -10.5 (Vector NE +10.5, Card). Contest-leader rows are not Vector picks. No Sunday games were graded. Saturday games SEA at PHI and CHI at BUF stay ungraded. Week 15 to date stays 1-0. Tracked weeks stay Best Bets 14-12-0 (+2u), Leans 22-28-0 (-6u), Card tier 25-32-3 (-7u), full card 62-73-3 (-11u), with 15 pending. The Shorts contest-leader block is still the Sunday Nov 8, 2026 unofficial snapshot. Entertainment only, not betting advice. Open gaps:

- No Sunday games were graded from this Short.
- Saturday games SEA at PHI and CHI at BUF stay ungraded.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, the same as the Week 14 leaders publish. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. TNF stays graded at the Thursday line.
- 15 Week 15 games are still pending.
- Entertainment only, not betting advice.

For Dec 19, 2026 the Saturday update grades SF @ LAC only. ESPN final checked 9:26 AM PT is SF 31, LAC 21. Vector's Thursday side LAC +10.5, Card, is an ATS win, covered by 0.5, +1 unit. The line, pick, Our Spread SF -8.3, gap 2.2, tier, and date are unchanged. Week 15 to date is 1-0 (Best Bets 0-0, Leans 0-0, Card 1-0) with 15 games pending by Thursday tiers: 0 Best Bets, 0 Leans, 15 Card. Tracked weeks are Best Bets 14-12-0 (+2u), Leans 22-28-0 (-6u), Card tier 25-32-3 (-7u), full card 62-73-3 (-11u). The Saturday section is separate. No Saturday Best Bet. No Saturday Lean. Top plays: NYJ -4.5 at ARI, BUF -3 vs CHI, HOU -3.5 vs JAX. Saturday side changes, not folded into the graded rows: HOU -3.5 replaces JAX +3.5, TEN -1.5 replaces IND +1.5, CLE +3 replaces NYG -3, WAS -5.5 replaces ATL +5.5, and NO +6.5 replaces TB -6.5. NYJ -4.5 and BUF -3 move from Card to Card star. PHI +11.5 drops from Card star to Card and stays model side only. The other games keep their Thursday sides. MIA +13.5 stays model side only, not a recommendation, and is not a Best Bet, a Lean, a top play, or a highlight. DAL +3.5 and LV +7 stay off Best Bets and top plays. The public Saturday Short is https://www.youtube.com/shorts/Px97aqAy3ng. The Thursday Short https://www.youtube.com/shorts/0Xcpz2yzVew stays listed. The AI board stays ungraded. Open gaps:

- 15 Week 15 games are still pending. Saturday, Sunday, and Monday have not kicked off.
- Vector numbers: Thursday model build with Saturday official injury statuses applied player by player. Only the injury layer changed. Monday NE @ KC uses Friday practice reports only. Not a fresh full rerun.
- No Saturday Best Bet. No Saturday Lean. Thursday's Card LAC +10.5 won.
- The Saturday card is not folded into the graded rows. TNF is graded at the Thursday line.
- Tiers are confidence labels, not proven probabilities.
- PHI +11.5 and MIA +13.5 are model side only, not a recommendation. MIA and PHI stay off Best Bets, Leans, top plays, and highlights.
- Thursday picks, Saturday update.
- Week 14 Saturday notes stay off the graded rows.
- The AI board stays its own board and is not graded from this update.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 17, 2026 the Thursday card is the Westgate SuperContest Week 15 selection sheet (official PDF created Wed Dec 16, 2026 10:18 AM PT; downloaded Wed Dec 16 2:25 PM PT; re-read Thu Dec 17). Stamp: Thu Dec 17, 2026 8:50 AM PT. 16 games, all pending. No Best Bets. No Leans. LAC +10.5 is a Card star. PHI +11.5 and MIA +13.5 stay model side only, not a recommendation, and stay on the full card. DAL +3.5 and LV +7 stay on the full card only. The Tuesday Dec 15 board was a provisional market board and is kept only as history. Week 14 stays the Thursday Dec 10 card, final 8-7-0, graded from the Thu Dec 17 public scoreboard snapshot. Best Bets 1-1-0, Leans 2-0-0, Card 5-6-0. Monday night is PIT 9, JAX 27 (PIT +6.5 lost). Tracked weeks are Best Bets 14-12-0 (+2u), Leans 22-28-0 (-6u), Card tier 24-32-3 (-8u), full card 61-73-3 (-12u), now with 16 Week 15 rows pending (0 Best Bets, 0 Leans, 16 Card). Official contest standings after Week 14: SuperContest leader LAMBDA LAMBDA LAMBDA-1 48-19-3; Gold leader JJ & JF-1 42-27-1, with DAWGS-1, BIG LIB-1 and JERRYDABEST-1 tied for 2nd. The Thursday Short is https://www.youtube.com/shorts/0Xcpz2yzVew. It is on the home Latest Short and the Week 15 card. It is not a line change. No Week 15 power rankings file is in the repo. The Week 15 AI board is unchanged. Open gaps:

- The Week 15 Thursday Short is https://www.youtube.com/shorts/0Xcpz2yzVew. It is the published Thursday card and is not a line change.
- Thursday injury update uses the official Wednesday practice reports. Not a fully reconciled rerun. Thursday reports for Saturday and Sunday games are not out. NE/KC reports are not out.
- No Best Bets this week. No Leans this week.
- PHI +11.5 and MIA +13.5 are model side only, not a recommendation.
- DAL +3.5 and LV +7 are bottom-5 defense underdogs and stay off Best Bets and highlights.
- Tiers are confidence labels, not proven probabilities.
- Thursday picks, Saturday update.
- Week 14 Saturday notes stay off the graded rows. Graded rows stay the Thursday Dec 10 card.
- No Week 15 power rankings file. Week 14 rankings stay archived.
- The Week 15 AI board stays its own board.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 16, 2026 the Wednesday AI board is the Westgate SuperContest Week 15 selection sheet (PDF created Wed Dec 16, 10:18 AM PT). 16 games, all pending. No byes. Claude, Gemini, and ChatGPT each answered all 16 games, three Best Bets, and a ranked top 5. Grok is not shown: it answered, but its reply could not be matched to the lines (the favorite was printed with a plus sign in 14 games, and its Best Bets contradict its table). Nothing was filled in for Grok. Vector has no Best Bet. All 16 sides are leans. PHI +11.5 stays on the every-game list as a model side only, never recommended, and is not in the top 5. Vector's top 5 is provisional (LAC +10.5, JAX +3.5, NYJ -4.5, NE +10.5, BUF -3). NYJ is NYJ -4.5, the Westgate number. BUF -3 is the Westgate number. Vector's LV and DAL sides stay model sides only and stay out of the top 5. This is not a fresh fully reconciled model run. ESPN on the afternoon of Dec 16 shows all 16 games scheduled and none final. No scores are stored. The weekly card, the record, the rankings, and the home card stay the Sunday Dec 13 package: Week 14 Thursday card, TNF NE +4.5 Lean win, 14 games pending. The home date line is Wednesday, Dec 16, 2026 PT because that is the pinned build date. Entertainment only, not betting advice. Open gaps:

- No Week 15 card, edges, or lines. The card still waits on Thursday. The AI board is its own board and is not graded from the card.
- Grok has no Week 15 picks on the board. Nothing was filled in.
- Vector has no Best Bet this week. Its top 5 is provisional.
- Vector's LV and DAL sides are model sides only and stay out of its top 5.
- 14 Week 14 games are still pending. The Thursday card is unchanged.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 14 AI board stays archived and is not graded from this package.
- Entertainment only, not betting advice.

For Dec 13, 2026 the public Short is https://www.youtube.com/shorts/K7FP7elGkwE (Week 14 Westgate SuperContest Top 5 Leaders | Bengals, Rams, Ravens & Falcons on 3 of 5). It lists the supplied top 5 Week 14 picks at the Westgate SuperContest Week 14 contest lines, using standings through Week 13. Tie at the cut: three entries tied for 4th at 41-22-2 for two spots. None is near the top of SuperContest Gold, so the tiebreak was Week 13 record: All Nevada Trends-1 and Hippoboy320-1 went 4-1, Rigged NFL-1 went 2-3 and is out. 2nd is a 2-way tie at 42-21-2. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/b57SmSZGz0M and the Thursday Short https://www.youtube.com/shorts/ODVM4-DEcr4 stay listed. Shared sides: CIN +2.5, LAR +6.5, BAL -2.5 and ATL +3.5 (3 of 5 each); BUF -2.5 and LAC +3 (2 of 5 each). MIN -4.5 already lost Thursday, MIN 10-9; NE +4.5 covered. The Saturday card agrees on CIN +2.5 (Best Bet), LAR +6.5 (Best Bet), ATL +3.5 (Card), BUF -2.5 (Card), and LAC +3 (Card), and goes the other way on BAL -2.5 (Vector TB +2.5, Card). Contest-leader rows are not Vector picks. No Sunday games were graded. Week 14 to date stays 1-0. Tracked weeks stay Best Bets 13-11-0 (+2u), Leans 21-28-0 (-7u), Card tier 19-26-3 (-7u), full card 54-66-3 (-12u), with 14 pending. The Shorts contest-leader block is still the Sunday Nov 8, 2026 unofficial snapshot. Entertainment only, not betting advice. Open gaps:

- No Sunday games were graded from this Short.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, the same as the Week 13 leaders publish. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. TNF stays graded at the Thursday line.
- 14 Week 14 games are still pending.
- Entertainment only, not betting advice.

For Dec 12, 2026 the Saturday update grades MIN @ NE only. ESPN final checked 9:17 AM PT is MIN 10, NE 9. Vector's Thursday side NE +4.5, Lean, is an ATS win, covered by 3.5, +1 unit. The line, pick, Our Spread MIN -0.5, gap 4.0, tier, and date are unchanged. Week 14 to date is 1-0 (Best Bets 0-0, Leans 1-0, Card 0-0) with 14 games pending by Thursday tiers: 2 Best Bets, 1 Lean, 11 Card. Tracked weeks are Best Bets 13-11-0 (+2u), Leans 21-28-0 (-7u), Card tier 19-26-3 (-7u), full card 54-66-3 (-12u). The Saturday section is separate. Saturday Best Bets are CIN +2.5 and LAR +6.5, both unchanged from Thursday. No Saturday Lean. SEA -7 drops from Lean on the Thursday card to Card star in the Saturday update. BUF -2.5 and PIT +6.5 drop from Card star to Card. WAS +2.5 replaces HOU -2.5, a coin flip. ATL +3.5 stays on both. The other ten games keep their Thursday sides and tiers. MIA +16.5 stays model side only, not a recommendation, and is not a Best Bet, a Lean, or a highlight. The public Saturday Short is https://www.youtube.com/shorts/b57SmSZGz0M. The Thursday Short https://www.youtube.com/shorts/ODVM4-DEcr4 stays listed. The AI board stays ungraded. Open gaps:

- 14 Week 14 games are still pending. Sunday and Monday have not kicked off.
- Vector numbers: Thursday model build with Saturday official injury statuses applied player by player. Only the injury layer changed. Monday PIT @ JAX uses Friday practice reports only. Not a fresh full rerun.
- No Saturday Lean. Thursday's Lean NE +4.5 won. SEA -7 is a Lean on the Thursday card and Card star in the Saturday update.
- The Saturday card is not folded into the graded rows. TNF is graded at the Thursday line.
- Tiers are confidence labels, not proven probabilities.
- MIA +16.5 is model side only, not a recommendation. MIA and PHI stay off Best Bets, Leans, and highlights.
- Thursday picks, Saturday update.
- Week 13 Saturday notes stay off the graded rows.
- The AI board stays its own board and is not graded from this update.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 10, 2026 the Thursday card is the Westgate SuperContest Week 14 selection sheet (official PDF created Wed Dec 9, 2026 10:09 AM PT; downloaded Wed Dec 9 2:16 PM PT; re-read Thu Dec 10). Stamp: Thu Dec 10, 2026 8:30 AM PT. 15 games, all pending. Best Bets are CIN +2.5 and LAR +6.5. Leans are NE +4.5 (TNF, backup QB, never a Best Bet) and SEA -7. MIA +16.5 stays model side only, not a recommendation, and stays on the full card. The Tuesday Dec 8 board was a provisional market board and is kept only as history. Week 13 stays the Thursday Dec 3 card, final 5-9-0. Tracked weeks stay Best Bets 13-11-0 (+2u), Leans 20-28-0 (−8u), Card tier 19-26-3 (−7u), full card 53-66-3 (−13u), now with 15 Week 14 rows pending (2 Best Bets, 2 Leans, 11 Card). The Week 14 power rankings from Tuesday stay, including the Tue Dec 8, 2026 8:55 AM PT note in the rankings file. Official Westgate Week 13 standings: SuperContest leader LAMBDA LAMBDA LAMBDA-1 45-17-3 (Week 13 4-1); Gold leader JERRYDABEST-1 39-24-2, who took the lead, and BIG LIB-1 fell to 3rd. SuperContest top 5 shared picks in Week 13 were 5-2. The card video_url stays empty, so the weekly card does not render a Short. The home Latest Short stays the Week 13 leaders Short. Open gaps:

- The Week 14 Thursday Short is https://www.youtube.com/shorts/ODVM4-DEcr4. It is the published Thursday card and is not a line change.
- Vector numbers use the official Wednesday practice reports. Not a fully reconciled rerun. Thursday reports for Sunday games are not out. PIT/JAX reports are not out.
- MIA +16.5 is model side only, not a recommendation.
- Tiers are confidence labels, not proven probabilities.
- Thursday picks, Saturday update.
- Week 13 Saturday notes stay off the graded rows. Graded rows stay the Thursday Dec 3 card.
- The Week 14 AI board stays its own board. Grok still has no answer.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 9, 2026 the Wednesday AI board is the Westgate SuperContest Week 14 selection sheet (PDF created Wed Dec 9, 10:09 AM PT). 15 games, all pending. Arizona and Dallas are on bye. Claude, Gemini, and ChatGPT each answered all 15 games, three Best Bets, and a ranked top 5. Grok has no answer this week: paid modes require a paid plan on this account, and two free Fast-mode tries (sent 2:19 PM and 2:47 PM PT) each stopped after about 10 minutes without an answer, the second with "Something went wrong". Nothing was filled in for Grok. Vector has one Best Bet, CIN +2.5. The other 14 sides are leans. Vector's top 5 is provisional (CIN +2.5, SEA -7, NE +4.5, DEN -2.5, LAR +6.5). Vector's MIA side is a model side only and is excluded from its top 5. This is not a fresh fully reconciled model run. ESPN on the afternoon of Dec 9 shows all 15 games scheduled and none final. No scores are stored. The weekly card, the record, the rankings, and the home card stay the Tuesday Dec 8 package: Week 14 card still pending, Week 13 final 5-9-0. Entertainment only, not betting advice. Open gaps:

- No Week 14 card, edges, or lines. The card still waits on that sheet. The AI board is its own board and is not graded from the card.
- Grok has no Week 14 picks. Nothing was filled in.
- Injury adjustments on the Week 14 rankings are provisional until Week 14 practice reports. Teams on bye (ARI, DAL) carry no injury adjustment. Not a fresh full rerun.
- Saturday Week 13 tier and side changes stay a note. Graded rows stay the Thursday card.
- MIA +16.5 stays model side only, not a recommendation.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 13 AI board stays archived and is not graded from this package.
- Contest-leader rows are not Vector picks and were not added to the tracker.
- Entertainment only, not betting advice.

For Dec 8, 2026 the Tuesday package grades Week 13 complete and posts Week 14 power rankings. Week 13 is 14 of 14 at the Thursday Dec 3 contest lines: full card 5-9-0, Best Bets 0-1-0 (LAR +2.5 loss, KC 17, LAR 10), Leans 1-2-0 (NE +9.5 win, NO +6.5 loss, ATL +5.5 loss), Card 4-6-0. Monday night is DAL 10, SEA 36 (SEA −6.5 won). Tracked weeks are Best Bets 13-11-0 (+2u), Leans 20-28-0 (−8u), Card tier 19-26-3 (−7u), full card 53-66-3 (−13u), including the Week 5 Hold 1-0 and Provisional 0-1. The Week 14 contest sheet was not posted as of Tue Dec 8, 2026 8:55 AM PT, so there is no Week 14 card and no Week 14 line. Saturday side and tier changes stay a note. Applied they would be Best Bets 0-1-0, Leans 1-3-0, Card 4-5-0, full card 5-9-0. Graded rows stay the Thursday card. MIA +16.5 stays model side only, not a recommendation. The Thursday, predictions, Saturday, and leaders Shorts stay listed. Open gaps:

- No Week 14 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 14 rankings are provisional until Week 14 practice reports. Teams on bye (ARI, DAL) carry no injury adjustment. Not a fresh full rerun.
- Saturday Week 13 tier and side changes stay a note. Graded rows stay the Thursday card.
- MIA +16.5 stays model side only, not a recommendation. It is on the full card.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 13 AI board stays its own board and is not graded from this package.
- Contest-leader rows are not Vector picks and were not added to the tracker.
- Entertainment only, not betting advice.

For Dec 6, 2026 the public Short is https://www.youtube.com/shorts/5N802Ns-7fI (Week 13 Westgate SuperContest Top 5 Leaders | Texans & Packers on 3 of 5). It lists the supplied top 5 Week 13 picks at the Westgate SuperContest Week 13 contest lines, using standings through Week 12. No tie at the cut: 2nd is a 2-way tie at 39-19-2, 5th is alone at 38-20-2, and 6th is 37-21-2, so the top five is exactly five entries. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/YyUakGWw4LM, the predictions Short https://www.youtube.com/shorts/Mpd8tQDqli0, and the Thursday Short https://www.youtube.com/shorts/LsvJ61LLLmY stay listed. Shared sides: HOU -2.5 and GB -6.5 (3 of 5 each); DET -5.5, TEN +4.5, ARI +4.5 (2 of 5 each). CHI -3.5 vs JAX +3.5 is a 2-2 split. KC -2.5 already won Thursday, KC 17-10. The Saturday card is on the other side of PIT +2.5 (Card), NO +6.5 (Lean), ATL +5.5 (Lean), and WAS -4.5 (Card), and agrees on ARI +4.5 (Card) and CHI -3.5 (Card). Contest-leader rows are not Vector picks. No Sunday games were graded. Week 13 to date stays 0-1. Tracked weeks stay Best Bets 13-11-0 (+2u), Leans 19-26-0 (-7u), Card tier 15-20-3 (-5u), full card 48-58-3 (-10u), with 13 pending. The Shorts contest-leader block is still the Sunday Nov 8, 2026 unofficial snapshot. Entertainment only, not betting advice. Open gaps:

- No Sunday games were graded from this Short.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, the same as the Week 12 leaders publish. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. TNF stays graded at the Thursday line.
- 13 Week 13 games are still pending.
- Entertainment only, not betting advice.

For Dec 5, 2026 the Saturday update grades KC @ LAR only. ESPN final checked 9:19 AM PT is KC 17, LAR 10, STATUS_FINAL. Vector's Thursday side LAR +2.5, Best Bet, is an ATS loss, -1 unit. The line, pick, Our Spread LAR -1.8, gap 4.3, tier, and date are unchanged. Week 13 to date is 0-1 (Best Bets 0-1, Leans 0-0, Card 0-0) with 13 games pending by Thursday tiers: 0 Best Bets, 3 Leans, 10 Card. Tracked weeks are Best Bets 13-11-0 (+2u), Leans 19-26-0 (-7u), Card tier 15-20-3 (-5u), full card 48-58-3 (-10u). The Saturday section is separate. No Saturday Best Bet. Saturday Leans are ATL +5.5 vs DET, NO +6.5 vs GB, NE +9.5 vs BUF, and CAR +6.5 at MIN (Card to Lean on the Saturday card only). Saturday side changes, not folded into the graded rows: CHI -3.5 replaces JAX +3.5, CLE +6.5 replaces CIN -6.5, WAS -4.5 replaces TEN +4.5, and DAL +6.5 replaces SEA -6.5. The other eight games keep their Thursday sides and tiers. MIA +16.5 stays model side only, not a recommendation, and is not a Best Bet, a Lean, or a highlight. The public Saturday Short is https://www.youtube.com/shorts/YyUakGWw4LM. The Thursday Short https://www.youtube.com/shorts/LsvJ61LLLmY and the predictions Short https://www.youtube.com/shorts/Mpd8tQDqli0 stay listed. The card video_url stays empty. The AI board stays ungraded. Open gaps:

- 13 Week 13 games are still pending. Sunday and Monday have not kicked off.
- Vector numbers: Thursday model build with Saturday official injury statuses applied player by player. Only the injury layer changed. Monday DAL @ SEA uses Thursday practice reports only. Not a fresh full rerun.
- No Saturday Best Bet. Thursday's Best Bet LAR +2.5 lost.
- The Saturday card is not folded into the graded rows. TNF is graded at the Thursday line.
- Tiers are confidence labels, not proven probabilities.
- MIA +16.5 is model side only, not a recommendation. MIA and PHI stay off Best Bets, Leans, and highlights.
- Thursday picks, Saturday update.
- Week 12 Saturday notes stay off the graded rows.
- The AI board stays its own board and is not graded from this update.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 3, 2026 the Thursday card is the Westgate SuperContest Week 13 selection sheet (official PDF created Wed Dec 2, 2026 10:43 AM PT; read Thu Dec 3 8:27 AM PT). Stamp: Thu Dec 3, 2026 8:35 AM PT. 14 games, all pending. Best Bet is LAR +2.5. Leans are ATL +5.5, NO +6.5, and NE +9.5. MIA +16.5 stays model side only, not a recommendation, and stays on the full card. The Tuesday Dec 1 board was a provisional market board and is kept only as history. Week 12 stays the Wednesday Nov 25 card, final 6-8-2. Tracked weeks stay Best Bets 13-10-0 (+3u), Leans 19-26-0 (−7u), Card tier 15-20-3 (−5u), full card 48-57-3 (−9u), now with 14 Week 13 rows pending (1 Best Bet, 3 Leans, 10 Card). The Week 13 power rankings from Tuesday stay, including the Tue Dec 1, 2026 8:59 AM PT note in the rankings file. The card video_url stays empty, so the weekly card does not render a Short. The home Latest Short is a separate predictions-only TNF Short, https://www.youtube.com/shorts/Mpd8tQDqli0 (Rams 23, Chiefs 21), with TikTok https://www.tiktok.com/@vector_picks/video/7715226960770731278. The earlier Thursday Short https://www.youtube.com/shorts/LsvJ61LLLmY stays on the Shorts page. Open gaps:

- The Week 13 card video_url stays empty. The predictions Short is on the home Latest Short and the Shorts page, not on the card.
- Vector numbers are provisional: Wednesday practice reports, not a fully reconciled rerun. Thursday reports for Sunday games are not out. DAL/SEA reports are not out.
- The market has moved to LAR +1.5 since the sheet posted. The card of record stays the Westgate sheet, KC −2.5 / LAR +2.5.
- MIA +16.5 is model side only, not a recommendation.
- Tiers are confidence labels, not proven probabilities.
- Thursday picks, Saturday update.
- Week 12 Saturday notes stay off the graded rows.
- The Wednesday AI board stays its own board. Grok still has no answer. ChatGPT's "KC +2.5" stays as written.
- Week 4's 13 unpublished model sides stay off the record.
- Entertainment only, not betting advice.

For Dec 2, 2026 the Wednesday AI board is the Westgate SuperContest Week 13 sheet (PDF created Wed Dec 2, 10:43 AM PT). 14 games, all pending. Claude, Gemini, and ChatGPT each answered all 14 games, three Best Bets, and a ranked top 5. Grok has no answer this week: Expert mode requires a paid plan on this account, and two Fast-mode tries failed before any answer. Nothing was filled in for Grok. ChatGPT's KC @ LAR pick is written "KC +2.5", which is not a number on this board (the line is KC -2.5). It is shown as written and flagged, not corrected. Vector's sides are leans from the Tuesday model update with Wednesday injury news applied. Vector's top 5 is provisional (LAR +2.5, ATL +5.5, CAR +6.5, NO +6.5, NYG +6.5) and it has no Best Bets. The weekly card, the record, the rankings, and the home card stay the Tuesday Dec 1 package: Week 13 card still pending, Week 12 final 6-8-2. Entertainment only, not betting advice.

For Dec 1, 2026 the Tuesday package grades Week 12 complete and posts Week 13 power rankings. Week 12 is 16 of 16 at the Wednesday Nov 25 contest lines: full card 6-8-2, Best Bets 0-0-0, Leans 2-1-0 (LAR −2.5 win, IND +7 win, ATL +7 loss), Card 4-7-2. Monday night is CAR 38, TB 20 (TB −3 lost). Pushes are NO +10 and SEA +3. Tracked weeks are Best Bets 13-10-0 (+3u), Leans 19-26-0 (−7u), Card tier 15-20-3 (−5u), full card 48-57-3 (−9u), including the Week 5 Hold 1-0 and Provisional 0-1. The Week 13 contest sheet was not posted as of Tue Dec 1, 2026 8:59 AM PT, so there is no Week 13 card and no Week 13 line. Open gaps:

- No Week 13 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 13 rankings are provisional until Week 13 practice reports. Teams on bye (BAL, IND, LV, NYJ) carry no injury adjustment. Not a fresh full rerun.
- Saturday Week 12 tier and side changes stay a note. Applied they would be Best Bets 0-0-1, Leans 3-1-0, Card 4-6-1, full card 7-7-2. Graded rows stay the Wednesday card. SEA +3 pushed. NE +1.5 won.
- PHI +8.5 and MIA +3.5 stay model side only, not a recommendation. They are on the full card.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 12 AI board stays its own board and is not graded from this package.
- Shared contest-leader sides at the fixed lines, not Vector picks: GB +2.5 loss (already graded), NO +10 push, NE +1.5 win, SEA +3 push. The Shorts contest block below that note is still the Sunday Nov 8 snapshot.
- Entertainment only, not betting advice.

For Nov 29, 2026 the public Short is https://www.youtube.com/shorts/vrJB_xGHe2o (Week 12 Westgate SuperContest Top 5 Leaders | Seahawks & Patriots on 3 of 5). It lists the supplied top 5 Week 12 picks at the Westgate SuperContest Week 12 contest lines, using standings through Week 11. Fourth place is a 2-way tie at 36-19, so the top five is exactly five entries. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/0NC66TPywiY and the Wednesday Short https://www.youtube.com/shorts/VMwVPQtbbeo stay listed. Shared sides: SEA +3 and NE +1.5 (3 of 5 each); NO +10 and GB +2.5 (2 of 5 each). GB +2.5 already lost Wednesday, LAR 26, GB 13. The Saturday card agrees on SEA +3 (Best Bet), NE +1.5 (Lean), and NO +10 (Card), and fades GB +2.5 (Vector LAR -2.5, Wednesday Lean, won). Contest-leader rows are not Vector picks. No Sunday games were graded. Week 12 to date stays 3-2. Tracked weeks stay Best Bets 13-10, Leans 18-25, Card tier 13-15-1, full card 45-51-1, with 11 pending. Entertainment only, not betting advice. Open gaps:

- No Sunday games were graded from this Short.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, the same as the Week 11 leaders publish. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows.
- Vector numbers are still provisional. Not a fresh full rerun.
- The Wednesday AI board stays its own labeled board.
- 11 Week 12 games are still pending.
- Entertainment only, not betting advice.

For Nov 28, 2026 the Saturday update grades the four remaining early Week 12 games and posts a separate Saturday section. ESPN finals checked 9:22 AM PT: CHI 39, DET 35 (CHI -2.5 win, Card); PHI 39, DAL 38 (PHI +8.5 win, Card, model side only, not a recommendation); KC 10, BUF 13 (KC +2.5 loss, Card); DEN 5, PIT 27 (DEN -2.5 loss, Card). GB @ LAR stays LAR -2.5, Lean, win, GB 13, LAR 26. No Wednesday pick, line, Our Spread, gap, tier, or date was rewritten. Week 12 to date is 3-2 (Best Bets 0-0, Leans 1-0, Card 2-2) with 11 games pending by Wednesday tiers: 0 Best Bets, 2 Leans, 9 Card. Tracked weeks are Best Bets 13-10-0 (+3u), Leans 18-25-0 (-7u), Card tier 13-15-1 (-2u), full card 45-51-1 (-6u). The homepage highlight is SEA +3 at SF, Sun Nov 29, 1:25 PM PT, Westgate SEA +3 (SF -3), Our Spread SEA -3.8, gap 6.8, Best Bet. Saturday Leans are ATL +7 at MIN, IND +7 vs NYG, and NE +1.5 at LAC. Saturday side changes, not folded into the graded rows: NYJ -3.5 replaces the Wednesday MIA +3.5 model side, CLE -4.5 replaces LV +4.5, and CAR +3 replaces TB -3. Saturday tier changes, also not folded in: SEA +3 Card to Best Bet, NE +1.5 Card to Lean. The other six Sunday games keep their Wednesday sides and tiers. MIA and PHI are not Best Bets, Leans, or the highlight. Week 11 stays 6-7, Best Bets 1-0, Leans 1-1, Card 4-6, including Monday night CIN 20, WAS 22. The public Saturday Short is https://www.youtube.com/shorts/0NC66TPywiY. The Wednesday Short https://www.youtube.com/shorts/VMwVPQtbbeo stays listed. The Wednesday AI board stays ungraded. Open gaps:

- 11 Week 12 games are still pending. Sunday and Monday have not kicked off.
- Vector numbers are provisional: Tuesday model build plus Wednesday and Saturday injury-status adjustments, player by player. Not a fresh full rerun.
- Tiers are confidence labels, not proven probabilities.
- PHI +8.5 stays model side only, not a recommendation, and is graded on the Wednesday card.
- MIA and PHI stay off Best Bets, Leans, and the highlight.
- Wednesday picks, Saturday update. The Saturday card is not folded into the graded rows.
- Week 11 Saturday notes stay off the graded rows.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday AI board stays its own board and is not graded from this update.
- Gold standings stay the official Week 10 line. No Week 11 Gold numbers were added.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 26, 2026 the Thursday grade is GB @ LAR only. ESPN final is GB 13, LAR 26. Vector's Wednesday side LAR -2.5, Lean, is an ATS win, +1 unit. The line, pick, Our Spread LAR -5.6, gap 3.1, tier, and date are unchanged. Week 12 so far is 1-0 (Leans 1-0, Best Bets 0-0, Card 0-0) with 15 games pending. Tracked weeks are Best Bets 13-10-0 (+3u), Leans 18-25-0 (-7u), Card tier 11-13-1 (-2u), full card 43-49-1 (-6u). The homepage highlight is KC +2.5 at BUF, Thursday Nov 26, 5:20 PM PT, Westgate KC +2.5 (BUF -2.5), Our Spread BUF -2.2, gap 0.3, Card, near coin flip. CHI -2.5 at DET (10:00 AM PT, Card, coin flip) stays on the card. PHI +8.5 stays model side only, not a recommendation, and is not the highlight. Week 11 stays 6-7, Best Bets 1-0, Leans 1-1, Card 4-6, including Monday night CIN 20, WAS 22. The official Westgate standings thru Week 11 list LAMBDA LAMBDA LAMBDA-1 at 39-15-1 (Wk11 3-2). The Gold line stays the Week 10 line. The Week 12 Short stays https://www.youtube.com/shorts/VMwVPQtbbeo. The Wednesday AI board stays ungraded. Open gaps:

- 15 Week 12 games are still pending. CHI @ DET had not kicked off at publish time.
- Injury layer is player by player but not a fresh fully reconciled rerun. LAC and SEA quarterback statuses are pending.
- Tiers are confidence labels, not proven probabilities.
- PHI +8.5 and MIA +3.5 are model side only, not a recommendation.
- Wednesday picks, Saturday update.
- Week 11 Saturday notes stay off the graded rows.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday AI board stays its own board and is not graded from this update.
- Gold standings stay the official Week 10 line. No Week 11 Gold numbers were added.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 25, 2026 the Wednesday card is 16 games, all pending. No Best Bets. Leans are LAR -2.5, ATL +7, and IND +7. PHI +8.5 and MIA +3.5 stay model side only, not a recommendation. Tonight's highlight is GB @ LAR, LAR -2.5, Lean, kickoff Wednesday Nov 25, 5:00 PM PT. Week 11 stays the Thursday card, final 6-7, Best Bets 1-0, Leans 1-1, Card 4-6, including Monday night CIN 20, WAS 22. Tracked weeks stay Best Bets 13-10-0 (+3u), Leans 17-25-0 (-8u), Card tier 11-13-1 (-2u), full card 42-49-1 (-7u). Week 12 counts only as pending: 0 Best Bets, 3 Leans, 13 Card. The Week 12 AI board is posted with earlier weeks kept. The Week 12 Short is https://www.youtube.com/shorts/VMwVPQtbbeo. Open gaps:

- Injury layer is player by player but not a fresh fully reconciled rerun. LAC and SEA quarterback statuses are pending.
- Tiers are confidence labels, not proven probabilities.
- PHI +8.5 and MIA +3.5 are model side only, not a recommendation.
- Wednesday picks, Saturday update.
- Week 11 Saturday notes stay off the graded rows.
- Week 4's 13 unpublished model sides stay off the record.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 24, 2026 the Tuesday package grades Week 11 complete and posts Week 12 power rankings. Week 11 is 13 of 13 at the Thursday Nov 19 Westgate SuperContest lines: full card 6-7, Best Bets 1-0 (WAS +6.5 win, CIN 20, WAS 22), Leans 1-1 (NO +11.5 win, TB +7 loss), Card 4-6. Monday night is CIN 20, WAS 22. MIN @ SF was in Mexico City (neutral) and is graded at SF -3. Tracked weeks are Best Bets 13-10-0 (+3u), Leans 17-25-0 (−8u), Card tier 11-13-1 (−2u), full card 42-49-1 (−7u), including the Week 5 Hold 1-0 and Provisional 0-1. The Week 12 Westgate SuperContest sheet was not posted as of Tue Nov 24, 2026 8:52 AM PT, so there is no Week 12 card and no Week 12 line. Open gaps:

- No Week 12 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 12 rankings are provisional until midweek practice reports. Not a fresh full rerun.
- Saturday Week 11 tier and side changes stay a note. Applied they would be Best Bets 1-1, Leans 1-0, Card 5-5, full card 7-6. Graded rows stay the Thursday card. BAL +2.5 would have covered (BAL 33, CAR 35). TB +7 lost.
- MIA +16.5 and PHI +4.5 stay model side only, not a recommendation. They are on the full card.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 11 AI board stays DraftKings and is not graded from this package. It is not the Westgate card.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 22, 2026 the public Short is https://www.youtube.com/shorts/aXnadwU-Z7U (Week 11 Westgate SuperContest Top 5 Leaders | Bucs +7 on 4 of 5). It lists the supplied top 5 Week 11 picks at the Westgate SuperContest Week 11 contest lines, using standings through Week 10. Fifth place was a 2-way tie at 33-17. RJ551155-3 is shown because that player's identical Gold entries are near the top of SuperContest Gold. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/Qd7DWqq_jy8 and the Thursday Short https://www.youtube.com/shorts/LqjTjbZOWb4 stay listed. Shared sides: TB +7 (4 of 5); MIA +16.5 and WAS +6.5 (3 of 5); SF -3, NYG +6, and CHI -11.5 (2 of 5). The Saturday card agrees on TB +7 (Best Bet), WAS +6.5 (Best Bet), and SF -3 (Card), and fades NYG +6 (Vector JAX -6) and CHI -11.5 (Vector NO +11.5, Lean). MIA +16.5 is Vector's model side only, not a recommendation. Contest-leader rows are not Vector picks. Entertainment only, not betting advice. Open gaps:

- No Week 11 results were graded from this Short. Sunday games had not been played.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. TNF stays graded at the Thursday line.
- Vector's Week 11 numbers are still provisional. Not a fresh full rerun.
- The Wednesday AI board stays its own labeled board.
- MIA +16.5 and PHI +4.5 stay model side only, not a recommendation.

For Nov 21, 2026 the Saturday update is separate from the Thursday Nov 19 Westgate card. TNF IND +12.5 lost, final HOU 26, IND 3 (ESPN), graded Card at HOU -12.5. No Thursday side, line, Our Spread, or tier was rewritten. Saturday, at the same Westgate lines: BAL +2.5 replaces CAR -2.5 (Card, coin flip) and TB +7 moves from Lean to Best Bet. Saturday Best Bets are TB +7 at DET and WAS +6.5 vs CIN (Monday). The Lean is NO +11.5 at CHI. MIA +16.5 and PHI +4.5 stay model side only, not a recommendation. The other 12 Week 11 rows stay pending. Tracked weeks, counted from the Thursday tiers after that one loss: Best Bets 12-10-0 (+2u), Leans 16-24-0 (-8u), Card tier 7-8-1 (-1u), full card 36-43-1 (-7u). Week 11 so far is 0-1 with 12 pending. The public Saturday Short is https://www.youtube.com/shorts/Qd7DWqq_jy8. The Thursday Short https://www.youtube.com/shorts/LqjTjbZOWb4 stays listed. Open gaps:

- Vector's Week 11 numbers are provisional: Friday model build plus Saturday injury-status adjustments, player by player. This is not a fresh full rerun.
- The Saturday card is not folded into the graded rows. TNF is graded at the Thursday line.
- Tiers are confidence labels, not proven probabilities.
- MIA +16.5 and PHI +4.5 are model side only, not a recommendation.
- The Saturday Short is public and is not itself a line change.
- The Wednesday AI board stays its own labeled board. It is not this Westgate card, and it is not graded from this update.
- Saturday Week 10 tier changes stay a note. Graded rows stay the Thursday Nov 12 card.
- Week 4's 13 unpublished model sides stay off the record.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Official Westgate standings after Week 10 are a separate note. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 19, 2026 the Thursday card is the Westgate SuperContest Week 11 contest card posted Wed Nov 18. All 13 games have a side and are pending. The Best Bet is WAS +6.5. Leans are NO +11.5 and TB +7. TNF is IND +12.5 at HOU, tier Card, Our Spread IND +11.0, gap 1.5, kickoff Thu Nov 19, 5:15 PM PT. MIA +16.5 and PHI +4.5 stay on the full card as model side only, not a recommendation. Week 10 stays the Thursday Nov 12 card, final 7-7. Tracked weeks stay Best Bets 12-10-0, Leans 16-24-0, Card tier 7-7-1, full card 36-42-1, with the 13 Week 11 rows pending. The public Thursday Short is https://www.youtube.com/shorts/LqjTjbZOWb4. Open gaps:

- Vector's Week 11 numbers are provisional. The injury layer is still being reconciled. This is not a fresh full rerun.
- Tiers are confidence labels, not proven probabilities.
- MIA +16.5 and PHI +4.5 are model side only, not a recommendation.
- The Thursday Short is public and is not a line change.
- The Wednesday AI board stays its own labeled board. It is not this Westgate card, and it is not graded.
- Injury adjustments on the Week 11 rankings stay provisional.
- Saturday Week 10 tier changes stay a note. Graded rows stay the Thursday Nov 12 card.
- Week 4's 13 unpublished model sides stay off the record.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Official Westgate standings after Week 10 are a separate note. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 18, 2026 the Wednesday AI board is a provisional DraftKings card fetched at 1:16 PM PT. Claude, Gemini, Grok, and ChatGPT each have a side, a confidence, and a reason on all 13 games, three Best Bets, and a ranked top 5. Vector has a provisional lean on all 13 and a provisional top 5, and no Best Bets. All 13 games are pending. MIN vs SF is in Mexico City (neutral). Byes: ATL, CLE, GB, LAR, NE, SEA. ESPN that afternoon shows every game scheduled and none final. This board is not the Westgate card. The Week 11 Westgate SuperContest sheet is still not the card of record, so the weekly card, the record, and the live board still have no Week 11 lines. Open gaps:

- No Week 11 Westgate card. The card, the record, and the live board wait on that sheet.
- The Wednesday AI board stays labeled DraftKings. It is not graded, and it is not the Westgate card.
- Injury adjustments on the Week 11 rankings and Vector leans are provisional. Not a fresh full rerun.
- Saturday Week 10 tier changes stay a note. Graded rows stay the Thursday card.
- Week 4's 13 unpublished model sides stay off the record.
- The Week 10 AI board stays DraftKings and is graded at those lines.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 17, 2026 the Tuesday package grades Week 10 complete and posts Week 11 power rankings. Week 10 is 14 of 14 at the Thursday Nov 12 Westgate lines: full card 7-7, Best Bets 1-1 (DAL +4.5 loss, LAC +4.5 win), Leans 3-4, Card 3-2. Monday night is LAC 23, BAL 20. Tracked weeks are Best Bets 12-10-0 (+2u), Leans 16-24-0 (−8u), Card tier 7-7-1 (0u), full card 36-42-1 (−6u). The Week 11 Westgate SuperContest sheet was not posted as of Tue Nov 17, 2026 8:56 AM PT, so there is no Week 11 card and no Week 11 line. Open gaps:

- No Week 11 picks, edges, or lines. The card waits on that sheet.
- Injury adjustments on the Week 11 rankings are provisional. Not a fresh full rerun.
- Saturday Week 10 tier changes stay a note. Applied they would be Best Bets 2-1, Leans 2-3, Card 3-3. Graded rows stay the Thursday card. The full card is 7-7 either way.
- Week 4's 13 unpublished model sides stay off the record.
- The Wednesday Week 10 AI board stays DraftKings and is graded at those lines. It is not the Westgate card.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- Entertainment only, not betting advice.

For Nov 15, 2026 the public Short is https://www.youtube.com/shorts/8cZ7qpdWyvU (Week 10 Westgate SuperContest Top 5 Leaders | Panthers & Steelers 3 of 5). It lists the supplied top 5 Week 10 picks at the Westgate fixed lines, using standings through Week 9. It is not a line change and it is not folded into the graded rows. The Saturday Short https://www.youtube.com/shorts/fvn8h67Mze0 and the Thursday Short https://www.youtube.com/shorts/1cY3MSjjkzE stay listed. Leaders agree on CAR +2.5 (3), PIT +3.5 (3), CLE +4.5 (2), and DAL +4.5 (2). The Saturday card agrees on CAR +2.5, PIT +3.5, and DAL +4.5, and fades CLE +4.5 (Vector has HOU -4.5). Contest-leader rows are not Vector picks. Entertainment only, not betting advice. Open gaps:

- No Week 10 results were graded from this Short. Sunday games had not been played.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- The Saturday card is not folded into the graded rows. TNF stays graded at the Thursday line.
- Vector's Week 10 numbers are still provisional. Not a fresh full rerun.
- The Wednesday AI board stays the DraftKings card.

For Nov 14, 2026 the Saturday update is separate from the Thursday Westgate card. TNF WAS +2.5 is a win, final WAS 24, NYG 21 (ESPN). No side changed. MIN +3.5 moved from Lean to Best Bet. HOU -4.5 moved from Lean to Card. Saturday Best Bets are DAL +4.5, MIN +3.5, and LAC +4.5. The public Saturday Short is https://www.youtube.com/shorts/fvn8h67Mze0. The Thursday Short https://www.youtube.com/shorts/1cY3MSjjkzE stays listed. Open gaps:

- Vector's Week 10 numbers are still provisional: Tuesday model build plus manual injury adjustments through Saturday morning. Not a fresh full rerun.
- The Saturday card is not folded into the graded rows. TNF is graded at the Thursday line.
- The tracked-weeks record was regraded Nov 14, 2026 from final scores at the posted Westgate lines. Best Bets 11-9-0, Leans 14-20-0, Card tier 4-5-1, full card 30-35-1. A separate tally (Leans 19-23, Card 9-7-1, full card 39-39-1) counted 13 Week 4 passes that grade 9-4. That tally is not the record. See docs/record-audit-w03-w10.md.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot. Those rows are not Vector picks.
- The Wednesday AI board stays the DraftKings card. TNF is graded there at the DraftKings line, which is the same NYG -2.5. Sides were not changed.

For Nov 12, 2026 the Thursday card is the Westgate SuperContest Week 10 sheet. All 14 games have a side and are pending. Best Bets are DAL +4.5 and LAC +4.5. The TNF lean is WAS +2.5 at NYG, kickoff Thu Nov 12, 5:15 PM PT. The public Short is https://www.youtube.com/shorts/1cY3MSjjkzE. Open gaps:

- Vector's Week 10 numbers are provisional. The injury layer is still being reconciled. This is not a fresh full rerun.
- The record box is the audited tracker since Week 3. It is not a full-season total. Week 10 rows are pending and do not change the W-L. Best Bets stay 11-9. Leans and the full card stay on this page's rows only.
- The Shorts contest-leader block is still the Sunday Nov 8 snapshot, with BUF @ MIN pending there. Official Westgate standings after Week 9 are a separate note. Those rows are not Vector picks.
- No Saturday Week 9 model rerun. The Thursday Week 9 card lines are unchanged.
- No Week 9 Westgate sheet file in the repo. The Thursday Week 9 card says the source file called those numbers Westgate. The AI board is DraftKings. The Week 9 AI archive still shows the previously published provisional early look. The Wednesday Week 10 AI board stays labeled DraftKings and is not the Westgate card.

For Nov 10, 2026 the Tuesday package graded BUF @ MIN (BUF 23, MIN 6, MIN +3.5 loss) and posted Week 10 power rankings. It did not include a Week 10 contest card. That gap closed on Nov 12.

For Nov 7, 2026 the open gaps were:

- No Saturday Week 9 model rerun. The Thursday card is unchanged.
- No Week 9 Westgate sheet file in the repo. The Thursday card says the source file called those numbers Westgate. The AI board is DraftKings.
- The Week 9 injury ledger is not reconciled. No model refresh is claimed.
- Week 4 tracker rows that contradict the published pass card are not on the record.
- Contest-leader rows are not Vector picks and are not on the record.
- Shorts that quote a season total are not copied onto the record when this page's audited rows differ.
