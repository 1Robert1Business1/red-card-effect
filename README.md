# Red Card Effect

[![tests](https://github.com/1Robert1Business1/red-card-effect/actions/workflows/tests.yml/badge.svg)](https://github.com/1Robert1Business1/red-card-effect/actions/workflows/tests.yml)

What happens to the goals in a football match after a player is sent off? I compared 6,167 sendings-off with similar matches that had no card by the same minute, using 49,055 matches from 12 European leagues. Five leagues run from 2009-10 and seven from 2014-15, all up to 2024-25.

**A red card mostly moves goals from one side to the other. On average it adds very few, but that depends on which side loses the player.**

![Goals before and after a sending-off for each side, compared with similar matches](results/timeline.png)

## Overview

Scoring rates rise by 42% after a red card, which makes it look as though red cards lead to a lot more goals. Most of that is the clock. Goals get more common as any match goes on, and cards tend to come late, so matches with no card at all show a 29% rise when they are split at the same minutes.

This project takes the clock out of the answer, then checks whether the new answer can be trusted.

## Approach

**Part 1 — Clean the data in SQL**

- Goals are read from changes in the running score, because the source labels scored and missed penalties the same way.
- A sending-off is a red card or a player's second yellow. The source records second yellows as ordinary yellows, so using its red card label alone would miss nearly half.
- Cards shown to managers and to players already substituted are left out.
- A match is used only if its goals add up to its final score. That removes 80 of 49,135.

**Part 2 — Compare like with like**

- Each sending-off is compared with matches that reached the same minute with no card so far, the same goal difference and a similar gap in strength between the sides.
- Counting starts two minutes after the card, so a penalty given with it isn't included.
- Only a match's first sending-off counts, and only up to the 80th minute.
- Ranges are 95% intervals from resampling matches 1,000 times.

**Part 3 — Test the comparison**

- The same method is run on the 15 minutes before the card, where it should find nothing.
- Unit tests run it on simulated matches where the true effect is known.

## Key Results

Goals from two minutes after the card to full time, compared with similar matches:

| | Change | 95% interval |
|---|---|---|
| Side with ten men | -40% | -43% to -38% |
| Opponents | +48% | +44% to +51% |
| Both sides together | +5.5% | +3.5% to +7.7% |

Part of the gap between the sides was there before the card. Allowing for that, the ten men's figure is nearer -31% and the opponents' +32%. The [limitations](#limitations) explain why.

![The simple before-and-after comparison gives +42%, the matched comparison +5.5%](results/total_goals.png)

My count of sendings-off, against the [Premier League's published totals](https://www.premierleague.com/news/3533373):

| Season | 2014-15 | 2018-19 | 2019-20 | 2020-21 | 2021-22 | 2022-23 |
|---|---|---|---|---|---|---|
| Premier League | 71 | 47 | 44 | 48 | 43 | 30 |
| This project | 71 | 47 | 45 | 48 | 43 | 30 |

## Key Findings

- **On average the total hardly changes.** A sending-off adds about 0.07 goals to a match, or one extra goal every 14 matches.
- **It depends which side loses the player.** Total goals rise 12% when a much weaker side is carded (8% to 17%) and fall about 5% when a much stronger side is (-10% to 0%). A [2009 study](https://doi.org/10.2202/1559-0410.1146) by Vecer, Kopriva and Ichiba found the same pattern using betting data from two tournaments.
- **It costs about a third of a point.** Sides down to ten men average 0.80 points where similar sides average 1.15.
- **It costs most when the match is level.** The average drops from 1.25 points to 0.75. For a side already losing it drops from 0.31 to 0.14.
- **The ten men's drop is steady, but the opponents' gain isn't.** The drop is about 40% whether the card is early or late, home or away, straight red or second yellow. Opponents gain more when the ten men were winning (+59%, against +44% when level) and when the home side loses a player (+55%, against +43% for the away side).
- **Trouble starts before the card.** In the 15 minutes before it, the side about to lose a player was already scoring 13% less than expected and conceding 12% more. The total was unchanged.

## Limitations

- **Part of the split isn't caused by the card.** The gap before the card shows that score and season-long strength don't capture everything about how a match is going. If that gap would have carried on unchanged, the effect is nearer -31% for the ten men and +32% for the opponents. The total isn't affected in the same way, because it was level before the card.
- **Strength is measured over the whole season**, including matches played later. That suits describing what happened, but wouldn't work for prediction.
- **Added time is counted in the last minute of its half**, because the source doesn't record how long each half ran.
- **A few cards are probably misread.** Managers are spotted by never having scored, assisted or been substituted in that league, so a goalkeeper or little-used player can be mistaken for one. 238 cards out of about 10,900 were removed this way.
- **Later cards aren't handled separately.** If a second player goes off after counting has started, the match stays in. So do comparison matches that had a card later on, because dropping them would mean choosing matches by what happened next.
- **I checked the count of sendings-off against official figures for England only.**

## Tech Stack

Python · SQL (DuckDB) · pandas · NumPy · SciPy · Matplotlib · pytest · Jupyter

## Reproduce

Needs Python 3.12 or newer. The download is about 150 MB, and can be run again if it's interrupted.

```bash
python -m venv .venv
.venv\Scripts\activate          # Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt

python src/download.py          # match files, from a fixed version of the source
python src/build_db.py          # runs the SQL and builds data/matches.duckdb
pytest
jupyter notebook notebooks
```

The second notebook takes a few minutes, mostly for the resampling.

## Structure

```
sql/          cleaning steps, run in order
src/          download, database build and the matched comparison
notebooks/    01 checks the data, 02 answers the question
results/      charts and result tables
tests/        cleaning rules and the comparison, on made-up matches
```

## Data and Licence

Match data comes from [football-data](https://github.com/schochastics/football-data) by David Schoch, under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). The raw files aren't copied here; the download script fetches them. The code is under the [MIT licence](LICENSE).

## Future Work

- Add shots or expected goals, to see how the match was going before the card.
- Look at what a second sending-off changes, for the same side or the other one.
