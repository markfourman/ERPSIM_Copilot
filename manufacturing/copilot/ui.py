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
.chips{{display:flex;flex-wrap:wrap;gap:.35rem;margin:.1rem 0 .5rem 0}}
.chip{{font-size:.76rem;color:{p['sub']};border:1px solid {p['border']};background:{p['chip']};border-radius:999px;
  padding:.12rem .6rem;white-space:nowrap}}
.chip b{{color:{p['text']};font-weight:650}}
.chip.warn{{border-color:#F79009;background:rgba(247,144,9,0.14)}}
.bignums{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.6rem;margin:.2rem 0 .6rem 0}}
.bignum{{border:1px solid {p['border']};border-radius:12px;padding:.6rem .9rem;background:{p['card']}}}
.bignum .v{{font-size:clamp(1.5rem,2.6vw,2.1rem);font-weight:750;color:{p['text']};line-height:1.15;white-space:nowrap}}
.bignum .l{{font-size:.8rem;color:{p['sub']}}}
.bignum .s{{font-size:.75rem;color:{p['muted']}}}
.takeaways{{margin:.1rem 0 .8rem 0;padding-left:1.1rem}}
.takeaways li{{margin:.15rem 0;color:{p['text']};font-size:.92rem}}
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
