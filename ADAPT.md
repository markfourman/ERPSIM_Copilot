# Use it for your game, or build on it

For Seneca students, or anyone else who wants a starting point. **These come as they are: I won't be updating them or giving support.**
New here? Do [START-HERE.md](START-HERE.md) first. This page tells you (or your Claude) what to change.

## Which game it fits

Both co-pilots were built for **version 3** of these ERPsim games:

| Co-pilot | Game | Length it expects |
|---|---|---|
| `manufacturing/` | Manufacturing Extended (muesli) | 4 rounds of 20 days |
| `logistics/` | Logistics Sustainability (dairy, with carbon tax and disruptions) | 5 rounds of 10 days |

**Another version, or another ERPsim game (such as Retail or Distribution), needs changes first.** Table names, products, costs
and rules can differ, and the advice will be wrong until they match. Don't trust it in a competition until you have checked it
in a practice game.

## Before your first game

1. Ask your instructor if an advisory tool is allowed.
2. Open the app and pick the sample game, so you know the screens.
3. Connect to a practice game. Open the **Data check** tab and look for anything missing.
4. Compare these with your job aid: rounds, days per round, products, costs, capacity, storage and lead times.
5. For the first few days, work out one price and one order by hand and compare.

## What to change, and where

| If this is different | Change it here |
|---|---|
| Team letter, targets, limits, carbon tax | `config.yaml` (copy it from `config.example.yaml`) |
| Rounds and days per round | `config.yaml`, under `rules:` |
| Your products and recipes (Manufacturing) | `config.yaml`, under `products:` |
| A column has a new name (Logistics) | `config.yaml`, under `columns:` |
| Products, suppliers, regions, built-in costs | `copilot/config.py` |
| The feed's table names | Logistics: `copilot/schema.py`. Manufacturing: `copilot/odata.py` |
| How prices, orders or production are decided | `copilot/engine.py` |
| Disruptions (Logistics) | `copilot/disruptions.py` and `copilot/detect.py` |

After a change, run `pytest -q` in that folder. Tests that need saved games are skipped.

**Not a programmer?** Neither am I. Give the folder and your job aid to an AI assistant, tell it which game and version you
play, and ask it to work through this page. Then test every number yourself.

## Make it your own

Our team's notes and past games aren't included. Add yours in `memory/private/` and `history/`. They stay on your computer.
Your own practice data is what makes the advice better.

The licence is MIT: copy it, change it and share it. Please keep the credit line.
