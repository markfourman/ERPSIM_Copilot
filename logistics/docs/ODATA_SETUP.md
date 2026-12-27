# Connecting the OData feed (app and Excel)

The game publishes its data as an **OData feed**: a web address that returns the game's tables (sales, stock, POs…).
You need three things: the **URL**, your **SAP user** and your **password**. OData access is allowed in the Cup
(HEC email).

## 1. The URL

- Format: `https://<server>:<port>/odata/<client>`. The **client number changes for every game**.
- Dec 1 HEC practice (client 601): `https://erpsiminabox.hec.ca:8001/odata/601`. Dec 4 Cup: not known yet.
- In the game: Fiori → cube icon (top right) shows it.
- **Test it in a browser first.** It asks for your SAP login, then shows a page listing the tables. If the browser
  can't open it, neither can Excel or the app.

## 2. The app

Either put the URL, user and password in `.env` (`ERPSIM_ODATA_URL`, `ERPSIM_USER`, `ERPSIM_PASSWORD`), or type them in
the sidebar after choosing **Live OData feed**. Then:

1. **Data check** tab: every field should say found. Missing ones can be mapped in `config.yaml` under `columns:`.
2. Sidebar → **Save the feed's $metadata (column map)**. It saves the feed's exact table and column names to
   `history/`. Do this at the Dec 1 practice: it is the one thing we can't know in advance.
3. Terminal option: `python -m copilot.cli --metadata` lists the tables, `python -m copilot.cli --watch` prints the
   to-do list as each day arrives.

How it stays fresh: one tiny "latest day?" request every few seconds, then only the new day's rows. The live bar shows
how old the data is.

## 3. Excel: the Team C dashboard (about 5 minutes, once per game)

These steps are for Excel for Windows (Microsoft 365). On a Mac, use the app.

1. **Clear the demo rows**: on each grey sheet (Sales, Inventory, Company_Valuation, Purchase_Orders, Stock_Transfers,
   Current_Pricing_Conditions, Carbon_Emissions, Market) press **Ctrl+A**, then **Delete**. Keep the sheets.
2. **Data → Get Data → From Other Sources → From OData Feed** → paste the URL → OK.
3. Login window: **Basic** → your SAP user (e.g. E_1) and password → Connect.
4. Navigator: tick **Select multiple items**, tick the 8 tables (Sales, Inventory, Company_Valuation,
   Purchase_Orders, Stock_Transfers, Current_Pricing_Conditions, Carbon_Emissions, Market) →
   **Load ▾ → Load To… → Only Create Connection**.
5. **Data → Queries & Connections**: right-click each query → **Load To… → Table → Existing worksheet** → click cell
   **A1 of the sheet with the same name** (e.g. `=Sales!$A$1`) → OK.
6. **Map** sheet: every row FOUND? If not, type the real header (row 1 of that sheet) in the blue Override cell.
7. **Inputs** sheet: team letter, carbon tax per round (check ZME12 on day 1), supplier per product.

During the game: **Data → Refresh All** (Ctrl+Alt+F5) each day, or set each query to refresh every minute
(right-click → Properties). Then read the Dashboard's to-do list.

Optional Power Query code for one table (Data → Get Data → From Other Sources → Blank Query → Advanced Editor):
```
let
    Source = OData.Feed("https://erpsiminabox.hec.ca:8001/odata/601", null, [Implementation = "2.0"]),
    Sales = Source{[Name = "Sales", Signature = "table"]}[Data]
in
    Sales
```

## 4. Excel: the Data Breach workbook (2 minutes, only when the breach hits)

1. **Settings**: team letter, tax now, our price floors (copy Economics column N from the Dashboard workbook).
2. Clear the demo rows on its 6 grey sheets (Sales, Inventory, Purchase_Orders, Stock_Transfers, Company_Valuation,
   Carbon_Emissions).
3. Same Get Data steps as above, ticking those 6 tables. Faster: copy the same sheets from the Dashboard workbook and
   paste values at A1.
4. **Map**: all FOUND? **Teams** sheet column C: how each team appears in the company column (default AA, BB, …).
5. Read the **Board**. Refresh every few game days.

Practise this once with our own feed before the Cup: the Board should say "Only one team in the feed". That proves
the connection works; it fills in by itself when the breach adds the other teams.

## 5. Which tables matter (ERPsim OData reference guides, rev. 12, Sept 2025)

The Simulation service lists 14 views for the Logistics game. The guides also cover Manufacturing-only views
(BOM_Changes, Production, Production_Orders, Marketing_Expenses): ignore those.

| Table | Use | Notes from the guide |
|---|---|---|
| **Sales** | units, revenue, cost, region, which warehouse shipped | one row per order line (SALES_ORDER_NUMBER + LINE_ITEM); no company code |
| **Inventory** | opening stock per warehouse per day | tagged for the *next* day; no company code |
| **Company_Valuation** | score, profit, cash, rating, risk % | COMPANY_CODE looks like C4 (team letter + 4 in the Nov 25 practice) |
| **Purchase_Orders** | what we ordered, from whom, arrival day | PO number is PURCHASING_ORDER; has COMPANY_CODE |
| **Stock_Transfers** | trucks to the regions | STORAGE_LOCATION = destination |
| **Current_Pricing_Conditions** | today's VK32 prices | current list only, **no day column** |
| **Carbon_Emissions** | kg CO2e by activity | real feed (Nov 25 practice): kg = TOTAL_CO2E_EMISSIONS, day = SIM_ELAPSED_STEPS (the guide says TOTAL_CO2_EMISSIONS / SIM_ELAPSED_STEP: both work); activity = TYPE + SUBTYPE; no tax column; carbon € is posted every 5 days |
| **Market** | all teams' units and prices per 5-day period | released every 5 days |
| Current_Game_Rules | the game's own rules list | check it against the Job Aid on day 1 |
| Current_Suppliers_Prices | supplier prices (V04 / V08) | VENDOR_CODE, NET_PRICE |
| Current_Inventory, Current_Inventory_KPI, Independent_Requirements, Financial_Postings | optional | not needed for the decisions |

A second "Analytics" service has full histories (Pricing_Conditions, Suppliers_Prices, Goods_Movements). The app and
the workbooks accept either name.

## 6. Things to know about this feed

- Numbers arrive as **text**. The app and the workbooks convert them; if Excel shows numbers left-aligned, set the
  column type to Decimal in Power Query.
- Days: `SIM_ROUND` and `SIM_STEP` (10 days per round). `SIM_ELAPSED_STEPS` is the running day. If it's missing, add
  a Power Query custom column `([SIM_ROUND]-1)*10+[SIM_STEP]` named `SIM_ELAPSED_STEPS`.
- Material codes carry the team: `CC-T01` is our Milk. That's how everything finds our rows, because Sales,
  Inventory and Stock_Transfers have no company code. Regions: `AREA` NO / SO / WE; storage locations 03 (main),
  03N, 03S, 03W.
- The **System Glitch** disruptor locks reports in SAP (€5,000 each to unlock), not the OData feed: check at the time
  whether the feed still shows the data before paying.
- During the **Data Breach**, every table shows every team. Our dashboard keeps filtering on our material codes.
