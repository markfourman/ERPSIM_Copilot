"""GameState: today's numbers for OUR team, computed from the raw OData tables.

Demand is estimated only from days when a region still had stock at the end of the day. A day where we sold
out shows how much stock we had, not how much customers wanted ("censored" days).
"""
from __future__ import annotations

import math
from functools import cached_property

import numpy as np
import pandas as pd

from . import detect
from .config import CENTRAL, PRODUCT_KEYS, REGION_KEYS, REGIONS, Settings
from .disruptions import Params, effective
from .economics import Volumes
from .schema import canon, own_rows, teams_in


def _num(x, default=0.0):
    try:
        x = float(x)
        return default if math.isnan(x) else x
    except (TypeError, ValueError):
        return default


class GameState:
    def __init__(self, frames: dict, settings: Settings, replay_day: int | None = None,
                 extra_disruptions: list | None = None):
        self.s = settings
        self.r = settings.rules
        self.raw = frames
        self.all, self.schema = canon(frames, settings)
        self.team = (settings.rules.team or "C").strip().upper()[:1]
        self.teams = teams_in(self.all)
        self.breach = len(self.teams) > 1
        self.t = {e: own_rows(df, self.team) for e, df in self.all.items()}
        self.replay = replay_day is not None
        def last_day(ents):
            return [int(df["day"].max()) for e, df in self.t.items()
                    if e in ents and not df.empty and "day" in df and df["day"].notna().any()]
        # Inventory is tagged for the NEXT day (Simulation guide p.4), so "today" comes from Sales / Valuation.
        days = last_day(("Company_Valuation", "Sales")) or last_day(("Inventory",))
        self.day = int(replay_day) if replay_day else (max(days) if days else 0)
        dpr = self.r.days_per_round
        self.round = 0 if self.day == 0 else (self.day - 1) // dpr + 1
        self.day_in_round = 0 if self.day == 0 else self.day - (self.round - 1) * dpr
        self.extra = list(extra_disruptions or [])
        # disruptions found in the feed by themselves (detect.py); anything typed in the sidebar wins
        self.detected = {"found": [], "measured": {}, "timeline": [], "notes": []}
        self.auto, self.clashes, self.measured_used = [], [], []
        auto_on = bool(getattr(self.r, "auto_detect", True))
        if auto_on:
            try:
                self.detected = detect.scan(self.t, self.all, self.day, settings, self.teams, self.team)
                self.auto, self.clashes = detect.merge(list(settings.disruptions) + self.extra, self.detected["found"])
            except Exception as e:  # noqa: BLE001 - a detection problem must never stop the app
                self.detected["notes"].append(f"Auto-detect skipped ({type(e).__name__}: {e}).")
        # rows that arrived twice (live mode during a Data Breach, Dec 2): removed in canon(); say so
        self.repeats = {e: int(r.get("repeats_removed") or 0) for e, r in self.schema.items()
                        if int(r.get("repeats_removed") or 0) > 0}
        if self.repeats:
            self.detected["notes"].append(
                "Removed rows the feed sent twice (" + ", ".join(f"{e} {n:,}" for e, n in self.repeats.items())
                + "): stock, sales and carbon are counted once.")
        self.p: Params = effective(settings, max(1, self.round), self.extra + self.auto)
        if auto_on and self.detected.get("measured"):
            self.measured_used = detect.apply_measured(self.p, self.detected["measured"], max(1, self.round), dpr)
        self.demo = any(df is not None and not df.empty and "DATA_SOURCE" in df
                        and (df["DATA_SOURCE"].astype(str) == "SIMULATED").any() for df in frames.values())

    # ------------------------------------------------------------------ basic tables
    def df(self, entity: str) -> pd.DataFrame:
        d = self.t.get(entity)
        if d is None or d.empty or "day" not in d:
            return d if d is not None else pd.DataFrame()
        return d[d["day"] <= self.day] if self.day else d

    def name(self, key: str) -> str:
        return self.s.product(key)["name"]

    def code(self, key: str) -> str:
        return self.s.material(key)

    @cached_property
    def sales(self) -> pd.DataFrame:
        s = self.df("Sales")
        need = {"day", "product", "qty"}
        if s.empty or not need <= set(s.columns):
            return pd.DataFrame(columns=["day", "product", "region", "loc", "qty", "value", "cost", "order"])
        s = s[s["product"].notna()].copy()
        for c in ("value", "cost"):
            if c not in s:
                s[c] = 0.0
        if "value" in s and (s["value"] == 0).all() and "price" in s:
            s["value"] = s["qty"] * s["price"]
        s["central"] = s.get("loc", pd.Series([""] * len(s), index=s.index)).astype(str).str.strip() == CENTRAL
        return s

    @cached_property
    def inventory(self) -> pd.DataFrame:
        i = self.df("Inventory")
        if i.empty or not {"day", "product", "stock"} <= set(i.columns):
            return pd.DataFrame(columns=["day", "product", "loc", "stock"])
        i = i[i["product"].notna()].copy()
        i["loc"] = i.get("loc", pd.Series([CENTRAL] * len(i), index=i.index)).astype(str).str.strip()
        return i

    # ------------------------------------------------------------------ fast lookups
    @cached_property
    def _by_loc(self) -> dict:
        s = self.sales
        if s.empty or "loc" not in s:
            return {}
        return s.assign(l=s["loc"].astype(str).str.strip()).groupby(["day", "product", "l"])["qty"].sum().to_dict()

    @cached_property
    def _by_region(self) -> dict:
        d = self.daily
        return {} if d.empty else d.groupby(["day", "product", "region"])["qty"].sum().to_dict()

    @cached_property
    def _central_by_region(self) -> dict:
        d = self.daily
        return {} if d.empty else d.groupby(["day", "product", "region"])["central_qty"].sum().to_dict()

    @cached_property
    def _opening(self) -> dict:
        i = self.inventory
        return {} if i.empty else i.groupby(["day", "loc", "product"])["stock"].sum().to_dict()

    # ------------------------------------------------------------------ sales
    @cached_property
    def daily(self) -> pd.DataFrame:
        """Units, revenue, cost per day x product x region (customer area)."""
        s = self.sales
        if s.empty:
            return pd.DataFrame(columns=["day", "product", "region", "qty", "value", "cost", "central_qty"])
        s = s.assign(central_qty=np.where(s["central"], s["qty"], 0))
        return s.groupby(["day", "product", "region"], dropna=False)[["qty", "value", "cost", "central_qty"]].sum().reset_index()

    def sold(self, key: str | None = None, days: int = 1, region: str | None = None) -> float:
        d = self.daily
        if d.empty:
            return 0.0
        m = (d["day"] > self.day - days) & (d["day"] <= self.day)
        if key:
            m &= d["product"] == key
        if region:
            m &= d["region"] == region
        return float(d.loc[m, "qty"].sum())

    def revenue(self, days: int = 1, key: str | None = None) -> float:
        d = self.daily
        if d.empty:
            return 0.0
        m = (d["day"] > self.day - days) & (d["day"] <= self.day)
        if key:
            m &= d["product"] == key
        return float(d.loc[m, "value"].sum())

    def gross_profit(self, days: int = 1, key: str | None = None) -> float:
        d = self.daily
        if d.empty:
            return 0.0
        m = (d["day"] > self.day - days) & (d["day"] <= self.day)
        if key:
            m &= d["product"] == key
        return float((d.loc[m, "value"] - d.loc[m, "cost"]).sum())

    @cached_property
    def orders_per_day(self) -> pd.DataFrame:
        """Distinct sales orders per day, split central vs regional (carbon is charged per order)."""
        s = self.sales
        if s.empty:
            return pd.DataFrame(columns=["day", "central", "orders"])
        key = s["order"] if "order" in s else s.index.astype(str)
        g = s.assign(o=key).groupby(["day", "central"])["o"].nunique().reset_index(name="orders")
        return g

    def units_per_order(self) -> float:
        s = self.sales
        if s.empty or "order" not in s:
            return self.r.units_per_order_default
        recent = s[s["day"] > self.day - 5]
        n = recent["order"].nunique()
        return float(recent["qty"].sum() / n) if n >= 10 else self.r.units_per_order_default

    # ------------------------------------------------------------------ stock
    def opening(self, loc: str | None = None, key: str | None = None, day: int | None = None) -> float:
        d = self.day if day is None else day
        locs = [loc] if loc else [CENTRAL] + [REGIONS[r]["loc"] for r in REGION_KEYS]
        keys = [key] if key else PRODUCT_KEYS
        o = self._opening
        return float(sum(o.get((d, l, k), 0.0) for l in locs for k in keys))

    def sold_from(self, loc: str, key: str, day: int) -> float:
        return float(self._by_loc.get((day, key, loc), 0.0))

    def stock_now(self, loc: str | None = None, key: str | None = None) -> float:
        """Stock after today. The real feed already has tomorrow's opening balance (exact, includes deliveries and
        trucks); otherwise opening stock today - what sold today + what was RECEIVED today (a PO that landed today is no
        longer 'on order' but not yet in an opening balance: game 4 day 38 showed Milk as neither, and the old plan
        asked for a second 1,685-unit PO) +/- today's trucks."""
        locs = [loc] if loc else [CENTRAL] + [REGIONS[r]["loc"] for r in REGION_KEYS]
        keys = [key] if key else PRODUCT_KEYS
        if any(k[0] == self.day + 1 for k in self._opening):
            return float(sum(self.opening(l, k, self.day + 1) for l in locs for k in keys))
        total = 0.0
        for l in locs:
            for k in keys:
                v = self.opening(l, k) - self.sold_from(l, k, self.day)
                if l == CENTRAL:
                    if not self._receipts_in_same_day_opening:
                        v += self.received_on(self.day, k)
                    v -= self.transferred_on(self.day, None, k)
                else:
                    v += self.transferred_on(self.day, l, k)
                total += max(0.0, v)
        return float(total)

    # ------------------------------------------------------------------ what moved today / what the feed can't see yet
    @cached_property
    def pos_all(self) -> pd.DataFrame:
        """Our POs up to today (one row per product line)."""
        po = self.t.get("Purchase_Orders")
        if po is None or po.empty or not {"product", "qty"} <= set(po.columns):
            return pd.DataFrame(columns=["day", "product", "qty", "vendor", "gr_day", "po"])
        po = po[po["product"].notna()].copy()
        if "day" in po and self.day:
            po = po[po["day"] <= self.day]
        return po

    def received_on(self, day: int, key: str | None = None) -> float:
        po = self.pos_all
        if po.empty or "gr_day" not in po:
            return 0.0
        m = po["gr_day"] == day
        if not self.replay and "status" in po:
            m &= po["status"].astype(str).str.lower().str.startswith("deliver")
        if key:
            m &= po["product"] == key
        return float(po.loc[m, "qty"].sum())

    @cached_property
    def _transfers(self) -> dict:
        tr = self.df("Stock_Transfers")
        if tr is None or tr.empty or "qty" not in tr or "day" not in tr:
            return {}
        tr = tr[(tr["qty"] > 0) & tr["product"].notna()]
        loc = (tr["loc"] if "loc" in tr else pd.Series([""] * len(tr), index=tr.index)).astype(str).str.strip()
        return tr.assign(l=loc).groupby(["day", "l", "product"])["qty"].sum().to_dict()

    def transferred_on(self, day: int, loc: str | None = None, key: str | None = None) -> float:
        regs = [loc] if loc else [REGIONS[r]["loc"] for r in REGION_KEYS]
        keys = [key] if key else PRODUCT_KEYS
        t = self._transfers
        return float(sum(t.get((day, l, k), 0.0) for l in regs for k in keys))

    @cached_property
    def _receipts_in_same_day_opening(self) -> bool:
        """Does a delivery on day d show in day d's opening balance (simulated demo) or only in day d+1's (the real
        game: game 4's day-2 delivery of 1,800 showed in day 3's opening)? Read from the main warehouse's own history:
        the unexplained jump in its opening stock lines up with one or the other."""
        po = self.pos_all
        if po.empty or "gr_day" not in po:
            return False
        recv = po.groupby("gr_day")["qty"].sum().to_dict()
        same = nxt = 0.0
        n = 0
        for g, q in recv.items():
            g = int(g)
            if g < 2 or g + 1 > self.day:
                continue
            def jump(d):
                return (self.opening(CENTRAL, None, d) - self.opening(CENTRAL, None, d - 1)
                        + sum(self.sold_from(CENTRAL, k, d - 1) for k in PRODUCT_KEYS) + self.transferred_on(d - 1))
            same += abs(jump(g) - q)
            nxt += abs(jump(g + 1) - q)
            n += 1
        return n > 0 and same < nxt

    def pending_pos(self) -> list:
        """POs marked as placed in the app that the feed doesn't show yet (OData lags SAP). An entry drops out per
        product once the feed shows a PO for that product placed on or after that day, or after 4 days."""
        led = (getattr(self.s, "pending", None) or {}).get("pos") or []
        po = self.pos_all
        out = []
        for e in led:
            d = int(e.get("day") or 0)
            if d <= 0 or self.day - d > 4 or d > max(self.day, 1) + 1:
                continue
            seen = set(po.loc[po["day"] >= d, "product"]) if not po.empty and "day" in po else set()
            qty = {k: float(q) for k, q in (e.get("qty") or {}).items() if k not in seen and float(q or 0) > 0}
            if qty:
                out.append({**e, "qty": qty})
        return out

    def po_days(self) -> list:
        """Days a PO was placed: from the feed, plus POs marked placed here that the feed doesn't show yet."""
        po = self.pos_all
        days = set(int(d) for d in po["day"].dropna().unique()) if not po.empty and "day" in po else set()
        days |= {int(e["day"]) for e in self.pending_pos()}
        return sorted(days)

    def last_po_day(self):
        d = self.po_days()
        return d[-1] if d else None

    def truck_days(self) -> list:
        t = self.trucks_per_day
        return sorted(int(d) for d in t.loc[t["trucks"] > 0, "day"]) if not t.empty else []

    def total_stock(self) -> float:
        return self.stock_now()

    @cached_property
    def sold_out_days(self) -> dict:
        """(product, region) -> set of days the region ran dry (and the main warehouse did not cover)."""
        out = {}
        if self.inventory.empty:
            return out
        op, cen = self._opening, self._central_by_region
        for r in REGION_KEYS:
            loc = REGIONS[r]["loc"]
            for k in PRODUCT_KEYS:
                days = set()
                for day in range(1, self.day + 1):
                    o = float(op.get((day, loc, k), 0.0))
                    sold_loc = self.sold_from(loc, k, day) if o > 0 else 0.0
                    if (o <= 0 or sold_loc >= o - 0.5) and cen.get((day, k, r), 0.0) <= 0:
                        days.add(day)
                out[(k, r)] = days
        return out

    @cached_property
    def demand_model(self):
        from .demand import DemandModel
        return DemandModel(self)

    @cached_property
    def po_cycle(self) -> int:
        """Days between full POs. Manual: rules.po_cycle_days. Auto (rules.po_auto): one PO ≈ po_target_units, i.e.
        cycle = 2,000 ÷ units/day at the prices customers will see, 4-8 days (3 days gains ~€1k at very high demand: not worth
        the extra POs and feed-lag risk). Simulation: 4 days at ~515/day (games
        1-4), 6 days at ~360/day (game 5); game 5's winner placed 6 POs of ~1,840 units at ~260 units/day."""
        r = self.r
        if not getattr(r, "po_auto", False):
            return max(1, int(r.po_cycle_days))
        dm = self.demand_model
        total = 0.0
        for k in PRODUCT_KEYS:
            pr = self.s.product(k)
            target = float(pr.get("V04", pr.get("initial_price", 0))) + 0.7 + float(r.target_margin_eur)
            p = target
            if self.day:
                now, _ = self.price_now(k)
                if abs(now - target) > 2.0 and not self.price_changed_recently(k, int(r.stale_price_days)):
                    p = now                                  # a price left far from target is what customers see
            total += dm.rate(k, None, p)
        if total <= 0:
            return max(1, int(r.po_cycle_days))
        return int(min(8, max(4, round(float(r.po_target_units) / total))))

    def demand(self, key: str, region: str | None = None, price: float | None = None) -> dict:
        """Units per day customers want at our current price (or at `price`): rehearsal prior + our in-stock days,
        corrected for our own price changes (copilot/demand.py)."""
        dm = self.demand_model
        regions = [region] if region else REGION_KEYS
        info = [dm.info[(key, r)] for r in regions]
        return {"units_per_day": round(dm.rate(key, region, price), 1), "lower_bound": False,
                "days_used": sum(i["days_used"] for i in info), "sold_out_days": sum(i["sold_out_days"] for i in info),
                "source": info[0]["source"] if len(info) == 1 else
                ("rehearsal prior" if all(i["source"] == "rehearsal prior" for i in info) else "our sales + prior")}

    # ------------------------------------------------------------------ region status (what kind of problem is it?)
    def region_flags(self, key: str, region: str, days: int = 2) -> dict:
        """never_stocked: no stock in the region for `days`+1 days (a SHIPPING problem, not a price signal).
        sold_out: it had stock and sold out in the last `days` days (a SUPPLY problem: ship/order more).
        stuck: it had stock every one of the last `days` days and sold nothing there (likely PRICE too high)."""
        loc = REGIONS[region]["loc"]
        last = [d for d in range(max(1, self.day - days + 1), self.day + 1)]
        opens = {d: self.opening(loc, key, d) for d in range(max(1, self.day - days), self.day + 1)}
        sold = {d: self.sold_from(loc, key, d) for d in last}
        never = all(v <= 0 for v in opens.values()) and self.stock_now(loc, key) <= 0
        sold_out = any(opens.get(d, 0) > 0 and sold[d] >= opens[d] - 0.5 for d in last)
        cen = self._central_by_region
        stuck = (len(last) >= days and all(opens.get(d, 0) > 0 for d in last) and all(sold[d] <= 0 for d in last)
                 and all(cen.get((d, key, region), 0.0) <= 0 for d in last))
        return {"never_stocked": never, "sold_out": sold_out and not never, "stuck": stuck}

    def price_changed_recently(self, key: str, days: int) -> bool:
        """Did our price move in the last `days` days? (sale prices, plus today's price list vs the last sale)."""
        h = self.price_history
        if h.empty:
            return False
        x = h[(h["product"] == key) & h["price"].notna()].sort_values("day")
        if x.empty:
            return False
        now, src = self.price_now(key)
        if src == "price list" and abs(now - float(x["price"].iloc[-1])) > 0.25 and int(x["day"].iloc[-1]) >= self.day - days:
            return True
        recent = x[x["day"] > self.day - days]
        before = x[x["day"] <= self.day - days]
        if recent.empty or before.empty:
            return False
        return abs(float(recent["price"].iloc[-1]) - float(before["price"].iloc[-1])) > 0.25

    def _sold_on(self, key: str, region: str, day: int) -> float:
        return float(self._by_region.get((day, key, region), 0.0))

    def prior_demand(self, key: str) -> float:
        """Units/day for this product (all regions) at our price, from the demand model (prior until we have data)."""
        return self.demand_model.rate(key)

    # ------------------------------------------------------------------ orders, prices, money
    def open_pos(self) -> pd.DataFrame:
        po = self.t.get("Purchase_Orders")
        if po is None or po.empty or "product" not in po:
            return pd.DataFrame(columns=["product", "qty", "vendor", "gr_day"])
        po = po[po["day"] <= self.day] if "day" in po else po
        if self.replay and "gr_day" in po:
            open_ = po["gr_day"] > self.day
        elif "status" in po:
            open_ = ~po["status"].str.lower().str.startswith("deliver")
        elif "gr_day" in po:
            open_ = po["gr_day"] > self.day
        else:
            open_ = pd.Series(False, index=po.index)
        return po[open_].copy()

    def on_order(self, key: str | None = None) -> float:
        """Open POs in the feed + POs marked placed in the app that the feed doesn't show yet."""
        o = self.open_pos()
        fed = 0.0 if o.empty else (float(o.loc[o["product"] == key, "qty"].sum()) if key else float(o["qty"].sum()))
        pend = sum(q for e in self.pending_pos() for k, q in e["qty"].items() if key is None or k == key)
        return fed + float(pend)

    def next_arrival(self, key: str | None = None):
        o = self.open_pos()
        if o.empty or "gr_day" not in o:
            return None
        if key:
            o = o[o["product"] == key]
        return int(o["gr_day"].min()) if not o.empty and o["gr_day"].notna().any() else None

    def price_now(self, key: str) -> tuple[float, str]:
        pc = self.df("Pricing_Conditions")
        if pc is not None and not pc.empty and "price" in pc:
            x = pc[(pc["product"] == key) & (pc["price"] > 0)]
            if "channel" in x and (x["channel"] == 16).any():   # Logistics sells on channel 16; else use what's there
                x = x[x["channel"] == 16]
            if not x.empty:
                if "day" in x and x["day"].notna().any():
                    x = x[x["day"] == x["day"].max()]
                return round(float(x["price"].iloc[-1]), 2), "price list"
        s = self.sales
        if not s.empty:
            x = s[(s["product"] == key) & (s["qty"] > 0)]
            if not x.empty:
                last = x[x["day"] == x["day"].max()]
                return round(float(last["value"].sum() / last["qty"].sum()), 2), "last sales"
        return float(self.s.product(key)["initial_price"]), "initial price"

    @cached_property
    def price_history(self) -> pd.DataFrame:
        """Average price we sold at, units and gross profit, per product per day."""
        d = self.daily
        if d.empty:
            return pd.DataFrame(columns=["day", "product", "qty", "value", "cost", "price"])
        g = d.groupby(["day", "product"])[["qty", "value", "cost"]].sum().reset_index()
        g["price"] = np.where(g["qty"] > 0, g["value"] / g["qty"].where(g["qty"] > 0, 1), np.nan)
        return g

    def valuation_row(self) -> dict:
        v = self.df("Company_Valuation")
        if v is None or v.empty:
            return {}
        row = v[v["day"] == v["day"].max()] if "day" in v else v
        return row.iloc[-1].to_dict()

    def valuation_series(self) -> pd.DataFrame:
        v = self.df("Company_Valuation")
        if v is None or v.empty or "day" not in v:
            return pd.DataFrame(columns=["day", "valuation", "profit"])
        cols = [c for c in ("day", "valuation", "profit", "cash") if c in v]
        return v[cols].groupby("day").last().reset_index()

    @cached_property
    def trucks_per_day(self) -> pd.DataFrame:
        tr = self.df("Stock_Transfers")
        if tr is None or tr.empty or "qty" not in tr:
            return pd.DataFrame(columns=["day", "trucks", "units"])
        tr = tr[tr["qty"] > 0]
        loc = tr["loc"] if "loc" in tr else tr["region"]
        g = tr.assign(l=loc).groupby("day").agg(trucks=("l", "nunique"), units=("qty", "sum")).reset_index()
        return g

    def units_per_truck(self) -> float:
        t = self.trucks_per_day
        if t.empty or t["trucks"].sum() == 0:
            return max(50.0, sum(self.prior_demand(k) for k in PRODUCT_KEYS) / 3 * self.r.transfer_interval)
        recent = t[t["day"] > self.day - 10]
        recent = recent if not recent.empty else t
        return float(recent["units"].sum() / max(1, recent["trucks"].sum()))

    def volumes(self) -> Volumes:
        prior = sum(self.prior_demand(k) for k in PRODUCT_KEYS)
        demand_total = max(sum(self.demand(k)["units_per_day"] for k in PRODUCT_KEYS), 0.5 * prior)
        return Volumes(units_per_po=max(200.0, demand_total * self.po_cycle),
                       units_per_truck=max(30.0, self.units_per_truck()),
                       units_per_order=max(1.0, self.units_per_order()))

    @cached_property
    def carbon(self) -> pd.DataFrame:
        c = self.df("Carbon_Emissions")
        if c is None or c.empty or "kg" not in c:
            return pd.DataFrame(columns=["day", "activity", "kg", "tax"])
        if "activity" not in c:
            c = c.assign(activity="(all)")
        return c

    def implied_tax(self) -> dict:
        """Carbon tax actually charged, per round. Lets the app follow the real schedule (rehearsals: €0.10, 0.10,
        0.15, 0.15, 0.20; Dec 1: €0.10 +€0.05 each round, +€0.20 after a Carbon Decree) without typing it.
        Overhead line first (always 100 kg/day): € / (100 kg x days billed); else all carbon € / kg up to the bill."""
        seen = detect.tax_by_round(self.df("Financial_Postings"), self.carbon, self.day, self.s)
        if seen:
            return seen
        fp, c = self.df("Financial_Postings"), self.carbon
        if fp is None or fp.empty or c.empty or not {"account", "amount", "round"} <= set(fp.columns) or "round" not in c:
            return {}
        acc = fp[fp["account"].astype(str).str.contains("Carbon", case=False, na=False)]
        eur = acc.groupby("round")["amount"].sum()
        kg = c.groupby("round")["kg"].sum()
        out = {}
        for rnd, k in kg.items():
            e = float(eur.get(rnd, 0.0))
            if k > 500 and e > 0:
                out[int(rnd)] = round(e / float(k), 3)
        return out

    def market_prices(self) -> dict:
        """Latest full week: all-team average price, and rivals' average (market minus us), per product."""
        m = self.df("Market")
        if m is None or m.empty or not {"period", "qty"} <= set(m.columns):
            return {}
        if "company" in m and m["company"].nunique() > 1:
            own = m[m["company"].astype(str).str.upper().str[0] == self.team]
            m = own if not own.empty else m[m["company"] == m["company"].iloc[0]]
        wk = m.loc[m["period"] <= self.day // 5, "period"]
        if wk.empty:
            return {}
        wk = int(wk.max())
        out = {}
        s = self.sales
        for k in PRODUCT_KEYS:
            x = m[(m["period"] == wk) & (m["product"] == k)]
            mq = float(x["qty"].sum())
            mv = float(x["value"].sum()) if "value" in x else float((x["qty"] * x.get("avg_price", 0)).sum())
            oq = ov = 0.0
            if not s.empty:
                y = s[(s["product"] == k) & (s["day"] > (wk - 1) * 5) & (s["day"] <= wk * 5)]
                oq, ov = float(y["qty"].sum()), float(y["value"].sum())
            rq = mq - oq
            out[k] = {"week": wk, "market_avg_price": round(mv / mq, 2) if mq else None,
                      "rivals_avg_price": round((mv - ov) / rq, 2) if rq > 50 else None,
                      "our_share": round(oq / mq, 3) if mq else None}
        return out
