"""Demand: units per day for each product x region, at any price we might charge.

How it works (docs/DEMAND_PLANNING.md has the evidence):
- Customers react to the EURO gap, not the percent gap. In all four practice games each €1 above list cost about 16%
  of a team's units, for every product (fitted slope -0.17 per €). So a +5% raise costs Milk ~22% of its units
  (€1.50) but Cheese ~55% (€4.50). Rivals' prices barely matter (+0.01 per € they charge above list).
- Each day a region had our stock tells us something. We convert what sold into "units per day at the LIST price"
  (undoing our own price at the time), so a cheap sell-out isn't read as huge demand and a high-price day isn't read
  as demand vanishing. Days that sold out are lower bounds, so they count a bit higher (x1.3). Days the region had
  no stock and only big main-warehouse orders sold count half, without the uplift (they are lumpy).
- Newer days count more (half-life 5 days). The four-game prior (config.DEMAND_PRIOR_AT_LIST) is worth 3 days per
  cell, and a game-wide level factor learns from ALL products at once (prior worth 10 cell-days, so one odd day can't
  swing it). Checked on all four games: expected sales on stocked days = 0.97 x actual.
- Once the Market table has data (every 5 days, all teams), each product's REGIONAL split in the prior moves toward
  the whole market's split, so a market that differs from practice (Dec 1 / Dec 4) is picked up faster, including in
  regions where we have no stock. Product totals are left alone: market units are capped by everyone's stockouts.
- Never zero: a product that never reached a region still has the prior, so the plan keeps every product in every
  region (Nov 25 evening: the old method gave Cheese, Butter and Ice Cream a target of 0).
"""
from __future__ import annotations

import math

import numpy as np

from .config import DEMAND_PRIOR_AT_LIST, PRODUCT_KEYS, REGION_KEYS, REGIONS

CENSOR_UPLIFT = 1.3      # a sold-out day saw more customers than units; +30% is the rehearsals' typical gap
LEVEL_STRENGTH = 10.0    # the prior's weight in the game-wide level, in cell-days. Was 3: on day 2 of game 4 two big
                         # main-warehouse orders pushed the level to 2.1x and every target up the full €4 cap
CENTRAL_ONLY_WEIGHT = 0.5  # a day the region had no stock and only main-warehouse orders sold: lumpy, half weight
CENTRAL_ONLY_UPLIFT = False  # ... and no sold-out uplift (four-game check: calibration 0.97, day-2 level <= 1.5x)
LOOKBACK = 20            # days of history used
MARKET_BLEND = True      # adapt the practice REGIONAL split with the whole market's split (Market table, every 5 days)
MARKET_PRIOR_PERIODS = 1.0  # the practice split counts as 1 period (5 days) of whole-market data; period 1 counts half.
                         # Test (4 games, all teams): same market -> MAE +0.5%; North/West swapped -> MAE -6%
GAP_CAP = 10.0           # euros: beyond ±€10 from list the response flattens (rehearsals: >+€7 above market still sold
                         # ~22% of the at-market volume), so price conversions never extrapolate further than this


def _gap(p: float, list_price: float) -> float:
    return max(-GAP_CAP, min(GAP_CAP, p - list_price))


def market_shares(st) -> dict | None:
    """Whole-market regional split per product (all teams) from the Market table. Exports hold one identical copy per
    company; period 1 counts half (it mostly shows where teams sent their starting stock)."""
    m = st.df("Market")
    if m is None or m.empty or not {"period", "qty", "product", "region"} <= set(m.columns):
        return None
    if "company" in m and m["company"].nunique() > 1:
        m = m[m["company"] == m["company"].iloc[0]]
    m = m[m["period"] <= st.day // 5]
    if m.empty:
        return None
    w = np.where(m["period"] == 1, 0.5, 1.0)
    m = m.assign(wq=m["qty"] * w)
    periods = sorted(int(p) for p in m["period"].unique())
    out = {"periods": periods, "weight": float(sum(0.5 if p == 1 else 1.0 for p in periods)), "share": {}, "units": {}}
    for k in PRODUCT_KEYS:
        x = m[m["product"] == k]
        q = {rg: float(x.loc[x["region"] == rg, "wq"].sum()) for rg in REGION_KEYS}
        tot = sum(q.values())
        out["units"][k] = float(x["qty"].sum())
        if tot >= 60:
            out["share"][k] = {rg: q[rg] / tot for rg in REGION_KEYS}
    return out


class DemandModel:
    def __init__(self, st):
        self.st = st
        self.r = st.r
        self.alpha = max(0.05, float(self.r.eur_sensitivity))
        self.list = {k: float(st.s.product(k)["initial_price"]) for k in PRODUCT_KEYS}
        self._observed = set()
        self._prices = self._daily_prices()
        self.base, self.info = {}, {}
        self.level = 1.0
        self._fit()

    # ------------------------------------------------------------------ inputs
    def _day_complete(self, day: int) -> bool:
        """Today's numbers are only final once tomorrow's opening stock is in the feed (or in a replay)."""
        if day < self.st.day or self.st.replay:
            return True
        return any(k[0] == day + 1 for k in self.st._opening)

    def _daily_prices(self) -> dict:
        """(product, day) -> our price that day. Sale days: what we sold at. Other days: halfway between the prices
        before and after (a raise that killed sales shows up as the next sale price). Today: the price list."""
        st = self.st
        out = {}
        h = st.price_history
        log = getattr(st.s, "price_log", None) or {}          # (product, day) -> price list seen live by the app
        for k in PRODUCT_KEYS:
            known = {}
            if not h.empty:
                x = h[(h["product"] == k) & h["price"].notna()]
                known = {int(d): float(p) for d, p in zip(x["day"], x["price"])}
            for (kk, d), pr in log.items():
                if kk == k and int(d) not in known and pr:
                    known[int(d)] = float(pr)
            self._observed |= {(k, d) for d in known}
            now = st.price_now(k)[0] if st.day else self.list[k]
            days = sorted(known)
            for d in range(1, max(1, st.day) + 1):
                if d in known:
                    out[(k, d)] = known[d]
                    continue
                prev = [known[x] for x in days if x < d]
                nxt = [known[x] for x in days if x > d]
                if prev and nxt:
                    out[(k, d)] = 0.5 * (prev[-1] + nxt[0])
                elif nxt:
                    out[(k, d)] = nxt[0]
                elif prev:
                    out[(k, d)] = 0.5 * (prev[-1] + now)
                else:
                    out[(k, d)] = now
        return out

    # ------------------------------------------------------------------ fit
    def _observations(self):
        """Yield (product, region, day, value_at_list, censored, weight)."""
        st = self.st
        cen = st._central_by_region
        hl = max(0.5, float(self.r.demand_halflife_days))
        for k in PRODUCT_KEYS:
            for rg in REGION_KEYS:
                loc = REGIONS[rg]["loc"]
                for day in range(max(1, st.day - LOOKBACK + 1), st.day + 1):
                    if not self._day_complete(day):
                        continue
                    o = st.opening(loc, k, day)
                    q_reg = st.sold_from(loc, k, day) if o > 0 else 0.0
                    q_cen = float(cen.get((day, k, rg), 0.0))
                    if o <= 0 and q_cen <= 0:
                        continue                      # no stock in the region and no backup sale: no information
                    p = self._prices.get((k, day), self.list[k])
                    q = q_reg + q_cen
                    censored = o <= 0 or q_reg >= o - 0.5
                    central_only = o <= 0
                    v = q * math.exp(self.alpha * _gap(p, self.list[k]))
                    if censored and (CENTRAL_ONLY_UPLIFT or not central_only):
                        v *= CENSOR_UPLIFT
                    w = 0.5 ** ((st.day - day) / hl)
                    if central_only:
                        w *= CENTRAL_ONLY_WEIGHT
                    if q <= 0 and (k, day) not in self._observed:
                        w *= 0.5                      # no sale and we can't see the price that day: half weight
                    yield k, rg, day, v, censored, w

    def _prior(self) -> dict:
        """Four-game demand per product x region at list. Once the Market table has data, each product's REGIONAL
        split moves toward the whole market's split (product totals stay; our own sales then correct the level).
        Dec 1 / Dec 4 may use a different market than the four practice games."""
        prior = {(k, rg): DEMAND_PRIOR_AT_LIST[k][rg] for k in PRODUCT_KEYS for rg in REGION_KEYS}
        self.market = None
        new = bool(getattr(self.r, "new_market", False))
        if new:                                    # unknown market: hedge each product's split toward even thirds
            keep = float(getattr(self.r, "new_market_split_weight", 0.5))
            for k in PRODUCT_KEYS:
                tot = sum(prior[(k, rg)] for rg in REGION_KEYS)
                for rg in REGION_KEYS:
                    prior[(k, rg)] = tot * (keep * prior[(k, rg)] / tot + (1 - keep) / 3)
        if not MARKET_BLEND:
            return prior
        try:
            ms = market_shares(self.st)
        except Exception:  # noqa: BLE001 - odd Market table: keep the practice split
            ms = None
        if not ms or not ms["share"]:
            return prior
        self.market = ms
        wm = ms["weight"]
        w0 = MARKET_PRIOR_PERIODS * (0.5 if new else 1.0)
        for k, sh in ms["share"].items():
            tot = sum(prior[(k, rg)] for rg in REGION_KEYS)
            for rg in REGION_KEYS:
                p_sh = prior[(k, rg)] / tot
                prior[(k, rg)] = tot * (w0 * p_sh + wm * sh[rg]) / (w0 + wm)
        return prior

    def _fit(self):
        obs = list(self._observations())
        w0 = max(0.1, float(self.r.prior_strength_days)) * (0.5 if getattr(self.r, "new_market", False) else 1.0)
        prior = self._prior()
        # game-wide level: are customers busier or quieter than in the rehearsals? (all cells at once)
        if obs:
            num = sum(w * v for k, rg, d, v, c, w in obs)
            den = sum(w * prior[(k, rg)] for k, rg, d, v, c, w in obs)
            strength = LEVEL_STRENGTH * sum(prior.values()) / len(prior)      # cell-days of prior
            self.level = float(np.clip((strength + num) / (strength + den), 0.3, 3.0))
        for k in PRODUCT_KEYS:
            for rg in REGION_KEYS:
                p0 = prior[(k, rg)] * self.level
                mine = [(v, c, w) for kk, r_, d, v, c, w in obs if kk == k and r_ == rg]
                num = w0 * p0 + sum(w * v for v, c, w in mine)
                den = w0 + sum(w for v, c, w in mine)
                self.base[(k, rg)] = num / den
                self.info[(k, rg)] = {"prior_at_list": round(p0, 1), "days_used": len(mine),
                                      "sold_out_days": sum(1 for v, c, w in mine if c),
                                      "split": "practice + market" if self.market else "practice",
                                      "source": "rehearsal prior" if not mine else
                                      ("our sales + prior" if len(mine) >= 3 else "mostly prior (few days of stock)")}

    # ------------------------------------------------------------------ answers
    def rate(self, key: str, region: str | None = None, price: float | None = None) -> float:
        """Units per day at `price` (default: our current price)."""
        p = self.st.price_now(key)[0] if price is None else float(price)
        regions = [region] if region else REGION_KEYS
        f = math.exp(-self.alpha * _gap(p, self.list[key]))
        return float(sum(self.base[(key, rg)] for rg in regions) * f)

    def at_list(self, key: str, region: str | None = None) -> float:
        regions = [region] if region else REGION_KEYS
        return float(sum(self.base[(key, rg)] for rg in regions))

    def units_change_per_eur(self) -> float:
        """Share of units lost per €1 of price (0.14 = 14%)."""
        return 1.0 - math.exp(-self.alpha)

    def price_for_units(self, key: str, units_per_day: float) -> float | None:
        """The price at which we'd expect to sell `units_per_day` (all regions)."""
        b = self.at_list(key)
        if b <= 0 or units_per_day <= 0:
            return None
        return self.list[key] + max(-GAP_CAP, min(GAP_CAP, math.log(b / units_per_day) / self.alpha))

    def table(self, prices: dict | None = None) -> list[dict]:
        out = []
        for k in PRODUCT_KEYS:
            p = (prices or {}).get(k)
            row = {"product": k, "name": self.st.name(k), "price": round(self.st.price_now(k)[0] if p is None else p, 2)}
            for rg in REGION_KEYS:
                row[rg] = round(self.rate(k, rg, p), 1)
                row[f"{rg}_source"] = self.info[(k, rg)]["source"]
            row["total"] = round(sum(row[rg] for rg in REGION_KEYS), 1)
            out.append(row)
        return out
