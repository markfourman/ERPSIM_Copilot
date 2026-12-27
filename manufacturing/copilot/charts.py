"""Charts for the Overview tab (Altair, ships with Streamlit). Colours follow the product, never its rank.

Categorical palette: the dataviz reference palette (validated for colour-blind separation in light and dark).
Every chart has a hover tooltip and a 'Show the numbers' table next to it in the app.
"""
from __future__ import annotations

import altair as alt
import pandas as pd

LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
OTHER = "#9aa4ad"
# Fixed product order: the same product keeps the same colour in every chart and every game.
ORDER = ["1kg Mixed Fruit Muesli", "1kg Nut Muesli", "1kg Blueberry Muesli", "500g Blueberry Muesli",
         "1kg Strawberry Muesli", "1kg Raisin Muesli", "500g Mixed Fruit Muesli"]


def palette(dark: bool) -> list:
    return DARK if dark else LIGHT


def product_scale(names, dark: bool) -> alt.Scale:
    pal = palette(dark)
    names = list(dict.fromkeys(names))
    dom, rng = [], []
    extra = iter(pal[len(ORDER):])
    for n in names:
        dom.append(n)
        if n in ORDER:
            rng.append(pal[ORDER.index(n)])
        else:
            rng.append(next(extra, OTHER))
    return alt.Scale(domain=dom, range=rng)


def _base(df):
    return alt.Chart(df).properties(height=230)


def bars(df: pd.DataFrame, x: str, y: str, title: str, dark: bool, fmt: str = ",.0f", slot: int = 0, xtitle="Game day"):
    c = palette(dark)[slot]
    return (_base(df).mark_bar(color=c, cornerRadiusEnd=3)
            .encode(x=alt.X(f"{x}:O", title=xtitle, axis=alt.Axis(labelAngle=0, labelOverlap=True)),
                    y=alt.Y(f"{y}:Q", title=title),
                    tooltip=[alt.Tooltip(f"{x}:O", title=xtitle), alt.Tooltip(f"{y}:Q", title=title, format=fmt)]))


def lines(df: pd.DataFrame, x: str, series: list[tuple[str, str]], title: str, dark: bool, fmt: str = ",.0f",
          rules: list[tuple[float, str]] | None = None):
    """Several measures of the SAME unit on one axis (e.g. boxes sold vs made). Never two scales."""
    long = df.melt(id_vars=[x], value_vars=[c for c, _ in series], var_name="m", value_name="v")
    names = dict(series)
    long["series"] = long["m"].map(names)
    pal = palette(dark)
    ch = (_base(long).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=18))
          .encode(x=alt.X(f"{x}:Q", title="Game day"), y=alt.Y("v:Q", title=title),
                  color=alt.Color("series:N", scale=alt.Scale(domain=[n for _, n in series], range=pal[:len(series)]),
                                  legend=alt.Legend(orient="top", title=None)),
                  tooltip=[alt.Tooltip(f"{x}:Q", title="Day"), "series:N", alt.Tooltip("v:Q", title=title, format=fmt)]))
    for val, label in rules or []:
        r = pd.DataFrame({"y": [val], "label": [label]})
        ch += alt.Chart(r).mark_rule(strokeDash=[4, 4], color=OTHER).encode(y="y:Q", tooltip=["label:N"])
    return ch


def product_lines(df: pd.DataFrame, value: str, title: str, dark: bool, fmt: str = ",.0f"):
    sc = product_scale(df["product"].unique(), dark)
    return (_base(df).mark_line(strokeWidth=2)
            .encode(x=alt.X("day:Q", title="Game day"), y=alt.Y(f"{value}:Q", title=title),
                    color=alt.Color("product:N", scale=sc, legend=alt.Legend(orient="top", title=None, columns=2)),
                    tooltip=[alt.Tooltip("day:Q", title="Day"), "product:N", alt.Tooltip(f"{value}:Q", title=title, format=fmt)]))


def donut(df: pd.DataFrame, label: str, value: str, title: str, dark: bool, products: bool = True, fmt: str = ",.0f"):
    d = df[df[value] > 0].copy()
    tot = d[value].sum() or 1
    d["pct"] = d[value] / tot
    if products:
        sc = product_scale(d[label], dark)
    else:
        sc = alt.Scale(domain=list(d[label]), range=palette(dark)[:len(d)])
    return (alt.Chart(d).mark_arc(innerRadius=55, padAngle=0.02, cornerRadius=3)
            .encode(theta=alt.Theta(f"{value}:Q", stack=True),
                    color=alt.Color(f"{label}:N", scale=sc, legend=alt.Legend(orient="right", title=None)),
                    tooltip=[alt.Tooltip(f"{label}:N", title=title), alt.Tooltip(f"{value}:Q", format=fmt),
                             alt.Tooltip("pct:Q", title="share", format=".0%")])
            .properties(height=230))


def dots(df: pd.DataFrame, cat: str, series: list[tuple[str, str]], title: str, dark: bool, fmt: str = ",.2f"):
    """Dot plot: one row per category, one dot per series (e.g. our price vs rivals' price). Same unit, one axis."""
    pal = palette(dark)
    long = df.melt(id_vars=[cat], value_vars=[c for c, _ in series], var_name="m", value_name="v").dropna()
    long["series"] = long["m"].map(dict(series))
    return (alt.Chart(long).mark_point(filled=True, size=160, opacity=1)
            .encode(y=alt.Y(f"{cat}:N", title=None, sort=list(df[cat]), axis=alt.Axis(labelLimit=220)),
                    x=alt.X("v:Q", title=title, scale=alt.Scale(zero=False, nice=True)),
                    color=alt.Color("series:N", scale=alt.Scale(domain=[n for _, n in series], range=pal[:len(series)]),
                                    legend=alt.Legend(orient="top", title=None)),
                    shape=alt.Shape("series:N", scale=alt.Scale(domain=[n for _, n in series], range=["circle", "diamond"]),
                                    legend=None),
                    tooltip=[f"{cat}:N", "series:N", alt.Tooltip("v:Q", title=title, format=fmt)])
            .properties(height=55 * len(df) + 130))


def hbars(df: pd.DataFrame, cat: str, value: str, title: str, dark: bool, fmt: str = ",.1f", slot: int = 0):
    """Horizontal bars, one series (e.g. final valuation per past game)."""
    return (alt.Chart(df).mark_bar(color=palette(dark)[slot], cornerRadiusEnd=3, height=16)
            .encode(y=alt.Y(f"{cat}:N", title=None, sort=list(df[cat]), axis=alt.Axis(labelLimit=260)),
                    x=alt.X(f"{value}:Q", title=title), tooltip=[f"{cat}:N", alt.Tooltip(f"{value}:Q", title=title, format=fmt)])
            .properties(height=34 * len(df) + 90))
