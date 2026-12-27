# Start here

> **These co-pilots come as they are.** I won't be updating them or giving support. They're a head start: download one, give it
> to your own Claude, and have Claude adjust it for the game you're playing.

You need a Windows or Mac laptop, about an hour, and your instructor's OK to use an advisory tool.

## 1. Download the co-pilot closest to your game

- [Logistics Sustainability](https://markfourman.github.io/ERPSIM_Copilot/downloads/erpsim-copilot-logistics.zip)
- [Manufacturing Extended](https://markfourman.github.io/ERPSIM_Copilot/downloads/erpsim-copilot-manufacturing.zip)

Both were built for **version 3** of those games.

## 2. Have your Claude adjust it

Start a new chat in [Claude](https://claude.ai). Attach the zip you downloaded and your job aid or game guide, then paste this:

```
I'm playing ERPsim and want to use the attached co-pilot. It was built for version 3 of ERPsim Manufacturing Extended or Logistics Sustainability, and my game may be different. Read START-HERE.md, ADAPT.md and README.md in the zip first.

My game and version:
Rounds and days per round:
My team letter:

1. Ask me for anything you still need.
2. Compare the co-pilot with my job aid: products, costs, capacity, storage, lead times, rounds and rules. List every difference.
3. Change the co-pilot to match my game. If a number isn't in my job aid, ask me. Don't guess.
4. Run the tests and try it with the sample game.
5. Give me back the full folder as a zip, with a short list of what you changed and what I should check by hand.

I'm not a programmer, so explain each step in plain words.
```

Fill in the three lines about your game. **Never paste your SAP password or Gemini key into a chat.** Unzip the version Claude
gives you to a normal folder, not OneDrive or Google Drive.

## 3. Get Python (required)

The app runs on Python, which is free.

1. Open the [Python 3.12.10 page](https://www.python.org/downloads/release/python-31210/) and scroll down to **Files**.
2. Download **Windows installer (64-bit)**. On a Mac, choose the **macOS installer**.
3. On Windows, tick **Add python.exe to PATH** on the first screen, then click **Install Now**.

Use 3.12, even if a newer version is offered. Some add-ons may not work with newer ones.

## 4. Get a Gemini API key (required for the AI chat and daily brief)

It's free and only needs a Google account.

1. Open [Google AI Studio](https://aistudio.google.com/app/apikey) and sign in.
2. Click **Create API key** and copy it.
3. In the co-pilot folder, double-click `edit_settings.cmd`. Paste the key right after `GEMINI_API_KEY=`, with no spaces, and save.

Treat the key like a password. On the free plan, Google may use what you send to improve its products.

## 5. Start it

1. Double-click `start_copilot.cmd`. The first start takes about five minutes, then the app opens in your browser. Leave the black window open.
2. Double-click `test_ai_key.cmd` to check your Gemini key.
3. Choose **Saved game** and pick the file in `sample_data/` to learn the screens.

On a Mac, the `.cmd` files don't work. Ask Claude for the Mac steps, or see the README in the folder.

## 6. Connect to your game

Your instructor gives you the OData address, user name and password. Add them with `edit_settings.cmd`, start the app and choose
**Live OData feed**. Do this in a **practice game** first, and check a price and an order by hand before you trust it.

## Stuck?

Give your Claude a screenshot of the problem and the file `docs/TROUBLESHOOTING.md`. Hide any passwords first.
