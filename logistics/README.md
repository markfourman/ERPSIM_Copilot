![ERPsim Co-pilot](assets/readme_banner_1600x400.png)

# ERPsim Co-pilot: Logistics Sustainability

> **Built for version 3 of ERPsim Logistics Sustainability.** For another version or game, read [ADAPT.md](https://github.com/markfourman/ERPSIM_Copilot/blob/main/ADAPT.md) first.

*Part of [ERPsim Co-pilot](../README.md). Built by Mark Fourmanovskis, who is not a programmer, with AI coding help from Anthropic's Claude and Google's Gemini.*

**A live advisor for the SAP ERPsim Logistics Sustainability game (with disruptors).** It reads the game's OData feed
and tells your team, in plain words, what to type in SAP today: prices (VK32), purchase orders (ME21N / ME59N), truck
targets to the regions (ZMB1B), and what each disruption changes.

It **advises only**: it never logs into SAP or changes anything. People make every entry.
**Check with your instructor that an advisory tool is allowed before using it in a competition.**

Built for **Team C** (Logistics), Year-End Cup (Dec 4, 2026), from the Manufacturing co-pilot (Team E). Rebuilt on
Nov 27 after four practice games: see **What's new** below.

---

## What's in the box

| Part | Use it for |
|---|---|
| **The app** (`streamlit run app.py`) | Live dashboard: three "Do now" cards, mistakes so far, day timer, price tests, disruptions, competitor view, game review, AI chat. Light and dark mode. |
| **`excel/ERPsim_LogSust_TeamC_Dashboard.xlsx`** | The same core numbers in Excel, loaded with Data → Get Data → From OData Feed. Works without Python. |
| **`excel/ERPsim_LogSust_DataBreach_Competitors.xlsx`** | Open it the moment the **Data Breach** disruptor hits: every team's prices, stock, suppliers, trucks and carbon, plus countermeasures. |
| `history/` | Your own saved games go here. Ours are not published, so this folder is empty on GitHub. |
| `sample_data/` | A **SIMULATED** demo game (Team C, and an all-teams version for the breach view). Not HEC's model: for practice only. |

Both workbooks open with demo data so you can see how they work. **START HERE** in each one explains how to clear
the demo rows and connect the real feed. Full steps: **[docs/ODATA_SETUP.md](docs/ODATA_SETUP.md)**.

---

## What's new in release 9

- Fixed a false Cold Spell / Supplier Disruption alert on day 1 (the opening delivery looks unusual in every game).
- Live mode no longer counts a day twice during a Data Breach (stock once showed 5,922 instead of 2,961).
- New stock-history chart and chat tool (days over 4,000 units), flood-at-round-break warnings, flooded stock counted as
  a disruption cost, and measured supplier-hit sizes per vendor.

## What's new (Dec 2, after the AI-assisted friendly)

Team C followed the co-pilot all game and won by a wide margin (€1.60M vs €677K). Two bugs showed up, both fixed:

- **Stock counted twice in live mode during a Data Breach.** The valuation table has one row per team per day, so
  "give me the last 2 rows" returned two copies of the same day and that day's sales, stock, trucks and carbon were
  downloaded twice. Day 30 showed **5,922 units (really 2,961)**, so the co-pilot said "skip the PO" when it should
  have said "order ~2,000 units", and carbon bills looked twice as big. Now each day is read once, and any row that
  arrives twice is dropped when the tables are read (a note in the sidebar says so if it ever happens).
- **"0 days over 4,000" in the chat.** The chat only saw today's stock. New **stock history** (Overview tab chart and
  a chat tool): stock at the start of every day by warehouse, the peak, the days over 4,000 and what the game
  charged. Dec 2, Team C: 2 days (day 11: 4,653, day 12: 4,270), €300 + 1,000 kg. The chat is told never to guess
  the past from today's numbers.
- **Flood at the break.** Both floods so far hit a region on day 21 (Dec 1 North, Dec 2 West, every team). New
  warnings: a PO about to land on the last days of a round (it would sit in the main warehouse over the break;
  Dec 2: 4,057 units, €176K, in 03 on day 11), and stock parked in 03 on the last two days of a round. When a PO
  would land right around the break, it says when waiting for the new round is the better call.
- **Flooded stock counts as a disruption cost** (Dec 2: €29,573 ≈ €473K of final valuation), next to the extra
  carbon tax.
- **Supplier hit size per vendor:** V04 measured +2.5 kg a unit and +200 kg a delivery (Dec 2), V08 +5 / +400
  (Dec 1). At +2.5, V04 stays cheaper than V08 below about €0.40/kg of tax. The vendor table's column is now
  "cheaper per unit", and the verdict says when moving a product would cost a second PO fee (Dec 2: moving Milk and
  Yoghurt to V08 cost ~€1,350).
- Past-game summaries now read each bundled export as our own team that day.

## What's new (Dec 1 evening, after the friendly with disruptions)

- **Disruptions are found in the feed by themselves.** No more typing them mid-round. The co-pilot reads the carbon
  and finance tables every update and shows each one as a chip under the day line (red = new today), with a to-do
  item and its card in the Disruptions tab. In the Dec 1 evening game it found all four on the first day they
  applied: Hub Gridlock (day 1), Cold Spell on Milk & Yoghurt (day 12), Carbon Decree (round 3), Supplier hit at
  V08 (day 31). It also finds the Dec 1 World Practice flood (North, day 21). AI Innovation leaves no trace: pick
  that one in the sidebar. Anything you pick wins over what it finds. Turn it off with **Spot disruptions in the
  feed**.
- **Real carbon values, not the deck's.** Every number the feed shows (kg per unit bought, per truck, per order,
  per delivery, energy per day, the tax actually charged) replaces the textbook value as soon as it appears. The
  Supplier hit measured **+5 kg a unit and +400 kg a delivery** (the deck says +2.5 / +200). A Carbon Decree is no
  longer counted twice once the round is billed.
- **New Overview tab:** big plain numbers (€881K, not €880,895.20), short takeaways, and charts as you scroll:
  profit each day, units by product, profit share, where we sold, where our carbon comes from, what each
  disruption has cost us, carbon bills, stock by warehouse, our price vs target. Every chart has a "Show the
  numbers" box with the detail.
- **Data Breach on one screen:** rank, valuation and carbon-tax bars, one short row per active team (teams that
  never played are listed apart), at most four things to do. The full table is still there, folded away.
- **Valuation dips explained properly:** a normal 5-day bill refills within the next 4 days; a bill several times
  bigger than usual is a real loss that stays (Dec 1 evening, day 35: one V08 delivery = €8,125 of an €8,879 bill,
  −€227K valuation). The explainer now names the biggest piece and says which case it is.
- **"PO lands after the roll" warning** on the last days of a round: a delivery that arrives after the round break
  pays the new round's carbon (that day-31 V08 delivery: +€4,160 from the Supplier hit alone).
- **Same € margin, now €5:** both Dec 1 games show customers lose ~19% of units per €1 above list on every
  product (16-22% each; −0.21 per € pooled), but ~7% (Milk) to ~16% (Cream) per 1% higher price. Raise and cut prices in euros, not
  percent. Best flat margin ≈ 1 ÷ 0.21 = €4.75; the setting is €5 (−0.17 and €5.90 in the practice market).

## What's new (Dec 1, after the World Practice)

- **Round-break check:** on the last 2 days of each round, an alert shows stock on hand in days of sales and what a
  Flash Flood would take from each warehouse (it empties one at random, at once). Dec 1: our North warehouse lost
  €39,820, two-thirds of it stock North wasn't selling.
- **Parked stock:** an alert and a table in the Transfers tab for a region holding a product it isn't selling.
- **Day-1 regions default to the hedge** (half practice pattern, half even). The Dec 1 "new" market had the practice
  pattern again; as a day-1 split, even thirds misplaced 20% of stock, the practice pattern 10%, the hedge 8%.

## What's new (Nov 30, after game 5)

- **New-market mode (on by default from Dec 1):** day-1 Pull targets start as even thirds, the practice regional split
  is hedged half-way and counts for less, and the Market table counts double, so this game's sales take over sooner.
  The day-1 plan can follow the game's real starting stock (type it from ZMB52 if it differs).
- **PO cycle follows demand:** one PO ≈ 2,000 units, so every 4 days at ~500 units/day, 6 at ~350, up to 8 (game 5's
  winner placed 6 POs of ~1,840). Turn it off in Planning settings for a fixed cycle.
- **Valuation explained:** valuation = average profit per day × 800. Every 5th day the game books 5 days of carbon tax,
  main-warehouse order fees and overhead at once, so valuation dips; the app now says so on that day, with the size.
- **Truck gaps and parked stock:** an alert when no truck has gone to the regions for 4+ days, and the game review flags
  stock sitting where it hardly sells while the same product runs empty elsewhere.

## What's new (Nov 28)

- **Day 1 plan instead of "Connected. Waiting…":** a checklist in the right order (carbon price → vendor V04 →
  VK32 → MD61 → MD01/ME59N → ZMB1B → direct sales) with numbers to copy for VK32, MD61 and all 18 ZMB1B Pull targets.
  Two questions first: which products to lean on (practice mix / more Milk & Yoghurt / more Cheese & Cream) and how
  much to trust the practice regional pattern (practice / hedge / even). The MD61 numbers are shaped to demand and
  netted against your 3,000 starting units (Cream needs nothing on day 1), and the PO keeps stock under 4,000. The
  same plan is in the **Day 1 plan** tab. Its buttons log the PO, prices and targets before the feed has any data.
- **V04 vs V08 up front:** a coloured vendor strip on the Buying card, in the Buying tab and in the day-1 plan:
  "V08 would cost +€X on this PO", with each product's break-even tax. It turns red if a recent PO went to V08.
- **Not-selling fix:** a product that sells nothing anywhere for 2+ days while it's on the shelf now gets LOWER
  (straight back to target if it's above it, else −€1/−€2, never under cost + €2), even if its price changed recently.
  The next PO skips it until it moves, so its space goes to Milk and Yoghurt. Game 4: our Cheese reached the regions on
  day 3 and sold nothing until day 12.
- **Market check (Demand plan tab):** every team's sales by product and region (Market table, every 5 days): regional
  split vs practice, our share of each product, the market's average price. If this market's split differs from
  practice, the demand model shifts Pull targets toward it automatically (tested: −6% forecast error when North and
  West are swapped, no loss when the market is the same).

## What's new (Nov 27 rebuild)

From the game 3 and game 4 analysis ([docs/DEMAND_PLANNING.md](docs/DEMAND_PLANNING.md)):

- **Team C by default** (Logistics). The Excel file is now `ERPsim_LogSust_TeamC_Dashboard.xlsx`.
- **Disruptions stay off in a live game** until you pick one. The demo file's sample disruptions never carry over;
  your live picks are remembered between restarts (per game).
- **"Do now" cards** for Prices (VK32), Buying (MD61 → MD01 → ME59N) and Trucks (ZMB1B), coloured by urgency, each
  with an **I did it** button. A PO you mark as placed counts as on order until the slow OData feed shows it, so the
  app never asks for the same PO twice.
- **No small POs:** one full PO every 4 days from your last PO, placed the day before a truck day; nothing for 2 days
  after a PO; if a product will run out first, the whole next PO is brought forward. A PO landing today now counts as
  stock (the old app missed it and asked for a duplicate). Nothing after the last useful PO day.
- **V08 alarm:** any PO that went to V08 is flagged with its extra cost (game 4: +€6,267).
- **Regions empty while the main warehouse has stock** are flagged with the target to type (game 4: 77% of our
  empty shelves). Expected truck size per region; small trucks and day-50 trucks are flagged.
- **Mistakes tab:** what has cost money so far, each item in € and coloured by severity (critical / high / medium /
  low). Works live and on any saved game.
- **Day timer** with your changes this game day (two price changes in one day undo each other).
- **Colours everywhere it matters** (price vs target, empty stock, retype cells, review metrics), a **dark mode**
  toggle, and header slots for the **Seneca Polytechnic** and **ERPsim** logos (add the official image files to
  `assets/`: see [assets/README.md](assets/README.md)).
- **Game review → Several games, our team:** lines up every saved game for Team C.
- New numbers from four games: price slope −0.17 per € (16% of units per €1), margin €6.00, PO every 4 days,
  new regional starting demand, a steadier early-game demand level.

---

## Try it in 2 minutes (no game needed)

After setup (below): `streamlit run app.py` → sidebar → **Saved game (pick a day)** → `sample_data/demo_game_team_C.xlsx`
(a simulated game) → move the day slider. Or pick **Practice live (saved game)** to rehearse with the timer and the
buttons. `sample_data/demo_game_ALL_TEAMS_breach.xlsx` fills in the **Competitors** tab.

---

## What you need

- A **Windows or Mac laptop** and about 20 minutes.
- **Python 3.12** (see the warnings below).
- A **free Google Gemini API key**, only for the Ask tab and the AI brief. Everything else works without it.
- Your **ERPsim login** and the game's **OData URL** (`https://<server>/odata/<client>`). The client number changes for
  every game (601 for the Dec 1 HEC practice).

> ⚠️ **Use Python 3.12, not the newest version.** Brand-new versions may not have ready-made add-ons yet and you get
> `Failed building wheel for pyyaml` / `Microsoft Visual C++ 14.0 or greater is required`. Install 3.12 alongside.
>
> ⚠️ **Don't put the folder on Google Drive, OneDrive or Dropbox.** Setup creates thousands of small files and the sync
> locks them. Use a normal folder like `C:\erpsim-logistics`.

---

## Quick start (Windows): double-click

1. Install **Python 3.12** from python.org (tick **"Add python.exe to PATH"**).
2. Unzip this folder somewhere that is **not** OneDrive or Google Drive.
3. Double-click **`start_copilot.cmd`**. The first run builds everything (about 5 minutes); later runs start in
   seconds. Leave the black window open while you play; close it to stop.
4. Double-click **`edit_settings.cmd`** to add your Gemini key (and later the OData URL, user, password).
5. Double-click **`test_ai_key.cmd`** to check the key.

Tip: right-click `start_copilot.cmd` → Send to → Desktop (create shortcut). If Windows shows "Windows protected your
PC", click More info → Run anyway (it's a plain text file you can open in Notepad to read).

The manual steps below do the same thing by hand.

## Setup (Windows, step by step)

**1. Install Python 3.12.** python.org → Downloads → *Looking for a specific release?* → newest **3.12** → Windows
installer (64-bit). On the first screen **tick "Add python.exe to PATH"**, then Install.

**2. Unzip this project** to `C:\erpsim-logistics`, so that `C:\erpsim-logistics\app.py` exists.

**3. Open a terminal in that folder.** Open the folder in File Explorer, click the address bar, type `cmd`, press Enter.
Use **Command Prompt**, not PowerShell (PowerShell often blocks step 4).

**4. Create the project's own Python (once):**
```
py -3.12 -m venv .venv
.venv\Scripts\activate
python --version
```
You'll see `(.venv)` at the start of the line, and `Python 3.12.x`. Run the `activate` line every time you open a new terminal.

**5. Install the add-ons (once):**
```
pip install -r requirements.txt
```

**6. Your settings (once):**
```
copy .env.example .env
copy config.example.yaml config.yaml
notepad .env
```
Fill in the Gemini key (step 7). The OData URL, user and password can wait until you have them: you can also type them
in the app's sidebar. Save and close. *`.env` holds your secrets, on your laptop only. Never upload or share it.*

**7. Free Gemini key.** **https://aistudio.google.com** → sign in → **Get API key → Create API key** → paste it after
`GEMINI_API_KEY=` in `.env`. No credit card needed.

**8. Check it works** (advice for day 30 of the demo game, the tests, then the AI key):
```
python -m copilot.cli --replay sample_data\demo_game_team_C.xlsx --day 30 --dry-run
pytest -q
python -m copilot.cli --test-ai
```

**9. Start the app:**
```
streamlit run app.py
```
It opens `http://localhost:8501` (your own laptop; nothing is online). Stop it with **Ctrl + C**.

**Every time after that:** open the folder → `cmd` in the address bar → `.venv\Scripts\activate` → `streamlit run app.py`.

**Mac:** install Python 3.12 from python.org, then in Terminal: `cd` to the folder, `python3.12 -m venv .venv`,
`source .venv/bin/activate`, `pip install -r requirements.txt`, `cp .env.example .env`,
`cp config.example.yaml config.yaml`, `open -e .env`, `streamlit run app.py`.

---

## Using it in a game

**Before day 1**
1. Sidebar → **Live OData feed** → URL, user, password (or put them in `.env`) → team letter **C**.
2. **Carbon tax this round**: check ZME12 → Estimate Total Cost → *Carbon Price* on day 1. Game 4 used the Cup rule:
   €0.10 in round 1, +€0.05 each round (the other three games used 0.10, 0.10, 0.15, 0.15, 0.20). Once carbon is
   posted, the sidebar shows the rate the game actually charged.
3. **Data check** tab: every field found? If not, see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

**The strategy** (from four practice games; evidence in [docs/DEMAND_PLANNING.md](docs/DEMAND_PLANNING.md))
- **Prices:** full unit cost + about **€5.00 on every product** (customers react to euros, not %): about Milk €28.66,
  Yoghurt €31.56, Butter €65.59, Ice Cream €48.86, Cream €77.78, Cheese €88.39 on day 1 at €0.10 tax (Dec 2: this
  beat percent markups side by side). Move at most €2
  at a time, hold 2 days, never twice in one game day. Sold out = ship/order more. Never follow a rival's fire sale.
- **Buying:** one full PO for all products every **4 days** from your last PO, placed the day before a truck day,
  vendor **V04** on every line. Buying card → MD61 → MD01 → ME59N → *I placed this PO*. Trimmed so the peak stays
  under 4,000 units.
- **Trucks:** ZMB1B on **Pull**, every **2 days**, targets ≈ 6 days of each region's demand, every product in every
  region. Retype only cells marked CHANGE and regions empty while 03 has stock, then *I typed these targets*.
  Direct sales from 03: ON, Min Qty 100.
- **Mistakes tab** at every round break; **Demand plan tab** for rhythm and margin; **Game review** after each game.

**Each game day** (one person reads, the others type)
1. **Do now cards**: green or grey = leave it; red or orange = type exactly what the card says, then press its
   button. The timer shows the seconds left in the game day and what you already changed today.
2. **The list under the cards**: everything else, most urgent first. Urgent items pop up with a sound (click the page
   once so the browser allows sound).
3. **Decision log**: one line per decision (followed / adjusted / rejected).

**End of each round**: sidebar → **Disruptions** → add the one that was rolled (they stack). Every tab updates.

**End of the game**: sidebar → **Save this game to history**. Next time, the chat remembers it.

---

## The tabs

| Tab | What you get |
|---|---|
| **Overview** | Big plain numbers, short takeaways, and charts as you scroll (profit each day, sales by product and region, carbon by source, what each disruption cost, bills, stock, price vs target). "Show the numbers" under each chart. |
| **Prices** | Target per product (full cost + the same euros), signal, the exact VK32 price, how far off target (coloured), rivals selling below cost, a price ladder. |
| **Transfers** | Pull targets per region for ZMB1B (cells to retype in orange), empty stock in red, regions empty while 03 has stock, expected truck size, end-of-game trucks, direct-sales Min Qty. |
| **Buying** | Today's PO decision (order / bring forward / wait / locked / no more), MD61 targets, vendor check, POs waiting for the feed, storage and cash checks. |
| **Mistakes** | What has cost money so far, worst first, each in € with a severity colour and the fix. |
| **Demand plan** | Demand per product × region, capacity vs 4,000, rest-of-game simulation of PO/truck rhythms and margins, numbers to type. |
| **Suppliers & carbon** | V04 vs V08 true cost per unit at today's tax, the tax at which V08 wins, carbon by source and the biggest lever. |
| **Disruptions** | What the feed shows for each disruption in force (found by itself or picked), its card and first moves, when each started, what each has cost us, and the carbon values in use. |
| **Price tests** | Did a price move earn more profit per day? Compares the tested group against the untouched one. |
| **Competitors** | Only during a **Data Breach**: our rank, valuation and carbon-tax bars, one row per active team, at most four things to do; prices, gaps and the full table folded below. |
| **Game review** | One game, every team (coloured by how good or bad each habit was), or several games for our team. |
| **Report** | Today's status report (also as a .md download) and the 1-minute solo routine. |
| **Decision log** | Your team's record of advice vs what you did. |
| **Data check** | What the feed contains and which columns were found. |
| **Ask** | AI chat that reads all of the above plus your team's memory. |

---

## The AI chat: same caveats as ERPsim's own AI

We assume the game's built-in AI assistant is **not** enabled for the Cup, so this app has its own. Treat it the way
the guide asks you to treat ERPsim's AI (Léger et al., 2026, pp. 33-34):

- **Form your own view first**, then ask. Don't let it decide for you.
- It can be **wrong or out of date**. The numbers on the tabs come from rules you can check; the chat explains them.
- It **can't see SAP**: it only knows the feed, your settings and your memory files.
- **Log** what you followed and what you didn't (Decision log tab).
- Free Gemini allows only a few questions per minute. During a game, use the tabs; ask during breaks.
- Model: `gemini-3.5-flash-lite` by default (free). Gemini 4 (`gemini-4-argon`) needs a paid key. If a model isn't
  available, the app switches to another free one and says so. Check your key: Ask tab → **Test the AI connection**,
  or `python -m copilot.cli --test-ai`. New keys start with `AQ.`: that's normal.

---

## Data Breach: switch to the competitor view

When the breach hits, the feed shows **every team's** data (and they see ours).

- **App**: the **Competitors** tab fills in by itself, summary first (rank, a few numbers per active team, at most four
  things to do); the full every-number table is folded at the bottom. The other tabs keep using only our rows.
- **Excel**: open the **Data Breach workbook** → START HERE (2-minute switch). The Board sheet shows where we sit on
  price, regions where most rivals are out of stock, the leader's playbook, and countermeasures.
- Teams are recognised by the material prefix (AA-T01 = team A). Valuation and carbon need the company column.

---

## Your memory: the part that makes it yours

```
erpsim-logistics\
├── .env                  your secrets (key, login)      ← never share
├── config.yaml           your settings                  ← never share
├── memory\
│   ├── templates\        empty examples
│   └── private\          YOUR files (Team C pack included): game_rules.md, strategy.md, lessons.md
└── history\              saved games, decision log, status reports
```

- Only **`.md` and `.txt`** files in `memory\private\` are read, about **40,000 characters** in total.
- They go with **every chat question**: keep them to rules and lessons that matter. Refresh the page after editing.
- **No passwords or personal details.** On the free tier Google may use what you send to improve its products.
- Prompts to write these files with any AI chat: **[docs/AI_PROMPTS.md](docs/AI_PROMPTS.md)**.

---

## Live mode: how it stays fresh

OData is pull, not push: the app has to ask. It asks small and often:

1. **Heartbeat**: every few seconds, one row ("what's the latest game day?").
2. **New day**: only that day's rows for the daily tables, plus fresh copies of the small tables (prices, POs). Each
   day is read once even when a Data Breach puts six teams' rows in the feed.
3. **To people**: the page updates, urgent items pop up, and (with a key) the AI writes a one-line brief.

The whole game downloads once, when you connect. The live bar shows how fresh the data is.

---

## How it decides (short version)

- **Profit per day, not units.** Every suggestion is judged by units × margin.
- **Demand** (copilot/demand.py): starts from what four games showed per product × region, then learns from our own
  in-stock days, undoing our own price changes. Customers lose ~16% per €1 above list, for every product; rivals'
  prices barely matter. Checked on all four games: expected sales on stocked days = 0.97 × actual.
- **Price target** = full unit cost + the same euros on every product (€5.00 default), plus the same euros on all if
  4,000 units can't keep up with demand (from day 3). Moves of at most €2; hold 2 days; sold out ≠ raise.
- **Buying**: plans stock at the price customers will see (the real price once one has sat >€2 off target for 4
  days), counts today's deliveries and POs you marked placed, and never suggests a small or back-to-back PO.
- **Suppliers**: V04 is cheaper per unit, V08 is greener per unit (0.8 vs 1.2 kg) but its PO weighs 400 kg; the app
  shows the tax level where V08 wins for your order sizes.
- **Trucks**: Pull targets cover the truck interval + transit + 3 safety days of each region's demand; stable unless
  demand moves >20%.
- **Disruptions** stack and change the costs and kg above; every tab recalculates.
- **Planner** (copilot/planner.py): simulates the rest of the game 150 times from today's stock to compare rhythms.

All settings live in `copilot/config.py` (`Rules`, `Logistics`) and can be changed in `config.yaml`.

---

## Known issues

| You see | Fix |
|---|---|
| `Failed building wheel` / `Visual C++ 14.0 is required` | Install **Python 3.12**, delete `.venv`, redo steps 4-5 |
| `'python' is not recognized` | Re-run the installer → Modify → tick "Add to PATH" (or use `py -3.12`) |
| `running scripts is disabled` | Use **Command Prompt**, not PowerShell |
| Odd file errors, slow install | Move the folder off Google Drive / OneDrive |
| Login errors (401 / 403) | Check URL (client number), user, password; open the URL in a browser to test |
| Data check shows MISSING | Map the real column name in `config.yaml` under `columns:` |
| "The free AI limit for this minute is used up" | Wait a minute; ask during breaks |

More: **[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)** · Practice checklist: **[docs/PRACTICE_TESTS.md](docs/PRACTICE_TESTS.md)**

---

## Privacy and fair play

- Secrets stay in `.env` on your laptop. `.env`, `config.yaml`, `memory/private/` and `history/` are ignored by git.
- The free Gemini tier may use what you send (questions, game numbers, memory) to improve Google's products.
- The Data Breach view only reads what the game itself shows every team during that disruptor.
- Advisory only. Ask your instructor before using it in a graded or competitive game.

## Project layout

```
app.py                    web app (Streamlit)
copilot/config.py         Job Aid values, team settings
copilot/disruptions.py    the 8 disruptor cards and how they stack
copilot/detect.py         finds disruptions in the feed by themselves and measures the real carbon values
copilot/odata.py          live feed + saved workbooks
copilot/live.py           heartbeat, new-day-only downloads, practice playback
copilot/schema.py         finds the columns, whatever the feed calls them
copilot/model.py          today's numbers per product and region
copilot/economics.py      true cost, supplier break-evens, truck and order costs
copilot/demand.py         demand per product x region at any price (four-game prior + our in-stock days)
copilot/planner.py        rest-of-game simulation: PO/truck rhythms, margins, capacity
copilot/review.py         post-game comparison of every team, and of several games for one team (Game review tab)
copilot/ledger.py         what you typed in SAP that the feed can't show yet; remembered disruptions; dark mode
copilot/ui.py             light/dark palettes, severity colours, header logos, the day timer
copilot/elasticity.py     price tests (what each of our price changes did)
copilot/engine.py         the decision rules (the tabs and the AI's tools)
copilot/competitors.py    Data Breach analysis
copilot/report.py         daily status report
copilot/agent.py          AI chat (Gemini by default, Claude optional)
copilot/simulator.py      SIMULATED demo games for practice
excel/                    the two workbooks
assets/                   put the Seneca Polytechnic and ERPsim logo files here (see assets/README.md)
history/                  saved games (practice games, game 5, both Dec 1 games)
tools/                    scripts that rebuild the workbooks
docs/                     setup, demand planning analysis, practice tests, troubleshooting, AI prompts
tests/                    rule tests (pytest -q)
```

## Sources

- ERPsim Lab. (2023). *Logistics Sustainability game (Preset 3): Job aid*. HEC Montréal.
- ERPsim Lab. (2023). *Logistics Sustainability game, Preset 3* [Game guide]. HEC Montréal.
- ERPsim Lab. (2026). *Logistics Sustainability game with disruptions* [Slides]. HEC Montréal.
- Michon, J.-F., Robert, J., Léger, P.-M., & Babin, G. (2025). *ERPsim for SAP HANA: OData simulation service reference
  guide* (Rev. 12) and *OData analytics service reference guide* (Rev. 12). ERPsim Lab, HEC Montréal.
- Léger, P.-M., Lyle, D., Robert, J., Pellerin, R., Babin, G., & Wagner, B. (2026). *ERPsim Logistics game:
  Participant's guide 2026–2027*. ERPsim Lab, HEC Montréal.
- ERPsim Lab. (2026). *LO_Practive_Nov_25_2026*, *West_Nov_25_8_PM*, *West_Prep_Nov27_2026_at_10-30* and
  *West_Cup_Prep_Nov_27_at_8_PM* [Data sets: practice game exports]. HEC Montréal.

## Licence

MIT. Not affiliated with SAP, ERPsim or HEC Montréal. The co-pilot can be wrong; the people at the keyboard make the calls.
Built by Mark Fourmanovskis, Seneca Polytechnic (Supply Chain Management), 2026.
