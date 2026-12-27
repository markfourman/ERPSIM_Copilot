![ERPsim Co-pilot, Manufacturing edition](docs/images/readme-banner-1600x560.png)

# ERPsim Co-pilot · Manufacturing (muesli) edition

> **Built for version 3 of ERPsim Manufacturing Extended.** For another version or game, read [ADAPT.md](https://github.com/markfourman/ERPSIM_Copilot/blob/main/ADAPT.md) first.

**A live advisor for the SAP ERPsim Manufacturing game.** It reads your game's OData feed and tells you what to make
next, how much, what to charge and which recipe to use, in plain words, with the exact numbers to copy into SAP.
Same look and routine as the Logistics co-pilot (dark mode, Do-now cards, copy boxes, timer, AI brief).

It **advises only**: it never logs into SAP or changes anything. Your team types every action.
**Check with your instructor that an advisory tool is allowed before using it in a competition.**

## Screenshots

| Today: brief, to-do list, Do now cards | Copy to SAP, in SAP's row order |
|---|---|
| ![Today screen, dark mode](docs/images/screenshot-today-dark.png) | ![Copy boxes for VK32](docs/images/screenshot-copy-to-sap.png) |
| ![Today screen, light mode](docs/images/screenshot-today-light.png) | ![Overview charts](docs/images/screenshot-overview-charts.png) |

*Screenshots from a replay of a saved 2026 practice game.*

---

## What it does

| Part | What you get |
|---|---|
| **Dark / light mode** | Toggle top right; remembered next time. |
| **Live feed + timer** | Asks the server one tiny question every few seconds ("latest game day?") and downloads the game only when a new day arrives. A countdown bar measures the real day length (≈ 45 s in the Nov 6 championship) and counts the SAP changes you logged today. |
| **Auto-detected game conditions** | Capacity (including capacity you buy), setup hours, days per round, free storage and its cost, lead times, market size per team, **how many teams are playing**, the recipes the game uses (BOM_Changes), material prices. Shown as chips under the day line and in the Data check tab, each with its source. |
| **Strategy picker** | Sidebar: your config.yaml plan, Core four (3/2/2/1), Focus three (1kg only), Wide five (crowded market), or Follow the market (re-ranks products from the Market table each week). It sets the core products, the mix and the day-1 numbers. |
| **Day 1 plan** | Before the feed has a finished day: a checklist in the right order (ZFB50 setup → ZCS02 recipes → VK32 prices → MD61 → MD01/ME59N → CO41) with copy boxes for every number, the materials MRP should order, storage warning and whether the setup investment pays. |
| **Daily brief + to-do list** | One line per game day ("Day 21: cut F02 to €6.50; MD61 forecast; convert F16"), written by the free Gemini AI if you have a key, else by the rules. Under it: everything to act on, do today and watch. Chime + pop-up on urgent items. |
| **Do now cards** | Prices (VK32), Demand plan (MD61), Make next (CO41/ME59N), each with a status pill and an "I typed this" button for the decision log. |
| **Copy to SAP** | Copy boxes: VK32 changes and the full price list per channel (DC10/12/14), MD61 numbers, ME59N materials, CO41, **ZCS02 recipes for every core product**. |
| **Overview** | Big plain numbers and short takeaways, then charts as you scroll (profit per day, sold vs made, finished goods vs the healthy band, sales mix donut, our price vs rivals, stock per product, market share by week, regions), each with "Show the numbers". |
| **Recipes (BOM)** | The recipe in the game vs your planned one, cost per box at real prices, saving per batch, ZCS02 copy boxes, what-if editor and swap ideas. |
| **Market & rivals** | Market € per week, our share, rivals' price and boxes by product, channel and region, products only rivals sell, the Follow-the-market ranking, marketing check. |
| **Prices / Stock / Money** | Undercut alarm, stock-aware price moves with price history chart; finished-goods gauge, materials; capacity vs loan, round-4 cut-offs. |
| **Game review** | Round by round (profit, factory use, idle days, product changes, setup hours, small orders) and **every past game in history/ side by side**. |
| **Ask** | Chat with the AI. It reads the live tools (incl. a day-by-day history table, so "was our stock ever above X?" gets real numbers) plus your team's memory and past games. |

---

## Quick start (Windows)

1. Install **Python 3.12** from python.org (tick **"Add python.exe to PATH"**). Not 3.14/3.15: some add-ons aren't ready.
2. Unzip this folder somewhere **not synced** (e.g. `C:\erpsim-copilot-manufacturing`, not OneDrive/Google Drive).
3. Double-click **`edit_settings.cmd`**: paste your free Gemini key (https://aistudio.google.com → Get API key), the
   game's OData URL, your ERPsim user and password. Save.
4. Double-click **`start_copilot.cmd`**. The first run installs everything (≈ 5 min), then the app opens at
   **http://localhost:8502** (the Logistics co-pilot uses 8501, so both can run at once).
5. To rehearse: sidebar → **Practice live (saved game)** → pick a game from history/ (or `sample_data/demo_game_made_up.xlsx`) → 20–30 s per day.

`test_ai_key.cmd` checks the Gemini key and finds a free model that answers. Mac: `python3.12 -m venv .venv`,
`source .venv/bin/activate`, `pip install -r requirements.txt`, `cp .env.example .env`, `streamlit run app.py --server.port 8502`.

## Game-day routine

- **Before day 1:** pick the strategy, open the **Day 1 plan**, work down the checklist, press the "I typed…" buttons.
- **Every day:** read the brief line, then the three Do-now cards. One price change per product per day.
- **Days 1, 6, 11, 16 of each round:** MD61 = stock + queued + whole 48,000 batches (the Demand plan card says so).
- **Round 4:** last MD61 day 71, last ME59N 74, last CO41 75 (moved automatically if the game's rounds differ).
- **After the game:** Log & report → **Save this game to history** (live mode).

---

## Your memory: the part that makes it yours

The co-pilot ships **without** anyone's strategy. Each team brings its own. This is what makes it competitive.

```
erpsim-copilot\
├── .env                     your secrets (key, login)          ← never share
├── config.yaml              your products, mix, recipes, costs ← never share
├── memory\
│   ├── templates\           empty examples to copy
│   └── private\             YOUR files: strategy.md, lessons.md, game_rules.md
└── history\                 YOUR past games: one .xlsx per game
```

**Memory (`memory\private\`)**
1. Copy the templates: `copy memory\templates\*.md memory\private\`
2. Fill them in: **strategy.md** (your playbook), **lessons.md** (what went right and wrong, with numbers),
   **game_rules.md** (facts you've checked: capacity, costs, score formula…).
   The fastest way is an AI chat; ready-made prompts are in **[docs/AI_PROMPTS.md](docs/AI_PROMPTS.md)**.

Good to know:
- Only **`.md` and `.txt`** files are read (not PDF, Word or Excel).
- About **40,000 characters in total** (15–20 pages); anything beyond is cut off. Shorter is faster.
- It's sent with **every question**: keep it to rules and lessons that matter.
- It guides the **chat**. The numbers on the tabs come from the engine and `config.yaml`.
- After editing, **refresh the browser page** so a new chat loads it.
- **No passwords or personal details.** On the free tier Google may use what you send to improve its products.

**History (`history\`)**
- At the end of a live game, click **Save this game to history** (Log & report tab). It saves every table to
  `history\<name>.xlsx`, which the co-pilot summarises and remembers (result, profit by round, prices, idle days,
  small orders, leftovers). You can also replay it in the app.
- Older games: any workbook with one sheet per OData table works (sheet names `Company_Valuation`, `Sales`,
  `Inventory`, `Production`, `Production_Orders`, `Purchase_Orders`, `Market`, `Current_Pricing_Conditions`,
  `Independent_Requirements`), e.g. one you built in Excel with Data → Get Data → From OData Feed.

---

## Known issues and fixes

| You see | Why | Fix |
|---|---|---|
| `Failed building wheel for pyyaml` · `Microsoft Visual C++ 14.0 is required` | Python too new for the add-ons | Install **Python 3.12**, delete `.venv`, run start_copilot.cmd again |
| Odd file errors, slow install | Folder on Google Drive / OneDrive | Move the folder to a local, non-synced folder |
| "The free AI limit for this minute is used up" | Gemini free tier: a few requests per minute | Wait a minute; the brief uses one call per day |
| AI error mentioning the model "not found" | Google renamed its models | Run test_ai_key.cmd; it finds a free model that answers |
| Chip says "Recipes config / default" | The feed has no BOM_Changes table | Fine: it uses config.yaml. Add BOM_Changes to see the game's own recipes |
| Port 8502 already in use | The co-pilot is already open | Use the open browser tab, or close the other black window |

More detail: **[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)**.

---

## How it decides (short version)

- **Next batch:** the product that runs out soonest at its real sales pace, if its materials are in.
- **Forecast (MD61):** stock + queued + whole 48,000 batches, so MRP only creates full batches.
- **Prices:** raise when a product sells faster than its share, never with 7+ days of stock; cut when it's slow while
  properly in stock, unsold, or piling up; never cut a product that's slow only because it's nearly out.
  Moves €0.25–€1.00, capped by floor/ceiling and €1 above rivals.
- **Undercut alarm:** rivals €1+ cheaper and our stock rising → cut every day until within €0.50.
- **Production brake:** over 250,000 boxes with every product above 10 days of stock → pause the line.
- **Costs:** the recipe the factory uses × the best prices known (game table > your latest purchase order > 2026 reference).
- **Warnings:** unpriced products, more than 5 products, DC10 above DC12, small batches, storage over the free space,
  rating at risk, cut-off days.

All thresholds live in `copilot/config.py` (`Rules`) and can be changed in `config.yaml`.

---

## Privacy and fair play

- Secrets stay in `.env` on your laptop. `.env`, `config.yaml`, `memory/private/` and `history/` are ignored by git.
- The free Gemini tier may use what you send (questions, game numbers, memory) to improve Google's products.
- Advisory only. Ask your instructor before using it in a graded or competitive game.

## Project layout

```
app.py                  web app (Streamlit)
start_copilot.cmd       double-click to start (first run installs everything)
copilot/odata.py        live feed + saved workbooks (rows that arrive twice are dropped)
copilot/live.py         heartbeat live mode and practice replay
copilot/conditions.py   auto-detected game conditions (rules, capacity, recipes, teams)
copilot/strategy.py     the strategy picker
copilot/dayone.py       the day-1 plan
copilot/alerts.py       the daily to-do list and brief
copilot/model.py        today's numbers per product and material
copilot/engine.py       prices, production, stock and money rules
copilot/bom.py          recipe costs and what-ifs
copilot/demand.py       MD61 numbers and checkpoints
copilot/market.py       the market and rivals
copilot/review.py       round-by-round and past-game review
copilot/charts.py       Overview charts
copilot/agent.py        AI chat and daily brief (Gemini by default, Claude optional)
history/                past games (one workbook per game)
memory/private/         your team's notes for the AI
tests/                  pytest -q
```

## Licence

MIT. Not affiliated with SAP, ERPsim or HEC Montréal. The co-pilot can be wrong; the people at the keyboard make the calls.
Built by Mark Fourmanovskis, Seneca Polytechnic (Supply Chain Management), 2026, with AI coding help from Anthropic's Claude and Google's Gemini.
