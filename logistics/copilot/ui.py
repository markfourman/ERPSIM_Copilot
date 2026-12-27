"""Look and feel: light/dark palettes, page CSS, severity colours for tables, header logos, the day timer.

Severity colours are see-through so they read on both themes:
critical = red · high = orange · medium = amber · low = blue · ok = green.
"""
from __future__ import annotations

import base64
import html
from pathlib import Path

import pandas as pd

SEV_BG = {"critical": "rgba(217,45,32,0.30)", "high": "rgba(247,144,9,0.30)", "medium": "rgba(253,176,34,0.18)",
          "low": "rgba(46,144,250,0.14)", "ok": "rgba(18,183,106,0.16)", "": ""}
SEV_SOLID = {"critical": "#D92D20", "high": "#F79009", "medium": "#DC9B04", "low": "#2E90FA", "ok": "#12B76A"}
SEV_LABEL = {"critical": "CRITICAL", "high": "HIGH", "medium": "MEDIUM", "low": "LOW", "ok": "OK"}

LOGO_NAMES = {"seneca": ("seneca_logo", "Seneca Polytechnic"), "erpsim": ("erpsim_logo", "ERPsim")}


def palette(dark: bool) -> dict:
    if dark:
        return {"bg": "#0F1418", "card": "#171D22", "card2": "#1E262D", "border": "#2C3640", "text": "#E7ECF0",
                "sub": "#B3BEC8", "muted": "#8D99A5", "accent": "#4FB393", "accent_bg": "rgba(79,179,147,0.14)",
                "act": "#F97066", "do": "#4FB393", "watch": "#FDB022", "chip": "#26303A"}
    return {"bg": "#FFFFFF", "card": "#FFFFFF", "card2": "#F7F9FA", "border": "#E4E7EC", "text": "#1C2B33",
            "sub": "#475467", "muted": "#667085", "accent": "#2E6B5B", "accent_bg": "rgba(46,107,91,0.08)",
            "act": "#B42318", "do": "#2E6B5B", "watch": "#B54708", "chip": "#F2F4F7"}


def css(p: dict) -> str:
    return f"""<style>
.hdr{{display:flex;align-items:center;gap:.9rem;margin:-.6rem 0 .2rem 0}}
.hdr .logos{{display:flex;align-items:center;gap:.6rem}}
.hdr .logos img{{height:42px;width:auto;border-radius:6px}}
.hdr .badge{{font-size:.72rem;font-weight:700;letter-spacing:.04em;color:{p['sub']};border:1px solid {p['border']};
  border-radius:6px;padding:.25rem .5rem;background:{p['chip']};white-space:nowrap}}
.hdr .title{{font-size:1.45rem;font-weight:700;color:{p['text']};line-height:1.15}}
.hdr .subtitle{{font-size:.82rem;color:{p['muted']}}}
.dayline{{font-size:1.02rem;color:{p['text']};margin:.1rem 0 .35rem 0}}
.dayline b{{color:{p['accent']}}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:.55rem;margin:.4rem 0 .9rem 0}}
.kpi{{padding:.5rem .75rem;border:1px solid {p['border']};border-left:5px solid {p['accent']};border-radius:10px;
  background:{p['card']};min-width:0}}
.kpi.critical{{border-left-color:#D92D20}}.kpi.high{{border-left-color:#F79009}}.kpi.medium{{border-left-color:#DC9B04}}
.kpi.ok{{border-left-color:#12B76A}}
.kpi .l{{font-size:.76rem;color:{p['sub']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.kpi .v{{font-size:clamp(1.0rem,1.7vw,1.45rem);font-weight:650;color:{p['text']};line-height:1.3;white-space:nowrap}}
.kpi .s{{font-size:.72rem;color:{p['muted']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.livebar{{font-size:.8rem;color:{p['sub']};margin:0 0 .3rem 0;line-height:1.5}}
.livebar .dot{{display:inline-block;width:.6rem;height:.6rem;border-radius:50%;margin-right:.45rem}}
.card-h{{display:flex;align-items:center;justify-content:space-between;gap:.5rem;margin-bottom:.25rem}}
.card-h .t{{font-weight:700;font-size:1.0rem;color:{p['text']}}}
.card-h .tx{{font-size:.72rem;color:{p['muted']};font-family:ui-monospace,Menlo,Consolas,monospace}}
.pill{{display:inline-block;font-size:.7rem;font-weight:800;letter-spacing:.05em;border-radius:999px;padding:.12rem .55rem;
  color:#fff;white-space:nowrap}}
.pill.critical{{background:#D92D20}}.pill.high{{background:#F79009}}.pill.medium{{background:#DC9B04}}
.pill.low{{background:#2E90FA}}.pill.ok{{background:#12B76A}}.pill.idle{{background:{p['muted']}}}
.card-b{{font-size:.88rem;color:{p['text']};line-height:1.45}}
.card-b .why{{font-size:.78rem;color:{p['muted']};margin-top:.25rem}}
.card-b table{{border-collapse:collapse;width:100%;margin:.2rem 0}}
.card-b td{{padding:.12rem .3rem;border-bottom:1px solid {p['border']};font-variant-numeric:tabular-nums}}
.card-b td.n{{text-align:right;font-weight:650}}
.card-b td.chg{{background:rgba(247,144,9,0.22)}}
.alerts{{border:1px solid {p['border']};border-radius:10px;padding:.5rem .85rem;margin:.2rem 0 .8rem 0;background:{p['card']}}}
.alerts .brief{{font-weight:650;color:{p['text']}}}
.alerts .src{{font-weight:400;font-size:.7rem;color:{p['muted']};margin-left:.5rem;border:1px solid {p['border']};
  border-radius:6px;padding:0 .35rem;white-space:nowrap}}
.alerts ul{{margin:.35rem 0 0 0;padding-left:1.15rem}}
.alerts li{{margin:.12rem 0;font-size:.88rem;color:{p['sub']}}}
.alerts li.act{{font-weight:650;color:{p['text']}}}
.alerts li.act::marker{{color:{p['act']}}}.alerts li.do::marker{{color:{p['do']}}}.alerts li.watch::marker{{color:{p['watch']}}}
.alerts .note{{font-size:.75rem;color:{p['muted']};margin-top:.3rem}}
.demo{{background:rgba(247,144,9,0.16);border:1px solid #F79009;border-radius:8px;padding:.35rem .7rem;margin:0 0 .6rem 0;
  font-size:.85rem;color:{p['text']}}}
.sevrow{{display:flex;gap:.6rem;align-items:flex-start;border:1px solid {p['border']};border-left:6px solid var(--c);
  border-radius:10px;padding:.5rem .75rem;margin:.35rem 0;background:{p['card']}}}
.sevrow .e{{font-weight:750;color:{p['text']};min-width:5.5rem;text-align:right;font-variant-numeric:tabular-nums}}
.sevrow .b{{flex:1;color:{p['text']};font-size:.9rem}}
.sevrow .b .d{{color:{p['sub']};font-size:.82rem}}
.sevrow .b .f{{color:{p['accent']};font-size:.82rem;margin-top:.15rem}}
.legend{{font-size:.75rem;color:{p['muted']}}}
.legend span{{display:inline-block;width:.75rem;height:.75rem;border-radius:3px;margin:0 .25rem -.1rem .6rem}}
.st-key-chime{{display:none}}
.vend{{display:flex;align-items:center;gap:.6rem;border-radius:10px;padding:.45rem .75rem;margin:.2rem 0 .45rem 0;
  font-size:.9rem;color:{p['text']};border:2px solid var(--c);background:var(--b)}}
.vend .big{{font-size:1.15rem;font-weight:850;letter-spacing:.02em;color:var(--c);white-space:nowrap}}
.vend .s{{font-size:.8rem;color:{p['sub']}}}
.step{{font-size:.92rem;color:{p['text']}}}
.d1note{{font-size:.82rem;color:{p['sub']};margin:.1rem 0 .5rem 0}}
</style>"""


# ---------------------------------------------------------------- header logos
def find_logo(assets: Path, stem: str) -> Path | None:
    for ext in (".png", ".svg", ".jpg", ".jpeg", ".webp"):
        f = assets / f"{stem}{ext}"
        if f.exists() and f.stat().st_size > 0:
            return f
    return None


def logo_block(assets: Path) -> tuple[str, list[str]]:
    """The two logos if their files are in assets/ (you add the official ones), else plain name badges."""
    parts, missing = [], []
    for key, (stem, label) in LOGO_NAMES.items():
        f = find_logo(assets, stem)
        if f is None:
            parts.append(f"<span class='badge' title='Add {stem}.png to the assets folder to show the logo'>"
                         f"{html.escape(label.upper())}</span>")
            missing.append(f"{stem}.png")
            continue
        mime = {".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(
            f.suffix.lower(), "image/png")
        data = base64.b64encode(f.read_bytes()).decode()
        parts.append(f"<img src='data:{mime};base64,{data}' alt='{html.escape(label)}'>")
    return "<div class='logos'>" + "".join(parts) + "</div>", missing


# ---------------------------------------------------------------- table colours
def _bg(color: str) -> str:
    return f"background-color: {color}" if color else ""


def _fmt(styler, df: pd.DataFrame):
    """Readable numbers: 2 decimals for euros, 1 for days and shares, thousands separators, '—' for blanks."""
    fmts = {}
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            name = str(c).lower()
            fmts[c] = ("{:,.1f}" if "%" in name else
                       "{:,.2f}" if ("€" in name or "price" in name or "cost" in name or "margin" in name) else "{:,.1f}")
        elif pd.api.types.is_integer_dtype(df[c]):
            fmts[c] = "{:,}"
    return styler.format(fmts, na_rep="—")


def style_rows(df: pd.DataFrame, sev: pd.Series | list, cols: list | None = None):
    """Colour whole rows (or just `cols`) by a severity per row."""
    sev = list(sev)
    d = df.reset_index(drop=True)

    def f(row):
        c = _bg(SEV_BG.get(sev[row.name] if row.name < len(sev) else "", ""))
        return [c if (cols is None or col in cols) else "" for col in row.index]
    return _fmt(d.style.apply(f, axis=1), d)


def scale(v, good: float, bad: float) -> str:
    """Severity for a number between a good and a bad value (either direction)."""
    if v is None or v != v:
        return ""
    t = (v - good) / (bad - good) if bad != good else 0.0
    return "ok" if t <= 0.25 else "medium" if t <= 0.6 else "high" if t <= 1.0 else "critical"


def style_cells(df: pd.DataFrame, rules: dict):
    """rules = {column: function(value, row) -> severity}. Unlisted columns stay plain."""
    d = df.reset_index(drop=True)

    def f(row):
        return [_bg(SEV_BG.get(rules[c](row[c], row), "")) if c in rules else "" for c in row.index]
    return _fmt(d.style.apply(f, axis=1), d)


def legend() -> str:
    return ("<div class='legend'>Colours:" + "".join(
        f"<span style='background:{SEV_SOLID[k]}'></span>{SEV_LABEL[k].lower()}" for k in ("critical", "high", "medium", "ok"))
            + "</div>")


# ---------------------------------------------------------------- day timer
def timer_html(day: int, left: float | None, length: float, source: str, p: dict, changes: str, warn: bool) -> str:
    """A small countdown that ticks in the browser between data refreshes."""
    left_js = "null" if left is None else f"{max(0.0, left):.1f}"
    warn_css = "#D92D20" if warn else p["muted"]
    return f"""<div style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;display:flex;align-items:center;
gap:14px;font-size:14px;color:{p['text']};padding:2px 0">
<div style="flex:0 0 auto"><b>Day {day}</b></div>
<div style="flex:1 1 auto;max-width:320px;height:10px;border-radius:6px;background:{p['chip']};overflow:hidden">
<div id="bar" style="height:100%;width:0%;background:{p['accent']};transition:width .9s linear"></div></div>
<div id="t" style="flex:0 0 auto;font-variant-numeric:tabular-nums;min-width:120px"></div>
<div style="flex:0 0 auto;font-size:12px;color:{p['muted']}">day ≈ {length:.0f} s ({html.escape(source)})</div>
<div style="flex:0 0 auto;font-size:12px;color:{warn_css}">{html.escape(changes)}</div>
</div>
<script>
let left = {left_js}; const len = {max(1.0, length):.1f};
function draw() {{
  const t = document.getElementById('t'), bar = document.getElementById('bar');
  if (left === null) {{ t.textContent = 'waiting for the next day'; bar.style.width = '0%'; return; }}
  const s = Math.max(0, left);
  t.textContent = s > 0 ? ('≈ ' + Math.ceil(s) + ' s left') : 'new day due…';
  t.style.color = s < 10 ? '#D92D20' : '{p['text']}';
  bar.style.width = (100 * (1 - s / len)) + '%';
  bar.style.background = s < 10 ? '#D92D20' : '{p['accent']}';
}}
draw(); setInterval(() => {{ if (left !== null) left -= 1; draw(); }}, 1000);
</script>"""


def vendor_strip(vd: dict, wrong: list | None = None, compact: bool = False) -> str:
    """The V04 / V08 decision as a coloured strip (green = V04 everywhere; red = a recent PO went to the wrong vendor)."""
    import html as _h
    if wrong:
        c, b = SEV_SOLID["critical"], SEV_BG["critical"]
        big = "CHECK VENDOR"
        txt = "; ".join(f"day {w['day']}: {w['units']:,} units went to {w['vendor']} (+€{w['extra_eur']:,})" for w in wrong[:2])
        txt += ". Next ME59N: every line V04."
    else:
        c, b = (SEV_SOLID["ok"], SEV_BG["ok"]) if vd["all_v04"] else (SEV_SOLID["high"], SEV_BG["high"])
        big = "VENDOR V04" if vd["all_v04"] else "VENDOR SPLIT"
        txt = ((f"every line · V08 = <b>+€{vd['v08_extra_eur']:,}</b>" if compact else
                f"on every line · V08 would cost <b>+€{vd['v08_extra_eur']:,}</b> on {vd['units']:,} units")
               if vd["all_v04"] else _h.escape(vd["verdict"]))
        if not compact:
            txt += f"<div class='s'>{_h.escape(vd['check'])}</div>"
    return f"<div class='vend' style='--c:{c};--b:{b}'><span class='big'>{big}</span><span>{txt}</span></div>"


# ---------------------------------------------------------------- easy numbers
def short_eur(x, signed: bool = False) -> str:
    """€1.04M, €55.1K, €850, −€8.6K: easy to read at a glance (tables keep the full numbers)."""
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    x = float(x)
    sign = "−" if x < 0 else ("+" if signed and x > 0 else "")
    a = abs(x)
    if a >= 1e6:
        body = f"{a / 1e6:.2f}M"
    elif a >= 1e4:
        body = f"{a / 1e3:.0f}K"
    elif a >= 1e3:
        body = f"{a / 1e3:.1f}K"
    else:
        body = f"{a:,.0f}"
    return f"{sign}€{body}"


def short_num(x) -> str:
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    x = float(x)
    a = abs(x)
    return (f"{x / 1e6:.2f}M" if a >= 1e6 else f"{x / 1e3:.1f}K" if a >= 1e4 else f"{x:,.0f}")


def chips_html(chips: list[dict], p: dict) -> str:
    """Disruptions in force as coloured chips (red = new today, amber = in force, grey outline = not sure yet)."""
    if not chips:
        return ""
    parts = []
    for c in chips:
        col = "#D92D20" if c.get("new") else ("#DC9B04" if c.get("sure", True) else p["muted"])
        tag = "NEW · " if c.get("new") else ""
        src = "found in the feed" if c.get("auto") else "picked"
        tip = html.escape((c.get("evidence") or "") + (" First move: " + c["first_move"] if c.get("first_move") else ""))
        parts.append(f"<span class='chip' style='--c:{col}' title='{tip}'><b>{tag}{html.escape(c['name'])}</b>"
                     f"<span class='s'>{html.escape(c.get('since') or '')} · {src}{'' if c.get('sure', True) else ' · check'}"
                     "</span></span>")
    return "<div class='chips'><span class='lbl'>Disruptions in force:</span>" + "".join(parts) + "</div>"


def big_numbers_html(items: list[tuple]) -> str:
    """Large, plain numbers: (label, value, small note, severity)."""
    return "<div class='bign'>" + "".join(
        f"<div class='b {sev}'><div class='l'>{html.escape(l)}</div><div class='v'>{html.escape(v)}</div>"
        f"<div class='s'>{html.escape(s)}</div></div>" for l, v, s, sev in items) + "</div>"


EXTRA_CSS = """<style>
.chips{{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.1rem 0 .55rem 0}}
.chips .lbl{{font-size:.78rem;color:{muted};margin-right:.2rem}}
.chip{{display:inline-flex;flex-direction:column;border:2px solid var(--c);border-radius:10px;padding:.18rem .55rem;
  font-size:.82rem;color:{text};background:{card};line-height:1.25}}
.chip b{{color:var(--c)}} .chip .s{{font-size:.7rem;color:{muted}}}
.bign{{display:grid;grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:.7rem;margin:.3rem 0 1rem 0}}
.bign .b{{border:1px solid {border};border-radius:12px;padding:.7rem .9rem;background:{card};border-top:6px solid {accent}}}
.bign .b.critical{{border-top-color:#D92D20}}.bign .b.high{{border-top-color:#F79009}}.bign .b.ok{{border-top-color:#12B76A}}
.bign .l{{font-size:.85rem;color:{sub}}}
.bign .v{{font-size:1.85rem;font-weight:750;color:{text};line-height:1.15;font-variant-numeric:tabular-nums}}
.bign .s{{font-size:.76rem;color:{muted}}}
.takeaway{{font-size:.95rem;color:{text};border-left:4px solid {accent};padding:.2rem .7rem;margin:.2rem 0 .6rem 0}}
</style>"""


def extra_css(p: dict) -> str:
    return EXTRA_CSS.format(**p)


# ---------------------------------------------------------------- charts (Altair ships with Streamlit)
PRODUCT_COLORS = {"Milk": "#2E90FA", "Cream": "#9E77ED", "Yoghurt": "#12B76A", "Cheese": "#F79009", "Butter": "#DC9B04",
                  "Ice Cream": "#EE46BC"}


def _alt():
    try:
        import altair as alt
        return alt
    except Exception:  # noqa: BLE001
        return None


def donut(rows: list[dict], cat: str, val: str, title: str = "", colors: dict | None = None, height: int = 260):
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty or df[val].sum() <= 0:
        return None
    df = df[df[val] > 0].copy()
    df["share"] = df[val] / df[val].sum()
    enc_color = alt.Color(f"{cat}:N", legend=alt.Legend(title=None, orient="right"))
    if colors:
        keys = [k for k in df[cat] if k in colors]
        if len(keys) == len(df):
            enc_color = alt.Color(f"{cat}:N", scale=alt.Scale(domain=keys, range=[colors[k] for k in keys]),
                                  legend=alt.Legend(title=None, orient="right"))
    base = alt.Chart(df, **({"title": title} if title else {})).encode(
        theta=alt.Theta(f"{val}:Q", stack=True), color=enc_color,
        tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=",.0f"), alt.Tooltip("share:Q", format=".0%")])
    labels = base.transform_filter("datum.share >= 0.04").mark_text(radius=112, size=12).encode(
        text=alt.Text("share:Q", format=".0%"))
    return (base.mark_arc(innerRadius=48, outerRadius=90) + labels).properties(height=height,
                                                                                padding={"top": 18, "bottom": 18})


def hbars(rows: list[dict], cat: str, val: str, title: str = "", color: str = "#2E6B5B", fmt: str = ",.0f",
          highlight: str | None = None, height: int | None = None, order: str = "value",
          highlight_color: str = "#2E90FA"):
    """Horizontal bars with the value printed at the end of each bar. order="value" puts the biggest first;
    order="given" keeps the rows as passed (days in order). highlight = a True/False column drawn in highlight_color
    (our team), the others in grey."""
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty:
        return None
    if order == "value":
        df = df.sort_values(val, ascending=False)
    sort = list(df[cat])
    col = (alt.condition(alt.datum[highlight], alt.value(highlight_color), alt.value("#98A2B3"))
           if highlight and highlight in df else alt.value(color))
    base = alt.Chart(df, **({"title": title} if title else {})).encode(
        y=alt.Y(f"{cat}:N", sort=sort, title=None), x=alt.X(f"{val}:Q", title=None),
        tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=fmt)])
    ch = base.mark_bar().encode(color=col) + base.mark_text(align="left", dx=4).encode(
        text=alt.Text(f"{val}:Q", format=fmt))
    return ch.properties(height=height or max(120, 34 * len(df)))


def profit_bars(rows: list[dict], height: int = 230):
    """Profit per day: green up, red down; carbon bill days stand out by themselves."""
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty:
        return None
    return alt.Chart(df).mark_bar().encode(
        x=alt.X("day:O", title="game day"), y=alt.Y("profit:Q", title="profit that day (€)"),
        color=alt.condition("datum.profit < 0", alt.value("#D92D20"), alt.value("#12B76A")),
        tooltip=[alt.Tooltip("day:O"), alt.Tooltip("profit:Q", format=",.0f"), alt.Tooltip("valuation:Q", format=",.0f")]
    ).properties(height=height)


def stacked_stock(rows: list[dict], height: int = 260):
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty or df["units"].sum() <= 0:
        return None
    keys = list(PRODUCT_COLORS)
    return alt.Chart(df).mark_bar().encode(
        y=alt.Y("where:N", title=None), x=alt.X("sum(units):Q", title="units"),
        color=alt.Color("product:N", scale=alt.Scale(domain=keys, range=[PRODUCT_COLORS[k] for k in keys]),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=[alt.Tooltip("where:N"), alt.Tooltip("product:N"), alt.Tooltip("units:Q", format=",.0f")]
    ).properties(height=height)


def stock_lines(rows: list[dict], free: int = 4000, height: int = 240):
    """Stock at the start of each day by warehouse (stacked areas) with the free 4,000 line in red."""
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty or "total" not in df:
        return None
    parts = [c for c in ("main", "north", "south", "west") if c in df]
    long = df.melt(id_vars=["day"], value_vars=parts, var_name="warehouse", value_name="units")
    long["warehouse"] = long["warehouse"].str.capitalize()
    area = alt.Chart(long).mark_area(opacity=0.85).encode(
        x=alt.X("day:Q", title="game day (stock at the start of the day)"),
        y=alt.Y("units:Q", stack=True, title="units"),
        color=alt.Color("warehouse:N", scale=alt.Scale(domain=["Main", "North", "South", "West"],
                                                         range=["#98A2B3", "#2E90FA", "#12B76A", "#F79009"]),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=[alt.Tooltip("day:Q"), alt.Tooltip("warehouse:N"), alt.Tooltip("units:Q", format=",.0f")])
    tot = alt.Chart(df).mark_line(color="#101828", strokeWidth=1).encode(
        x="day:Q", y="total:Q", tooltip=[alt.Tooltip("day:Q"), alt.Tooltip("total:Q", format=",.0f", title="all")])
    rule = alt.Chart(pd.DataFrame({"y": [free]})).mark_rule(color="#D92D20", strokeDash=[5, 4]).encode(y="y:Q")
    return (area + tot + rule).properties(height=height)


def price_vs_target(rows: list[dict], height: int | None = None):
    """Our price minus the target, per product: 0 = on target, right = dearer, left = cheaper. Orange beyond €2."""
    alt = _alt()
    df = pd.DataFrame(rows)
    if alt is None or df.empty or "gap_eur" not in df:
        return None
    df = df.assign(off=df["gap_eur"].abs() > 2.0)
    base = alt.Chart(df).encode(
        y=alt.Y("product:N", title=None, sort=list(df["product"])),
        x=alt.X("gap_eur:Q", title="our price minus target (€ per unit)"),
        tooltip=[alt.Tooltip("product:N"), alt.Tooltip("price_now:Q", format=",.2f", title="our price"),
                 alt.Tooltip("target:Q", format=",.2f"), alt.Tooltip("full_cost:Q", format=",.2f", title="full cost"),
                 alt.Tooltip("gap_eur:Q", format="+,.2f", title="gap €")])
    bars = base.mark_bar().encode(color=alt.condition("datum.off", alt.value("#F79009"), alt.value("#12B76A")))
    text = base.mark_text(align="left", dx=4).encode(text=alt.Text("gap_eur:Q", format="+,.2f"))
    rule = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#667085").encode(x="x:Q")
    return (bars + text + rule).properties(height=height or max(150, 34 * len(df)))
