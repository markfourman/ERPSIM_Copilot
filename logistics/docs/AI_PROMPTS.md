# AI prompts to build your team's files

The co-pilot's chat is only as good as the memory you give it. These prompts turn the notes, screenshots and
spreadsheets you already have into the files it reads. Paste them into any AI chat (Gemini, ChatGPT, Claude…),
attach your material where it says, and save the answer into the file named at the top of each prompt.

**Before you start**
- Never paste passwords, API keys or anyone's personal details.
- Check the AI's numbers against your own. The prompts tell it not to invent facts, but read the result anyway.
- Keep the three memory files together under ~25,000 characters. Shorter answers come back faster.
- Team C already has a starter pack in `memory/private/` (game_rules.md, strategy.md, lessons.md). Use these prompts
  to update it after each practice.

---

## 1. `memory/private/game_rules.md`: facts you have checked

*Attach: the Job Aid, the participant's guide, the disruptors deck, the instructor's email, your practice results.*

```
From the attached ERPsim Logistics Sustainability material, list the game facts that matter for decisions:
products and supplier prices (V04, V08), carbon per unit and per order, lead times, payment terms, truck and order
fees, storage limits and costs, carbon tax per round, how company valuation and the credit rating work, round length,
the 8 disruptors and what each changes, and any special rules for our event.

Rules: one bullet per fact, numbers exactly as written, the source in brackets (e.g. "[Job Aid p.2]").
Do not add facts that are not in the material. If two sources disagree, show both. Under 700 words.

Material:
[ATTACH HERE]
```

## 2. `memory/private/strategy.md`: our decision rules

*Attach or paste: our meeting notes, the practice debrief, anything describing how we want to play.*

```
We play the SAP ERPsim Logistics Sustainability game (6 dairy products, 2 suppliers, a main warehouse and 3 regions,
carbon tax, random disruptors that stack each round). Below are my team's notes about how we play.
Turn them into decision rules that an AI advisor will read before every question.

Rules:
- Use exactly these headings: Roles; Opening (days 1-3); Prices; Buying and suppliers; Trucks and regions;
  Carbon; Disruptions (one line per card); Data Breach; End of game.
- Write rules as "When X, do Y" with the numbers we gave. Not a fixed plan: the game changes each time.
- Do not invent rules or numbers. If something is missing or unclear, write "TO DECIDE:" and the question.
- Plain language, no filler. Under 1,200 words.

Our notes:
[PASTE OR ATTACH HERE]
```

## 3. `memory/private/lessons.md`: what each game taught us

*Attach: the leaderboard screenshot, the decision log (`history/decision_log.csv`), our debrief. One entry per game.*

```
Here is information about one ERPsim Logistics Sustainability game my team played (leaderboard, decision log, notes).
Write a lessons entry for an AI advisor that will read it before future games.

Format:
## Game: <date> (<practice / tournament>, <number of teams>)
- Result: rank, company valuation, profit, credit rating.
- Disruptions rolled, by round.
- What worked (with numbers).
- What cost us (with numbers and, if possible, an estimate of what it cost).
- What we change next time (one line each, as rules we can follow).

Only use facts in the material. Mark guesses with "(estimate)". Under 300 words.

Material:
[PASTE OR ATTACH HERE]
```

## 4. Lessons from a saved game workbook

*Attach: a workbook from `history/` (saved with the app's "Save this game to history" button). Needs an AI chat that
can read Excel files.*

```
The attached workbook is one ERPsim Logistics Sustainability game: one sheet per OData table (Company_Valuation,
Sales, Inventory, Purchase_Orders, Stock_Transfers, Carbon_Emissions, ...). Material codes start with our team code
(CC-T01 = our Milk). Storage locations: 03 = main warehouse, 03N/03S/03W = regions. 10 days per round.

Work out, with numbers:
1. Profit by round (Company_Valuation PROFIT at days 10, 20, 30, 40, 50).
2. Days each product sold out in each region (opening stock 0 in Inventory).
3. Average selling price per product per round, and units per day.
4. Share of purchases from V04 vs V08, and number of POs and truck days per round.
5. Carbon per unit sold by round (Carbon_Emissions kg ÷ units sold) and the biggest carbon sources.
6. Stock left on the last day, valued at supplier cost.

Then write a lessons entry: Result / What worked / What cost us / What we change next time.
Only use numbers you calculated from the file. Under 300 words.
```

## 5. Tidy up your memory

```
Below are the memory files an AI advisor reads before every question about our ERPsim game.
Make them shorter and clearer without losing any rule or number:
- remove repeats, merge overlapping points;
- if two points contradict each other, keep both and flag them with "CONFLICT:";
- keep the same file names and headings; total under 20,000 characters.
Return each file separately, starting with its file name.

[PASTE game_rules.md, strategy.md and lessons.md]
```

---

## Good questions to ask the co-pilot during a game

Form your own view first, then ask (Léger et al., 2026, pp. 33-34).

- Which prices should we change right now, and to what? Which product is the test group today?
- Are we earning more per day since the last price change, or just selling more units?
- What should the ZMB1B targets be for each region before the next truck?
- What do we order today, from which supplier, and why that one at this carbon tax?
- Cold Spell hit Milk and Yoghurt: what changes for us, and what do we do first?
- Is selling from the main warehouse worth it at today's tax?
- Will we be over the 4,000-unit storage cap after the next delivery?
- Data Breach: who leads, how do they play differently, and what should we copy or avoid?
- What will be left in stock on day 50 at this pace?
