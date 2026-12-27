# Changelog (Manufacturing edition)

## Release 3 — Dec 9, 2026 (after the class game)
- MD61 numbers now include this round's sales (MRP subtracts them) and use the stock at the start of the day being played,
  so CO41 shows whole 48,000 batches; every product without a new batch gets 0 (no stray 16,000 minimum orders).
- "Copy to SAP now" box under the Do-now cards: VK32 per channel screen, MD61 column, CO41.
- Never advise a small order while the line still has work.
- Prices: at most €0.50 above rivals (was €1.00); undercut alarm from €0.75 (was €1.00).
- Round 4 sell-down starts as soon as a product can't sell out by day 80; floor drops to cost + €0.50.
- Money card (setup, capacity, loan, marketing, rating); planned-order top-up tool; SAP-day labels; Excel copies
  ("Sales (2)") load.

## Release 2 — Dec 6, 2026
Brought up to the Logistics co-pilot's standard (minus disruptions and CO₂):
- Dark / light mode in the header, remembered.
- Heartbeat live feed with a countdown timer that measures the real day length; practice mode replays history/ games.
- Auto-detected game conditions: capacity (incl. capacity bought), setup hours, days per round, storage, lead times,
  market size per team, teams playing, recipes (BOM_Changes), material prices. Chips under the day line + Data check tab.
- Strategy picker (config plan, Core four, Focus three, Wide five, Follow the market).
- Day 1 plan with copy boxes: ZFB50, ZCS02, VK32, MD61, ME59N check, CO41 order.
- Daily brief (free Gemini, one call per day; rules line without a key) and a to-do list; chime + toast on urgent items.
- Copy to SAP: VK32 changes + full list per channel, MD61, ME59N, CO41, ZCS02 for every core product.
- Overview: big plain numbers, takeaways, charts with "Show the numbers".
- Market & rivals, Game review (rounds + every past game), Log & report, Ask (with a day-by-day history tool).
- Fixes: default recipe now matches the game's own BOM (oats 0.6 / wheat 0.2 / fruit 0.2); replay prices per channel use
  what each channel paid; price moves never round past the floor, the ceiling or €1 above rivals; rows that arrive twice
  are dropped; stock falls back to the latest Inventory day when the feed lags.
- history/: six Team E games (Oct 29 – Nov 6), monitor sheets removed.

## Release 1 — Dec 2, 2026
First manufacturing app on the Logistics look: copy boxes, Do-now cards, BOM what-if, demand plan.
