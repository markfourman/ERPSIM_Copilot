"""ERPsim Co-pilot, Manufacturing (muesli) edition.  Run:  streamlit run app.py   (or double-click start_copilot.cmd)"""
from __future__ import annotations

import html
import io
import time
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import streamlit as st

from copilot import alerts as alerts_mod
from copilot import bom, charts, conditions, dayone, demand, engine, ledger, market, report, review, strategy, ui
from copilot.config import CHANNELS, MATERIALS, ROOT, channels_for, load_settings
from copilot.live import LiveFeed, ReplayServer, alert_sound
from copilot.memory import load_history, load_notes
from copilot.model import GameState
from copilot.odata import DUPLICATES, OPTIONAL, REQUIRED, ExcelSource, ODataSource, cut_to_day

st.set_page_config(page_title="ERPsim Co-pilot · Manufacturing", layout="wide")
S0 = load_settings()
ss = st.session_state
LIVE, PRACTICE, PICK, UPLOAD = "Live OData feed", "Practice live (saved game)", "Saved game (pick a day)", "Upload a file…"
ASSETS = ROOT / "assets"

# ---------------------------------------------------------------- light / dark (remembered in history/ui_prefs.json)
PREFS = ledger.load_ui(S0.history_dir)
if "dark" not in ss:
    ss.dark = bool(PREFS.get("dark", True))
_want = "dark" if ss.dark else "light"
THEMES = {"light": {"base": "light", "primaryColor": "#2E6B5B", "backgroundColor": "#FFFFFF",
                    "secondaryBackgroundColor": "#EEF3F1", "textColor": "#1C2B33"},
          "dark": {"base": "dark", "primaryColor": "#4FB393", "backgroundColor": "#0F1418",
                   "secondaryBackgroundColor": "#1E262D", "textColor": "#E7ECF0"}}
try:
    if st._config.get_option("theme.base") != _want:      # the browser picks the theme up on the next run
        for k_, v_ in THEMES[_want].items():
            st._config.set_option(f"theme.{k_}", v_)
        st.rerun()
except Exception:  # noqa: BLE001 - older Streamlit: the page CSS below still follows the toggle
    pass
P = ui.palette(ss.dark)
st.markdown(ui.css(P), unsafe_allow_html=True)


def save_pref(key, value):
    prefs = ledger.load_ui(S0.history_dir)
    if prefs.get(key) != value:
        prefs[key] = value
        try:
            ledger.save_ui(S0.history_dir, prefs)
        except OSError:
            pass


def _toggle_theme():
    ss.dark = bool(ss.get("dark_toggle"))
    save_pref("dark", ss.dark)


# ---------------------------------------------------------------- helpers
@st.cache_data(show_spinner=False)
def file_frames(data: bytes) -> dict:
    return ExcelSource(io.BytesIO(data)).load()


def workbook_choices() -> list[Path]:
    found = []
    for folder in (S0.history_dir, ROOT / "sample_data"):
        if folder.exists():
            found += sorted(f for f in folder.glob("*.xlsx") if not f.name.startswith("~$"))
    return found


def choose_workbook(key: str, hint: str = "championship"):
    games = workbook_choices()
    labels = [f"{g.parent.name}/{g.name}" for g in games]
    default = next((i for i, l in enumerate(labels) if hint in l), 0)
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


def copy_boxes(title: str, boxes: list[tuple[str, list]], note: str = ""):
    """Columns of numbers to paste into SAP. Each box has a copy icon (top right, on hover)."""
    if title:
        st.markdown(f"**{title}**")
    cols = st.columns(len(boxes))
    for col, (label, values) in zip(cols, boxes):
        col.caption(label)
        col.code("\n".join(str(v) for v in values) or " ", language=None)
    if note:
        st.caption(note)


def card(col, title: str, tx: str, sev: str, pill: str, body: str):
    col.markdown(f"<div class='card-h'><span class='t'>{html.escape(title)}</span><span class='tx'>{html.escape(tx)}</span>"
                 f"<span class='pill {sev}'>{html.escape(pill)}</span></div><div class='card-b'>{body}</div>",
                 unsafe_allow_html=True)


def rows_html(rows: list[tuple]) -> str:
    out = "".join(f"<tr><td>{html.escape(str(a))}</td><td class='n{' chg' if hl else ''}'>{html.escape(str(b))}</td></tr>"
                  for a, b, hl in rows)
    return f"<table>{out}</table>"


def table(rows, styler=None, **kw):
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    st.dataframe(styler(df) if styler else df, hide_index=True, width="stretch", **kw)
    return df


def nice(rows, money=(), money2=(), pct=(), whole=(), rename=None, drop=()):
    """Easy-to-read table: €M / € / % / whole numbers, friendly column names, blanks instead of None."""
    df = (rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)).copy()
    df = df.drop(columns=[c for c in drop if c in df])

    def f(fmt):
        return lambda v: "" if v is None or (isinstance(v, float) and v != v) else fmt(v)
    for c in money:
        if c in df:
            df[c] = df[c].map(f(lambda v: f"€{v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"€{v:,.0f}"))
    for c in money2:
        if c in df:
            df[c] = df[c].map(f(lambda v: f"€{v:,.2f}"))
    for c in pct:
        if c in df:
            df[c] = df[c].map(f(lambda v: f"{v:.0%}"))
    for c in whole:
        if c in df:
            df[c] = df[c].map(f(lambda v: f"{v:,.0f}"))
    df = df.astype(object).where(df.notna(), "")
    df = df.map(lambda v: (f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip("."))
                if isinstance(v, float) else v)   # no 17.100000 in tables
    if rename:
        df = df.rename(columns=rename)
    return df.rename(columns=lambda c: str(c).replace("_", " "))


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


def chart(ch, numbers: pd.DataFrame | None = None, caption: str = ""):
    """An Altair chart with a 'Show the numbers' table under it."""
    st.altair_chart(ch, width="stretch", theme="streamlit")
    if caption:
        st.caption(caption)
    if numbers is not None:
        with st.expander("Show the numbers"):
            st.dataframe(numbers, hide_index=True, width="stretch")


eur = lambda x: "—" if x is None else (f"€{x / 1e6:,.2f}M" if abs(x) >= 1e6 else f"€{x:,.0f}")


def ago(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


def live_bar(feed: LiveFeed, every: float, err: str) -> str:
    now = time.time()
    parts = [f"<b>{'PRACTICE' if feed.replay else 'LIVE'}</b>", f"day {feed.day}"]
    if feed.day_seen_at:
        parts.append(f"new data {ago(now - feed.day_seen_at)} ago")
    parts.append(f"checking every {every:.0f} s")
    s = feed.stats
    if s["kind"]:
        parts.append(f"last download: {s['requests']} requests, {max(1, round(s['bytes'] / 1000))} KB")
    stale = bool(err) or (feed.last_ok is not None and now - feed.last_ok > max(20.0, 3 * every))
    text = " · ".join(parts)
    if err:
        text += (f"<br><span style='color:#D92D20'>Can't reach the game server ({html.escape(err[:140])}). "
                 "Showing the last data and retrying.</span>")
    return f"<div class='livebar'><span class='dot' style='background:{'#D92D20' if stale else '#12B76A'}'></span>{text}</div>"


# ---------------------------------------------------------------- sidebar: data source
with st.sidebar:
    st.subheader("Game data")
    mode = st.radio("Source", [LIVE, PRACTICE, PICK], index=0 if S0.odata_url else 2, label_visibility="collapsed",
                    help="Practice live plays a saved game day by day as if it were live. history/ holds your past games.")
    sound = ai_brief = False
    name = data = None
    every, pace, start, day_pick = 5.0, 30, 1, 25
    if mode == LIVE:
        url = st.text_input("OData URL", S0.odata_url, placeholder="https://clue.ucc.uwm.edu/odata/418")
        user = st.text_input("ERPsim user", S0.odata_user, placeholder="E_1")
        pwd = st.text_input("Password", S0.odata_password, type="password")
        every = st.slider("Check for a new game day every (seconds)", 3, 30, 5)
        day_secs = st.number_input("Seconds per game day (until measured)", 10, 600, int(ss.get("day_secs", S0.rules.seconds_per_day)), 5,
                                   help="The timer measures the real pace from the feed after two new days. "
                                        "The Nov 6 championship ran ≈ 45 s per day.")
        ss.day_secs = day_secs
        ready, feed_key, name = bool(url and user and pwd), (LIVE, url, user, pwd), url
    elif mode == PRACTICE:
        name, data = choose_workbook("practice")
        start = st.number_input("Start on day", 1, 79, 1)
        pace = st.slider("Seconds per game day", 5, 120, 30, help="20–30 s to rehearse the daily routine.")
        if st.button("Restart"):
            ss.restarts = ss.get("restarts", 0) + 1
        every = 2.0 if pace >= 10 else 1.0
        ready, feed_key = data is not None, (PRACTICE, name, start, pace, ss.get("restarts", 0))
    else:
        name, data = choose_workbook("pick")
        day_pick = st.slider("Replay day", 1, 80, 25)
        ready, feed_key = data is not None, (PICK, name)
    if mode != PICK:
        sound = st.toggle("Sound on urgent alerts", True, help="Click anywhere on the page once so the browser allows sound.")
        ai_brief = st.toggle("AI brief each new day", S0.has_chat_key(), disabled=not S0.has_chat_key(),
                             help=("One AI call per game day (fits the free tier)." if S0.has_chat_key()
                                   else f"Add {S0.chat_key_name()} to .env (edit_settings.cmd) to turn this on."))
    if st.button("Reload everything", help="Download the whole game again."):
        st.cache_data.clear()
        if "feed" in ss:
            ss.feed.reset()
    st.divider()
    st.subheader("Strategy")
    opts = strategy.options(S0)
    _sk = PREFS.get("strategy") if PREFS.get("strategy") in opts else strategy.default_key(S0)
    _labels = list(opts.values())
    _choice = st.selectbox("Which plan are we playing?", _labels, index=list(opts).index(_sk), key="strategy_pick",
                           label_visibility="collapsed")
    strat_key = list(opts)[_labels.index(_choice)]
    save_pref("strategy", strat_key)
    if strat_key in strategy.STRATEGIES:
        st.caption(strategy.STRATEGIES[strat_key]["why"])
    with st.expander("Planning settings (auto-detected)"):
        st.caption("Capacity and teams are read from the feed. Tick a box only to use your own number.")
        keep = set()
        own_cap = st.checkbox("Set capacity myself", key="own_cap")
        cap_in = st.number_input("Factory capacity (boxes/day)", 10000, 60000, int(S0.rules.capacity), 1000, disabled=not own_cap)
        own_teams = st.checkbox("Set number of teams myself", key="own_teams")
        teams_in = st.number_input("Teams playing", 1, 30, int(S0.teams_active), disabled=not own_teams)
        fg_lo, fg_hi = st.slider("Healthy finished-goods band (boxes)", 20000, 300000, (S0.rules.fg_low, S0.rules.fg_high), 10000)
        max_prod = st.number_input("Most products at once", 2, 8, int(S0.rules.max_products))
        d1_batches = st.number_input("Day-1 forecast: batches in all", 2, 16, int(S0.rules.day1_batches),
                                     help="8 batches of 48,000 = 16 days of work at 24,000/day (our day-1 routine).")

if not ready:
    st.markdown(f"<div class='hdr'><div><div class='title'>ERPsim Co-pilot · Manufacturing</div>"
                "<div class='subtitle'>Connect the live feed, or pick a saved game, in the sidebar.</div></div></div>",
                unsafe_allow_html=True)
    st.stop()

# ---------------------------------------------------------------- load the data
feed, new_day, first_view, peek = None, False, True, {}
if mode == PICK:
    try:
        frames = cut_to_day(file_frames(data), day_pick)
    except Exception as e:  # noqa: BLE001
        st.error(f"Could not read the game data: {e}")
        st.stop()
    replay_day = day_pick
else:
    if ss.get("feed_key") != feed_key:
        source = (ODataSource(url, user, pwd) if mode == LIVE
                  else ReplayServer(file_frames(data), start_day=start, seconds_per_day=pace))
        ss.feed, ss.feed_key, ss.shown_day, ss.briefs = LiveFeed(source), feed_key, None, {}
    feed = ss.feed
    if not feed.frames:
        try:
            with st.spinner("Downloading the whole game once. After this, only a tiny check until a new day arrives."):
                feed.check()
        except Exception as e:  # noqa: BLE001
            st.error(f"Could not read the game data: {e}")
            st.stop()
    first_view = ss.get("shown_day") is None
    new_day = feed.day != ss.get("shown_day")
    ss.shown_day = feed.day
    frames, replay_day = feed.frames, (feed.day if feed.replay else None)
    if not frames or feed.day < 1:
        peek = feed.peek()

# ---------------------------------------------------------------- settings: detected game conditions + the strategy
detect_frames = frames if frames else peek
cond = conditions.detect(detect_frames or {}, S0, day=replay_day)
if own_cap:
    cond["values"]["capacity"] = int(cap_in)
    keep.add("capacity")
if own_teams:
    cond["values"]["teams"] = int(teams_in)
S1 = conditions.apply(S0, cond)
S1.rules.fg_low, S1.rules.fg_high, S1.rules.max_products, S1.rules.day1_batches = fg_lo, fg_hi, int(max_prod), int(d1_batches)
probe = GameState(frames or {}, S1, replay_day=replay_day)
S = strategy.apply(S1, strat_key, probe)
S.detected = cond
state = GameState(frames or {}, S, replay_day=replay_day)
log = ledger.load_log(S.history_dir)
today_log = [e for e in log if e["day"] == state.day]

# ---------------------------------------------------------------- header (logos, title, theme)
h1, h2 = st.columns([5, 1], vertical_alignment="center")
logos, missing_logos = ui.logo_block(ASSETS)
team = cond["values"].get("team", "E")
h1.markdown(f"<div class='hdr'>{logos}<div><div class='title'>ERPsim Co-pilot · Manufacturing</div>"
            f"<div class='subtitle'>Team {html.escape(team)} · Manufacturing Extended, for game version 3 · advisory only: you make every SAP entry"
            "</div></div></div>", unsafe_allow_html=True)
h2.toggle("Dark mode", value=ss.dark, key="dark_toggle", on_change=_toggle_theme)


def chips_html() -> str:
    v = cond["values"]
    out = [f"<span class='chip'>Strategy <b>{html.escape(opts.get(strat_key, strat_key).split(':')[0].split('(')[0].strip())}</b></span>",
           f"<span class='chip'>Capacity <b>{S.rules.capacity:,}/day</b></span>",
           f"<span class='chip'>Setup <b>{S.rules.setup_hours:g} h</b></span>"]
    if v.get("market_week"):
        out.append(f"<span class='chip'>Market <b>€{v['market_week'] / 1e6:,.1f}M/week</b> · ≈ <b>{S.teams_active}</b> teams</span>")
    out.append(f"<span class='chip'>Recipes <b>{'from the game BOM' if v.get('recipes') else 'config / default'}</b></span>")
    out.append(f"<span class='chip'>Material prices <b>{html.escape(state.costs_from())}</b></span>")
    if v.get("version", "").startswith("Sustain"):
        out.append("<span class='chip warn'><b>Sustainability version</b> (CO₂ tracked)</span>")
    for c in (v.get("recipe_changes") or [])[-2:]:
        out.append(f"<span class='chip'>Recipe change day {c['day']}: <b>{html.escape(c['product'])}</b></span>")
    return "<div class='chips'>" + "".join(out) + "</div>"



def render_all_boms(key: str):
    """All 12 recipes at once: edit once on day 1, copy each into ZCS02, then leave them."""
    st.markdown("### All 12 recipes at once (ZCS02)")
    st.caption("Type your best recipe for every product here once, copy each block into ZCS02 on day 1, then forget about "
               "recipes and focus on production and materials. Starts from your saved recipes (config.yaml), else the game's.")
    prices = state.supplier_prices()
    ed = st.data_editor(bom.all_recipes_table(S), hide_index=True, width="stretch", disabled=["code", "product"],
                        key=f"allbom_{key}", column_config={m: st.column_config.NumberColumn(m, min_value=0.0, max_value=2.0,
                                                                                             step=0.01, format="%.3f")
                                                            for m in MATERIALS})
    recs = bom.table_to_recipes(ed)
    summary, warn = [], []
    for name, rec in recs.items():
        c_, _ = bom.recipe_cost(rec, prices)
        d_, _ = bom.recipe_cost(S.recipe(name), prices)
        summary.append({"product": name, "cost/box €": c_, "game's recipe now €": d_, "saves per batch €": round((d_ - c_) * S.rules.batch)})
        warn += [f"{name}: {w}" for w in bom.check_recipe(name, rec)]
    table(nice(summary, money2=("cost/box €", "game's recipe now €"), money=("saves per batch €",)))
    for w in warn:
        st.warning(w)
    cols = st.columns(4)
    for i, (name, rec) in enumerate(recs.items()):
        with cols[i % 4]:
            st.caption(f"{state.code(name)} {name}")
            _q, _o = bom.zcs02(rec)
            st.code(_q, language=None)
            st.caption("Rows: " + _o)
    allt = "\n\n".join(f"{state.code(n)} {n}\n" + "\n".join(f"{m}\t{r[m]:g}" for m in bom.zcs02(r)[1].split(" · ")) for n, r in recs.items())
    b1, b2 = st.columns(2)
    b1.download_button("Download all 12 (text)", allt, file_name="all_recipes_ZCS02.txt", width="stretch", key=f"dl_{key}")
    if b2.button("Save as my recipes (config.yaml)", width="stretch", key=f"save_{key}", disabled=bool(warn)):
        bom.save_recipes(ROOT / "config.yaml", recs)
        if mode != PICK:
            ledger.add_entry(S.history_dir, max(1, state.day), "ZCS02", "all 12 recipes saved")
        st.success("Saved. The day-1 plan, copy boxes and costs now use these recipes.")
        st.rerun()


def vk32_boxes(full: dict, changed: set, title: str):
    """Three copy boxes, one per VK32 channel screen, in that screen's row order."""
    st.markdown(f"**{title}**")
    cols = st.columns(3)
    for col, (ch, name) in zip(cols, ((10, "DC10 Hypermarket (F11–F16)"), (12, "DC12 Grocery chains (F01–F16)"),
                                      (14, "DC14 Indept. grocers (F01–F06)"))):
        q, cap = strategy.vk32_column(full, ch, changed)
        col.caption(name)
        col.code(q, language=None)
        col.caption(cap)
    st.caption("Open VK32 for each channel, click the first Amount cell, Ctrl+V: SAP fills down. Every row is filled "
               "(unchanged products keep today's price). ← marks a change.")


def zads_plan() -> pd.DataFrame:
    """12 products x North/South/West: the latest daily marketing amounts in the feed (0 where none)."""
    from copilot.config import DEFAULT_PRODUCTS
    me = (frames or {}).get("Marketing_Expenses")
    last = {}
    if me is not None and not me.empty and "AMOUNT" in me:
        x = me[me.SIM_ELAPSED_STEPS <= state.day]
        if not x.empty:
            x = x[x.SIM_ELAPSED_STEPS == x.SIM_ELAPSED_STEPS.max()]
            last = {(str(r.MATERIAL_NUMBER).split("-")[-1], str(r.AREA)): float(r.AMOUNT) for r in x.itertuples()}
    return pd.DataFrame([{"code": p["code"], "product": p["name"],
                          **{a: last.get((p["code"], a), 0.0) for a in ("North", "South", "West")}} for p in DEFAULT_PRODUCTS])


def render_zads(key: str):
    st.markdown("**ZADS: marketing plan (daily amounts)**")
    ed = st.data_editor(zads_plan(), hide_index=True, width="stretch", disabled=["code", "product"], key=f"zads_{key}",
                        column_config={a: st.column_config.NumberColumn(a, min_value=0, step=25, format="%d")
                                       for a in ("North", "South", "West")})
    block = "\n".join("\t".join(f"{int(v)}" for v in (r.North, r.South, r.West)) for r in ed.itertuples())
    st.code(block, language=None)
    tot = int(ed[["North", "South", "West"]].sum().sum())
    st.caption(f"12 rows (F01 … F16) × North, South, West, tab-separated. In ZADS click the F01 North cell, Ctrl+V: SAP fills "
               f"the whole grid. Daily total €{tot:,} (≈ €{tot * 5:,} a week). Starts from your latest amounts in the feed; "
               "edit the table to change them.")

# ---------------------------------------------------------------- day 1 (before the feed has a finished day)
def render_day_one(stx: GameState, day: int = 1, logging: bool = True):
    st.markdown("### Day 1 plan")
    st.markdown("<div class='d1note'>The feed shows a game day only once it is over, so day 1 runs on your strategy "
                "and this game's conditions (read from the feed when it has them). Work down the checklist.</div>",
                unsafe_allow_html=True)
    q1, q2 = st.columns([3, 2])
    q1.markdown(f"**Strategy:** {html.escape(opts.get(strat_key, strat_key))}  \n<span style='font-size:.8rem'>Change it in "
                "the sidebar.</span>", unsafe_allow_html=True)
    _so = list(dayone.SETUP_OPTIONS.values())
    setup = list(dayone.SETUP_OPTIONS)[_so.index(q2.radio("Setup reduction (ZFB50)", _so, key=f"d1_setup_{day}_{logging}"))]
    d1 = dayone.day_one_plan(S, stx, setup)
    prods = d1["products"]
    left, right = st.columns([4, 5])
    with left:
        st.markdown("**Checklist**")
        for i, (title, tx, text) in enumerate(d1["steps"], 1):
            st.checkbox(f"**{i}. {title}**" + (f" · `{tx}`" if tx else ""), key=f"d1_step_{i}_{logging}")
            st.caption(text)
    with right:
        rows = [(x["code"], x["prices"]) for x in prods]
        _new = {str(c).split("-")[-1]: p for c, p in rows}
        vk32_boxes(strategy.vk32_full(S, stx, _new), set(_new), "VK32: opening prices")
        st.markdown("**MD61: forecast (whole batches)**")
        _q, _o = demand.md61_column({x["code"]: x["md61"] for x in prods})
        st.code(_q, language=None)
        st.caption(f"12 lines in MD61's row order (F01 at the top). Click the F01 cell in the month column, then Ctrl+V. "
                   f"Rows: {_o}. {d1['batches_total']} batches × {S.rules.batch:,} = ≈ {d1['days_of_work']:.0f} days of work.")
        mats = d1["materials"]
        copy_boxes("What MRP will order from this forecast (ME59N then buys all of it; check only)", [("Material", list(mats)), ("Quantity", [f"{v:,}" for v in mats.values()])],
                   f"≈ €{d1['spend']:,} in all, prices from: {d1['prices_from']}.")
        copy_boxes("CO41: conversion order", [("#", [s_["order"] for s_ in d1["sequence"]]),
                                             ("Product", [s_["code"] for s_ in d1["sequence"]]),
                                             ("Quantity", [s_["qty"] for s_ in d1["sequence"]]),
                                             ("Starts ≈ day", [s_["starts_about_day"] for s_ in d1["sequence"]])])
    st.markdown("**ZCS02: recipes (kg or units per box)**")
    rc = st.columns(min(4, max(1, len(prods))))
    for i, x in enumerate(prods):
        with rc[i % len(rc)]:
            st.caption(f"{x['code']} {x['product']} · from {x['recipe_from']} · €{x['cost_per_box']:.2f}/box")
            _q, _o = bom.zcs02(x["recipe"])
            st.code(_q, language=None)
            st.caption("Rows: " + _o)
    if st.toggle("Set all 12 recipes at once", key=f"d1_all_{logging}"):
        render_all_boms(f"d1_{logging}")
    if d1["storage_over_kg"]:
        st.warning(f"{d1['ingredients_kg']:,} kg of ingredients against {S.rules.storage_free_raw:,} kg of free space: "
                   f"≈ {d1['storage_over_kg']:,} kg over for ≈ {d1['storage_days_over']:.0f} days (≈ €{d1['storage_extra_cost']:,} "
                   "extra storage). Fine for a few days; don't add more on day 6 unless stock is low.")
    table([{"product": x["product"], "code": x["code"], "batches": x["batches"], "MD61": x["md61"],
            "cost/box €": x["cost_per_box"], "DC12 €": x["prices"].get(12), "margin at DC12 €": x["margin_dc12"],
            "recipe from": x["recipe_from"]} for x in prods])
    if logging and mode != PICK:
        b = st.columns(4)
        for col, (kind, label) in zip(b, (("ZFB50", "I bought setup reduction"), ("ZCS02", "I typed the recipes"),
                                          ("VK32", "I typed these prices"), ("MD61", "I typed the forecast"))):
            if col.button(label, key=f"d1_{kind}", width="stretch"):
                ledger.add_entry(S.history_dir, day, kind, "day-1 plan")
                st.rerun()
        done = [e["kind"] for e in ledger.load_log(S.history_dir) if e["day"] == day]
        if done:
            st.success("Logged today: " + ", ".join(dict.fromkeys(done)) + ".")


if feed is not None:
    @st.fragment(run_every=every)
    def pulse():
        err = ""
        try:
            feed.check(min_interval=max(0.5, every * 0.8))
        except Exception as e:  # noqa: BLE001
            err = str(e)
        if feed.frames and feed.day != ss.get("shown_day"):
            st.rerun()
        st.markdown(live_bar(feed, every, err), unsafe_allow_html=True)

    pulse()

_cv = (frames or {}).get("Company_Valuation")
if not frames or state.day < 1 or _cv is None or _cv.empty:
    st.markdown(chips_html(), unsafe_allow_html=True)
    st.info("Connected. The feed shows day 1 once it's over; until then, here is the day-1 plan.")
    render_day_one(state, 1)
    st.stop()

# ---------------------------------------------------------------- day line, chips, timer
snap = engine.snapshot(state)
alerts = alerts_mod.daily_alerts(state)
pa = engine.price_advice(state)
dp = demand.plan(state)
pl = engine.production_plan(state)
_sd = state.sap_day
_sr, _sdr = (_sd - 1) // state.dpr + 1, (_sd - 1) % state.dpr + 1
st.markdown(f"<div class='dayline'>SAP is on <b>day {_sd}</b> (round {_sr}, day {_sdr}) of {S.rules.total_days} · "
            f"the numbers below are up to the end of day {state.day} (the feed shows finished days) · phase: {snap['phase']}</div>",
            unsafe_allow_html=True)
st.markdown(chips_html(), unsafe_allow_html=True)
if feed is not None:
    length, src = feed.day_length(float(ss.get("day_secs", S.rules.seconds_per_day)))
    changes = len(today_log)
    rep = ledger.repeats_today(log, state.day)
    ch_txt = (f"{changes} SAP change{'s' if changes != 1 else ''} logged today" + (f" · twice: {', '.join(rep)}" if rep else ""))
    _t = ui.timer_html(state.sap_day, feed.seconds_left(float(ss.get("day_secs", S.rules.seconds_per_day))), length, src, P,
                       ch_txt, bool(rep))
    if hasattr(st, "iframe"):
        st.iframe(_t, height=40)
    else:
        import streamlit.components.v1 as components
        components.html(_t, height=34)

# ---------------------------------------------------------------- today: brief + to-do list (+ chime on a new day)
briefs = ss.setdefault("briefs", {})
want_ai = (mode != PICK and ai_brief and new_day and not first_view and state.day not in briefs and state.day < S.rules.total_days)
rules_line = alerts_mod.brief_line(alerts, state.sap_day)
today_box = st.empty()


def render_today(line: str, source: str, note: str = ""):
    items = "".join(f"<li class='{a['level']}'>{html.escape(a['text'])}</li>" for a in alerts)
    today_box.markdown(
        f"<div class='alerts'><div class='brief'>{html.escape(line)}<span class='src'>{source}</span></div>"
        + (f"<ul>{items}</ul>" if items else "") + (f"<div class='note'>{html.escape(note)}</div>" if note else "") + "</div>",
        unsafe_allow_html=True)


render_today(briefs.get(state.day) or rules_line, "AI brief" if briefs.get(state.day) else "rules",
             "Writing the AI brief…" if want_ai else "")
if feed is not None and new_day and not first_view:
    urgent = [a for a in alerts if a["level"] == "act"]
    for a in urgent[:3]:
        st.toast(a["text"][:200])
    if sound and urgent:
        with st.container(key="chime"):
            st.audio(alert_sound(), format="audio/wav", autoplay=True)

# ---------------------------------------------------------------- KPI cards
use = snap["factory_use_3d"]
gauge_sev = {"IN BAND": "ok", "TOO HIGH": "critical", "TOO LOW": "high", "TOO MUCH FOR DAYS LEFT": "critical"}.get(snap["finished_goods_gauge"], "")
cards = [("Valuation", eur(snap["valuation"]), "our score", ""),
         ("Profit", eur(snap["profit"]), "so far", "ok" if (snap["profit"] or 0) > 0 else "high"),
         ("Rating", snap["rating"] or "—", f"debt loading {eur(snap['debt_loading'])}", "" if (snap["rating"] or "AAA+") == "AAA+" else "high"),
         ("Market share", f"{snap['market_share_last_week']:.0%}", "last full week", ""),
         ("Sold / day", f"{snap['sold_per_day_3d']:,}", "3-day average", ""),
         ("Made / day", f"{snap['made_per_day_3d']:,}", "3-day average", ""),
         ("Factory use", "—" if use is None else f"{use:.0%}", "winners 94–98%",
          "high" if use is not None and use < 0.9 and snap["phase"] == "running" else ("ok" if use else "")),
         ("Finished goods", f"{snap['finished_goods']:,.0f}", f"{snap['finished_goods_gauge'].lower()} · {S.rules.fg_low // 1000}k–{S.rules.fg_high // 1000}k", gauge_sev),
         ("Storage cost", f"€{snap['storage_cost_per_day']:,.0f}", "per day over free space", "high" if snap["storage_cost_per_day"] > 0 else "ok")]
st.markdown('<div class="kpis">' + "".join(
    f'<div class="kpi {sev}"><div class="l">{a}</div><div class="v">{b}</div><div class="s">{c}</div></div>'
    for a, b, c, sev in cards) + "</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- DO NOW: three cards
st.markdown("#### Do now")
c1, c2, c3 = st.columns(3)
moves = [x for x in pa["products"] if x["move"] and x["signal"] in ("RAISE", "LOWER")]
typed_vk = any(e["kind"] == "VK32" for e in today_log)
with c1.container(border=True):
    if moves:
        crit = any("UNDERCUT" in x["why"] or "Nothing sold" in x["why"] for x in moves)
        sev, pill = ("critical", "CUT NOW") if crit else ("high", f"{len(moves)} TO CHANGE")
        if typed_vk:
            sev, pill = "medium", "DONE TODAY"
        body = rows_html([(f"{x['code']} {x['signal'].lower()}", f"€{x['new_prices'].get('12', 0):.2f}  ({x['move']:+.2f})", True)
                          for x in moves])
        body += ("<div class='why'>Already changed today: let tomorrow's sales show the effect first.</div>" if typed_vk else
                 "<div class='why'>All channels in Copy to SAP. One change per product per day.</div>")
    else:
        sev, pill, body = "ok", "HOLD", "No price moves today."
    card(st, "Prices", "VK32", sev, pill, body)
    if moves and mode != PICK and st.button("I typed these prices", key="done_vk32", width="stretch"):
        ledger.add_entry(S.history_dir, state.day, "VK32", ", ".join(f"{x['code']} {x['move']:+.2f}" for x in moves))
        st.rerun()
cp = dp["checkpoints"]
new_b = [x for x in dp["rows"] if x["new_batches"] and not x["blocked"]]
with c2.container(border=True):
    if state.day > S.rules.last_forecast_day:
        sev, pill, body = "low", "NO MORE FORECASTS", f"The last forecast day was {S.rules.last_forecast_day}."
    elif cp["today_is"] and new_b:
        sev, pill = "critical", "MD61 TODAY"
        body = rows_html([(f"{x['code']} +{x['new_batches']} batch", f"{x['md61_number']:,}", True) for x in new_b])
        body += ("<div class='why'><b>Order today:</b> 1) MD61 (these numbers) → 2) MRP: MD01 → 3) ME59N: converts ALL open "
                 "requisitions. Whole 48,000 batches.</div>")
    elif cp["today_is"]:
        sev, pill, body = "ok", "NOTHING TO ADD", ("Checkpoint day, but no product needs a new batch. Run MRP (MD01) only if "
                                                    "materials show short.")
    else:
        sev, pill = "ok", "WAIT"
        body = (f"Next MD61 checkpoint: SAP day {cp['next']}" + (f" (in {cp['days_to_next']} day{'s' if cp['days_to_next'] != 1 else ''})."
                                                               if cp["next"] else ".")
                + "<div class='why'>Then MRP (MD01) and ME59N the same day."
                + (" <b>Materials short now: run MD01 → ME59N today.</b>" if dp["materials_short"] else "") + "</div>")
        if dp["materials_short"]:
            sev, pill = "high", "RUN MRP"
    card(st, "Demand plan", "MD61", sev, pill, body)
    if cp["today_is"] and new_b and mode != PICK and st.button("I typed the forecast", key="done_md61", width="stretch"):
        ledger.add_entry(S.history_dir, state.day, "MD61", ", ".join(f"{x['code']} {x['md61_number']}" for x in new_b))
        st.rerun()
nxt = pl["next_product"]
from copilot import money as money_mod
mm = money_mod.money_moves(state)
with c3.container(border=True):
    lvl = {"act": ("critical", "ACT NOW"), "do": ("high", "TO DO"), "ok": ("ok", "ALL GOOD")}[mm["level"]]
    rows_m = [(m["title"], m["verdict"], m["level"] in ("act", "do")) for m in mm["moves"]]
    tips = "".join(f"<div class='why'><b>{html.escape(m['title'])}:</b> {html.escape(m['why'])}</div>"
                   for m in mm["moves"] if m["level"] in ("act", "do") and m["why"])
    card(st, "Money", "ZFB50 · ZADS", lvl[0], lvl[1], rows_html(rows_m) + tips)

# ---- Copy right here: exactly what the cards say, in SAP's row order
with st.container(border=True):
    st.markdown("**Copy to SAP now** · each box pastes straight into its SAP screen (click the first cell, Ctrl+V)")
    _chg = [x for x in pa["products"] if x["move"]]
    if _chg:
        _newp = {str(x["code"]).split("-")[-1]: x["new_prices"] for x in _chg}
        vk32_boxes(strategy.vk32_full(S, state, _newp), set(_newp), "VK32 (one box per channel screen)")
    else:
        st.caption("VK32: no price changes today.")
    if cp["today_is"] and new_b and state.sap_day <= S.rules.last_forecast_day:
        _q, _o = demand.md61_column({x["code"]: x["md61_number"] for x in new_b})
        k1, k2 = st.columns([1, 3])
        k1.markdown("**MD61** (F01 cell, month column)")
        k1.code(_q, language=None)
        k2.caption("Then MD01, then ME59N (buys everything MRP planned), then CO41 the 48,000 orders. Rows: " + _o)
        k2.caption("0 = no new batch: MRP plans nothing for that product. The numbers already allow for this round's sales, "
                   "today's stock and orders still on the line, so CO41 should show whole 48,000 batches.")
    elif state.sap_day <= S.rules.last_forecast_day:
        st.caption(f"MD61: not today. Next checkpoint SAP day {cp['next']}. Don't run MD61/MD01 between checkpoints: every "
                   "extra run creates 16,000-box minimum orders.")
    if nxt and not pl["production_brake"] and state.sap_day <= S.rules.last_convert_day:
        st.markdown(f"**CO41:** convert the 48,000 order for **{nxt['code']} {nxt['product']}**"
                    + (" now." if pl["line_days_of_work"] < 1 else f" when the line has under a day of work (now {pl['line_days_of_work']:.1f} days)."))

# ---- Make next: full width, with the queue and the materials
with st.container(border=True):
    if pl["production_brake"]:
        sev, pill = "critical", "PAUSE LINE"
    elif nxt and pl["line_days_of_work"] < 1 and not dp["materials_short"]:
        sev, pill = "critical", "CONVERT NOW"
    elif nxt and not dp["materials_short"]:
        sev, pill = "high", "NEXT UP"
    elif dp["materials_short"]:
        sev, pill = "medium", "BUY MATERIALS"
    else:
        sev, pill = "ok", "WAIT"
    days_q = pl["line_days_of_work"]
    head = (f"{html.escape(pl['action'])}<div class='why'>Line has <b>{days_q:.1f} days</b> of work queued"
            + (f" → it runs dry around SAP day {state.sap_day + int(days_q)}." if days_q < 5 else ".")
            + (f" Next conversion: <b>{html.escape(nxt['code'])} {html.escape(nxt['product'])}, {S.rules.batch:,} boxes</b> (CO41)."
               if nxt and not pl["production_brake"] else "") + "</div>")
    card(st, "Make next", "CO41 · MD01 · ME59N", sev, pill, head)
    m1, m2 = st.columns([3, 2])
    with m1:
        st.caption("Products, most urgent first (days of stock = stock ÷ sales per day)")
        q = sorted(pl["per_product"], key=lambda x: (x["cover_days"] if x["cover_days"] is not None else 999))
        cov3 = [x["cover_days"] for x in q]
        table(nice([{"product": f"{x['code']} {x['product']}", "stock": x["stock"], "queued": x["queued"],
                     "sells/day": x["sales_rate_used"],
                     "days of stock": ("" if x["cover_days"] is None else ("99+" if x["cover_days"] > 99 else f"{x['cover_days']:.1f}")), "note": x["blocked"] or ""} for x in q],
                   whole=("stock", "queued", "sells/day")),
              styler=lambda d: ui.style_cells(d, {"days of stock": lambda v, r: ui.scale(cov3[r.name], 12, 3)}))
    with m2:
        if nxt:
            mats = state.materials(nxt["product"])
            short = mats[mats.status == "ORDER NOW"]
            st.caption(f"Materials for one batch of {nxt['code']}" + (" — short: MD01 → ME59N (buys all open requisitions; if this product isn't in MD61, add its batch first):"
                                                         if not short.empty else ": all covered"))
            table(nice(mats[["material", "free", "on_order", "need_for_batch", "status"]], whole=("free", "on_order", "need_for_batch")),
                  styler=lambda d: ui.style_cells(d, {"status": lambda v, r: {"ORDER NOW": "critical", "ARRIVING": "medium", "OK": "ok"}.get(v, "")}))
    if nxt and not pl["production_brake"] and mode != PICK and st.button("I converted it", key="done_co41"):
        ledger.add_entry(S.history_dir, state.day, "CO41", f"{nxt['code']} {nxt['product']}")
        st.rerun()

# ---------------------------------------------------------------- tabs
TAB_NAMES = ["Overview", "Copy to SAP", "Demand plan", "Recipes (BOM)", "Prices", "Market & rivals", "Stock", "Money",
             "Game review", "Day 1 plan", "Log & report", "Data check", "Ask"]
if state.day <= 3:
    TAB_NAMES.insert(0, TAB_NAMES.pop(TAB_NAMES.index("Day 1 plan")))
T = dict(zip(TAB_NAMES, st.tabs(TAB_NAMES)))
DK = ss.dark
daily = review.daily(state)
pdaily = review.product_daily(state)
mv = market.market_view(state)

with tab(T["Overview"], "Overview"):
    last5 = pdaily[pdaily.day > state.day - 5] if not pdaily.empty else pdaily
    today_row = daily.iloc[-1] if not daily.empty else None
    rnd = review.rounds(state)
    cur_round = rnd[-1] if rnd else {}
    big = [("Valuation", eur(snap["valuation"]), f"rating {snap['rating'] or '—'}"),
           ("Profit so far", eur(snap["profit"]), f"this round {eur(cur_round.get('profit'))}"),
           ("Sold yesterday", f"{int(today_row['sold']):,} boxes" if today_row is not None else "—",
            f"€{today_row['revenue']:,.0f}" if today_row is not None else ""),
           ("Market share", f"{snap['market_share_last_week']:.0%}", f"≈ {S.teams_active} teams playing"),
           ("Finished goods", f"{snap['finished_goods']:,.0f}", snap["finished_goods_gauge"].lower())]
    st.markdown("<div class='bignums'>" + "".join(f"<div class='bignum'><div class='l'>{a}</div><div class='v'>{b}</div>"
                                                   f"<div class='s'>{html.escape(str(c))}</div></div>" for a, b, c in big)
                + "</div>", unsafe_allow_html=True)
    tk = []
    if len(rnd) >= 2 and rnd[-2].get("profit") is not None:
        tk.append(f"Round {rnd[-2]['round']} made {eur(rnd[-2]['profit'])}; round {cur_round['round']} has made "
                  f"{eur(cur_round.get('profit'))} in {state.day_in_round} day{'s' if state.day_in_round != 1 else ''}.")
    if cur_round:
        tk.append(f"Factory use this round {cur_round['factory_use']:.0%}"
                  + (f", idle on days {', '.join(map(str, cur_round['idle_days']))}" if cur_round["idle_days"] else "")
                  + f", {cur_round['product_changes']} product changes.")
    tk.append(f"Finished goods {snap['finished_goods']:,.0f} boxes: {snap['finished_goods_gauge'].lower()} "
              f"(healthy {S.rules.fg_low:,}–{S.rules.fg_high:,}).")
    for x in mv["we_are_dearer_by_1_or_more"][:2]:
        tk.append(f"{x['product']}: we charge €{x['ours']:.2f}, rivals €{x['rivals']:.2f} (week {mv['week']}).")
    if mv["products_only_rivals_sell"]:
        tk.append("Only rivals sell: " + ", ".join(mv["products_only_rivals_sell"][:4]) + ".")
    st.markdown("<ul class='takeaways'>" + "".join(f"<li>{html.escape(t)}</li>" for t in tk) + "</ul>", unsafe_allow_html=True)
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("**Profit per day (€)**")
        if "profit_day" in daily:
            chart(charts.bars(daily, "day", "profit_day", "Profit (€)", DK), daily[["day", "profit_day", "profit"]])
    with a2:
        st.markdown("**Boxes sold vs made per day**")
        chart(charts.lines(daily, "day", [("sold", "Sold"), ("made", "Made")], "Boxes", DK,
                           rules=[(S.rules.capacity, f"capacity {S.rules.capacity:,}")]),
              daily[["day", "sold", "made"]], f"Dashed line: capacity {S.rules.capacity:,}/day.")
    b1, b2 = st.columns(2)
    with b1:
        st.markdown("**Sales mix, last 5 days (€ by product)**")
        if not last5.empty:
            mix = last5.assign(eur=last5.sold * last5.price.fillna(0)).groupby("product", as_index=False).agg(
                boxes=("sold", "sum"), eur=("eur", "sum")).sort_values("eur", ascending=False)
            chart(charts.donut(mix, "product", "eur", "Product", DK, fmt=",.0f"), mix.round(0))
    with b2:
        st.markdown("**Finished goods per day (boxes)**")
        if "finished_goods" in daily:
            chart(charts.lines(daily, "day", [("finished_goods", "Finished goods")], "Boxes", DK,
                               rules=[(S.rules.fg_low, "healthy band, low"), (S.rules.fg_high, "healthy band, high")]),
                  daily[["day", "finished_goods"]], f"Dashed lines: healthy band {S.rules.fg_low:,}–{S.rules.fg_high:,}.")
    c_1, c_2 = st.columns(2)
    with c_1:
        st.markdown(f"**Our price vs rivals' price (week {mv['week'] or '—'})**")
        pr = pd.DataFrame([{"product": p["key"], "ours": p["our_price"], "rivals": p["rivals_price"]} for p in mv["products"]
                           if p["our_boxes"] > 0])
        if not pr.empty:
            chart(charts.dots(pr, "product", [("ours", "Our price"), ("rivals", "Rivals' average price")], "€ per box", DK), pr,
                  "Each row is a product: the gap between the two dots is how much dearer (or cheaper) we are.")
        else:
            st.caption("Appears after the first full week (day 5).")
    with c_2:
        st.markdown("**Stock per product (boxes)**")
        if not pdaily.empty and "stock" in pdaily:
            sp = pdaily.dropna(subset=["stock"])
            sp = sp[sp["product"].isin(state.active_products())]
            chart(charts.product_lines(sp, "stock", "Boxes", DK), sp.pivot_table(index="day", columns="product", values="stock").reset_index())
    d_1, d_2 = st.columns(2)
    with d_1:
        st.markdown("**Our market share by week**")
        wk = pd.DataFrame(mv["weeks"])
        if not wk.empty:
            wk["share_pct"] = (wk.share * 100).round(1)
            chart(charts.bars(wk, "week", "share_pct", "Share of market €  (%)", DK, fmt=".1f", xtitle="Week"), wk)
    with d_2:
        st.markdown(f"**Our sales by region (week {mv['week'] or '—'}, €)**")
        rg = pd.DataFrame(mv["regions"])
        if not rg.empty and rg.our_eur.sum() > 0:
            chart(charts.donut(rg, "key", "our_eur", "Region", DK, products=False), rg)

with tab(T["Copy to SAP"], "Copy to SAP"):
    st.caption("Each box has a copy icon (top right, on hover). Rows line up across the boxes of one block.")
    changed = [x for x in pa["products"] if x["move"]]
    allp = pa["products"]

    _new = {str(x["code"]).split("-")[-1]: x["new_prices"] for x in changed}
    vk32_boxes(strategy.vk32_full(S, state, _new), set(_new),
               "VK32: price lists" + (" (replay: today's prices = what each channel last paid)" if state.replay else ""))
    with st.expander("ZADS marketing grid (copy box)"):
        render_zads("copy")
    md = [(x["code"], x["md61_number"] if x["new_batches"] and not x["blocked"] else 0) for x in dp["rows"]]
    st.markdown("**MD61: planned independent requirement**")
    _q, _o = demand.md61_column({c: v for c, v in md})
    st.code(_q, language=None)
    st.caption(f"12 lines in MD61's row order (F01 at the top; 0 = no forecast, every line filled so nothing shifts). Click the F01 cell in the month column, "
               f"then Ctrl+V. Rows: {_o}. "
               f"Only on checkpoint days ({', '.join(map(str, cp['all'][:4]))} … of each round) and not after day "
               f"{S.rules.last_forecast_day}. Products with no new batch get 0, so MRP plans nothing for them (no stray 16,000 orders).")
    if nxt:
        need = bom.batch_needs(S.recipe(nxt["product"]), S.rules.batch)
        mats = state.materials(nxt["product"]).set_index("material")
        short = [(m, max(0, need[m] - int(mats.loc[m, "free"] + mats.loc[m, "on_order"]))) for m in need if m in mats.index]
        short = [(m, q) for m, q in short if q > 0]
        st.markdown("**MD01 → ME59N: nothing to type, but read this**")
        st.caption("ME59N has no choice: it converts EVERY open purchase requisition into purchase orders. What gets bought is "
                   "decided earlier, by your MD61 numbers and the MRP run (MD01). So keep MD61 at whole batches you really "
                   "want made: a too-high forecast is bought in full (cash + storage cost).")
        if short:
            st.warning(f"Short for the next batch of {nxt['code']}: " + ", ".join(f"{m} {q:,}" for m, q in short)
                       + ". If {0} is in MD61, run MD01 then ME59N (buys all open requisitions). If it isn't, add its "
                       "batch to MD61 first, then MD01 → ME59N.".format(nxt["code"]))
    st.markdown("**CO41:** convert " + (f"**{nxt['code']} {nxt['product']}**, quantity **{S.rules.batch:,}**."
                                          if nxt and not pl["production_brake"] else "nothing now."))
    st.markdown("**ZCS02: recipes for the core products**")
    core = [p["name"] for p in S.products if p.get("plan") == "core"] or state.active_products()
    rc = st.columns(min(4, max(1, len(core))))
    for i, n_ in enumerate(core):
        with rc[i % len(rc)]:
            rec = S.planned_recipe(n_)
            st.caption(f"{state.code(n_)} · {S.planned_source(n_)}")
            _q, _o = bom.zcs02(rec)
            st.code(_q, language=None)
            st.caption("Rows: " + _o)

with tab(T["Demand plan"], "Demand plan"):
    with st.expander("Top-up: CO41 shows planned orders under 48,000?", expanded=True):
        st.caption("Why it happens: MRP subtracts stock, open orders AND the sales that already used up this month's "
                   "forecast, and the feed is a day old. Fix: type each planned order's size from CO41 below (0 if none). "
                   "The co-pilot adds what's missing to your last MD61 number so MRP makes whole 48,000 batches. Paste the "
                   "column into MD61, run MD01, check CO41, convert.")
        from copilot.config import DEFAULT_PRODUCTS
        typed = demand.last_md61(state)
        tu = st.data_editor(pd.DataFrame([{"code": p["code"], "product": p["name"], "last MD61 typed": int(typed.get(p["code"], 0)),
                                           "planned order in CO41": 0} for p in DEFAULT_PRODUCTS]),
                            hide_index=True, width="stretch", disabled=["code", "product"], key="topup")
        new = demand.top_up(dict(zip(tu.code, tu["last MD61 typed"])), dict(zip(tu.code, tu["planned order in CO41"])), S.rules.batch)
        _q, _o = demand.md61_column(new)
        st.code(_q, language=None)
        st.caption("12 lines, F01 at the top. Click the F01 cell in MD61's month column, Ctrl+V, then MD01. Rows: " + _o)
    st.subheader(dp["action"])
    st.caption(f"Checkpoint days: {', '.join(map(str, cp['all']))}. Next: {cp['next'] or '—'}. "
               + " · ".join(f"{k}: day {v}" for k, v in cp["cutoffs"].items()))
    if dp["rows"]:
        df = pd.DataFrame(dp["rows"])[["code", "product", "stock", "queued", "sales_rate_used", "cover_days", "new_batches",
                                        "md61_number", "boxes_needed_to_day80", "short_by", "batches_to_day80", "blocked"]]
        cov = list(df.cover_days)
        table(nice(df, whole=("stock", "queued", "sales_rate_used", "md61_number", "boxes_needed_to_day80", "short_by"),
                   rename={"sales_rate_used": "sales per day used", "md61_number": "type in MD61", "blocked": "skip because"}),
              styler=lambda d: ui.style_cells(d, {"cover days": lambda v, r: ui.scale(cov[r.name], 12, 3),
                                                  "skip because": lambda v, r: "medium" if v else ""}))
    else:
        st.info("No product has stock or sales yet. Day-1 order: recipes (ZCS02) → MD61 whole 48,000 batches → VK32 prices.")
    st.caption(f"Most {S.rules.max_products} products. Whole {S.rules.batch:,}-box batches only: a part batch costs a full setup.")
    st.markdown("**Materials for the next batch**")
    table(nice(state.materials(nxt["product"] if nxt else None), whole=("stock", "reserved", "free", "on_order", "need_for_batch")),
          styler=lambda d: ui.style_cells(d, {"status": lambda v, r: {"ORDER NOW": "critical", "ARRIVING": "medium", "OK": "ok"}.get(v, "")}))

with tab(T["Recipes (BOM)"], "Recipes (BOM)"):
    srcs = state.price_sources()
    prices = {m: p for m, (p, _) in srcs.items()}
    st.caption("Material prices: " + "; ".join(f"{m} €{p:.2f} ({s_})" for m, (p, s_) in list(srcs.items())[:10]))
    ov = []
    for n_ in dict.fromkeys(core + state.active_products()):
        now_c, _ = bom.recipe_cost(S.recipe(n_), prices)
        plan_c, _ = bom.recipe_cost(S.planned_recipe(n_), prices)
        price = state.price_got(n_) or state.price_last(n_)
        ov.append({"product": n_, "code": state.code(n_), "recipe in the game": S.recipe_source(n_), "cost/box now €": now_c,
                   "your planned recipe": S.planned_source(n_), "cost/box planned €": plan_c,
                   "saves per batch €": round((now_c - plan_c) * S.rules.batch), "price €": price or None,
                   "margin now €": round(price - now_c, 2) if price else None})
    table(ov, styler=lambda d: ui.style_cells(d, {"saves per batch €": lambda v, r: "ok" if v and v > 0 else ""}))
    st.caption("'Recipe in the game' is read from BOM_Changes when the feed has it. 'Planned' is config.yaml (your team's "
               "recipes), else the game's. A positive saving means ZCS02 still needs your recipe.")
    with st.expander("All 12 recipes at once (set on day 1, then leave them)", expanded=state.day <= 2):
        render_all_boms("tab")
    st.markdown("**ZCS02 copy boxes**")
    st.caption("Each box is quantities only, in ZCS02's row order. In ZCS02 click the first Quantity cell "
               "(Large Bag) and paste (Ctrl+V); SAP fills down the column.")
    rc = st.columns(min(4, max(1, len(core))))
    for i, n_ in enumerate(core):
        with rc[i % len(rc)]:
            rec = S.planned_recipe(n_)
            st.caption(f"{state.code(n_)} {n_}")
            _q, _o = bom.zcs02(rec)
            st.code(_q, language=None)
            st.caption("Rows: " + _o)
    ch_ = (cond["values"].get("recipe_changes") or [])
    if ch_:
        st.markdown("**Recipe changes seen in the game:** " + "; ".join(f"day {c['day']} {c['product']}" for c in ch_))
    st.divider()
    st.markdown("**Try a recipe (what-if)**")
    prod = st.selectbox("Product", list(dict.fromkeys(core + state.active_products())) or [p["name"] for p in S.products], key="bom_prod")
    cur = S.planned_recipe(prod)
    cols = st.columns(4)
    new = {m: cols[i % 4].number_input(m, 0.0, 5.0, float(q), step=0.01, format="%.3f", key=f"rc_{prod}_{m}")
           for i, (m, q) in enumerate(cur.items())}
    res = bom.analyse(state, prod, new, prices)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Cost per box now", f"€{res['current']['cost_per_box']:.3f}")
    m2.metric("Cost per box new", f"€{res['proposed']['cost_per_box']:.3f}", f"{-res['saving_per_box']:+.3f}", delta_color="inverse")
    m3.metric("Saved per 48,000 batch", f"€{res['saving_per_batch']:,}")
    m4.metric("Saved per day at today's pace", f"€{res['saving_per_day_at_current_pace']:,}")
    if abs(res["proposed"]["weight_kg"] - res["current"]["weight_kg"]) > 0.001:
        st.warning(f"Ingredient weight changed: {res['current']['weight_kg']} → {res['proposed']['weight_kg']} kg per box. "
                   "Check the pack size and what ZCS02 allows.")
    st.markdown(f"**ZCS02: {res['code']} (this what-if)**")
    _q, _o = bom.zcs02(dict(res["zcs02_rows"]))
    st.code(_q, language=None)
    st.caption("Rows: " + _o)
    ideas = bom.swap_ideas(state, prod, prices=prices)
    if ideas:
        st.markdown("**Swap ideas (0.02 kg per box, same total weight)**")
        table(pd.DataFrame(ideas).drop(columns="recipe"))
        st.caption("Arithmetic only: it can't know how a recipe changes demand. Change ONE product first and watch its "
                   "sales pace for 2–3 days.")

with tab(T["Prices"], "Prices"):
    st.caption(pa["rule"] + f"  Costs from: {snap['costs_from']}.")
    rows = [{"code": p["code"], "product": p["product"], "signal": p["signal"], "move €": p["move"],
             "new DC12 €": p["new_prices"].get("12") if p["new_prices"] else None, "why": p["why"], "stock": p["stock"],
             "days of stock": p["days_of_stock"], "rivals €": p["rivals_avg_price"], "model best €": p["model_best_price"],
             "sensitivity": p["price_model"]["sensitivity"], "cost/box €": p.get("cost_per_box"), "flags": " ".join(p["flags"])}
            for p in pa["products"]]
    dos = [r_["days of stock"] for r_ in rows]
    table(nice(rows, money2=("new DC12 €", "rivals €", "model best €", "cost/box €"), whole=("stock",)),
          styler=lambda d: ui.style_cells(d, {"signal": lambda v, r: {"LOWER": "high", "RAISE": "low", "HOLD": "ok"}.get(v, ""),
                                              "days of stock": lambda v, r: ui.scale(dos[r.name], 5, 15)}))
    st.markdown(ui.legend(), unsafe_allow_html=True)
    if not pdaily.empty:
        st.markdown("**Price history (average paid per box, active products)**")
        ph = pdaily[pdaily["product"].isin(state.active_products())].dropna(subset=["price"])
        if not ph.empty:
            chart(charts.product_lines(ph, "price", "€ per box", DK, fmt=",.2f"),
                  ph.pivot_table(index="day", columns="product", values="price").reset_index())

with tab(T["Market & rivals"], "Market & rivals"):
    st.caption(mv["note"] + f" Teams: ≈ {S.teams_active} (market ÷ €{S.rules.market_per_team_week / 1000:,.0f}k per team per week).")
    wk = pd.DataFrame(mv["weeks"])
    if not wk.empty:
        m_1, m_2 = st.columns(2)
        with m_1:
            st.markdown("**Market size by week (all teams, €)**")
            chart(charts.bars(wk, "week", "market_eur", "€", DK, xtitle="Week", slot=0), wk)
        with m_2:
            st.markdown("**Our sales by week (€)**")
            chart(charts.bars(wk, "week", "ours_eur", "€", DK, xtitle="Week", slot=0), None)
    st.markdown(f"**By product, week {mv['week'] or '—'}**")
    MKT = dict(money=("market_eur", "our_eur"), money2=("rivals_price", "our_price"), pct=("share",),
               whole=("market_boxes", "our_boxes", "rival_boxes"),
               rename={"market_eur": "market €", "our_eur": "our €", "rivals_price": "rivals' price", "our_price": "our price",
                       "share": "our share"})
    if mv["products"]:
        dear = {p["key"] for p in mv["products"] if p["our_price"] and p["rivals_price"] and p["our_price"] - p["rivals_price"] >= 1}
        table(nice(mv["products"], **MKT).rename(columns={"key": "product"}),
              styler=lambda d: ui.style_cells(d, {"our price": lambda v, r: "high" if r["product"] in dear else ""}))
    if mv["products_only_rivals_sell"]:
        st.caption("Only rivals sell: " + ", ".join(mv["products_only_rivals_sell"]))
    k1, k2 = st.columns(2)
    with k1:
        st.markdown("**By channel**")
        if mv["channels"]:
            table(nice(pd.DataFrame(mv["channels"]).assign(key=lambda d: d.key.map(lambda c: f"DC{int(c)} {CHANNELS.get(int(c), '')}")),
                       **MKT).rename(columns={"key": "channel"}))
    with k2:
        st.markdown("**By region**")
        if mv["regions"]:
            table(nice(mv["regions"], **MKT).rename(columns={"key": "region"}))
    st.markdown("**Follow the market: products ranked by margin at rivals' price × boxes per team**")
    mp = strategy.market_pick(state)
    if mp:
        table(nice(mp, money=("score_eur_per_day",), money2=("avg_price", "rivals_price", "cost_per_box", "margin_at_rivals_price"),
                   whole=("market_boxes_per_day",), rename={"score_eur_per_day": "€ per day for us (est.)"}),
              styler=lambda d: ui.style_cells(d, {"pick": lambda v, r: "ok" if v is True else ""}))
    else:
        st.caption("Needs the first full market week (day 5).")
    mk = engine.marketing_check(state)
    with st.expander("Marketing (ZADS) check and plan"):
        render_zads("market")
        table(pd.DataFrame(mk["regions"]))
        if mk["spend_last_week"]:
            st.write("Marketing spend last week:", mk["spend_last_week"])
        st.caption(mk["how_to_test"])

with tab(T["Stock"], "Stock"):
    inv = engine.inventory_advice(state)
    for a in inv["actions"]:
        st.write("• " + a)
    _ib = pd.DataFrame(inv["by_product"])
    if not _ib.empty:
        dos2 = list(_ib.days_of_stock)
        table(nice(_ib, whole=("stock",)), styler=lambda d: ui.style_cells(d, {"days of stock": lambda v, r: ui.scale(dos2[r.name], 5, 15)}))
    st.caption(inv["note"])
    st.markdown("**Raw materials and packaging**")
    table(nice(state.materials(None)[["material", "code", "stock", "reserved", "free", "on_order", "first_arrival_day"]],
               whole=("stock", "reserved", "free", "on_order")))
    st.caption(f"Free space: {S.rules.storage_free_fg:,} finished boxes, {S.rules.storage_free_raw:,} kg ingredients, "
               f"{S.rules.storage_free_pack:,} packaging units; each started {S.rules.storage_step:,} over costs "
               f"€{S.rules.storage_cost_fg:,.0f} / €{S.rules.storage_cost_raw:,.0f} / €{S.rules.storage_cost_pack:,.0f} a day.")

with tab(T["Money"], "Money"):
    st.markdown("**Money moves today**")
    table([{"decision": m["title"], "verdict": m["verdict"], "why": m["why"]} for m in mm["moves"]],
          styler=lambda d: ui.style_cells(d, {"verdict": lambda v, r: "critical" if str(v).isupper() or v.startswith(("BUY", "REPAY", "TEST", "AT"))
                                               else ""}))
    st.caption(f"Cash €{mm['cash']:,.0f} · loan €{mm['loan']:,.0f} · cash to keep for materials ≈ €{mm['cushion']:,.0f}. "
               "Score ≈ 30 × profit at AAA+; only the day-80 rating counts.")
    amt = st.number_input("Amount to compare (€)", 250_000, 5_000_000, 1_000_000, step=250_000)
    cl = engine.capacity_vs_loan(state, amt)
    st.subheader(cl["verdict"])
    m1, m2, m3 = st.columns(3)
    m1.metric("Capacity: extra profit", eur(cl["capacity_extra_profit"]), f"score {eur(cl['capacity_score_effect'])}")
    m2.metric("Loan repaid: interest saved", eur(cl["loan_interest_saved"]), f"score {eur(cl['loan_score_effect'])}")
    m3.metric("Day-80 debt loading after capacity", eur(cl["projected_day80_debt_loading_after_capacity"]))
    st.caption(cl["notes"])
    eg = engine.endgame_plan(state)
    st.markdown("**Round 4 cut-offs**")
    st.write(" · ".join(eg.get("cutoffs", [])) or eg.get("advice"))
    if eg.get("leftover_risk"):
        table(eg["leftover_risk"])

with tab(T["Game review"], "Game review"):
    rnd = review.rounds(state)
    if rnd:
        rd = pd.DataFrame(rnd)
        r1, r2 = st.columns([3, 2])
        with r1:
            fu = list(rd.factory_use)
            table(nice(rd.assign(idle_days=rd.idle_days.map(lambda v: ", ".join(map(str, v)))), money=("profit",),
                       money2=("avg_price",), pct=("factory_use",), whole=("boxes_sold", "boxes_made", "finished_goods_peak",
                                                                          "setup_hours")),
                  styler=lambda d: ui.style_cells(d, {"factory use": lambda v, r: ui.scale(fu[r.name], 0.95, 0.75)}))
        with r2:
            chart(charts.bars(rd, "round", "profit", "Profit (€)", DK, xtitle="Round"), None)
    sm = review.summary(state)
    st.caption(f"This game so far: factory use {sm['factory_use'] or 0:.0%}, {sm['product_changes']} product changes, "
               f"{sm['idle_days']} idle days, {sm['orders_under_batch'] or 0} orders under {S.rules.batch:,}, "
               f"setup hours {sm['setup_hours'] or 0:,.0f}.")
    st.markdown("**Past games (history/)**")
    pg = review.past_games(S.history_dir, S0)
    if pg:
        pgd = pd.DataFrame(pg)
        cols_ = [c for c in ("game", "last_day", "valuation", "profit", "rating", "boxes_sold", "avg_price", "factory_use",
                             "idle_days", "product_changes", "orders_under_batch", "setup_hours", "finished_goods_left", "products")
                 if c in pgd]
        fu2 = list(pgd.get("factory_use", pd.Series([None] * len(pgd))))
        table(nice(pgd[cols_], money=("valuation", "profit"), money2=("avg_price",), pct=("factory_use",),
                   whole=("boxes_sold", "setup_hours", "finished_goods_left", "orders_under_batch", "idle_days", "product_changes")),
              styler=lambda d: ui.style_cells(d, {"factory use": lambda v, r: ui.scale(fu2[r.name], 0.95, 0.75)}))
        if "valuation" in pgd:
            vv = pgd.dropna(subset=["valuation"]).assign(valuation_m=lambda d: (d.valuation / 1e6).round(1),
                                                         game=lambda d: d.game.map(lambda g: " ".join(str(g).split("_")[:3])))
            st.markdown("**Final valuation by game (€M)**")
            st.altair_chart(charts.hbars(vv, "game", "valuation_m", "€M", DK), width="stretch", theme="streamlit")
    else:
        st.caption("Save games into history/ (Log & report tab, live mode) to compare them here.")

with tab(T["Day 1 plan"], "Day 1 plan"):
    if state.day > 1:
        st.caption("Reference: the day-1 plan for this strategy and this game's conditions (logging buttons work on day 1 only).")
    render_day_one(state, 1, logging=state.day <= 1)

with tab(T["Log & report"], "Log & report"):
    st.markdown("**Decision log** (what you typed in SAP, by game day)")
    if log:
        table(pd.DataFrame(log)[::-1])
    else:
        st.caption("Nothing logged yet. Use the 'I typed…' buttons in the Do now cards and the Day 1 plan.")
    st.markdown("**Status report**")
    md_report = report.status_report(state)
    st.download_button("Download status report (.md)", md_report, file_name=f"status_day_{state.day:02d}.md")
    with st.expander("Preview"):
        st.markdown(md_report)
    if mode == LIVE:
        nm = st.text_input("Save the whole game as", f"game_{pd.Timestamp.now():%Y-%m-%d}")
        if st.button("Save this game to history"):
            path = save_game(feed.frames, S.history_dir / f"{nm}.xlsx")
            st.success(f"Saved {path.name} (day {snap['day']}). The Game review tab and the AI now include it.")
    if log and st.button("Clear the decision log"):
        ledger.clear_log(S.history_dir)
        st.rerun()

with tab(T["Data check"], "Data check"):
    st.markdown("**Game conditions (auto-detected)**")
    table(pd.DataFrame(cond["items"]).assign(value=lambda d: d.value.map(str)))
    st.caption(f"Cut-offs used: last MD61 day {S.rules.last_forecast_day}, last ME59N {S.rules.last_po_day}, last CO41 "
               f"{S.rules.last_convert_day}, game ends day {S.rules.total_days}.")
    st.markdown("**Tables in the feed**")
    trows = []
    for t in REQUIRED + OPTIONAL:
        df = (frames or {}).get(t)
        n = 0 if df is None else len(df)
        last = int(df.SIM_ELAPSED_STEPS.max()) if n and "SIM_ELAPSED_STEPS" in df else None
        trows.append({"table": t, "rows": n, "last day": last, "needed for": "core" if t in REQUIRED else "extra",
                      "rows dropped (arrived twice)": DUPLICATES.get(t, 0)})
    table(trows, styler=lambda d: ui.style_cells(d, {"rows": lambda v, r: "critical" if v == 0 and r["needed for"] == "core" else
                                                     ("medium" if v == 0 else "ok")}))
    st.caption("Extra tables make the co-pilot smarter: Current_Game_Rules (capacity, storage, market size), BOM_Changes "
               "(recipes), Current_Suppliers_Prices (costs). Tick them in Excel / Power BI too.")

with tab(T["Ask"], "Ask"):
    if not S.has_chat_key():
        st.info(f"To chat, add your free key to .env as {S.chat_key_name()}= (double-click edit_settings.cmd). Every other "
                "tab works without it.")
    else:
        if "bot" not in ss:
            from copilot.agent import Copilot
            ss.bot = Copilot(S, lambda: state, load_notes(S.memory_dir), load_history(S.history_dir, S0))
            ss.chat = []
        ss.bot.get_state = lambda: state
        st.caption(f"AI: {S.provider} · {ss.bot.model}" + (" · free tier: a few questions per minute" if S.provider == "gemini" else ""))
        quick = st.columns(6)
        presets = [("What now?", "What exactly should we type in SAP right now? Give transaction, product and value."),
                   ("Make next?", "What should we produce next, and how much?"),
                   ("Cheaper recipe?", "Which recipe change would save the most per box? Use recipe_costs."),
                   ("Forecast numbers?", "What do I type in MD61 today?"),
                   ("Price changes?", "Which prices should we change right now, and why?"),
                   ("Rivals?", "Where are rivals undercutting us, and which products do only rivals sell?")]
        clicked = next((full for (label, full), col in zip(presets, quick) if col.button(label, width="stretch", help=full)), None)
        q = st.chat_input("Ask about the game") or clicked
        if q:
            with st.spinner("Reading the game..."):
                res = ss.bot.ask(q)
            ss.chat.append((q, res["answer"], res["tool_calls"]))
        for q_, a_, calls in reversed(ss.chat[-8:]):
            st.chat_message("user").write(q_)
            st.chat_message("assistant").write(a_ + (f"\n\n*used: {', '.join(calls)}*" if calls else ""))
    if st.button("Test the AI key"):
        from copilot.agent import test_ai
        st.json(test_ai(S))

# ---------------------------------------------------------------- the AI brief (after the page is drawn, so nothing waits)
if want_ai:
    from copilot.agent import daily_brief
    line, why = daily_brief(S, alerts_mod.brief_facts(state, snap, alerts))
    briefs[state.day] = line
    render_today(line or rules_line, "AI brief" if line else "rules", "" if line else f"AI brief skipped: {why}.")
