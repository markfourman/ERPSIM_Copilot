"""ERPsim Co-pilot, Logistics Sustainability edition (Team C).  Run:  streamlit run app.py"""
from __future__ import annotations

import csv
import html
import io
import json
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from copilot import dayone, engine, ledger, planner, review, ui
from copilot.config import PRODUCT_KEYS, PRODUCTS, REGIONS, ROOT, load_settings
from copilot.disruptions import CATALOG, COLD_SPELL_PAIRS, FLOOD_EVENTS, GLITCH_REPORTS, describe
from copilot.live import LiveFeed, ReplayServer, alert_sound
from copilot.memory import load_history, load_notes
from copilot.model import GameState
from copilot.odata import ExcelSource, ODataSource, cut_to_day
from copilot.report import status_report

st.set_page_config(page_title="ERPsim Co-pilot · Logistics · Team C", layout="wide")
S = load_settings()
ss = st.session_state
LIVE, PRACTICE, PICK = "Live OData feed", "Practice live (saved game)", "Saved game (pick a day)"
UPLOAD = "Upload a file…"
SAMPLES = ROOT / "sample_data"
ASSETS = ROOT / "assets"
NAMES = {p["key"]: p["name"] for p in PRODUCTS}

# ---------------------------------------------------------------- light / dark (remembered in history/ui_prefs.json)
if "dark" not in ss:
    ss.dark = bool(ledger.load_ui(S.history_dir).get("dark", False))
_want = "dark" if ss.dark else "light"
THEMES = {"light": {"base": "light", "primaryColor": "#2E6B5B", "backgroundColor": "#FFFFFF",
                    "secondaryBackgroundColor": "#EEF3F1", "textColor": "#1C2B33"},
          "dark": {"base": "dark", "primaryColor": "#4FB393", "backgroundColor": "#0F1418",
                   "secondaryBackgroundColor": "#1E262D", "textColor": "#E7ECF0"}}
try:
    if st._config.get_option("theme.base") != _want:          # the browser picks the theme up on the next run
        for k_, v_ in THEMES[_want].items():
            st._config.set_option(f"theme.{k_}", v_)
        st.rerun()
except Exception:  # noqa: BLE001 - older Streamlit: the page CSS below still follows the toggle
    pass
P = ui.palette(ss.dark)
st.markdown(ui.css(P), unsafe_allow_html=True)
st.markdown(ui.extra_css(P), unsafe_allow_html=True)


def _toggle_theme():
    ss.dark = bool(ss.get("dark_toggle"))
    prefs = ledger.load_ui(S.history_dir)
    prefs["dark"] = ss.dark
    try:
        ledger.save_ui(S.history_dir, prefs)
    except OSError:
        pass


@st.cache_data(show_spinner=False)
def file_frames(data: bytes) -> dict:
    return ExcelSource(io.BytesIO(data)).load()


def workbook_choices() -> list[Path]:
    found = []
    for folder in (S.history_dir, SAMPLES):
        if folder.exists():
            found += sorted(folder.glob("*.xlsx"))
    return found


def choose_workbook(key: str, default_hint: str = "game4"):
    games = workbook_choices()
    labels = [f"{g.parent.name}/{g.name}" for g in games]
    default = next((i for i, l in enumerate(labels) if default_hint in l),
                   next((i for i, l in enumerate(labels) if "demo_game_team" in l), 0))
    choice = st.selectbox("Game file", labels + [UPLOAD], index=default if labels else 0, key=f"{key}_pick")
    if choice == UPLOAD:
        up = st.file_uploader("Workbook with one sheet per OData table", type=["xlsx"], key=f"{key}_upload")
        return (up.name, up.getvalue()) if up else (None, None)
    path = games[labels.index(choice)]
    return path.name, path.read_bytes()


def save_game(frames: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        for table, df in frames.items():
            if df is not None and not df.empty:
                df.to_excel(xl, sheet_name=table[:31], index=False)
    return path


def ago(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


def size(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1000))} KB"


def live_bar(feed: LiveFeed, every: float, err: str) -> str:
    now = time.time()
    parts = [f"<b>{'PRACTICE' if feed.replay else 'LIVE'}</b>", f"day {feed.day}"]
    if feed.day_seen_at:
        parts.append(f"new data {ago(now - feed.day_seen_at)} ago")
    parts.append(f"checking every {every:.0f} s")
    s = feed.stats
    if s["kind"] == "new day":
        parts.append(f"last update {s['requests']} small requests, {size(s['bytes'])}")
    elif s["kind"]:
        parts.append(f"whole game downloaded: {s['requests']} requests, {size(s['bytes'])}")
    stale = bool(err) or (feed.last_ok is not None and now - feed.last_ok > max(20.0, 3 * every))
    text = " · ".join(parts)
    if err:
        text += (f"<br><span style='color:#D92D20'>Can't reach the game server ({html.escape(err[:140])}). "
                 "Showing the last data and retrying.</span>")
    return f"<div class='livebar'><span class='dot' style='background:{'#D92D20' if stale else '#12B76A'}'></span>{text}</div>"


def copy_boxes(title: str, boxes: list[tuple[str, list]], note: str = ""):
    """Columns of numbers to paste into SAP. Each box has a copy icon (top right, on hover)."""
    st.markdown(f"**{title}**")
    cols = st.columns(len(boxes))
    for col, (label, values) in zip(cols, boxes):
        col.caption(label)
        col.code("\n".join(str(v) for v in values), language=None)
    st.caption((note + " " if note else "") + "Rows are in product order: Milk, Cream, Yoghurt, Cheese, Butter, "
               "Ice Cream. Check the SAP screen uses the same order.")


def table(rows, styler=None, **kw):
    df = pd.DataFrame(rows)
    st.dataframe(styler(df) if styler else df, hide_index=True, width="stretch", **kw)
    return df


eur = lambda x: "—" if x is None else (f"€{x / 1e6:,.2f}M" if abs(x) >= 1e6 else f"€{x:,.0f}")


# ---------------------------------------------------------------- sidebar: data source
with st.sidebar:
    st.subheader("Game data")
    modes = [LIVE, PRACTICE, PICK]
    mode = st.radio("Source", modes, index=0 if S.odata_url else 2, label_visibility="collapsed",
                    help="Practice live plays a saved game day by day as if it were live. history/ holds the four "
                         "practice games (Nov 25 and 27); sample_data/ a SIMULATED demo.")
    sound = ai_brief = False
    name = None
    if mode == LIVE:
        url = st.text_input("OData URL", S.odata_url, placeholder="https://erpsiminabox.hec.ca:8001/odata/601")
        user = st.text_input("ERPsim user", S.odata_user, placeholder="C_1")
        pwd = st.text_input("Password", S.odata_password, type="password")
        every = st.slider("Check for a new game day every (seconds)", 3, 30, 5)
        day_secs = st.number_input("Seconds per game day (until measured)", 10, 600, int(ss.get("day_secs", 60)), 5,
                                   help="The timer measures the real pace from the feed after two new days.")
        ss.day_secs = day_secs
        ready, feed_key = bool(url and user and pwd), (LIVE, url, user, pwd)
        name = url
    elif mode == PRACTICE:
        name, data = choose_workbook("practice")
        start = st.number_input("Start on day", 1, S.rules.rounds * S.rules.days_per_round - 1, 2)
        pace = st.slider("Seconds per game day", 5, 120, 30,
                         help="Use 20-30 seconds to rehearse the daily routine; set the real pace from the timer.")
        if st.button("Restart"):
            ss.restarts = ss.get("restarts", 0) + 1
        every = 2.0 if pace >= 10 else 1.0
        ready, feed_key = data is not None, (PRACTICE, name, start, pace, ss.get("restarts", 0))
    else:
        name, data = choose_workbook("pick")
        day_pick = st.slider("Replay day", 1, S.rules.rounds * S.rules.days_per_round, 25)
        ready = data is not None
    if mode != PICK:
        sound = st.toggle("Sound on urgent alerts", True, help="Click anywhere on the page once so the browser allows sound.")
        ai_brief = st.toggle("AI brief each new day", S.has_chat_key(), disabled=not S.has_chat_key(),
                             help=("One AI call per game day (fits the free tier)." if S.has_chat_key()
                                   else f"Add {S.chat_key_name()} to .env to turn this on."))
    if st.button("Reload everything", help="Download the whole game again."):
        if mode == PICK:
            st.cache_data.clear()
        elif "feed" in ss:
            ss.feed.reset()
    st.divider()
    st.subheader("Our team and this round")
    _prefs = ledger.load_ui(S.history_dir)
    _team0 = (_prefs.get("team") or S.rules.team or "C").upper()[:1]
    _fixed = not _prefs.get("team") and _team0 == "E"     # the Manufacturing letter left in .env / config.yaml
    if _fixed:
        _team0 = "C"
    S.rules.team = st.text_input("Team letter", _team0, max_chars=1,
                                 help="Logistics game: Team C (material codes CC-T01…). Manufacturing was Team E. The app "
                                      "remembers what you type here.").upper() or "C"
    if _fixed:
        st.caption("Your .env or config.yaml says team E (your Manufacturing letter), so the app uses C for Logistics. "
                   "Change ERPSIM_TEAM in .env (edit_settings.cmd) when convenient.")
    if _prefs.get("team") != S.rules.team:
        _prefs["team"] = S.rules.team
        try:
            ledger.save_ui(S.history_dir, _prefs)
        except OSError:
            pass

# ---------------------------------------------------------------- header (logos, title, theme)
h1, h2 = st.columns([5, 1], vertical_alignment="center")
logos, missing_logos = ui.logo_block(ASSETS)
h1.markdown(f"<div class='hdr'>{logos}<div><div class='title'>ERPsim Co-pilot · Logistics Sustainability</div>"
            f"<div class='subtitle'>Team {html.escape(S.rules.team)} · Year-End Cup, Dec 4 2026 · advisory only: "
            "you make every SAP entry</div></div></div>", unsafe_allow_html=True)
h2.toggle("Dark mode", value=ss.dark, key="dark_toggle", on_change=_toggle_theme)

TARGETS_FILE = S.history_dir / f"zmb1b_targets_team{S.rules.team}.json"


def game_key() -> str:
    """Same key the ledger uses once the feed has data, so day-1 buttons carry over into the game."""
    return f"{mode}|{name}|{feed_key[2] if mode == LIVE else feed_key[2:]}|{datetime.now():%Y-%m-%d}"


def render_day_one(tax: float | None, led_=None, day: int = 1):
    """Day-1 checklist with numbers to copy (works before the feed has any data)."""
    st.markdown("### Day 1 plan")
    st.markdown("<div class='d1note'>The feed shows a game day only once it's over, so day 1 runs on what four practice "
                "games showed. Answer two questions, then work down the checklist.</div>", unsafe_allow_html=True)
    q1, q2, q3 = st.columns([5, 5, 2])
    mix = q1.radio("1 · Which products do you want to lean on?", list(dayone.MIX_OPTIONS),
                   format_func=dayone.MIX_OPTIONS.get, key="d1_mix")
    regs = q2.radio("2 · Use the practice regional pattern?", list(dayone.REGION_OPTIONS),
                    index=list(dayone.REGION_OPTIONS).index(dayone.default_regions(S)),
                    format_func=dayone.REGION_OPTIONS.get, key="d1_reg",
                    help="Dec 1 and Dec 4 may use a different market. From day 3 the co-pilot learns from your sales, "
                         "from day 5 from the whole market (Market table).")
    if tax is None:
        tax = q3.number_input("Carbon price (ZME12) €/kg", 0.0, 2.0, float((S.rules.tax_by_round or [0.10])[0]), 0.05,
                              key="d1_tax")
    else:
        q3.metric("Carbon price", f"€{tax:.2f}/kg")
    with st.expander("Starting stock (check ZMB52 on day 1: a new market may start with different amounts)"):
        sc = st.columns(6)
        start = {k: sc[i].number_input(NAMES[k], 0, 4000, dayone.JOB_AID_STOCK[k], 10, key=f"d1_stock_{k}")
                 for i, k in enumerate(PRODUCT_KEYS)}
    d1 = dayone.day_one_plan(S, mix, regs, tax, start_stock=start)
    vd = d1["vendor"]
    st.markdown(ui.vendor_strip(vd), unsafe_allow_html=True)
    st.caption(vd["why"])
    left, right = st.columns([4, 5])
    prods = d1["products"]
    with left:
        st.markdown("**Checklist**")
        for i, (title, tx, text) in enumerate(d1["steps"], 1):
            st.checkbox(f"**{i}. {title}**" + (f" · `{tx}`" if tx else ""), key=f"d1_step_{i}")
            st.caption(text)
    with right:
        copy_boxes("Copy for VK32 and MD61", [("VK32 price €", [f"{x['price']:.2f}" for x in prods]),
                                              ("MD61 forecast", [x["md61"] for x in prods]),
                                              ("MRP will order", [x["mrp_orders"] for x in prods])],
                   f"MD61 = the stock you want; MRP orders it minus your starting {sum(start.values()):,}.")
        copy_boxes("Copy for ZMB1B (Pull targets)", [("North", [x["N"] for x in prods]), ("South", [x["S"] for x in prods]),
                                                     ("West", [x["W"] for x in prods])],
                   f"Planning mode PULL, scheduling every {S.rules.transfer_interval} days.")
    st.markdown(f"**The plan:** {d1['demand_total']:,} units/day expected at these prices · MRP orders "
                f"**{d1['orders_total']:,}** units (V04) · stock peaks at ~{d1['peak_after_delivery']:,} of "
                f"{d1['free']:,} when it lands · Pull targets total {d1['pull_total']:,} (more than the 3,000 you have, "
                "so day 1's trucks empty the main warehouse; the PO refills it).")
    table([{"product": x["name"], "price €": x["price"], "full cost €": x["full_cost"], "demand/day": x["demand_per_day"],
            "share of units %": x["mix_pct"], "starting stock": x["start_stock"], "covers (days)": x["start_days"],
            "MD61": x["md61"], "MRP orders": x["mrp_orders"], "N/day": x["N_day"], "S/day": x["S_day"], "W/day": x["W_day"]}
           for x in prods],
          styler=lambda d: ui.style_cells(d, {"covers (days)": lambda v, r: "ok" if v is not None and v >= 8 else "",
                                             "MRP orders": lambda v, r: "low" if v == 0 else ""}))
    st.caption("Green 'covers' = the starting stock already lasts 8+ days, so MRP orders little or none of it (Cream). "
               "Game 4's flat +300 of everything added under 2 days of Milk but over 10 days of Cream (on top of the 10 "
               "days of Cream already in stock). " + d1["note"])
    if led_ is not None:
        b1, b2, b3 = st.columns(3)
        if b1.button("I typed these prices", key="d1_vk32", width="stretch"):
            for x in prods:
                plog_ = ss.setdefault("price_log", {})
                plog_[(x["product"], day)] = x["price"]
            ledger.add_action(led_, day, "VK32")
            ledger.save(S.history_dir, S.rules.team, led_)
            st.rerun()
        if b2.button("I placed this PO", key="d1_po", width="stretch",
                     disabled=any(p_.get("day") == day for p_ in led_.get("pos", []))):
            ledger.add_po(led_, day, {x["product"]: x["mrp_orders"] for x in prods}, "V04")
            ledger.save(S.history_dir, S.rules.team, led_)
            st.rerun()
        if b3.button("I typed these targets", key="d1_zmb", width="stretch"):
            TARGETS_FILE.parent.mkdir(parents=True, exist_ok=True)
            TARGETS_FILE.write_text(json.dumps({f"{x['product']}|{r_}": int(x[r_]) for x in prods for r_ in ("N", "S", "W")}),
                                    encoding="utf-8")
            ledger.add_action(led_, day, "ZMB1B")
            ledger.save(S.history_dir, S.rules.team, led_)
            st.rerun()
        done = [a_["kind"] for a_ in ledger.actions_on(led_, day)]
        if done:
            st.success("Logged today: " + ", ".join(dict.fromkeys(done)) + ". The co-pilot counts them before the feed shows them.")
    return d1


if not ready:
    st.write("Connect the live feed, or pick a saved/demo game, in the sidebar.")
    st.stop()

# ---------------------------------------------------------------- load the data
if mode == PICK:
    new_day = first_view = False
    try:
        frames = cut_to_day(file_frames(data), day_pick, S.rules.days_per_round)
    except Exception as e:
        st.error(f"Could not read the game data: {e}")
        st.stop()
    replay_day, feed = day_pick, None
else:
    if ss.get("feed_key") != feed_key:
        source = (ODataSource(url, user, pwd, days_per_round=S.rules.days_per_round) if mode == LIVE
                  else ReplayServer(file_frames(data), start_day=start, seconds_per_day=pace,
                                    days_per_round=S.rules.days_per_round))
        ss.feed, ss.feed_key, ss.shown_day, ss.briefs = LiveFeed(source), feed_key, None, {}
    feed: LiveFeed = ss.feed
    if not feed.frames:
        try:
            with st.spinner("Downloading the whole game once. After this, only new days are fetched."):
                feed.check()
        except Exception as e:
            st.error(f"Could not read the game data: {e}")
            st.stop()
    first_view = ss.get("shown_day") is None
    new_day = feed.day != ss.get("shown_day")
    ss.shown_day = feed.day

    @st.fragment(run_every=every)
    def pulse():
        err = ""
        try:
            feed.check(min_interval=max(0.5, every * 0.8))
        except Exception as e:
            err = str(e)
        if feed.frames and feed.day != ss.get("shown_day"):
            st.rerun()
        st.markdown(live_bar(feed, every, err), unsafe_allow_html=True)

    pulse()
    if not feed.frames or (feed.day or 0) < 1:
        st.info("Connected. The feed shows day 1 once it's over; until then, here is the day-1 plan.")
        _led0 = ledger.start_game(ledger.load(S.history_dir, S.rules.team), game_key())
        render_day_one(None, _led0, 1)
        st.stop()
    frames, replay_day = feed.frames, (feed.day if feed.replay else None)

probe = GameState(frames, S, replay_day=replay_day)

# ---------------------------------------------------------------- what we typed that the feed can't see yet (live/practice)
LEDGER_ON = mode != PICK
if LEDGER_ON:
    led = ledger.load(S.history_dir, S.rules.team)
    gkey = game_key()
    if probe.day and probe.day < int(led.get("last_day") or 0) - 1:
        led = ledger.start_game({}, gkey)                 # the day went backwards: a new game on the same feed
    led = ledger.start_game(led, gkey)
    if probe.day > int(led.get("last_day") or 0):
        led["last_day"] = probe.day
        try:
            ledger.save(S.history_dir, S.rules.team, led)
        except OSError:
            pass
    S.pending = led
else:
    led = None
    S.pending = {}


def save_ledger():
    if led is not None:
        try:
            ledger.save(S.history_dir, S.rules.team, led)
        except OSError:
            pass


# ---------------------------------------------------------------- sidebar: tax, disruptions, planning settings
DEMO_FILE = mode != LIVE and probe.demo
with st.sidebar:
    rnd = max(1, probe.round)
    detected = probe.implied_tax()
    sched = list(S.rules.tax_by_round)
    while len(sched) < rnd:
        sched.append(sched[-1] + 0.05)
    # the schedule stays the tax BEFORE any Carbon Decree; once this round is billed the co-pilot uses what the game
    # really charged (so a decree is never counted twice)
    tax = st.number_input(f"Carbon tax schedule, round {rnd} (€/kg)", 0.0, 2.0, float(sched[rnd - 1]), 0.05,
                          help="Before any Carbon Decree. Dec 1 (both games): €0.10 in round 1, +€0.05 each round; a "
                               "Carbon Decree adds €0.20 on top. From the round's first bill (its day 5) the co-pilot "
                               "uses what the game really charged. Check ZME12's Carbon Price box.")
    if detected:
        st.caption("Charged by the game: " + ", ".join(f"R{k} €{v:.2f}" for k, v in sorted(detected.items()))
                   + ("  (includes the Carbon Decree)" if any(e["type"] == "carbon_decree"
                                                              for e in probe.detected.get("found", [])) else ""))
    sched[rnd - 1] = tax
    S.rules.tax_by_round = sched

    S.rules.auto_detect = st.toggle("Spot disruptions in the feed", bool(S.rules.auto_detect),
                                    help="Reads the carbon and finance tables every update (Dec 1 evening: Hub Gridlock, "
                                         "Cold Spell, Carbon Decree and the V08 Supplier hit all showed on their first "
                                         "day). Anything you pick below wins over what it finds.")
    if S.rules.auto_detect:
        _found = [e for e in probe.detected.get("found", []) if e["type"] != "data_breach" or mode == LIVE]
        if _found:
            st.caption("Found in the feed (nothing to type):")
            st.markdown("\n".join(f"- **{html.escape(describe({k_: v_ for k_, v_ in e.items() if k_ not in ('auto', 'round')}))}**"
                                  f" · day {e['day']}" + ("" if e.get("sure", True) else " · *not sure yet*")
                                  for e in _found))
        else:
            st.caption("Nothing found in the feed yet.")
    st.markdown("**Picked by hand** (they stack; only for what the feed can't show, like AI Innovation, or to correct it)")
    dis_key = f"{mode}|{name}"
    if ss.get("dis_key") != dis_key:          # a different game: never carry the demo's sample disruptions over
        if DEMO_FILE:
            from copilot.simulator import DEMO_DISRUPTIONS
            ss.dis = {d["round"]: dict(d) for d in DEMO_DISRUPTIONS}
        elif LEDGER_ON:
            ss.dis = {int(k): dict(v) for k, v in (led.get("disruptions") or {}).items()}
        else:
            ss.dis = {}
        ss.dis_key = dis_key
        ss.dis_gen = ss.get("dis_gen", 0) + 1
    gen = ss.get("dis_gen", 0)
    if DEMO_FILE:
        st.caption("Demo file: its sample disruptions are shown. They are never carried into a live game.")
    types = ["(none yet)"] + list(CATALOG)
    for r in range(2, S.rules.rounds + 1):
        cur = ss.dis.get(r, {})
        t = st.selectbox(f"End of round {r - 1} → affects round {r}+", types,
                         index=types.index(cur.get("type")) if cur.get("type") in types else 0,
                         format_func=lambda x: CATALOG[x]["name"] if x in CATALOG else x, key=f"dis_{r}_{gen}")
        if t == "(none yet)":
            ss.dis.pop(r, None)
            continue
        entry = {"type": t, "round": r}
        if t == "cold_spell":
            opts = list(COLD_SPELL_PAIRS.values())
            label = lambda pair: " & ".join(NAMES[k] for k in pair)
            prev = cur.get("products") if cur.get("type") == t else opts[0]
            entry["products"] = st.selectbox("Products hit", opts, index=opts.index(prev) if prev in opts else 0,
                                             format_func=label, key=f"cold_{r}_{gen}")
        elif t == "supplier":
            entry["vendor"] = st.radio("Supplier hit", ["V04", "V08"], horizontal=True,
                                       index=0 if cur.get("vendor", "V04") == "V04" else 1, key=f"sup_{r}_{gen}")
        elif t == "flash_flood":
            locs = list(FLOOD_EVENTS.values())
            entry["warehouse"] = st.selectbox("Warehouse flooded", locs,
                                              index=locs.index(cur["warehouse"]) if cur.get("warehouse") in locs else 0,
                                              key=f"flood_{r}_{gen}")
        elif t == "system_glitch":
            entry["reports"] = st.multiselect("Reports locked", list(GLITCH_REPORTS), default=cur.get("reports", ["inventory"]),
                                              format_func=lambda x: GLITCH_REPORTS[x], key=f"gl_{r}_{gen}")
        ss.dis[r] = entry
    if ss.dis and st.button("Clear all disruptions"):
        ss.dis = {}
        ss.dis_gen = gen + 1
        if LEDGER_ON:
            led["disruptions"] = {}
            save_ledger()
        st.rerun()
    S.disruptions = [ss.dis[r] for r in sorted(ss.dis)]
    if LEDGER_ON and not DEMO_FILE:
        stored = {str(k): v for k, v in sorted(ss.dis.items())}
        if stored != (led.get("disruptions") or {}):
            led["disruptions"] = stored
            save_ledger()

    with st.expander("Planning settings"):
        S.rules.target_margin_eur = st.number_input("Margin per unit over full cost (€, same on every product)", 2.0, 15.0,
                                                    float(S.rules.target_margin_eur), 0.5,
                                                    help="Dec 1 market: best ≈ 1 ÷ 0.21 = €4.75 (practice market €5.90). "
                                                         "Same euros on every product, never the same %: 1% on Cream "
                                                         "cost ~16% of its units on Dec 1, 1% on Milk ~7%.")
        S.rules.new_market = st.toggle("New market (Dec 1 / Dec 4)", bool(S.rules.new_market),
                                       help="A different client than the five practice games: the practice regional "
                                            "split is hedged half-way to even thirds and counts for less, so this "
                                            "game's sales take over sooner.")
        S.rules.po_auto = st.toggle("PO cycle from demand (one PO ≈ 2,000 units)", bool(S.rules.po_auto),
                                    help="4 days at ~500 units/day, 6 at ~350, up to 8. Game 5's winner: 6 POs of "
                                         "~1,840 units. Off = the fixed number below.")
        S.rules.po_cycle_days = st.number_input("Order every (days)", 1, 10, int(S.rules.po_cycle_days),
                                                disabled=bool(S.rules.po_auto))
        S.rules.transfer_interval = st.number_input("Truck to regions every (days)", 1, 10, int(S.rules.transfer_interval))
        S.rules.region_safety_days = st.number_input("Pull target safety days", 0.0, 6.0, float(S.rules.region_safety_days), 0.5,
                                                     help="Pull target = regional demand × (truck interval + 1 + this).")
        S.rules.main_safety_days = st.number_input("MD61 safety days", 0.0, 6.0, float(S.rules.main_safety_days), 0.5)
        S.rules.min_po_units = st.number_input("Skip a PO smaller than (units)", 0, 3000, int(S.rules.min_po_units), 50)
        S.rules.central_min_qty = st.number_input("Main-warehouse sales Min Qty", 0, 500, int(S.rules.central_min_qty), 10)
        S.rules.hold_days = st.number_input("Hold a new price for (days)", 0, 5, int(S.rules.hold_days))
        st.caption("Vendor per product (blank = co-pilot's choice: V04 at every tax we've seen)")
        for k in PRODUCT_KEYS:
            v = st.selectbox(NAMES[k], ["", "V04", "V08"], index=["", "V04", "V08"].index(S.vendor_choice.get(k, "")),
                             key=f"vend_{k}")
            if v:
                S.vendor_choice[k] = v
            else:
                S.vendor_choice.pop(k, None)

def load_targets() -> dict:
    try:
        return {k: int(v) for k, v in json.loads(TARGETS_FILE.read_text(encoding="utf-8")).items()}
    except Exception:  # noqa: BLE001 - no file yet / unreadable
        return {}


# Pull targets count as typed only if "I typed these targets" was pressed in THIS game (a file from an older game
# would hide the day-1 "set 18 targets" card and compare against stale numbers)
typed_this_game = LEDGER_ON and any(a_.get("kind") == "ZMB1B" for a_ in led.get("actions", []))
S.current_targets = load_targets() if typed_this_game else {}
plog = ss.setdefault("price_log", {})
if mode != PICK:                         # remember the price list each day: demand needs prices on no-sale days too
    for k in PRODUCT_KEYS:
        pr, src = probe.price_now(k)
        if src == "price list" and probe.day:
            plog[(k, probe.day)] = pr
S.price_log = dict(plog)
state = GameState(frames, S, replay_day=replay_day)


def current_state() -> GameState:
    if mode == PICK:
        return GameState(cut_to_day(file_frames(data), day_pick, S.rules.days_per_round), S, replay_day=day_pick)
    f = ss.feed
    return GameState(f.frames, S, replay_day=f.day if f.replay else None)


snap = engine.snapshot(state)
alerts = engine.daily_alerts(state)
pa = engine.price_advice(state)
pp = engine.purchase_plan(state)
tp = engine.transfer_plan(state)
mk = engine.mistakes(state)

if mode == LIVE:
    with st.sidebar:
        st.divider()
        save_as = st.text_input("Save as", f"game_{pd.Timestamp.now():%Y-%m-%d_%H%M}")
        if st.button("Save this game to history"):
            path = save_game(feed.frames, S.history_dir / f"{save_as}.xlsx")
            st.success(f"Saved {path.name} (day {snap['day']}).")
        if st.button("Save the feed's $metadata (column map)"):
            try:
                xml = feed.source.metadata()
                p_ = S.history_dir / f"{save_as}_metadata.xml"
                p_.parent.mkdir(parents=True, exist_ok=True)
                p_.write_text(xml, encoding="utf-8")
                st.success(f"Saved {p_.name}. Send it to the team's data person.")
            except Exception as e:
                st.error(f"Could not read $metadata: {e}")

# ---------------------------------------------------------------- day line, timer, banners
total_days = S.rules.rounds * S.rules.days_per_round
_chips = [c for c in engine.disruption_banner(state) if c["type"] != "data_breach" or mode == LIVE]
st.markdown(f"<div class='dayline'>Day <b>{snap['day']}</b> of {total_days} · round {snap['round']}, day "
            f"{snap['day_in_round']} · carbon tax <b>€{state.p.tax:.2f}/kg</b>"
            + ("" if _chips else " · no disruption in force") + "</div>", unsafe_allow_html=True)
if _chips:
    st.markdown(ui.chips_html(_chips, P), unsafe_allow_html=True)
if LEDGER_ON:
    acts = ledger.actions_on(led, state.day)
    reps = ledger.repeats_today(led, state.day)
    ch_txt = ("changes today: " + ", ".join(f"{a['kind']} {a['at']}" for a in acts[-4:])) if acts else "no changes typed today"
    if reps:
        ch_txt += f" · {', '.join(reps)} changed twice today: wait for tomorrow's data"
    length, src = feed.day_length(float(ss.get("day_secs", 60)))
    components.html(ui.timer_html(state.day, feed.seconds_left(float(ss.get("day_secs", 60))), length, src, P, ch_txt,
                                  bool(reps)), height=36)
if state.demo:
    st.markdown("<div class='demo'><b>SIMULATED demo data.</b> For learning the screens only. Pick a real game in "
                "history/ or switch to the live feed.</div>", unsafe_allow_html=True)
if state.breach and mode == LIVE:
    st.markdown(f"<div class='demo'><b>Data Breach view:</b> the feed shows {len(state.teams)} teams. All our numbers are "
                f"filtered to Team {state.team}. See the Competitors tab.</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------- DO NOW: three cards
def card(col, title: str, tx: str, sev: str, pill: str, body: str):
    col.markdown(f"<div class='card-h'><span class='t'>{html.escape(title)}</span><span class='tx'>{html.escape(tx)}</span>"
                 f"<span class='pill {sev}'>{html.escape(pill)}</span></div><div class='card-b'>{body}</div>",
                 unsafe_allow_html=True)


def rows_html(rows: list[tuple]) -> str:
    out = "".join(f"<tr><td>{html.escape(str(a))}</td><td class='n{' chg' if hl else ''}'>{html.escape(str(b))}</td></tr>"
                  for a, b, hl in rows)
    return f"<table>{out}</table>"


if state.day <= 1 and state.sales.empty:        # day 1 just showed up in the feed, nothing has sold yet
    render_day_one(state.p.tax, led, 1)
    st.stop()

st.markdown("#### Do now")
c1, c2, c3 = st.columns(3)
# prices
moves = [x for x in pa["products"] if x["signal"] in ("SET", "FLOOR", "THIN", "RAISE", "LOWER", "STRETCH")]
typed_prices_today = LEDGER_ON and any(a["kind"] == "VK32" for a in ledger.actions_on(led, state.day))
with c1.container(border=True):
    if moves:
        crit = any(x["signal"] in ("FLOOR", "THIN", "SET") or x.get("not_selling") for x in moves)
        sev, pill = ("critical", "TYPE NOW") if crit else ("high", f"{len(moves)} TO CHANGE")
        if typed_prices_today:
            sev, pill = "medium", "DONE TODAY"
        body = rows_html([(f"{x['name']} " + ("NOT SELLING" if x.get("not_selling") else x["signal"].lower()),
                           f"€{x['price']:.2f} → €{x['new_price']:.2f}", True) for x in moves])
        body += ("<div class='why'>Already changed today: let tomorrow's sales show the effect first.</div>"
                 if typed_prices_today else "<div class='why'>Type only these rows. Hold 2 days after a change.</div>")
    else:
        sev, pill = "ok", "HOLD"
        off = [x for x in pa["products"] if x["severity"] in ("high", "critical")]
        body = ("All prices at or near target. Nothing to type." if not off else
                "Holding (price changed recently): " + ", ".join(f"{x['name']} €{x['gap_eur']:+.2f} vs target" for x in off))
    card(st, "Prices", "VK32", sev, pill, body)
    if moves and LEDGER_ON and st.button("I typed these prices", key="done_vk32", width="stretch"):
        for x in moves:
            plog[(x["product"], state.day)] = x["new_price"]
        ledger.add_action(led, state.day, "VK32")
        save_ledger()
        st.rerun()
# buying
po_units = {x["product"]: x["order_qty"] for x in pp["rows"]} if pp["order_today"] else None
vd = engine.vendor_decision(state, po_units)
wrong_v = engine.vendor_check(state)
with c2.container(border=True):
    status = pp["status"]
    if status in ("order", "bring_forward"):
        sev, pill = "critical", ("PO TODAY" if status == "order" else "BRING PO FORWARD")
        body = rows_html([(x["name"], f"{x['md61_target']:,}  (orders {x['order_qty']:,})", x["order_now"]) for x in pp["rows"]])
        body = ui.vendor_strip(vd, wrong_v, compact=True) + body
        body += (f"<div class='why'>Set the vendor BEFORE MD01, check it after ME59N · {pp['units_total']:,} units, "
                 f"lands day {pp['lands_days'][0]}–{pp['lands_days'][1]}. {html.escape(pp['why'])}</div>")
        skipped = [x["name"] for x in pp["rows"] if x.get("not_selling")]
        if skipped:
            body += f"<div class='why'>Skipped (not selling, stock already there): {html.escape(', '.join(skipped))}.</div>"
    elif status == "locked":
        sev, pill = "low", "PO PLACED"
        body = html.escape(pp["why"]) + f"<div class='why'>Next PO day: {pp['next_po_day']}.</div>"
    elif status == "no_more":
        sev, pill = "low", "NO MORE POs"
        body = html.escape(pp["why"])
    else:
        sev, pill = "ok", "WAIT"
        body = (html.escape(pp["why"]) + f"<div class='why'>Next PO day {pp['next_po_day']} (placed the day before a truck "
                f"day so it goes out on the next truck). Stock {snap['total_stock']:,} of 4,000.</div>")
    if wrong_v and status not in ("order", "bring_forward"):
        sev, pill = "critical", "CHECK VENDOR"
        body = ui.vendor_strip(vd, wrong_v, compact=True) + body
    card(st, "Buying", "MD61 · MD01 · ME59N", sev, pill, body)
    if pp["order_today"] and LEDGER_ON and st.button("I placed this PO", key="done_po", width="stretch"):
        ledger.add_po(led, state.day, {x["product"]: x["order_qty"] for x in pp["rows"]}, "V04")
        save_ledger()
        st.rerun()
# trucks
with c3.container(border=True):
    cells = [(f"{g['name']} {REGIONS[r_]['name']}", f"{g[r_ + '_current']} → {g[r_]}", True)
             for g in tp["grid"] for r_ in REGIONS if g[r_ + "_change"]]
    em = tp["empty_while_main_has_it"]
    if not tp["has_current"] and mode != PICK:
        sev, pill = "critical", "SET 18 TARGETS"
        body = rows_html([(g["name"], f"N {g['N']} · S {g['S']} · W {g['W']}", False) for g in tp["grid"]])
        body += "<div class='why'>ZMB1B → Pull → every product in every region. Then press the button.</div>"
    elif em or cells or tp["missing"]:
        sev, pill = ("critical" if (em or tp["missing"]) else "high"), f"{len(cells) + len(em) + len(tp['missing'])} TO FIX"
        body = rows_html(cells[:8]) if cells else ""
        if em:
            body += "<div class='why'>Empty but the main warehouse has it: " + html.escape(
                "; ".join(f"{e['region']} {e['product']} (target → {e['target_new']})" for e in em[:4])) + "</div>"
        if tp["missing"]:
            body += "<div class='why'>Never stocked: " + html.escape("; ".join(tp["missing"][:4])) + "</div>"
    else:
        sev, pill = "ok", "LEAVE IT"
        body = ("Pull targets are fine. Next truck day " + str(tp["next_truck_day"]) + ": "
                + ", ".join(f"{k} ~{v}" for k, v in tp["next_truck_units"].items()) + " units.")
    if tp["end_game_note"]:
        body += f"<div class='why'>{html.escape(tp['end_game_note'])}</div>"
    card(st, "Trucks", "ZMB1B (Pull)", sev, pill, body)
    if (cells or not tp["has_current"] or em) and LEDGER_ON and st.button("I typed these targets", key="done_zmb",
                                                                          width="stretch"):
        TARGETS_FILE.parent.mkdir(parents=True, exist_ok=True)
        TARGETS_FILE.write_text(json.dumps({f"{g['product']}|{r_}": int(g[r_]) for g in tp["grid"] for r_ in ("N", "S", "W")}),
                                encoding="utf-8")
        ledger.add_action(led, state.day, "ZMB1B")
        save_ledger()
        st.rerun()

# ---------------------------------------------------------------- alerts list + KPIs
briefs = ss.setdefault("briefs", {})
want_ai = (mode != PICK and ai_brief and new_day and not first_view and state.day not in briefs and 0 < state.day < total_days)
rules_line = engine.brief_line(alerts, state.day)
today_box = st.empty()


def render_today(line: str, source: str, note: str = ""):
    items = "".join(f"<li class='{a['level']}'>{html.escape(a['text'])}</li>" for a in alerts)
    today_box.markdown(
        f"<div class='alerts'><div class='brief'>{html.escape(line)}<span class='src'>{source}</span></div>"
        + (f"<ul>{items}</ul>" if items else "") + (f"<div class='note'>{html.escape(note)}</div>" if note else "") + "</div>",
        unsafe_allow_html=True)


render_today(briefs.get(state.day) or rules_line, "AI brief" if briefs.get(state.day) else "rules",
             "Writing the AI brief…" if want_ai else "")
if mode != PICK and new_day and not first_view:
    urgent = [a for a in alerts if a["level"] == "act"]
    for a in urgent[:3]:
        st.toast(a["text"][:200])
    if sound and urgent:
        with st.container(key="chime"):
            st.audio(alert_sound(), format="audio/wav", autoplay=True)

use = snap["storage_use"]
empty_now = sum(1 for g in tp["grid"] for r_ in REGIONS if g[r_ + "_stock"] <= 0)
cards = [
    ("Valuation", ui.short_eur(snap["valuation"]), "our score", ""),
    ("Profit", ui.short_eur(snap["profit"]), "so far", "ok" if (snap["profit"] or 0) > 0 else "high"),
    ("Cash", ui.short_eur(snap["cash"]), "keep it positive", "critical" if snap["cash"] is not None and snap["cash"] <= 0 else ""),
    ("Stock", f"{snap['total_stock']:,}", f"{use:.0%} of 4,000 free", "critical" if use > 1 else "medium" if use > 0.9 else "ok"),
    ("Empty shelves now", f"{empty_now} of 18", "region × product", "critical" if empty_now >= 4 else "medium" if empty_now else "ok"),
    ("Mistakes so far", ui.short_eur(mk["total_eur"]), f"≈ {ui.short_eur(mk['valuation_eur'])} valuation · Mistakes tab",
     engine.severity_of(mk["total_eur"] / 3)),
    ("Sold today", f"{snap['units_sold_today']:,.0f}", f"3-day avg {snap['units_per_day_3d']:,}/day", ""),
    ("€1 profit =", f"€{snap['valuation_per_euro_profit']}", "of final valuation", ""),
]
st.markdown('<div class="kpis">' + "".join(
    f'<div class="kpi {c}"><div class="l">{l}</div><div class="v">{v}</div><div class="s">{s}</div></div>'
    for l, v, s, c in cards) + "</div>", unsafe_allow_html=True)
ve = engine.valuation_explain(state)
with st.expander(("Why did valuation drop today? " if ve["billed_today"] and state.day >= 5 else "Why valuation jumps ")
                 + f"(next 5-day bill: day {ve['bill_day']}, ~€{ve['bill_eur']:,})", expanded=bool(ve["billed_today"])
                 and state.day >= 5 and ve["bill_eur"] >= 1000):
    st.write(f"**{ve['formula']}.** Today €1 of profit adds about €{ve['euro_now']:,.0f} of valuation; by day "
             f"{total_days} about €{ve['euro_at_end']:,.0f}. Early days swing hard because profit is divided by so few days.")
    st.write(ve["text"])
    vs = state.valuation_series()
    if not vs.empty and len(vs) > 3:
        vs = vs.assign(**{"profit per day €": vs["profit"] / vs["day"].clip(lower=1)})
        st.line_chart(vs.set_index("day")[["valuation"]], height=160)
        st.caption("Dips on days 5, 10, 15 … are the game booking 5 days of carbon tax, main-warehouse order fees "
                   "(€350 each) and overhead at once (game 5: day 15 −€188k, then back up).")


# ---------------------------------------------------------------- tabs
@contextmanager
def tab(container, tname: str):
    """One tab's error never breaks the others (Streamlit's own stop/rerun signals are not Exceptions)."""
    with container:
        try:
            yield
        except Exception as e:  # noqa: BLE001
            st.error(f"The {tname} tab hit a problem and was skipped; the other tabs still work. Details: "
                     f"{type(e).__name__}: {e}")
            with st.expander("Technical details (send these to fix it)"):
                st.exception(e)


TAB_NAMES = ["Overview", "Prices", "Transfers", "Buying", "Mistakes", "Demand plan", "Game review", "Day 1 plan",
             "Suppliers & carbon", "Disruptions", "Competitors", "Price tests", "Report", "Decision log", "Data check", "Ask"]
if state.day <= 3:                                   # first days: the day-1 plan up front
    TAB_NAMES.insert(0, TAB_NAMES.pop(TAB_NAMES.index("Day 1 plan")))
T = dict(zip(TAB_NAMES, st.tabs(TAB_NAMES)))
t_over = T["Overview"]
(t_price, t_tr, t_buy, t_mis, t_plan, t_review, t_d1, t_sup, t_dis, t_comp, t_test, t_rep, t_log, t_data, t_ask) = (
    T[n_] for n_ in ["Prices", "Transfers", "Buying", "Mistakes", "Demand plan", "Game review", "Day 1 plan",
                     "Suppliers & carbon", "Disruptions", "Competitors", "Price tests", "Report", "Decision log",
                     "Data check", "Ask"])

def chart(ch, fallback=None):
    """An Altair chart full width; if Altair isn't there, the plain Streamlit chart (or nothing)."""
    if ch is not None:
        st.altair_chart(ch, width="stretch")
    elif fallback is not None:
        fallback()


with tab(t_over, "Overview"):
    ov = engine.overview(state)
    k_ = ov["kpis"]
    st.markdown(ui.big_numbers_html([
        ("Valuation", ui.short_eur(k_["valuation"]), f"round {state.round}, day {state.day_in_round}", ""),
        ("Profit so far", ui.short_eur(k_["profit"]), f"today {ui.short_eur(k_['profit_today'], signed=True)}",
         "ok" if (k_["profit"] or 0) > 0 else "high"),
        ("Sold this round", f"{k_['units_round']:,} units", f"{ui.short_eur(k_['revenue_round'])} of sales", ""),
        ("Carbon tax paid", ui.short_eur(k_["carbon_tax_paid"]),
         f"{k_['kg_per_unit']} kg CO2e per unit sold" if k_["kg_per_unit"] else "so far", ""),
        ("Stock", f"{k_['stock']:,}", f"units now · peak {k_['peak_stock']:,} (day {k_['peak_day']})"
         if k_.get("peak_day") else "units, 4,000 free", "critical" if (k_["stock"] or 0) > 4000 else ""),
        ("Cash", ui.short_eur(k_["cash"]), "keep it above zero",
         "critical" if k_["cash"] is not None and k_["cash"] <= 0 else ""),
    ]), unsafe_allow_html=True)
    for t_ in ov["takeaways"]:
        st.markdown(f"<div class='takeaway'>{html.escape(t_)}</div>", unsafe_allow_html=True)

    st.markdown("##### Profit each day")
    st.caption("Red days are mostly the 5-day carbon bills (days 5, 10, 15 …). A red bar much taller than the others is "
               "a real loss, not just billing.")
    chart(ui.profit_bars(ov["profit_by_day"]))
    with st.expander("Show the numbers: profit and valuation by day"):
        table(ov["profit_by_day"])

    st.markdown("##### What we sell")
    c1_, c2_ = st.columns(2)
    with c1_:
        st.caption(f"Units sold this round (round {state.round})")
        chart(ui.hbars(ov["by_product"], "product", "units_round", color="#2E90FA"))
    with c2_:
        st.caption("Share of gross profit, whole game")
        chart(ui.donut([x for x in ov["by_product"] if (x["gross_profit_game"] or 0) > 0], "product",
                       "gross_profit_game", colors=ui.PRODUCT_COLORS))
    with st.expander("Show the numbers: each product"):
        table([{"product": x["product"], "units this round": x["units_round"], "units game": x["units_game"],
                "sales this round €": x["revenue_round"], "avg price €": x["avg_price"],
                "margin per unit €": x["margin_per_unit"], "gross profit game €": x["gross_profit_game"]}
               for x in ov["by_product"]])

    c3_, c4_ = st.columns(2)
    with c3_:
        st.markdown("##### Where we sold")
        st.caption("Units by warehouse they left from, whole game")
        chart(ui.donut(ov["by_region"], "where", "units"))
    with c4_:
        st.markdown("##### Where our carbon comes from")
        st.caption("kg CO2e by source, whole game")
        chart(ui.donut(ov["carbon_by_source"][:7], "source", "kg"))
    with st.expander("Show the numbers: regions and carbon sources"):
        g1_, g2_ = st.columns(2)
        with g1_:
            table(ov["by_region"])
        with g2_:
            table(ov["carbon_by_source"])

    dc_ = ov["disruption_costs"]
    if dc_.get("available") and dc_["rows"]:
        st.markdown("##### What each disruption has cost us")
        st.caption(f"So far: {ui.short_eur(dc_['total_eur'])} (≈ {ui.short_eur(dc_['total_final_valuation_eur'])} of final "
                   f"valuation). Extra carbon tax {ui.short_eur(dc_.get('carbon_eur', dc_['total_eur']))} of the "
                   f"{ui.short_eur(dc_['carbon_tax_paid'])} we paid"
                   + (f"; flooded stock {ui.short_eur(dc_['stock_lost_eur'])}" if dc_.get("stock_lost_eur") else "")
                   + f". {dc_['how']}")
        chart(ui.hbars(dc_["rows"], "disruption", "eur", color="#D92D20", fmt=",.0f"))
    if ov["carbon_bills"]:
        st.markdown("##### Carbon tax bills (every 5 days)")
        chart(ui.hbars([{"bill": f"day {b['day']}", "carbon_tax": b["carbon_tax"]} for b in ov["carbon_bills"]],
                       "bill", "carbon_tax", color="#DC9B04", order="given"))
        with st.expander("Show the numbers: each bill"):
            table(ov["carbon_bills"])

    sh_ = ov["stock_history"]
    if sh_["by_day"]:
        st.markdown("##### Stock each day")
        st.caption(sh_["text"] + " Red dashed line = 4,000 free units. Stock counts at the start of each day, which "
                   "is when the game charges storage.")
        chart(ui.stock_lines(sh_["by_day"], sh_["free_units"]))
        with st.expander("Show the numbers: stock at the start of each day"):
            table(sh_["by_day"])

    st.markdown("##### Stock right now")
    chart(ui.stacked_stock(ov["stock"]))
    with st.expander("Show the numbers: stock by product and warehouse"):
        sdf = pd.DataFrame(ov["stock"]).pivot_table(index="product", columns="where", values="units", aggfunc="sum")
        st.dataframe(sdf, width="stretch")

    st.markdown("##### Our prices vs target")
    st.caption("0 = on target. Right = dearer than target, left = cheaper. Orange = more than €2 off. Target = full cost "
               "(incl. carbon) + the same € margin on every product.")
    chart(ui.price_vs_target(ov["prices"]))
    with st.expander("Show the numbers: prices"):
        table(ov["prices"])

with tab(t_d1, "Day 1 plan"):
    st.caption("What to type on day 1 (also shown on the start screen before the feed has data). Useful to rehearse, or "
               "to compare with what you did.")
    render_day_one(state.p.tax, None, 1)

SIG_SEV = {"FLOOR": "critical", "THIN": "critical", "SET": "high", "RAISE": "high", "LOWER": "high", "STRETCH": "medium",
           "HOLD": "ok"}

with tab(t_price, "Prices"):
    for x in [x for x in pa["products"] if x.get("not_selling")]:
        st.error(f"{x['name']}: " + x["why"] + f" Type €{x['new_price']:.2f} in VK32.")
    for x in [x for x in pa["products"] if x["signal"] in ("FLOOR", "THIN")]:
        st.error(("SELLING BELOW COST: " if x["signal"] == "FLOOR" else "THIN MARGIN: ") + f"{x['name']} at "
                 f"€{x['price']:.2f}, full cost €{x['floor']:.2f}. Type €{x['new_price']:.2f} in VK32.")
    st.caption(pa["rule"])
    tg = pa["targets"]
    if tg["capacity_raise_eur"] >= 0.25:
        st.warning(f"Demand at the targets is more than 4,000 units of space can keep stocked: every target is "
                   f"€{tg['capacity_raise_eur']:.2f} higher (same euros on all products).")
    prows = [{"product": x["name"], "signal": "NOT SELLING" if x.get("not_selling") else x["signal"],
              "type in VK32 €": x["new_price"], "price now €": x["price"],
              "target €": x["target_price"], "off target €": x["gap_eur"], "full cost €": x["floor"],
              "margin €": round(x["price"] - x["floor"], 2), "demand/day": x["demand_per_day"],
              "profit/day €": x["profit_per_day"], "days of cover": x["cover_days"], "rivals avg €": x["rivals_avg_price"],
              "why": x["why"]} for x in pa["products"]]
    sev_p = [x["severity"] for x in pa["products"]]
    table(prows, styler=lambda d: ui.style_cells(d, {
        "signal": lambda v, r: "critical" if v == "NOT SELLING" else SIG_SEV.get(v, ""),
        "off target €": lambda v, r: sev_p[int(r.name)] if r.name < len(sev_p) else "",
        "margin €": lambda v, r: "critical" if v is not None and v < 0 else "medium" if v is not None and v < 2 else "",
        "days of cover": lambda v, r: "critical" if v is not None and v < 1 else "medium" if v is not None and v < 2 else ""}))
    st.markdown(ui.legend(), unsafe_allow_html=True)
    copy_boxes("Copy for VK32", [("New price €", [f"{x['new_price']:.2f}" for x in pa["products"]]),
                                  ("Target €", [f"{x['target_price']:.2f}" for x in pa["products"]]),
                                  ("Lowest OK price €", [f"{x['lowest_ok_price']:.2f}" for x in pa["products"]])],
               "Only type the rows that changed.")
    pw = engine.price_war(state)
    if pw:
        st.warning("Rivals are selling " + ", ".join(f"{w['name']} at ~€{w['rivals_avg_price']:.2f} (our cost "
                   f"€{w['our_cost']:.2f})" for w in pw) + ". Don't follow them down: over four games a rival €10 "
                   "cheaper cost us only ~10-14% of units.")
    st.info(f"**Why the same euros on every product?** Across four games each €1 above list cost about "
            f"{pa['products'][0]['sensitivity'].split()[0].lstrip('-')} of a product's units, Milk and Cheese alike. So "
            f"the best margin is about €{S.rules.target_margin_eur:.2f} a unit on everything. Game 4: Cheese at €95 and "
            "Cream at €85-88 (targets ~€90 and ~€80) sold half the units; the Mistakes tab prices that.")
    with st.expander("Price ladder: units/day and profit/day around each target"):
        lad = []
        for x in pa["products"]:
            for l_ in x["ladder"]:
                lad.append({"product": x["name"], "price €": l_["price"], "units/day": l_["units_per_day"],
                            "profit/day €": l_["profit_per_day"], "": "← target" if abs(l_["price"] - x["target_price"]) < 0.01 else ""})
        table(lad)

with tab(t_tr, "Transfers"):
    st.subheader(f"ZMB1B: Pull, every {tp['interval_days']} days · next truck day {tp['next_truck_day']}")
    st.caption(tp["how"])
    for m_ in tp["missing"]:
        st.error(m_ + ": add a Pull target. Customers there can't buy it (not a price problem).")
    if tp["empty_while_main_has_it"]:
        st.error("Empty while the main warehouse has it (game 4: 77% of our empty shelves): " + "; ".join(
            f"{e['region']} {e['product']}: 03 has {e['main_stock']}, target → {e['target_new']}"
            for e in tp["empty_while_main_has_it"]))
    trows = []
    for g in tp["grid"]:
        row = {"product": g["name"]}
        for r_, nm in (("N", "North"), ("S", "South"), ("W", "West")):
            row[f"{nm} target"] = f"{g[r_]}  ← was {g[r_ + '_current']}" if g[r_ + "_change"] else g[r_]
        for r_, nm in (("N", "North"), ("S", "South"), ("W", "West")):
            row[f"{nm} stock"] = g[r_ + "_stock"]
        for r_, nm in (("N", "North"), ("S", "South"), ("W", "West")):
            row[f"{nm} days left"] = g[r_ + "_cover"]
        trows.append(row)
    chg = {(i, nm): tp["grid"][i][r_ + "_change"] for i in range(len(tp["grid"])) for r_, nm in
           (("N", "North"), ("S", "South"), ("W", "West"))}
    rules = {}
    for nm in ("North", "South", "West"):
        rules[f"{nm} target"] = (lambda nm_: lambda v, r: "high" if chg.get((int(r.name), nm_)) else "")(nm)
        rules[f"{nm} stock"] = lambda v, r: "critical" if v is not None and v <= 0 else ""
        rules[f"{nm} days left"] = lambda v, r: ("critical" if v is not None and v < 1 else "medium" if v is not None and v < 2
                                                else "ok" if v is not None and v <= 8 else "low" if v is not None else "")
    table(trows, styler=lambda d: ui.style_cells(d, rules))
    st.markdown(ui.legend() + "<div class='legend'>orange target = retype it · red stock = empty · blue = more than 8 "
                "days (target may be too high)</div>", unsafe_allow_html=True)
    st.write("**Next truck, expected units per region:** " + ", ".join(f"{k} ~{v}" for k, v in tp["next_truck_units"].items())
             + (f" · small: {', '.join(tp['small_trucks'])}" if tp["small_trucks"] else ""))
    if tp["end_game_note"]:
        st.warning(tp["end_game_note"])
    copy_boxes("Copy for ZMB1B (Pull targets)", [
        ("North", [g["N"] for g in tp["grid"]]), ("South", [g["S"] for g in tp["grid"]]),
        ("West", [g["W"] for g in tp["grid"]]),
        ("All three (N ⇥ S ⇥ W)", ["\t".join(str(g[r_]) for r_ in ("N", "S", "W")) for g in tp["grid"]])],
        f"Planning mode PULL, scheduling every {tp['interval_days']} days.")
    bc = engine.break_check(state)
    if bc["parked"]:
        st.markdown("**Parked stock** (a region holding a product it isn't selling: lower that target)")
        table([{"region": p_["region"], "product": p_["name"], "units": p_["stock"], "days of its sales": p_["days"],
                "sold there, last 10 days": p_["sold_10d"], "value €": p_["value"],
                "short elsewhere": ", ".join(p_["short_in"])} for p_ in bc["parked"]],
              styler=lambda d: ui.style_cells(d, {"sold there, last 10 days": lambda v, r: "critical" if v == 0 else "medium"}))
    st.caption("Round-break check: " + bc["text"] + " Simulation on Dec 1's demand: holding no excess at the breaks pays; "
               "emptying the shelves to dodge a flood doesn't.")
    cs = tp["central_sales"]
    st.subheader(f"Sales from the main warehouse (Sloc 03): {cs['advice']}")
    st.caption(cs["why"] + " " + cs["note"])
    st.caption("Why trucks every 2 days: across 14 profitable team-games, more trucks went with MORE profit (empty "
               "shelves were the biggest loss); the simulation on all four games' demand agrees (3 days loses ~€7k).")

with tab(t_buy, "Buying"):
    (st.error if pp["order_today"] else st.subheader)(("ORDER TODAY: " if pp["order_today"] else "") + pp["why"])
    st.caption(f"Rhythm: one full PO every {pp['po_cycle_days']} days "
               + ("(auto: about 2,000 units of demand per PO) " if S.rules.po_auto else "")
               + f"from your last PO (day {pp['last_po_day'] or '—'}), "
               f"placed the day before a truck day. Next: day {pp['next_po_day']}. Last useful PO day: "
               f"{pp['last_useful_po_day']}. " + pp["how"])
    if pp["pending_pos"]:
        st.info("Counted as on order until the feed shows them: " + "; ".join(
            f"day {e['day']} ({sum(e['qty'].values()):,} units)" for e in pp["pending_pos"]))
    for vc in engine.vendor_check(state, days=50):
        st.error(f"Day {vc['day']}: {vc['units']:,} units went to {vc['vendor']} ({', '.join(vc['products'])}), "
                 f"≈ €{vc['extra_eur']:,} more than V04. Check the vendor before ME59N.")
    st.markdown("**Vendor decision (make it before MD01)**")
    st.markdown(ui.vendor_strip(vd, wrong_v), unsafe_allow_html=True)
    st.caption(vd["why"] + " Supplier Disruption on V04 (+2.5 kg a unit, Dec 2) is the one case that can flip it: "
               "the Disruptions tab shows the new break-even. The verdict line includes the PO fees; the 'cheaper per "
               "unit' column does not.")
    table(vd["rows"], styler=lambda d: ui.style_cells(d, {"cheaper per unit": lambda v, r: "ok" if v == "V04" else "high"}))
    copy_boxes("Copy for MD61", [("MD61 target (type this)", [x["md61_target"] for x in pp["rows"]]),
                                 ("MRP will order", [x["order_qty"] for x in pp["rows"]])],
               "MD61 holds the TARGET stock; MRP (MD01) orders target − (stock + on order); ME59N makes one PO per vendor.")
    brow = [{"product": x["name"], "MD61 target": x["md61_target"], "orders": x["order_qty"], "vendor": x["vendor"],
             "note": "not selling: skip" if x.get("not_selling") else "",
             "stock": x["stock_now"], "on order": x["on_order"], "demand/day": x["demand_per_day"],
             "plan price €": x["plan_price"], "days of cover": x["cover_days"],
             "runs out first?": "YES" if x["order_now"] else ""} for x in pp["rows"]]
    table(brow, styler=lambda d: ui.style_cells(d, {
        "vendor": lambda v, r: "critical" if v != "V04" else "ok",
        "note": lambda v, r: "high" if v else "",
        "runs out first?": lambda v, r: "critical" if v else "",
        "days of cover": lambda v, r: "critical" if v is not None and v < 2 else "medium" if v is not None and v < 4 else ""}))
    st.write(f"Peak stock after delivery ≈ **{pp['projected_peak_stock']:,}** of 4,000"
             + (f" · trimmed: {', '.join(pp['trimmed_to_fit_storage'])}" if pp["trimmed_to_fit_storage"] else ""))
    st.write(f"PO value ≈ €{pp['po_value']:,} · cash after bills ≈ €{pp['cash_after_bills']:,}")
    if pp["cash_warning"]:
        st.warning("Cash may go negative: that lowers the credit rating for the rest of the game.")
    if pp["end_game"]:
        st.info("End of game: order only what can still sell (plus ~1 day). Extra stock is valued at cost, but its PO fee "
                "and carbon are wasted.")

with tab(t_mis, "Mistakes"):
    st.caption("What has cost us money so far in this game, worst first. Built from the feed, so it also works on any "
               "saved game (pick one in the sidebar). " + mk["note"])
    if not mk["items"]:
        st.success("Nothing found yet.")
    for x in mk["items"]:
        st.markdown(f"<div class='sevrow' style='--c:{ui.SEV_SOLID[x['severity']]}'><div class='e'>€{x['eur']:,}<br>"
                    f"<span class='pill {x['severity']}'>{ui.SEV_LABEL[x['severity']]}</span></div><div class='b'>"
                    f"<b>{html.escape(x['title'])}</b><div class='d'>{html.escape(x['detail'])}</div>"
                    f"<div class='f'>Fix: {html.escape(x['fix'])}</div></div></div>", unsafe_allow_html=True)
    if mk["items"]:
        st.write(f"**Total ≈ €{mk['total_eur']:,}** (≈ €{mk['valuation_eur']:,} of valuation if all of it were avoidable). "
                 "The lost-sales items are estimates; the V08, truck, storage and PO items are exact fees and prices.")

with tab(t_plan, "Demand plan"):
    st.caption("For the demand planner: what customers want, where, at what price; whether it fits in 4,000 units; and "
               "which ordering/trucking rhythm and margin pay best from today to the end (simulated 150 times).")
    run_sims = st.toggle("Run the rest-of-game simulations (≈1 s)", True, key="plan_sims")
    dp = planner.demand_plan(state, simulate_policies=run_sims)
    cap = dp["capacity"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Demand at planned prices", f"{cap['demand_per_day']:,}/day", help="All products, all regions.")
    m2.metric("4,000 units can keep stocked", f"~{cap['sustainable_per_day']:,}/day")
    m3.metric("Peak after next PO", f"{cap['peak_after_next_po']:,}", f"{cap['days_of_stock_at_peak']} days of stock",
              delta_color="off")
    m4.metric("Market vs four practice games", f"×{dp['market_level_vs_rehearsals']}",
              help="Learned from all products at once: >1 means customers here buy more than our practice games.")
    st.caption(cap["verdict"] + f" Each €1 of price changes units by about {dp['units_lost_per_eur_pct']}%.")
    st.markdown("**Demand by product and region** (units/day at the price customers will see)")
    table([{"product": r_["name"], "plan price €": r_["planned_price"], "target €": r_["target_price"],
            "North": r_["N_per_day"], "South": r_["S_per_day"], "West": r_["W_per_day"], "total/day": r_["total_per_day"],
            "share of units %": r_["share_of_units_pct"],
            "split N/S/W %": "/".join(str(r_["region_split_pct"][g]) for g in ("N", "S", "W")),
            "profit/day €": r_["profit_per_day"], "based on": r_["N_source"]} for r_ in dp["products"]],
          styler=lambda d: ui.style_cells(d, {}))
    mc = engine.market_check(state)
    st.markdown("**Market check: what every team's sales say** (Market table, every 5 days)")
    if not mc["available"]:
        st.caption(mc["why"])
    else:
        (st.success if not any(n_["level"] == "do" for n_ in mc["notes"]) else st.warning)(
            f"{mc['verdict']} ({mc['days_covered']}, about {mc['market_units_per_day']:,} units/day across the market.)")
        for n_ in mc["notes"]:
            st.write("• " + n_["text"])
        table([{k_: v_ for k_, v_ in r_.items() if k_ != "product"} for r_ in mc["rows"]],
              styler=lambda d: ui.style_cells(d, {"region shift": lambda v, r: ui.scale(v, 15, 35)}))
        st.caption(mc["how"])
    if run_sims and dp.get("policies", {}).get("rows"):
        pol = dp["policies"]
        st.markdown("**Ordering and trucking rhythm, today to the end of the game**")
        st.write(pol["note"])
        best_p = pol["rows"][0]["profit"] if pol["rows"] else 0
        table([{"PO every (days)": x["po_every"], "truck every (days)": x["truck_every"], "": "← current" if x["current"] else "",
                "profit to the end €": x["profit"], "vs best €": x["profit"] - best_p, "bad-luck case €": x["profit_low"],
                "fill rate %": x["fill_pct"], "empty shelves %": x["empty_shelf_pct"], "peak stock": x["peak_stock"],
                "POs": x["pos"], "trucks": x["trucks"], "kg CO2e/unit": x["kg_per_unit"]} for x in pol["rows"]],
              styler=lambda d: ui.style_cells(d, {"vs best €": lambda v, r: ui.scale(-v, 0, 8000)}))
        st.markdown("**Margin per unit (same euros on every product), today to the end**")
        best_m = max((m_["profit"] for m_ in dp["margins"]), default=0)
        table([{"margin over full cost €": m_["margin_eur"], "profit to the end €": m_["profit"],
                "units/day": m_["units_per_day"], "fill rate %": m_["fill_pct"], "kg CO2e/unit": m_["kg_per_unit"],
                "": "← current setting" if abs(m_["margin_eur"] - S.rules.target_margin_eur) < 0.01 else ""}
               for m_ in dp["margins"]],
              styler=lambda d: ui.style_cells(d, {"profit to the end €": lambda v, r: ui.scale(best_m - v, 0, 6000)}))
        st.caption("Simulated with today's stock, open POs and demand estimate; a delivery reaches the regions on the next "
                   "day's truck. Compare rows, not exact euros: real execution and disruptions move the numbers.")
    with st.expander("What four practice games taught us (Nov 25 and 27)"):
        st.markdown(
            "- **Customers react to euros, not percent:** about −16% units per €1 above list, every product, every game.\n"
            "- **Rivals' prices barely matter:** a rival €10 cheaper cost us ~10-14% of units. Fire-sellers lose money; "
            "don't follow them.\n"
            "- **Regions differ the same way every game:** Milk and Ice Cream North; Yoghurt and Cream South; Cheese West.\n"
            "- **Empty shelves decide games** (correlation with profit −0.72 across 14 team-games). In game 4, 77% of ours "
            "happened while the main warehouse had the product: targets too low or not retyped.\n"
            "- **V08 costs ~5% more per unit:** game 4 paid €6,267 extra for it, most of the €7,579 gap to the winner.\n"
            "- **PO every 4 days, trucks every 2:** best in simulation on all four games' demand.\n"
            "Details and sources: docs/DEMAND_PLANNING.md.")

with tab(t_review, "Game review"):
    st.caption("After each practice game: load the exported file (all teams, one sheet per table) and compare every "
               "active team, or line several games up for our team.")
    view = st.radio("Review", ["One game, every team", "Several games, our team"], horizontal=True, key="rev_view")
    rteam = st.text_input("Our team in those games", S.rules.team, max_chars=1, key="rev_team").upper() or S.rules.team
    if view.startswith("One"):
        src_ = st.radio("Game", ["This game (current data)", "A saved / uploaded file"], horizontal=True, key="rev_src")
        rev_frames = frames
        if not src_.startswith("This"):
            nm, raw = choose_workbook("review")
            rev_frames = file_frames(raw) if raw is not None else None
        if rev_frames is not None:
            rv = review.review(rev_frames, S, rteam)
            if not rv["teams"]:
                st.info("No active teams found (the file needs Sales, Purchase_Orders and Stock_Transfers for all teams).")
            else:
                nice = {"team": "team", "profit": "profit €", "valuation": "valuation €", "profit_day10": "profit by day 10 €",
                        "units": "units", "gross_margin_pct": "gross margin %", "price_vs_market_pct": "price vs market %",
                        "empty_shelf_pct": "empty shelves %", "empty_main_had_it_pct": "…while 03 had it %",
                        "v08_unit_pct": "V08 units %", "v08_extra_eur": "V08 extra €", "pos": "POs", "units_per_po": "units/PO",
                        "trucks": "trucks", "small_trucks": "trucks <100", "units_per_truck": "units/truck",
                        "main_wh_orders": "main-wh orders", "overflow_fees": "over-4,000 fees €", "kg_per_unit": "kg CO2e/unit",
                        "price_changes": "price changes", "no_sale_days": "days with no sales"}
                df_ = pd.DataFrame(rv["teams"])
                df_ = df_[[c for c in nice if c in df_]].rename(columns=nice)
                st.dataframe(ui.style_cells(df_, {
                    "team": lambda v, r: "ok" if v == rteam else "",
                    "profit €": lambda v, r: "ok" if v is not None and v > 0 else "critical",
                    "empty shelves %": lambda v, r: ui.scale(v, 10, 40),
                    "…while 03 had it %": lambda v, r: ui.scale(v, 30, 80),
                    "V08 units %": lambda v, r: ui.scale(v, 0, 30),
                    "V08 extra €": lambda v, r: ui.scale(v, 0, 5000),
                    "trucks <100": lambda v, r: ui.scale(v, 3, 25),
                    "over-4,000 fees €": lambda v, r: ui.scale(v, 0, 3000),
                    "kg CO2e/unit": lambda v, r: ui.scale(v, 3.0, 4.5)}), hide_index=True, width="stretch")
                st.markdown(ui.legend(), unsafe_allow_html=True)
                st.subheader(f"Lessons for Team {rv['our_team']}")
                for l_ in rv["lessons"]:
                    st.write("• " + l_)
                st.caption(rv["note"])
    else:
        hist = [g for g in workbook_choices() if g.parent.name == S.history_dir.name]
        picks = st.multiselect("Games", [g.name for g in hist], default=[g.name for g in hist][:6], key="rev_multi")
        if picks:
            games = {nm_: file_frames((S.history_dir / nm_).read_bytes()) for nm_ in picks}
            cg = pd.DataFrame(review.compare_games(games, S, rteam))
            if cg.empty:
                st.info(f"Team {rteam} isn't active in those files.")
            else:
                st.dataframe(ui.style_cells(cg, {
                    "rank": lambda v, r: "ok" if v == 1 else "medium" if v == 2 else "high",
                    "gap_to_winner": lambda v, r: ui.scale(v, 0, 20000),
                    "empty_shelf_pct": lambda v, r: ui.scale(v, 10, 40),
                    "empty_main_had_it_pct": lambda v, r: ui.scale(v, 30, 80),
                    "v08_unit_pct": lambda v, r: ui.scale(v, 0, 30),
                    "small_trucks": lambda v, r: ui.scale(v, 3, 25),
                    "kg_per_unit": lambda v, r: ui.scale(v, 3.0, 4.5)}), hide_index=True, width="stretch")
                st.markdown(ui.legend(), unsafe_allow_html=True)

with tab(t_sup, "Suppliers & carbon"):
    sp = engine.supplier_table(state)
    st.subheader(f"V04 vs V08 at €{sp['tax_now']:.2f}/kg")
    st.caption(sp["how_to_read"])
    table([{"product": x["name"], "V04 all-in €": x["V04_all_in"], "V08 all-in €": x["V08_all_in"],
            "cheaper per unit": x["cheaper_per_unit"], "saving/unit €": x["saving_per_unit"],
            "V08 wins above tax €/kg": x["break_even_tax"], "recommended": x["recommended"]} for x in sp["products"]],
          styler=lambda d: ui.style_cells(d, {"recommended": lambda v, r: "ok" if v == "V04" else "medium"}))
    st.write(f"PO cost incl. carbon: V04 €{sp['po_cost']['V04']:,.0f} · V08 €{sp['po_cost']['V08']:,.0f}. "
             f"Cycle plan: **{sp['cycle_plan']['best']}**.")
    cr = engine.carbon_report(state)
    st.subheader("Carbon")
    st.caption(cr["source"])
    st.write(f"{cr['kg_last_5_days']:,} kg CO2e in the last 5 days (≈ €{cr['tax_last_5_days']:,} tax)"
             + (f" · {cr['kg_per_unit_sold']} kg per unit sold" if cr["kg_per_unit_sold"] else ""))
    if cr.get("main_lever"):
        st.info("**Biggest lever:** " + cr["main_lever"])
    if cr.get("game_breakdown"):
        st.caption("Whole game so far" + (f" · {cr['kg_per_unit_game']} kg per unit sold" if cr.get("kg_per_unit_game") else ""))
        table([{"source": g["source"], "kg": g["kg"], "share %": g["share_pct"], "can we change it?": g["controllable"]}
               for g in cr["game_breakdown"]])
    with st.expander("This round / today by activity"):
        table(cr["by_activity"])
    for lv in cr["levers"]:
        st.write("• " + lv)
    st.caption(cr["greener_pays"])

with tab(t_dis, "Disruptions"):
    ds = engine.disruption_status(state)
    for c_ in ds["clashes"]:
        st.warning(c_)
    for e in [e for e in ds["detected"] if e.get("new") and e["type"] != "data_breach"]:
        st.error(f"NEW: {e['text']}  \nFirst move: {e['first_move']}")
    if not ds["active"]:
        st.info("No disruption in force. The co-pilot reads the feed every update and adds what it finds by itself. "
                "AI Innovation leaves no trace in the data: pick it in the sidebar if it is announced.")
    for c in sorted(ds["active"], key=lambda x: -int(x.get("day") or 0)):
        if c["type"] == "data_breach" and mode != LIVE:
            continue
        with st.container(border=True):
            st.markdown(f"**{c['active']}**" + ("" if c.get("sure", True) else "  ·  *not sure yet: check*"))
            if c.get("evidence"):
                st.caption("What the feed shows: " + c["evidence"])
            st.write(c["changes"])
            for m in c["first_moves"] or []:
                st.write("☐ " + m)
            st.caption("Watch: " + (c["watch"] or ""))
    dc2 = engine.disruption_costs(state)
    if dc2.get("available") and dc2["rows"]:
        st.subheader("What they have cost us so far")
        st.caption(dc2["how"])
        table([{"disruption": r_["disruption"], "cost €": r_["eur"], "what": r_.get("kind", "carbon tax"),
                "≈ final valuation €": r_["final_valuation_eur"]} for r_ in dc2["rows"]],
              styler=lambda d: ui.style_cells(d, {}))
    if ds["timeline"]:
        with st.expander("When each one first showed in the feed"):
            table([{"day": t_["day"], "what": t_["what"], "evidence": t_["evidence"]} for t_ in ds["timeline"]])
    with st.expander("Carbon values the co-pilot is using now (measured in the feed where it could)"):
        ef = ds["effective"]
        st.write(f"Tax €{ef['tax']:.2f}/kg · each truck {ef['transfer_kg']:.0f} kg · each main-warehouse order "
                 f"{ef['central_kg']:.0f} kg · each delivery V04 {ef['po_kg']['V04']:.0f} kg / V08 {ef['po_kg']['V08']:.0f} kg")
        table([{"supplier": v_, **{NAMES[k]: ef["unit_kg"][v_][k] for k in PRODUCT_KEYS}} for v_ in ("V04", "V08")])
        st.caption("Measured this round: " + (", ".join(ds["measured_used"]) or "nothing yet (textbook values)") + ". "
                   + " ".join(ds["notes"]))
    st.subheader("If it hit right now: what it would cost us")
    imp = ds["impacts_if_hit_now"]
    cs_ = imp["cold_spell"]
    st.write(f"**Cold Spell:** +€{cs_['extra_cost_per_unit']:.2f} per unit on the 2 products hit; share of today's margin: "
             + ", ".join(f"{k} {v}%" for k, v in cs_["share_of_margin"].items() if v is not None) + ".")
    cd = imp["carbon_decree"]
    st.write(f"**Carbon Decree:** tax → €{cd['new_tax']:.2f}/kg"
             + (f", about €{cd['extra_tax_per_day']:,}/day more tax at our current carbon." if cd["extra_tax_per_day"] else "."))
    st.write("**Supplier Disruption at V04:** V08 becomes cheaper per unit above these taxes: "
             + ", ".join(f"{k} €{v}" for k, v in imp["supplier"]["if_V04_hit_switch_to_V08_above_tax"].items()))
    hg = imp["hub_gridlock"]
    st.write(f"**Hub Gridlock:** one central order €{hg['central_order_cost']:.0f}, one truck €{hg['truck_cost']:.0f}.")
    st.write(f"**System Glitch:** a €5,000 report ≈ €{imp['system_glitch']['valuation_impact']:,} of valuation. Use OData instead.")
    st.write("**Flash Flood:** stock value at risk now: " +
             ", ".join(f"{k} €{v:,}" for k, v in imp["flash_flood"]["stock_value_at_risk"].items()))
    with st.expander("All 8 disruption cards (deck slides 7-22)"):
        for key, info in CATALOG.items():
            st.markdown(f"**{info['name']}**: {info['changes']}")
            for m in info["first_moves"]:
                st.write("☐ " + m)

with tab(t_comp, "Competitors"):
    from copilot import competitors as comp_
    cs_ = comp_.summary(state)
    if not cs_["available"]:
        st.info(cs_["message"])
        st.caption("To practise this view: Saved game → any file in history/ (exports show all teams).")
    else:
        st.subheader(f"We're #{cs_['our_rank'] or '—'} of {cs_['active']} active teams"
                     + (f" ({', '.join(cs_['inactive'])} not playing)" if cs_["inactive"] else ""))
        for t_ in cs_["todo"]:
            st.markdown(f"<div class='takeaway'>{html.escape(t_)}</div>", unsafe_allow_html=True)
        cc1, cc2 = st.columns([3, 2])
        with cc1:
            st.caption("Valuation by team")
            chart(ui.hbars(cs_["chart"], "team", "valuation", highlight="ours", fmt=",.0f"))
        with cc2:
            st.caption("Carbon tax paid so far")
            chart(ui.hbars([{"team": f"Team {c['team']}" + (" (us)" if c["ours"] else ""), "carbon_tax": c["carbon_tax"] or 0,
                             "ours": c["ours"]} for c in cs_["cards"]], "team", "carbon_tax", color="#DC9B04",
                           highlight="ours"))
        table([{"rank": c["rank"], "team": c["team"] + (" (us)" if c["ours"] else ""),
                "valuation": ui.short_eur(c["valuation"]), "profit": ui.short_eur(c["profit"]),
                "units/day": c["units_per_day"], "margin % before carbon": c["margin_pct"], "kg CO2e/unit": c["kg_per_unit"],
                "carbon tax": ui.short_eur(c["carbon_tax"]), "supplier": c["supplier"] or "—",
                "trucks (10 days)": c["trucks_10d"], "empty shelves now": c["empty_shelves"]} for c in cs_["cards"]],
              styler=lambda d: ui.style_cells(d, {"team": lambda v, r: "ok" if "(us)" in str(v) else ""}))
        st.caption("Units/day = last 5 days. Margin (sales minus purchase cost), kg CO2e per unit and carbon tax = whole "
                   "game so far. The game's own gross margin also takes off the carbon on operations.")
        with st.expander("Prices by product: ours vs the rivals"):
            st.caption(f"Average sold price over the last {cs_['window_days']} days.")
            table([{"product": p_["name"], "ours €": p_["our_price"], "rivals median €": p_["rivals_median"],
                    "cheapest €": p_["rivals_min"], "cheapest team": p_["cheapest_rival"], "dearest €": p_["rivals_max"],
                    "our full cost €": p_["our_true_cost"]} for p_ in cs_["products"]],
                  styler=lambda d: ui.style_cells(d, {"cheapest €": lambda v, r: "high" if v is not None and r["our full cost €"]
                                                     is not None and v < r["our full cost €"] else ""}))
        if cs_["gaps"]:
            with st.expander(f"Gaps: where most rivals are out of stock ({len(cs_['gaps'])})"):
                table([{"product": g["product"], "region": g["region"], "rivals out": ", ".join(g["rivals_out"]),
                        "of": g["rivals_total"]} for g in cs_["gaps"]])
        with st.expander("Every number, every team (the full breach table)"):
            tdf = pd.DataFrame(cs_["full_rows"])
            nice = {f"price_{k}": f"{NAMES[k]} €" for k in PRODUCT_KEYS}
            cols = ["team", "valuation", "profit", "rating", "units_per_day", "revenue_share", "gross_margin_pct",
                    "central_share", "share_N", "share_S", "share_W", "share_V08", "pos_last_10d", "trucks_last_10d",
                    "kg_per_unit", "stock_total", "regional_stockouts"] + list(nice)
            st.dataframe(tdf[[c for c in cols if c in tdf]].rename(columns=nice), hide_index=True, width="stretch")

with tab(t_test, "Price tests"):
    pt_ = engine.price_test_table(state)
    st.caption(pt_["how"])
    if pt_["tests"]:
        table([{"product": e["name"], "day": e["day"], "price": f"€{e['old_price']} → €{e['new_price']}",
                "change %": e["change_pct"], "units/day before": e["units_before"], "after": e["units_after"],
                "others moved %": e["control_change_pct"], "adjusted units %": e["adjusted_units_change_pct"],
                "profit/day before €": e["profit_day_before"], "after €": e["profit_day_after"],
                "verdict": e["verdict"]} for e in pt_["tests"]],
              styler=lambda d: ui.style_cells(d, {"verdict": lambda v, r: "ok" if v == "better" else "high" if v == "worse" else ""}))
    else:
        st.info("No price changes yet.")
    st.subheader("What we've learned about each product")
    table([{"product": NAMES[k], "sensitivity": m["sensitivity"], "source": m["source"], "quality": m["quality"],
            "days used": m["n"], "fit r²": m["r2"]} for k, m in pt_["models"].items()])

with tab(t_rep, "Report"):
    with st.expander("Playing alone? The 1-minute routine (fewest screens)", expanded=False):
        cs0 = engine.central_sales_advice(state)
        st.markdown(
            "1. **Day 1:** VK32 → the target prices. MD61 → MD01 → ME59N with the Buying numbers (Milk and Yoghurt heavy, "
            "never a flat amount per product; vendor V04). ZMB1B → Pull, every "
            f"{S.rules.transfer_interval} days, every product in every region. Direct sales from 03: {cs0['advice']}. "
            "Press the three 'I did it' buttons.\n"
            "2. **Every day:** read the three cards at the top. Grey/green = leave it. Red/orange = type exactly what it says.\n"
            f"3. **PO days only** (every {pp['po_cycle_days']} days, next: day {pp['next_po_day']}): one full PO, then "
            "'I placed this PO'. Never a second one the same day.\n"
            "4. **ZMB1B:** retype only cells marked CHANGE and regions that are empty while 03 has stock.\n"
            "5. **Prices:** VK32 only on a signal. Never twice in one day (the timer counts your changes).\n"
            "6. **Round break:** add the disruptor in the sidebar, check the carbon price, look at the Mistakes tab.")
    rep = status_report(state)
    st.download_button("Download today's status report (.md)", rep, file_name=f"team{state.team}_day{state.day:02d}_status.md")
    g1, g2 = st.columns(2)
    vs = state.valuation_series()
    if not vs.empty and "valuation" in vs:
        g1.caption("Valuation by day")
        g1.line_chart(vs.set_index("day")[["valuation"]])
    h = state.price_history
    if not h.empty:
        g2.caption("Units sold per day, by product")
        g2.bar_chart(h.pivot_table(index="day", columns="product", values="qty", aggfunc="sum").rename(columns=NAMES))
    st.markdown(rep)

with tab(t_log, "Decision log"):
    st.caption("The guide's advice for any AI: note what it suggested, what you decided, and what happened (p.34).")
    log_path = S.history_dir / "decision_log.csv"
    with st.form("log", clear_on_submit=True):
        adv = st.text_input("What the co-pilot suggested", rules_line)
        dec = st.radio("We…", ["followed it", "adjusted it", "rejected it"], horizontal=True)
        note = st.text_input("What we did / why")
        if st.form_submit_button("Add to log"):
            log_path.parent.mkdir(parents=True, exist_ok=True)
            new = not log_path.exists()
            with log_path.open("a", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                if new:
                    w.writerow(["time", "day", "suggestion", "decision", "note"])
                w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), state.day, adv, dec, note])
            st.success("Logged.")
    if log_path.exists():
        st.dataframe(pd.read_csv(log_path), hide_index=True, width="stretch")
    if LEDGER_ON and led.get("actions"):
        st.caption("Changes you marked as typed in SAP (this game)")
        st.dataframe(pd.DataFrame(led["actions"][-30:]), hide_index=True, width="stretch")

with tab(t_data, "Data check"):
    st.caption("What the co-pilot found in the feed. Missing fields can be mapped in config.yaml under columns:.")
    rows = []
    for entity, info in state.schema.items():
        found = [f for f, c in info["fields"].items() if c]
        miss = [f for f, c in info["fields"].items() if not c]
        rows.append({"table": entity, "found as": info["source"] or "— not in feed", "rows": info["rows"],
                     "fields found": ", ".join(f"{f}={info['fields'][f]}" for f in found), "missing": ", ".join(miss)})
    table(rows, styler=lambda d: ui.style_cells(d, {"found as": lambda v, r: "high" if str(v).startswith("—") else ""}))
    st.write(f"Teams in the feed: {', '.join(state.teams) or '—'} · our team: {state.team} · "
             f"data: {'SIMULATED' if state.demo else 'real/saved'}")
    if missing_logos:
        st.caption("Header logos: put the official files in the assets folder as " + " and ".join(missing_logos)
                   + " (PNG or SVG, about 120 px high). Until then the header shows the names.")
    if mode == LIVE and getattr(feed.source, "missing", None):
        st.write("Tables this server doesn't have: " + ", ".join(sorted(feed.source.missing)))
    rules_df = next((frames.get(n) for n in ("Current_Game_Rules",) if frames.get(n) is not None
                     and not frames[n].empty), None)
    if rules_df is not None:
        st.markdown("**The game's own rules (Current_Game_Rules)**")
        st.dataframe(rules_df.drop(columns=[c for c in ("ROW_ID", "DATA_SOURCE") if c in rules_df]), hide_index=True,
                     width="stretch", height=260)

with tab(t_ask, "Ask"):
    if not S.has_chat_key():
        st.info(f"To chat, add your free key to .env as {S.chat_key_name()}= (see README). Every other tab works without it.")
    else:
        if "bot" not in ss:
            from copilot.agent import Copilot
            ss.bot = Copilot(S, current_state, load_notes(S.memory_dir), load_history(S.history_dir, S))
            ss.chat = []
        ss.bot.get_state = current_state
        st.caption(f"AI: {S.provider} · {S.chat_model()}. Form your own view first, then compare (guide p.33).")
        if st.button("Test the AI connection", help="Checks the key and finds a free model that answers (1-4 calls)."):
            from copilot.agent import test_ai

            with st.spinner("Asking Google..."):
                r = test_ai(S)
            if r["working"]:
                extra = "" if r["working"] == r["chosen_model"] else f" Add COPILOT_MODEL={r['working']} to .env to use it by default."
                st.success(f"Working: {r['working']} · key type: {r.get('key_type')}.{extra}")
            else:
                st.error(r.get("key_problem") or "No model answered: " + "; ".join(
                    f"{t['model']}: {t.get('error', '')[:80]}" for t in r["tried"]))
        quick = st.columns(5)
        presets = [("What now?", "What exactly should we type in SAP right now? Give transaction, field and value."),
                   ("Order?", "Should we place a PO now? Give the MD61 numbers for every product."),
                   ("Transfers?", "Which ZMB1B Pull targets should we change, if any? Give the numbers."),
                   ("Mistakes?", "What has cost us the most money so far in this game, and what do we change today?"),
                   ("Disruption?", "A disruption just hit. What do we do in the next 5 minutes, with numbers?")]
        clicked = next((full for (label, full), col in zip(presets, quick)
                        if col.button(label, width="stretch", help=full)), None)
        q = st.chat_input("Ask about the game") or clicked
        if q:
            with st.spinner("Reading the game..."):
                res = ss.bot.ask(q)
            ss.chat.append((q, res["answer"], res["tool_calls"]))
        for q_, a_, calls in reversed(ss.chat[-8:]):
            st.chat_message("user").write(q_)
            st.chat_message("assistant").write(a_ + (f"\n\n*used: {', '.join(calls)}*" if calls else ""))

if want_ai:
    from copilot.agent import daily_brief

    line, why = daily_brief(S, engine.brief_facts(state, snap, alerts))
    briefs[state.day] = line
    render_today(line or rules_line, "AI brief" if line else "rules", "" if line else f"AI brief skipped: {why}.")
