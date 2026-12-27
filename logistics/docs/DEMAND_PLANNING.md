# Demand planning: what the practice games tell us

Four practice games, all with every player solo:

| Game | When | Active teams | Team C result | Winner |
|---|---|---|---|---|
| Rehearsal 1 | Nov 25, morning | 5 | 3rd, €50,717 profit | D, €79,991 |
| Rehearsal 2 ("West") | Nov 25, evening | 3 | 3rd, €39,891 | D, €73,803 |
| Game 3 | Nov 27, 10:30 | 5 (newcomers played) | **1st, €145,751** | C |
| Game 4 | Nov 27, 8 PM | 4 (newcomers fire-sold) | 3rd, €82,673 | A, €90,252 (E €89,403) |

Each export holds every team's data, one sheet per OData table. The app uses the results:
- `copilot/demand.py`: the demand model.
- `engine.target_prices`: prices.
- `copilot/planner.py`: the planner.
- `copilot/review.py`: the game review.
- `engine.mistakes`: the mistakes list.

## The short version

1. **Customers react to the euro gap, every product, every game.**
   - Each €1 above list cost about **16% of a team's units**. The fitted slope is −0.170 per €, and every game gave −0.16 to −0.18.
   - So a +5% raise costs Cheese about half its sales (€4.50) but Milk only about a fifth (€1.50).
2. **Rivals' prices barely matter.**
   - A rival €10 cheaper cost us only about 10–14% of units.
   - How many rivals stocked the region made no difference.
   - The newcomers' fire sales in games 3 and 4 lost them money and hardly touched ours. Don't follow them down.
3. **Best price = full unit cost + about €6 on every product** (1 ÷ 0.17 = €5.90).
   - When demand is more than 4,000 units of space can carry, every price goes up by the same euros.
   - A Cheese/Cream premium and cheap Milk both earn less.
4. **Regions differ the same way in all four games:** Milk and Ice Cream sell most in North, Yoghurt and Cream in South, Cheese in West.
5. **Empty shelves decide games.** Across the 14 profitable team-games, the share of empty region-days was the habit most tied to profit (correlation −0.72).
   - In game 4, **77% of our empty region-days happened while the main warehouse had the product**. The Pull targets were too low or not retyped.
6. **V08 costs about 5% more per unit.** In game 4, 4,296 V08 units cost **€6,267 extra**. The gap to the winner was €7,579.
7. **PO every 4 days, trucks every 2 days** was best in the simulation on all four games' demand.
   - More trucks went with *more* profit across the 14 team-games, because they keep shelves full.
   - Small trucks are a symptom of low targets, not of trucking too often.
8. **The carbon tax schedule changes.**
   - Games 1–3: €0.10, 0.10, 0.15, 0.15, 0.20.
   - Game 4 used the Cup rule: €0.10, then +€0.05 each round, up to €0.30.
   - The app reads the tax the game actually charged.

## 1. Price response, including rivals

- **Data:**
  - Every team × product × region × day with opening stock, days 3–50, active teams, all four games.
  - That's 9,369 region-days; 10% sold out.
  - Our price on days without a sale is the midpoint of the prices before and after.
  - The rivals' price is the average price of the other teams with stock in that region that day.
- **Model:** a Poisson regression with a fixed effect per product × region and per game. The sold-out check uses a censored model.

| Model (fit on days that didn't sell out) | Own price, per € above list | Rivals' average price, per € above list | Number of rivals |
|---|---|---|---|
| Own price only | −0.170 | — | — |
| + rivals' price | −0.170 | +0.015 | — |
| + number of rivals | −0.170 | +0.015 | +0.010 (no effect) |
| Censored model, all stocked days | −0.170 (fixed) | +0.010 | — |

Own-price slope by game: −0.182, −0.162, −0.159 and −0.172. **App setting:** `eur_sensitivity = 0.17`.

**Market size per day, all teams:**

| Game | Units a day | Revenue a day |
|---|---|---|
| Rehearsal 1 | 1,421 | €61k |
| Rehearsal 2 | 867 | €35k |
| Game 3 | 1,807 | €77k |
| Game 4 | 1,754 | €77k |

The market grew with more active sellers and lower prices. It is not a fixed pie: each team's sales depend on its own price and stock.

## 2. Does the app's demand model forecast well?

**Check:**
- For every stocked region-day of every active team, the model's expected sales are worked out with the region's stock limit and lumpy store orders.
- That expectation is compared with what actually sold.
- Sold-out days are included, which avoids flattering the model.

| Version | Expected ÷ actual sales, all days | Days 3–8 | Level on day 2 (highest seen) |
|---|---|---|---|
| Nov 25 version | 1.04 | 1.09 | 2.57× |
| Nov 27 rebuild | **0.97** | **0.96** | **1.47×** |

**The fix:**
- On days when a region had no stock, only big main-warehouse orders sold. These days now count half and get no sold-out uplift.
- The game-wide level now needs more evidence before it moves.
- Before, on game 4's day 2, two big main-warehouse orders pushed every target up by €4.

**Why game 4 still over-bought:** the forecast was fine for the prices it assumed. Buying planned at the target prices, while our prices stayed €3–9 above them, so sales fell short of plan.

The rebuild plans stock at the price customers actually see once a price has sat more than €2 off target for 4 days.

## 3. Regions: same pattern in all four games

Market units by region, rounds 2–5, North / South / West %:

| Product | Rehearsal 1 | Rehearsal 2 | Game 3 | Game 4 |
|---|---|---|---|---|
| Milk | 45/20/35 | 67/16/17 | 59/17/24 | 67/12/21 |
| Yoghurt | 29/52/19 | 40/46/14 | 32/58/9 | 38/45/17 |
| Cheese | 33/19/48 | 27/39/34 | 15/9/76 | 26/24/50 |
| Cream | 35/49/16 | 34/46/20 | 24/62/14 | 21/46/33 |
| Butter | 34/46/21 | 37/39/24 | 34/52/14 | 40/37/23 |
| Ice Cream | 50/22/28 | 46/36/18 | 59/17/24 | 55/24/22 |

**Starting demand** is used until our own sales take over, in about 3 days. It is units a day for one team in one region, with stock, at the **list** price.

It comes from the censored fit on all four games: the geometric mean of the four game levels (rehearsal 2: 0.81, game 3: 0.93 and game 4: 1.03 × rehearsal 1).

| Product | North | South | West |
|---|---|---|---|
| Milk | 221.9 | 52.7 | 76.0 |
| Cream | 6.4 | 12.5 | 5.2 |
| Yoghurt | 90.7 | 156.3 | 29.5 |
| Cheese | 6.8 | 5.3 | 38.2 |
| Butter | 23.8 | 33.6 | 9.3 |
| Ice Cream | 58.4 | 14.1 | 16.0 |

## 4. What separated the winners (14 profitable team-games)

Correlation of each habit with final profit:

| Habit | Correlation |
|---|---|
| Empty region-days | −0.72 |
| kg CO2e per unit sold | −0.67 |
| Margin per unit | +0.59 |
| Units per day | +0.53 |
| Trucks | +0.53 |
| Share of units bought from V08 | −0.39 |
| Number of POs | +0.03 |

Team C across the games:

| Game | Rank | Empty region-days | …while 03 had it | V08 units | Trucks under 100 units | POs |
|---|---|---|---|---|---|---|
| Rehearsal 1 | 3 of 5 | 15% | 84% | 26% | 9 | 32 |
| Rehearsal 2 | 3 of 3 | 43% | 44% | 54% | 19 | 7 |
| Game 3 | **1 of 5** | **9%** | 78% | **0%** | 23 | 9 |
| Game 4 | 3 of 4 | 24% | 78% | 31% | 28 | 10 |

## 5. Game 4: where the €7,579 gap to Team A came from

From `Financial_Postings` (C minus A):

| Item | C − A |
|---|---|
| Sales revenue | +€5,984 |
| Cost of goods sold (V08 units, mix) | −€9,355 |
| Trucks (61 vs 30 at €100) | −€3,100 |
| Storage over 4,000 (fees €1,200, carbon €500) | −€1,700 |
| Operating carbon | +€592 |
| **Profit** | **−€7,579** |

**What drove it:**
- **V08:** 4,296 units on days 14, 17 and 19 at about +5% cost **€6,267 more**, or about €4,900 net of V08's lower PO fees.
  - When the old app is replayed with or without the demo disruptions, it recommended V04 every time, so the V08 lines came from the SAP side.
- **Prices:**
  - Cheese €95–96 vs about €90 target, Cream €85–88 vs about €80, Yoghurt €36.22 vs about €33–34 in rounds 4–5, and Milk below target early (€26.81 in round 2).
  - The app said LOWER on Cream, Cheese, Butter and Ice Cream from day 12.
  - Pricing at target would have added about **€9k**, estimated from actual units, or about €15k from the day-by-day model.
- **Day-1 PO:** a flat 300 of every product (1,800 units). That's about 2 days of Milk but about 15 days of Cream.
- **Distribution:**
  - 214 empty region-days (24%), rising every round: 3, 24, 42, 57, 78.
  - 165 of them happened while 03 had the product.
  - 28 of 61 trucks carried under 100 units, while 03 held a median of 1,249 units.
- **Timing:**
  - A delivery reaches the regions only on the **next** day's truck: the day-31 delivery missed the day-31 truck.
  - So place POs the day before a truck day.

## 6. What the old app got wrong (fixed in the Nov 27 rebuild)

| Problem | Evidence | Fix |
|---|---|---|
| Demo disruptions carried into live games | Sidebar seeded the demo set and kept it after switching | Demo disruptions only on the demo file; live choices remembered per game |
| A PO landing today counted as neither stock nor on order | Game 4, day 38: asked for 1,685 more Milk after 2,320 landed | `stock_now` adds today's receipts (timing detected from the data) |
| Off-cycle "emergency" POs | Replay: POs suggested on days 17 and 19 | No PO for 2 days after one; bring the whole next PO forward instead |
| OData lag | A fresh PO isn't in the feed yet | "I placed this PO" button: counted as on order until the feed shows it |
| Buying at target prices that weren't typed | Game 4 prices stayed €3–9 above target | Plan at the real price once it has sat >€2 off target for 4 days |
| Day-2 level jump | Two main-warehouse orders → level 2.1×, +€4 on every price | Level needs more evidence; main-only days count half; no storage raise before day 3 |
| Trucks after the game ends | Game 3 trucked 2,071 units on day 50 | End-of-game truck warning |

## 7. Ordering and trucking rhythm (simulation on four games' demand)

**Setup:**
- C's demand as learned by day 30 of each game, price slope −0.17, margin €6, a whole game from day 1, 120 runs each.
- A delivery is usable from the next day's truck.
- These are clean-execution numbers. Compare the rows, not the euros.

| PO every | Truck every | Average profit (4 games) |
|---|---|---|
| **4 days** | **2 days** | **€131.0k** |
| 5 | 2 | €124.9k |
| 4 | 3 | €123.9k |
| 6 | 2 | €121.0k |
| 5 | 3 | €116.6k |
| 4 | 5 | €108.9k |
| 5 | 5 | €84.4k |

**Margin:** with this demand, profit kept rising up to €8, because demand at €6 was more than 4,000 units could carry. In a live game, the app's storage raise does this automatically: every price goes up by the same euros until demand fits. The Demand plan tab re-runs both comparisons from your current stock.

## 8. Why Cheese and Cream are hard to sell (and should we drop them?)

**Why they feel hard** (all four games, every team, regional sales):
- **Fewer, smaller orders.** A store order line averages Milk 62 and Yoghurt 55 units but Cheese 19 and Cream 22, and
  Cheese and Cream get far fewer orders. Near target, a region sells about 8 Cream a day vs about 53 Milk.
- **So empty days are normal for them.** Near target, 72% of Cream region-days and 56% of Cheese region-days sold
  nothing (Milk 46%). Outside their main region it's worse: Cream West 84%, Cheese South 83%. Across all three regions
  two empty days in a row are rare (≈7% for Cream at target, ≈0.1% for Cheese), which is what the not-selling rule uses.
- **Percent markups hurt them most.** Customers react to euros (−16% units per €1). A 10% markup is €2.50 on Milk but
  €9 on Cheese. Teams priced Cheese and Cream more than €3 over target on 60-68% of days (Milk 16%); on those days 82%
  and 89% of region-days sold nothing.

**Should we drop them?** No. Simulation on each game's demand (PO every 4 days, trucks every 2, best margin each,
100 runs; storage 4,000):

| Products | Avg profit, 4 games | Units/day |
|---|---|---|
| **All six** | **€142.5k** | 501–578 (at €6) |
| No Cheese, no Cream | €125.9k | 442–528 |
| Milk + Yoghurt only | €93.6k | 348–410 |

Milk and Yoghurt alone can't fill 4,000 units of space fast enough, and every product earns the same euros a unit at
target. Keep all six at full cost + €6, stock Cheese mainly West and Cream mainly South, and cut a price only when it
truly stops selling.

## 9. What the Market table can and can't tell you

- **What it is:** every team's units, revenue and average price per product and region, totalled every 5 days.
- **Market average price:** easy to read, but in four games our sales hardly reacted to rivals' prices (+1% units per
  €1 they charge more) while our own price vs list moved sales 16% per €1. So matching the market average doesn't help;
  price off your own cost + €6. Its use: spotting fire-sellers (market average under our cost: hold, don't follow).
- **Regional split:** useful. It shows where customers buy, including regions where we have no stock. Same-client games
  drifted up to 25 points from the practice split (where teams stocked, who ran out), so the app flags a different
  market at 30+ points and blends the market's split into the demand model (weight: the practice split counts as one
  5-day period; period 1 counts half). Test on all four games, all teams: same market, forecast error +0.5%; North and
  West swapped (a different market), −6%.
- **Product mix:** misleading on its own. Units are what sold, so a product everyone ran out of (Milk) looks smaller
  than its demand. The app shows **our share** of each product instead: a product where our share is half our usual
  share is usually priced too high or missing in a region (game 4, day 15: Cheese 2%, Cream 3% vs ~7% on the rest).

## 10. Game 5 (Nov 30): Team A won with few POs and high prices

| Team | Profit | Valuation | POs (units each) | V08 units | Empty shelves | Trucks (<100 units) |
|---|---|---|---|---|---|---|
| **A (us)** | **€91,954** | **€1.47M** | **6 (1,839)** | **0%** | **18%** | **38 (5)** |
| B | €45,388 | €726k | 8 (1,214) | 0% | 23% | 47 (19) |
| F | €26,754 | €428k | 17 (747) | 96% | 24% | 37 (4) |

C, D and E only sold their starting stock (from Financial Statements R1-R5 and the game export).

- **What worked:** 6 full POs, all V04, stock between ~1,500 and ~3,900. Team F's V08 buying cost about €18k net (+€24k in unit prices, less the lower PO fees).
- **Price response held:** −0.177 per € in game 5 (−0.169 over all five games, 16% of units per €1).
- **Prices:** A sat above target on Cheese (+€5.60 on average), Cream (+€4.40), Yoghurt (+€2.60), Butter (+€2.40) and
  Milk (+€1.30), and below it on Ice Cream. Estimated cost: ~€17k of profit, Cheese and Yoghurt most.
- **Regions:** 133 region-days empty while 03 had the product. Targets were round and close to flat (Cream 50/50/50,
  Butter 100/100/50); Yoghurt West was refilled to ~200-340 while selling ~6 a day; Ice Cream North and Cheese West
  (their main regions) ran empty 25 and 23 days. Two 8-day stretches had no truck (days 2→10, 25→33).
- **Simulation on A's own demand:** best ≈ €105k (margin €6, PO every 6 days), vs €92k actual. At ~360 units a day a
  6-day cycle beat 4 days; at ~515 a day (games 1-4) 4 days won. Both are ≈ 2,000 units per PO, now the app's rule.
- **Valuation swings:** valuation = profit ÷ days played × 10 × 8 ÷ (7% + 3%) = average profit per day × 800. On days
  5, 10, 15 … the game books 5 days of carbon tax, the €350 main-warehouse order fees and overhead at once (day 15:
  €4,195), so valuation fell €188k that day and climbed back.

## 11. New market from Dec 1

Tested on all five games, all teams, with North and West swapped to imitate a new market: hedging the practice split
and halving its weight cut forecast error 1-2% when the market differs and cost 1-2% when it doesn't. The model relearns
within a few days either way; the real gain is on day 1, where even thirds avoid shipping most stock to the wrong
region.

## 12. Dec 1 World Practice (we were Team E)

- **Result:** 2nd after R1, 4th after R2, 9th after R3, 4th after R4. Our R4 profit (€15,928) was the best of 11 teams,
  but the Flash Flood in North on day 21 scrapped €39,820 of stock. Without it, our R4 valuation would have been
  about €1.07M against the leader's €774k.
- **Flood:** North held 954 units (15 days of its own sales). 350 Yoghurt and 100 Cheese had not sold in North for
  10 days. Every active team lost money in R3, so the flood hit every team's North warehouse.
- **Transfers:** 34 trucks of ~305 units (fine). 131 region-days empty while 03 had stock; 34% of units went out as
  main-warehouse orders (30 × €350 + 300 kg).
- **Prices:** Cheese opened at €106.41 (about €15 over list); in R1-R2 we sold 166-235 units a day. In R4, near or
  below target, 444 a day and the most profit of any team. Price response for us: −0.23 per € (about −20% units/€1).
- **Credit rating:** in the R1, R2 and R4 statements the 5 teams with the lowest CO2e per unit sold were AAA+, the
  next 3 AA+, the last 3 AA (the R3 statement shows all AAA+). We were AA in R1 at 5.49 kg/unit.
- **Simulation (400 games on our demand, €6 margin, flood odds 1 in 8 per break):** co-pilot rhythm €109.5k; lean
  in the last 3 days of each round €106.0k; Dec 1 style (PO every 7 days, regions 8-10 days) €94.4k. Leaning out
  before breaks saves ~€2.8k of flood losses on average but loses ~€6k of sales.

## 13. Dec 1 evening friendly with disruptions (we were Team A, won)

- **Result:** 1st with €880,895 (D €700,646, F €486,711; B lost money; C and E never played). We sold the fewest
  units of the top three (9,452 vs D 14,374 and F 17,885) and had the smallest gross margin in euros (€77.2k vs
  €79.2k and €81.2k). We won on cost: €18.0k of carbon tax against D €31.2k and F €41.9k (ERPsim Lab, 2026j).
- **Day 35 drop (R4 day 5):** the 5-day carbon bill was €8,879 (the one before: €760); profit that day −€8,639,
  valuation €1.04M → €810k. €8,125 of it was one PO: ordered from V08 on day 30, delivered day 31 just after the
  roll hit V08 (Milk and Yoghurt 10.8 kg a unit, the rest 5.8, 900 kg for the delivery). Split at €0.45/kg: €4,160
  Supplier hit, €3,103 Cold Spell on Milk and Yoghurt, €862 normal. The same PO from V04 would have cost €6,575 less
  (V08 was already ~€2,400 dearer before the hit).
- **After the hit:** no truck from day 28 to day 34 (Milk ran out in all three regions on days 34-35), then Milk at
  €35.50 and Yoghurt at €38.50: no Milk sold on days 39-40 with stock in every region. The carbon was already
  paid when the stock arrived; the higher prices only cut sales. R4: 771 units (R3 2,054; R5 3,075).
- **Trucks:** 9 truck days in 50 (D and F 13). 109 region-days empty while 03 had stock; at our own in-stock rates
  that's roughly 2,970 units and ~€22k of gross margin (an estimate).
- **Prices in euros, not percent:** our percent markups gave Butter €13.21, Cheese €11.52 and Cream €11.15 of margin
  a unit against ~€6.90 on Milk and Yoghurt. Butter: no sales on days 24-45 with 300+ units in the regions; 590
  units for the game vs D 1,287 and F 2,435. Across the four active teams (2,410 stocked region-days), each €1 above
  list cost 16-22% of units on every product (−0.21 per € pooled), while 1% cost ~7% on Milk and ~16% on Cream: customers
  react to euros. Same result in the World Practice (−0.21 per €).
- **What each disruption added to our carbon tax:** Carbon Decree €6,271 (net of the energy it saves), Cold Spell
  €2,381, Supplier hit €2,311, Hub Gridlock €770: €11,733 of our €18,046. D, buying mostly Milk on V04, paid €9,072
  for the Cold Spell; F, on V08 all game, €9,076 for the Supplier hit.
- **Round 5 went well:** back to €30 Milk / €32 Yoghurt, the round's PO from V04, stock run down: our best round
  (+€15,044, the best of all teams).

| What changed (measured, Dec 1 evening) | Normal | With the disruption |
|---|---|---|
| Hub Gridlock: truck / main-warehouse order / delivery | 50 / 300 / V04 100, V08 400 kg | 150 / 600 / +100 kg |
| Cold Spell (Milk, Yoghurt): each unit bought | V04 1.2 · V08 0.8 kg | +5 kg; energy 100 → 75 kg/day |
| Carbon Decree | €0.10, +€0.05 a round | +€0.20/kg; energy −50 kg/day |
| Supplier hit (V08): each unit / each delivery | 0.8 kg / 400 kg | +5 kg / +400 kg (deck: +2.5 / +200) |

## 14. Dec 2 friendly (we were Team C on our own, following the co-pilot; won)

- **Result:** 1st with €1,598,837 and €99,927 profit; Team A (our teammates) €677,060, D €267,996, F €212,114,
  B €119,164; E never played. 1st after every round (ERPsim Lab, 2026l, 2026m).
- **Volume and margin together this time:** 19,717 units (most of any team; F 18,374, A 13,880) at €7.45 gross
  margin a unit (A €6.60, F €3.99). Profit per unit sold after everything: €5.07 (A €3.05, F €0.72).
- **Same € margin vs percent, side by side:** our gross margin a unit was €6.75-7.71 on every product. Team A's
  ranged from €5.40 (Yoghurt) to €11.38 (Cheese). Cheese: A 1,006 units at €11.38 = €11.4k; us 2,391 at €7.21 =
  €17.2k. Cream: A €4.4k, us €8.2k. Milk: A €27.1k, us €49.1k.
- **Flash Flood, day 21, West, every active team:** we lost €29,573 (D €53,710, B €39,318, A €33,956, F €32,919).
  Round 3 profit −€9,561; without the flood about +€20,000. €1 of loss = €16 of final valuation, so the flood cost
  us ~€473k of valuation. Final valuation depends only on total profit, so a flood of the same size costs the same
  in any round. What changes is how much stock sits where it hits. Our main warehouse held 4,057 units (€176k) on
  day 11, because the day-8 PO landed on day 10; a flood there at that break would have been ~6 times worse. Both
  floods so far hit a region on day 21.
- **Supplier hit at V04 (round 5):** +2.5 kg a unit (1.2 → 3.7) and +200 kg a delivery, half the size seen at V08 on
  Dec 1. At €0.30/kg V04 stayed cheaper than V08 on every product (V08 wins on Milk only above ~€0.40). The day-44
  PO moved Milk and Yoghurt (1,554 units) to V08: ~€600 of unit cost plus a second PO (€600 + 500 kg with the Gridlock) ≈ €1,350 extra.
- **Other disruptions:** Hub Gridlock from day 21 (€765 of extra tax), no Carbon Decree (tax €0.10 → €0.30, +€0.05 a
  round), Data Breach.
- **Live-mode bug:** during the breach the app read day 30 twice and showed 5,922 units of stock (really 2,961), so it
  said to skip the day-30 PO. With the right stock it would have said ~2,000 units. The PO went in on day 32 at 1,322
  units; round 4 then had 63 region-days with a product sold out, the most after the start-up round (rough cost
  ~€5k, an estimate). Fixed in release 8.
- **Storage:** 2 days started over 4,000 (day 11: 4,653; day 12: 4,270): €300 + 1,000 kg. Team A: 7 days, €1,200.
- **Still to fix:** 60 region-days empty while the main warehouse had the product (A: 117), and 7 trucks under 100
  units.

| Measured, Dec 2 | Normal | With the disruption |
|---|---|---|
| Supplier hit (V04): each unit / each delivery | 1.2 kg / 100 kg | +2.5 kg / +200 kg (Dec 1 at V08: +5 / +400) |
| Hub Gridlock: truck / delivery | 50 kg / +0 | 150 kg / +100 kg |
| Flash Flood | — | one region emptied on day 21 (scrap posting, GL 400001) |

## Carbon factors (all games, from `Carbon_Emissions`)

| Activity | kg CO2e |
|---|---|
| PO trip | V04 100 · V08 400 |
| Each unit bought | V04 1.2 · V08 0.8 |
| Truck to one region | 50 |
| Sales order from a region | 75 per order |
| Sales order from 03 | 300 per order, plus €350 |
| Overhead | 200 per day, fixed |
| Overstock | 500 per started 1,000 units per day, plus €300 |

An order covers about 1.7 products. Store order lines average Milk 62, Yoghurt 55, Ice Cream 34, Butter 27, Cream 22 and Cheese 19 units. Lead times seen: V04 took 1 day 57% of the time and 2 days otherwise.

## Using it in a game (demand planner)

1. **Day 1:** the start screen shows the Day 1 plan (also a tab). Answer the two questions, then follow the checklist:
   - Carbon price, then vendor V04 for every product (before MRP).
   - VK32 to the targets.
   - MD61 numbers from the plan → MD01 → ME59N (V04 on every line), then press *I placed this PO*.
   - ZMB1B Pull for all 18 cells, then *I typed these targets*.
   - Direct sales ON, Min Qty ~100.
2. **Every day:** read the three cards at the top (Prices, Buying, Trucks). Green or grey means leave it; red or orange means type exactly what the card says. The timer counts your changes; never change the same thing twice in a game day.
3. **At each round break:**
   - Open the Mistakes tab and fix the worst item.
   - Check the tax and the disruptor.
   - Look at the Demand plan tab's rhythm table.
4. **After each game:** Game review tab → *Several games, our team*.

## Limits

- Day 1 runs on the four practice games' demand (one client). Dec 1 / Dec 4 may differ: from day 3 the app learns from
  our sales, from day 5 from the Market table.
- Few teams per game, and newcomers distort the market. The Cup has 20+ teams; the price slope may differ, so check the Price tests tab.
- Prices on no-sale days are estimated, and the lost-sales figures in the Mistakes tab are estimates.
- The simulation assumes the plan is followed every day; solo execution is noisier.
- The Excel twin plans stock at the target prices and uses a simpler demand blend than the app. Totals agree within about 5% (game 4, day 23: 543 vs 566 units a day); per-product numbers can differ more.

## Sources

- ERPsim Lab. (2026a). *LO_Practive_Nov_25_2026* [Data set: ERPsim Logistics game export, rehearsal 1]. HEC Montréal.
- ERPsim Lab. (2026b). *West_Nov_25_8_PM* [Data set: ERPsim Logistics game export, rehearsal 2]. HEC Montréal.
- ERPsim Lab. (2026c). *West_Prep_Nov27_2026_at_10-30* [Data set: ERPsim Logistics game export, game 3]. HEC Montréal.
- ERPsim Lab. (2026d). *West_Cup_Prep_Nov_27_at_8_PM* [Data set: ERPsim Logistics game export, game 4]. HEC Montréal.
- ERPsim Lab. (2026f). *West_Cup_Prep_Nov_30_at_8_PM_2026* [Data set: ERPsim Logistics game export, game 5]. HEC Montréal.
- ERPsim Lab. (2026g). *Financial statements, rounds 1–5, game 5* [Screenshots]. HEC Montréal.
- ERPsim Lab. (2026h). *Odata_Dec_1_World_Practice* [Data set: ERPsim Logistics game export, Team E]. HEC Montréal.
- ERPsim Lab. (2026i). *Financial statements, rounds 1–4, Dec 1 World Practice* [Screenshots]. HEC Montréal.
- ERPsim Lab. (2026e). *Financial statements, rounds 1–5, games 3 and 4* [Screenshots]. HEC Montréal.
- ERPsim Lab. (2026j). *Dec_1_Evening_Friendly_Disruptions_Present* [Data set: ERPsim Logistics game export, all teams]. HEC Montréal.
- ERPsim Lab. (2026k). *Financial statements, rounds 1–5, Dec 1 evening friendly* [Screenshots]. HEC Montréal.
- Léger, P.-M., Lyle, D., Robert, J., Pellerin, R., Babin, G., & Wagner, B. (2026). *ERPsim Logistics game: Participant's guide 2026–2027* (pp. 7–10, 14–27, 49). ERPsim Lab, HEC Montréal.
- ERPsim Lab. (2023). *Logistics Sustainability Preset 3 job aid*. HEC Montréal.
- ERPsim Lab. (2026l). *Friendly_Game_Dec_2_AI_assist_team_C* [Data set: ERPsim Logistics game export, all teams]. HEC Montréal.
- ERPsim Lab. (2026m). *Financial statements, rounds 1–5, Dec 2 friendly* [Screenshots]. HEC Montréal.
