# Practice plan and tests

Two practices before the Cup: our informal one (Wed Nov 25, morning) and the HEC practice (Tue Dec 1, client 601).
The same list is on the **Practice Tests** sheet of the dashboard workbook, with a Result column to fill in.

## Wed Nov 25: informal practice (no OData yet)

**First half: learn the transactions (Job Aid only)**
Walk through each one once, with one person typing and everyone watching:
VK32 (prices) · MD61 → MD01 → ME59N or ME21N (buying) · ZMB1B (truck targets to the regions) · ZME12 (supplier costs
and the Carbon Price box) · ZMB52 (stock) · ZVA05 / ZVC2 (sales) · ZME2N (open POs) · F.01 (costs).

**Second half: two small teams**

| | Team 1 (3 people) | Team 2 (2 people) |
|---|---|---|
| Run 1 | Plays the game in SAP (if we have a practice client), or walks through a day with the Job Aid | Runs the app in **Practice live** with `demo_game_team_C.xlsx` at 20 seconds per day: reads the to-do list aloud and times it |
| Run 2 | Swap | Swap |

What we're testing in the tool runs: can one person read the Today panel and say the 3-4 entries for the day in under
a minute? Who types what? Which alerts were noise?

Suggested Cup roles (5 people): **Prices** (VK32) · **Buying** (MD61 / ME59N, supplier choice) · **Trucks** (ZMB1B,
regions) · **Data** (app + Excel, carbon, disruptions) · **Lead** (final call, decision log).

## Tests (fill in on Nov 25 where possible, the rest on Dec 1)

| # | Test | How | Our assumption |
|---|---|---|---|
| 1 | OData URL and login | Fiori → cube icon (top right). Log in with your SAP user. | `https://<server>/odata/<client>` (Dec 1: `…:8001/odata/601`) |
| 2 | Table names | Excel Navigator or the app's Data check tab | The 14 Logistics views in the reference guide (see ODATA_SETUP.md §5) |
| 3 | Column names | Map sheet all FOUND? | ✅ Nov 25 file: all found (carbon kg = TOTAL_CO2E_EMISSIONS) |
| 4 | Save $metadata | App sidebar button, or open `<URL>/$metadata` and save the page | — |
| 5 | Carbon tax on day 1 | ZME12 → Estimate Total Cost → Carbon Price | €0.10 in round 1 |
| 6 | Products and round length | VK32; day counter at round end | 6 products, 10 days per round |
| 7 | Where starting stock sits | ZMB52 on day 1 | All in the main warehouse (03) |
| 8 | Day-1 transfer empties 03? | Set pull targets on day 1 | Yes: regions sell from day 2 |
| 9 | What Min Qty does | Sales from SLoc 03 on, Min Qty 50; watch ZVA05 Location 03 lines | Smallest order the main warehouse fills (guide p.27) |
| 10 | Transfer fee per region or per product? | F.01 transport costs on a truck day | €100 per region per truck |
| 11 | Storage cap company-wide? | Go over 4,000 units in total | 4,000 for all locations together |
| 12 | Real lead times | ZME2N: order day vs arrival day | V04 1-2 days, V08 1-4 days |
| 13 | Region and location codes | Sales sheet AREA and location values | NO/SO/WE, 03/03N/03S/03W |
| 14 | Company code column | Company_Valuation and Carbon_Emissions | ✅ Nov 25: letter + 4 (C4). Workbooks default to `C*` |
| 15 | Units per sales order | ZVC2 for one day: Quantity ÷ Orders → Inputs B65 | Unknown |
| 16 | Price test | Raise group A 3% for 2 days, hold B, then swap; Prices sheet calculator | Sensitivity around −6 |
| 17 | Refresh speed | Refresh All during a day | Under 20 seconds |
| 18 | App live mode + AI | Live bar updates each new day? Ask tab → Test the AI connection | Within 5-10 seconds; a model answers |
| 19 | Game rules table | App Data check tab shows Current_Game_Rules | Same numbers as the Job Aid |
| 20 | Breach workbook dry run | Load our own feed: Map all FOUND, Board says "Only one team" | Works with 1 team |

## Tue Dec 1: HEC practice (client 601)

1. Before it starts: open both workbooks and the app; URL `https://erpsiminabox.hec.ca:8001/odata/601`.
2. In the first 5 minutes: tests 1-5 and 13-14. **Save the $metadata** (test 4).
3. During the game: the app live + one Excel dashboard refreshing; log every decision.
4. When disruptions are rolled: set them in the app sidebar and on Inputs rows 68-80. Note how they are announced.
5. After the game: **Save this game to history**, export the leaderboard, fill `memory/private/lessons.md`
   (prompt in [AI_PROMPTS.md](AI_PROMPTS.md)).

## Bring back for the next update

The saved `$metadata` file and one saved game · the real tax per round · real lead times · what Min Qty did ·
units per sales order · how long Refresh All took · which alerts were useful or noise · how disruptions were announced.
