"""How does each product's sales react to price? Learned from THIS game's own data, like the guide asks.

ln(units per day) = a + b * ln(price), fitted on recent days when no region sold out (so stock did not cap
sales). b is the price sensitivity: b = -2.5 means 10% higher price -> about 25% fewer units.
Until our own price changes give enough signal, a prior guess (rules.prior_sensitivity) is blended in and
labelled as a guess. The ERPsim built-in AI was trained on many games; we cannot access it, so this is our
own, more humble version: it starts from a guess and learns only from what we try.

price_tests() measures each price change we made: units per day before vs after, corrected by what the
unchanged products did over the same days (so a market-wide swing is not mistaken for our price effect).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import PRODUCT_KEYS, REGION_KEYS


def in_stock_days(st, key: str) -> set:
    """Days on which no region ran dry for this product."""
    out = set()
    for day in range(1, st.day + 1):
        if not any(day in st.sold_out_days.get((key, r), set()) for r in REGION_KEYS):
            out.add(day)
    return out


def _fit(prices, qty):
    p, q = np.asarray(prices, float), np.asarray(qty, float)
    ok = (p > 0) & (q > 0)
    p, q = p[ok], q[ok]
    if len(p) < 4 or np.std(np.log(p)) < 0.01:
        return None
    X = np.vstack([np.ones(len(p)), np.log(p)]).T
    coef, *_ = np.linalg.lstsq(X, np.log(q), rcond=None)
    pred = X @ coef
    ss_res = float(((np.log(q) - pred) ** 2).sum())
    ss_tot = float(((np.log(q) - np.log(q).mean()) ** 2).sum()) or 1e-9
    return {"a": float(coef[0]), "b": float(coef[1]), "n": int(len(p)), "r2": round(1 - ss_res / ss_tot, 2)}


def price_response(st, key: str, window: int = 20) -> dict:
    r = st.r
    h = st.price_history
    out = {"product": key, "source": "prior guess", "sensitivity": r.prior_sensitivity, "n": 0, "r2": None,
           "quality": "guess (no price changes yet)"}
    if h.empty:
        return out
    ok_days = in_stock_days(st, key)
    x = h[(h["product"] == key) & (h["day"] > st.day - window) & (h["day"].isin(ok_days)) & (h["qty"] > 0)]
    fit = _fit(x["price"], x["qty"]) if not x.empty else None
    if fit and fit["b"] < 0:
        w0, n = r.prior_weight_days, fit["n"]
        b = (w0 * r.prior_sensitivity + n * fit["b"]) / (w0 + n)
        out.update(source=f"our sales, last {window} days (+ guess)", sensitivity=round(b, 2), n=n, r2=fit["r2"],
                   fitted=round(fit["b"], 2))
        out["quality"] = "good" if fit["r2"] >= 0.5 and n >= 8 else ("fair" if fit["r2"] >= 0.2 and n >= 5 else "weak")
    elif fit:
        out.update(n=fit["n"], r2=fit["r2"], quality="unclear (sales rose with price: other teams moved?)")
    return out


def best_price(sensitivity: float, true_cost: float) -> float | None:
    """Profit per day is highest at cost x b / (1 + b), but only when b < -1 (otherwise: raise)."""
    if sensitivity is None or sensitivity >= -1.0 or true_cost <= 0:
        return None
    return true_cost * sensitivity / (1.0 + sensitivity)


def price_tests(st, min_change: float = 0.01, span: int = 2) -> list[dict]:
    """Every price change we made, and what it did to units/day and profit/day (with a control group)."""
    h = st.price_history
    if h.empty:
        return []
    events = []
    piv_p = h.pivot_table(index="day", columns="product", values="price")
    piv_q = h.pivot_table(index="day", columns="product", values="qty").fillna(0)
    days = sorted(piv_p.index)
    for key in PRODUCT_KEYS:
        if key not in piv_p:
            continue
        ser = piv_p[key].dropna()
        prev_day, prev_p = None, None
        for d, pr in ser.items():
            if prev_p is not None and abs(pr / prev_p - 1) >= min_change:
                before = [x for x in days if d - span <= x < d]
                after = [x for x in days if d <= x < d + span]
                if len(before) >= 1 and len(after) >= 1:
                    q0, q1 = piv_q.loc[before, key].mean(), piv_q.loc[after, key].mean()
                    ctrl = [k for k in PRODUCT_KEYS if k != key and k in piv_p
                            and piv_p.loc[before + after, k].dropna().pct_change().abs().fillna(0).max() < min_change]
                    c0 = piv_q.loc[before, ctrl].sum(axis=1).mean() if ctrl else np.nan
                    c1 = piv_q.loc[after, ctrl].sum(axis=1).mean() if ctrl else np.nan
                    ctrl_ratio = (c1 / c0) if ctrl and c0 > 0 else 1.0
                    adj = (q1 / q0) / ctrl_ratio if q0 > 0 and ctrl_ratio > 0 else np.nan
                    dp = pr / prev_p - 1
                    elastic = (math.log(adj) / math.log(pr / prev_p)) if adj and adj > 0 and dp != 0 else None
                    cost = st.product_costs.get(key, {}).get("true_cost") if hasattr(st, "product_costs") else None
                    events.append({
                        "product": key, "name": st.name(key), "day": int(d), "old_price": round(prev_p, 2),
                        "new_price": round(pr, 2), "change_pct": round(dp * 100, 1),
                        "units_before": round(q0, 1), "units_after": round(q1, 1),
                        "control_change_pct": round((ctrl_ratio - 1) * 100, 1),
                        "adjusted_units_change_pct": round((adj - 1) * 100, 1) if adj == adj else None,
                        "implied_sensitivity": round(elastic, 2) if elastic is not None else None,
                        "control_products": ", ".join(ctrl) or "none",
                        "sold_out_in_window": any(x in st.sold_out_days.get((key, r), set())
                                                  for x in before + after for r in REGION_KEYS),
                        "true_cost_now": cost,
                    })
            prev_day, prev_p = d, pr
    return sorted(events, key=lambda e: (e["day"], e["product"]))
