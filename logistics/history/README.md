# History

The app saves here: games (**Save this game to history** in the sidebar, one sheet per OData table), the feed's
`$metadata`, `decision_log.csv` (Decision log tab), daily status reports, and three small files it manages itself:

- `pending_team<letter>.json`: what you marked as typed in SAP this game (POs waiting for the feed, changes per day,
  the disruptions you picked). A new game starts it fresh.
- `zmb1b_targets_team<letter>.json`: the Pull targets you marked as typed (only cells that move >20% get flagged).
- `ui_prefs.json`: dark mode on or off.

Included: the four practice games as exports, for replay (**Saved game** / **Practice live**) and for
**Game review → Several games, our team**:

| File | Game |
|---|---|
| `rehearsal1_nov25_am.xlsx` | Nov 25 morning, 5 active teams |
| `rehearsal2_west_nov25_pm.xlsx` | Nov 25 evening ("West"), 3 active teams |
| `game3_nov27_am.xlsx` | Nov 27 10:30 ("West Prep"), Team C 1st |
| `game4_nov27_pm.xlsx` | Nov 27 8 PM ("West Cup Prep"), Team C 3rd |

The co-pilot summarises each saved game and uses the summaries as memory in the chat. Everything here except this
file is ignored by git.
- `game5_nov30_pm.xlsx`: game 5, Nov 30 evening (we were Team A, 3 people; won with €91,954).
- `dec1_world_practice.xlsx`: Dec 1 World Practice (we were Team E; our data only; Flash Flood North in round 3).
- `dec1_evening_disruptions.xlsx`: Dec 1 evening friendly, all six teams (we were Team A; won with €880,895).
  Hub Gridlock from day 1, Cold Spell on Milk & Yoghurt from day 12, Carbon Decree from round 3, Supplier hit at
  V08 from day 31, and a Data Breach (its round is not visible in the export; by elimination round 5). Used by
  tests/test_detect.py.
- `dec2_friendly_ai_team_c.xlsx`: Dec 2 friendly, all six teams (we were Team C, following the co-pilot; won with
  €1,598,837). Flash Flood West and Hub Gridlock from day 21, Supplier hit at V04 from round 5 (+2.5 kg/unit,
  +200 kg/delivery), Data Breach. Used by tests/test_dec2.py.
- `dec3_practice_team_a.xlsx`: Dec 3 practice, all teams (we were Team A; won). V04 hit from day 23, Cold Spell on
  Milk and Cream, Hub Gridlock in round 5, Data Breach. The day-1 opening delivery shows 3.7 kg/unit for every team
  with no disruption (the detector now skips day 1). Used by tests/test_dec3.py.
