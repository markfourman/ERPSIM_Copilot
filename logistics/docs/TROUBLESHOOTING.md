# Troubleshooting

If your problem isn't here, copy the **last 10 lines of red text** from the terminal or the app: errors usually name
exactly what is missing.

## Installing

### `Failed building wheel for pyyaml` / `Microsoft Visual C++ 14.0 or greater is required`
**Why:** your Python is newer than the add-ons. **Fix:** install **Python 3.12** next to it, then rebuild:
```
rmdir /s /q .venv
py -3.12 -m venv .venv
.venv\Scripts\activate
python --version          (should say 3.12.x)
pip install -r requirements.txt
```

### `'python' is not recognized as an internal or external command`
Python isn't on PATH. Run the installer again → **Modify** → tick **Add Python to environment variables**
(or use `py -3.12` instead of `python`).

### `running scripts is disabled on this system`
PowerShell blocks the activate script. Use **Command Prompt**: click the folder's address bar, type `cmd`, Enter.

### Slow install, files "in use", random errors
The folder is inside Google Drive / OneDrive / Dropbox. Move it to a local folder (e.g. `C:\erpsim-logistics`),
delete `.venv`, redo setup steps 4-5.

### `No module named ...`
The line doesn't start with `(.venv)`. Run `.venv\Scripts\activate`, then `pip install -r requirements.txt`.

## Connecting to the game

### Login errors (401 / 403) or "can't reach the game server"
Check the **URL** (the client number changes for every game), your **SAP user** and **password**. Open the URL in a
browser: if the browser can't, neither can the app. The live bar turns red when Wi-Fi drops; it keeps the last data and
retries by itself.

### Data check shows a field as MISSING
The feed calls that column something else. Open the table in the Data check tab, find the real name, and add it to
`config.yaml`:
```
columns:
  Sales: {qty: ORDER_QUANTITY}
```
Restart the app. Older servers call `Carbon_Emissions` **Carbon_Operations**: the app already knows both names.

### Everything is zero, or "no rows for team C"
The team letter must match the material codes (`CC-T01` for team C in the Logistics game). Sidebar → Team letter.

### Numbers look stale
The live bar says how old the data is. The game only creates new data once per game day, so nothing can be fresher.
Click **Reload everything** in the sidebar to download the whole game again.

### No sound on urgent alerts
Click anywhere on the page once (browsers block sound until you do), check **Sound on urgent alerts** in the sidebar,
and unmute the laptop. Pop-ups appear either way.

## Excel workbooks

### "Connection could not be refreshed" / login loop
Data → Get Data → **Data Source Settings** → select the URL → **Edit Permissions** → Credentials: **Basic** → re-enter
user and password.

### A Map row says MISSING
Type the real column header (row 1 of that grey sheet) in the blue **Override** cell on the Map sheet. If
`SIM_ELAPSED_STEPS` is missing, add a Power Query custom column `([SIM_ROUND]-1)*10+[SIM_STEP]` with that name.

### The demo banner won't go away
The banner shows while a grey sheet still has the demo `DATA_SOURCE` column. Clear every grey sheet before loading.

### Refresh is slow
Load fewer tables (Market and Carbon_Emissions are optional in the team dashboard), or refresh every 2 days.

### The Data Breach workbook shows only one team
Normal until the breach. If the breach is on: check the team letter on Settings, and that each grey sheet was reloaded.
Valuation or carbon blank for a team: set its company key on the Teams sheet (column C).

## The Ask tab (AI)

### "To chat, add your free key to .env…"
Open `.env` (`notepad .env`), check the line `GEMINI_API_KEY=your-key` has no spaces or quotes, save, restart the app.

### "The free AI limit for this minute is used up"
The free tier allows only a few requests per minute and each question uses 2-4. Wait a minute; during a game use the
tabs and save questions for breaks.

### Which Gemini model? Does "Gemini 4" work?
The default is `gemini-3.5-flash-lite` (free tier). **Gemini 4 (`gemini-4-argon`) is paid-tier only**: on a free key it
fails with a quota of 0. If a model is missing or not free, the app tries `gemini-3.8-flash`, `gemini-3.1-flash-lite`
and `gemini-flash-latest` by itself and says which one answered. To check in 10 seconds:
```
python -m copilot.cli --test-ai
```
It prints the key type, the models your key can see, and the first model that answers. Put that name in `.env` as
`COPILOT_MODEL=` if it differs from the default.

### My new key starts with `AQ.` instead of `AIza`
Normal. Since 2026 AI Studio makes "auth keys" (AQ.…) by default and older AIza keys are being retired. The app's
Google library accepts them. A key doesn't say which model it's for: one key works with every model your tier allows.

### 401 / UNAUTHENTICATED / ACCESS_TOKEN_TYPE_UNSUPPORTED
Google rejected the key. Check `.env` has the **whole** key after `GEMINI_API_KEY=` (no quotes, no spaces), save,
restart. If it still fails, create a new key in AI Studio (some fresh AQ. keys have been rejected for a while; a key
in another project often works) and run `--test-ai` again. If you ever paste a key into a chat or screenshot, delete
that key in AI Studio and make a new one.

### The answer ignores my memory files
Refresh the browser page after editing. Only `.md` / `.txt` files in `memory\private\` are read, up to about 40,000
characters in total.

## Advice looks wrong

- **Day 1-2:** there's almost no sales history yet, so demand uses a starting guess. It settles after 3 in-stock days.
- **"Price below floor":** the floor includes carbon tax on every kg (product, PO, truck, order). Check the tax per
  round in the sidebar matches ZME12.
- **Transfers look too big or too small:** check "Truck to regions every (days)" and "Safety days" in the sidebar match
  what the team actually does in ZMB1B.
- **A disruption isn't reflected:** add it in the sidebar with the round it starts affecting (rolled at the end of
  round 1 → affects round 2).
- **Replay prices:** a saved game only has the end-of-game price list, so replay uses the prices you actually sold at.
