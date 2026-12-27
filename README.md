![ERPsim Co-pilot](assets/banner.png)

# ERPsim Co-pilot

**A live advisor for the SAP ERPsim business game.** It reads the game's data feed and tells the team what to price, buy,
make and ship next, in plain words, with the reason and the exact numbers to type into SAP.

### ▶ [Play a simulated game in your browser](https://markfourman.github.io/ERPSIM_Copilot/)

No install needed. Move through the game day by day and see what the co-pilot says.

> [!IMPORTANT]
> **Built for version 3 of these two ERPsim games: Manufacturing Extended and Logistics Sustainability.** Using another version or
> another game? You'll need to adjust it first. See [ADAPT.md](ADAPT.md).

| Logistics Sustainability | Manufacturing Extended (muesli) |
|---|---|
| ![Logistics edition](assets/logistics-dark.webp) | ![Manufacturing edition](assets/manufacturing-dark.webp) |
| Prices, purchase orders, truck targets, carbon tax, and disruptions found in the data | Prices, demand forecasts, production batches, recipes, materials, capacity and loans |
| **[Download](https://markfourman.github.io/ERPSIM_Copilot/downloads/erpsim-copilot-logistics.zip)** · [open the folder](logistics) · release 9 | **[Download](https://markfourman.github.io/ERPSIM_Copilot/downloads/erpsim-copilot-manufacturing.zip)** · [open the folder](manufacturing) · release 3 |

*Screenshots use made-up sample games.*

## Why I built it

ERPsim is a business game played in a real SAP S/4HANA system. A game day lasts about a minute, and in that time a team has
to read several reports and decide on prices, orders and stock. I wanted the reports turned into one short list of what to do.

**Results**

- **2nd place, ERPsim Year-End Cup West 2026** (December 4, 2026), Seneca Polytechnic. Our team used this co-pilot in the competition.
- **December 2, 2026 friendly, six teams:** the team following the co-pilot finished first, with a valuation of €1.60 million
  against €0.68 million for second place.

## How it works

```mermaid
flowchart LR
  A[SAP ERPsim<br>data feed] --> B[Co-pilot reads<br>each new day]
  B --> C[Works out stock,<br>demand, cost, carbon]
  C --> D[Written rules<br>decide the numbers]
  D --> E[Today's list and<br>copy boxes]
  D --> F[AI chat explains<br>the numbers]
  E --> G[People type it<br>into SAP]
```

- **It advises only.** It never logs in to SAP or changes anything.
- **Rules decide, AI explains.** Prices and quantities come from written rules, so the same data always gives the same advice.
  Google Gemini (free tier) writes the daily brief and answers questions.
- **It is tested.** 131 automatic tests. The ones that replay our private games are skipped here, because that data isn't published.

## What it covers

| Decision | SAP screen |
|---|---|
| Set prices | `VK32` |
| Forecast demand, plan materials, order | `MD61` · `MD01` · `ME59N` |
| Move stock to regions | `ZMB1B` |
| Start production | `CO41` |
| Change recipes | `ZCS02` |

**Built with:** Python, pandas, Streamlit, OData, Google Gemini, Excel (Power Query).

## Playing ERPsim? Take one and make it yours

> [!WARNING]
> **These come as they are. I won't be updating them or giving support.** Download one, upload it to your own Claude, and have
> Claude adjust it for your game and settings.

1. **Download** the co-pilot closest to your game (links above).
2. **Upload the zip to your Claude** with your job aid, and paste the ready-made prompt from [START-HERE.md](START-HERE.md).
3. **Get Python 3.12.** Required: the app runs on it.
4. **Get a free Gemini API key.** Required for the AI chat and daily brief.
5. **Start it** with the sample game, then try a practice game before a real one.

**[START-HERE.md](START-HERE.md) has every step**, with links. [ADAPT.md](ADAPT.md) lists what to change and where.
Ours was tuned with our own strategy notes and practice games, which aren't included.

## What's not here

Our passwords, team strategy notes and real game data are private. The sample games are made up.

## Credit

By **Mark Fourmanovskis**, Supply Chain Management, Seneca Polytechnic · [LinkedIn](https://www.linkedin.com/in/mark-fourmanovskis/) · [more of my apps](https://markfourman.github.io/crossdock-arcade/apps/)

I'm not a programmer. I brought the supply chain rules, the testing and the game experience, and built this with Anthropic's
Claude and Google's Gemini.

MIT licence. Not affiliated with SAP, ERPsim or HEC Montréal. Check with your instructor before using an advisory tool in a competition.

*The first version (November 2026) [is still here](https://github.com/markfourman/ERPSIM_Copilot/tree/30c2a1b6d6fd6db86a5fd9e1f23b712daca06249).*
