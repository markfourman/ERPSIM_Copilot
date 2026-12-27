"""Settings for the ERPsim Co-pilot, Logistics Sustainability edition.

Game facts below come from the ERPsim Logistics Sustainability Preset 3 Job Aid (ERPsim Lab, 2023) and the
"Logistics Sustainability Game with Disruptions" deck (ERPsim Lab, 2026). Anything team-specific lives in
config.yaml (copy config.example.yaml). Secrets come from .env, never from the repo.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

try:  # optional: load a local .env file
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent

# Job Aid p.2: unit cost per vendor, initial price, initial stock.
PRODUCTS = [
    {"key": "T01", "name": "Milk", "V04": 22.95, "V08": 24.10, "initial_price": 25.25, "initial_stock": 950},
    {"key": "T02", "name": "Cream", "V04": 72.07, "V08": 75.67, "initial_price": 79.78, "initial_stock": 300},
    {"key": "T03", "name": "Yoghurt", "V04": 25.85, "V08": 27.14, "initial_price": 28.43, "initial_stock": 700},
    {"key": "T04", "name": "Cheese", "V04": 82.68, "V08": 86.81, "initial_price": 90.95, "initial_stock": 350},
    {"key": "T05", "name": "Butter", "V04": 59.88, "V08": 62.87, "initial_price": 65.87, "initial_stock": 400},
    {"key": "T06", "name": "Ice Cream", "V04": 43.15, "V08": 45.31, "initial_price": 47.47, "initial_stock": 300},
]
PRODUCT_KEYS = [p["key"] for p in PRODUCTS]
NAME_TO_KEY = {p["name"].lower(): p["key"] for p in PRODUCTS}

# Job Aid p.2 (suppliers, transport and carbon fees).
VENDORS = {
    "V04": {"name": "Dairy Cooperative", "po_fee": 1000.0, "po_kg": 100.0, "unit_kg": 1.2, "lead_min": 1, "lead_max": 2,
            "pay_days": 5},
    "V08": {"name": "Nordik Dairy Company", "po_fee": 600.0, "po_kg": 400.0, "unit_kg": 0.8, "lead_min": 1, "lead_max": 4,
            "pay_days": 10},
}

# Regions: storage location, the AREA code used in sales reports (guide: North NO, South SO, West WE).
REGIONS = {
    "N": {"name": "North", "loc": "03N", "areas": ("NO", "NORTH", "N")},
    "S": {"name": "South", "loc": "03S", "areas": ("SO", "SOUTH", "S")},
    "W": {"name": "West", "loc": "03W", "areas": ("WE", "WEST", "W")},
}
REGION_KEYS = list(REGIONS)
CENTRAL = "03"

# What four games taught us (two rehearsals Nov 25, games 3 and 4 Nov 27 2026; docs/DEMAND_PLANNING.md).
# Units per day ONE team sells in ONE region when it has stock there and charges the LIST price (censored fit on all
# four games, price slope -0.17 per €, geometric mean of the four game levels). Used as the starting guess; our own
# sales take over within ~3 days. The same regional pattern showed up in all four games.
DEMAND_PRIOR_AT_LIST = {
    "T01": {"N": 221.9, "S": 52.7, "W": 76.0},     # Milk: North
    "T02": {"N": 6.4, "S": 12.5, "W": 5.2},        # Cream: South
    "T03": {"N": 90.7, "S": 156.3, "W": 29.5},     # Yoghurt: South
    "T04": {"N": 6.8, "S": 5.3, "W": 38.2},        # Cheese: West
    "T05": {"N": 23.8, "S": 33.6, "W": 9.3},       # Butter: South
    "T06": {"N": 58.4, "S": 14.1, "W": 16.0},      # Ice Cream: North
}
# Units in one store order line (median, both rehearsals). An order is worth about €1,800 whatever the product.
ORDER_SIZE = {"T01": 62, "T02": 22, "T03": 55, "T04": 19, "T05": 27, "T06": 34}


@dataclass
class Logistics:
    """Job Aid p.2. Hub Gridlock and other disruptions change these at run time (see disruptions.py)."""
    transfer_fee: float = 100.0         # € per transfer to one regional storage location
    transfer_kg: float = 50.0           # kg CO2e per transfer
    central_fee: float = 350.0          # € per sales order shipped from the main warehouse
    central_kg: float = 300.0           # kg CO2e per sales order from the main warehouse
    region_kg: float = 75.0             # kg CO2e per sales order from a regional warehouse (no fee)
    storage_free: int = 4000            # units, all storage locations together (guide p.18-19)
    overflow_fee: float = 300.0         # € per day per extra 1,000 units
    overflow_kg: float = 500.0          # kg CO2e per day per extra 1,000 units
    energy_kg_day: float = 100.0        # 500 kg every 5 days (purchased energy, Scope 2)
    other_kg_day: float = 100.0         # 500 kg every 5 days (other overhead, Scope 3)
    start_cash: float = 250000.0        # guide p.8


@dataclass
class Rules:
    """Planning settings. Change them in config.yaml under rules:."""
    team: str = "C"                     # your team letter in the LOGISTICS game; material codes look like CC-T01
    rounds: int = 5                     # Year-End Cup: 5 rounds (HEC email)
    days_per_round: int = 10            # guide p.10
    # Carbon tax per round, € per kg CO2e. Team assumption (Nov 24): €0.10 in round 1, +€0.05 each round
    # (HEC email: +€0.05/kg from round 2). Check ZME12's "Carbon Price" box on day 1 and change if different.
    tax_by_round: list = field(default_factory=lambda: [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45])
    po_cycle_days: int = 4              # how often we run MD61 -> MD01 -> ME59N when po_auto is off. With po_auto the
                                        # cycle = po_target_units ÷ demand/day, 4-8 days (4 at ~500/day, 6 at ~350/day)
    transfer_interval: int = 2          # ZMB1B scheduling (days between trucks). Simulation (4 games): 2 best; 3 loses
                                        # ~€7k, 5 loses ~€20k. Across 14 team-games more trucks went with MORE profit
    transit_days: int = 1               # main warehouse -> region (guide p.19)
    safety_days: float = 1.0            # (old) extra cover on top of the cycle
    region_safety_days: float = 3.0     # Pull target = regional demand x (interval + transit + this): ~6 days at 2-day trucks
    main_safety_days: float = 2.5       # MD61 = demand x (PO cycle + lead + transit + this), then trimmed to fit 4,000
    demand_window: int = 3              # (old) days of in-stock sales used to estimate demand
    demand_halflife_days: float = 5.0   # newer days count more; a day 5 days old counts half
    prior_strength_days: float = 3.0    # the rehearsal prior is worth this many days of our own data
    new_market: bool = True             # Dec 1 / Dec 4: a different client than the five practice games. The practice
                                        # demand then only seeds day 1: its regional split is hedged half-way to even
                                        # thirds, it counts for half as many days, and the Market table counts double
    new_market_split_weight: float = 0.5   # share of the practice regional split kept in a new market (rest: even thirds)
    po_auto: bool = True                # PO cycle from demand: one PO ≈ po_target_units (game 5: 6 POs of ~1,840 at
                                        # ~260 units/day won; simulation: best cycle ≈ 2,000 ÷ demand per day)
    po_target_units: int = 2000
    target_margin_eur: float = 5.0      # PRICE = full unit cost + this, the SAME euros on every product. Best margin
                                        # with spare storage = 1 / eur_sensitivity: €4.75 in the Dec 1 market, €5.90 in
                                        # the practice market; €5 loses <2% either way. When storage binds the app
                                        # raises every price by the same euros on top (capacity raise)
    eur_sensitivity: float = 0.21       # units fall by e^(-0.21) = 19% per €1 above list in the Dec 1 market (World
                                        # Practice -0.21; evening game -0.21 pooled over 4 teams, 2,410 stocked
                                        # region-days). Every product -0.17 to -0.25 per €1 (16-22% of units), but 1%
                                        # costs ~7% on Milk and ~16% on Cream: customers react to euros, not percent.
                                        # Practice market: -0.17 (4 games). Rivals' prices barely matter: a rival €10
                                        # cheaper costs us only ~10-14%
    auto_detect: bool = True            # read disruptions from the feed (detect.py); typed ones in the sidebar win
    min_margin_eur: float = 2.0         # lowest price we will ever suggest = full cost + this ("THIN" below it)
    max_step_eur: float = 2.0           # largest price move at once (≈ -27% units); smaller moves read cleaner
    min_step_eur: float = 0.5           # smaller gaps to the target are not worth a VK32 entry
    hold_days: int = 2                  # after a price change, wait this many days before judging it
    target_change_pct: float = 0.20     # only ask to retype a Pull target when it moved by more than this
    central_min_qty: int = 100          # main-warehouse direct sales: ON with Min Qty 100 (simulation: Min Qty 0 cost €5-10k)
    min_po_units: int = 600             # a PO day that would order less than this is skipped (merged into the next one)
    po_lock_days: int = 2               # after a PO (seen in OData or marked placed here), no new PO for this many days:
                                        # the feed lags SAP, so a fresh PO can look missing (games 3-4: small extra POs)
    small_truck_units: int = 100        # a truck to one region carrying less than this is flagged as small
    stale_price_days: int = 4           # a price left this long >€2 from target is used as-is for buying (not the target)
    lead_days: dict = field(default_factory=lambda: {"V04": 2, "V08": 4})   # planning uses the slow end
    max_step: float = 0.05              # largest price move suggested at once (5%)
    min_step: float = 0.02              # smallest price move worth typing (2%)
    floor_margin: float = 0.0           # price floor = true cost x (1 + this)
    min_margin: float = 0.05            # never SUGGEST a price under cost x 1.05; below it = "THIN" warning
    max_sensitivity: float = -10.0      # our own fits often over-react (stock-outs, rivals); never act on steeper than this
    actual_cost_days: int = 10          # the game's own cost per unit (Sales COST / QUANTITY) over the last N days
    overstock_days: float = 6.0         # more than this many days of stock and slow -> cut
    low_cover_days: float = 1.5         # less than this and no truck in time -> raise / move stock
    prior_sensitivity: float = -6.0     # guess until our own price tests say otherwise (NOT learned): -6 means
    #                                     a 20% markup maximises profit/day, near HEC 2024 winners' ~15% gross margin
    prior_weight_days: float = 4.0      # how many days of data the guess is "worth"
    units_per_order_default: float = 70.0   # until the data shows real order sizes (rehearsals: 70-80 units/order)


@dataclass
class Settings:
    odata_url: str = ""
    odata_user: str = ""
    odata_password: str = ""
    provider: str = "gemini"
    model: str = ""
    memory_dir: Path = ROOT / "memory" / "private"
    history_dir: Path = ROOT / "history"
    rules: Rules = field(default_factory=Rules)
    logistics: Logistics = field(default_factory=Logistics)
    products: list = field(default_factory=lambda: [dict(p) for p in PRODUCTS])
    vendors: dict = field(default_factory=lambda: {k: dict(v) for k, v in VENDORS.items()})
    vendor_choice: dict = field(default_factory=dict)        # product key -> V04/V08 (blank = cheapest)
    disruptions: list = field(default_factory=list)          # active disruptions, see disruptions.py
    columns: dict = field(default_factory=dict)              # column-name overrides, see schema.py
    price_log: dict = field(default_factory=dict)            # (product, day) -> price list the app saw live
    current_targets: dict = field(default_factory=dict)      # "T01|N" -> Pull target typed in ZMB1B (app remembers)
    pending: dict = field(default_factory=dict)              # actions typed in SAP that the feed may not show yet

    # ------------------------------------------------------------------ helpers
    @property
    def team_code(self) -> str:
        t = (self.rules.team or "C").strip().upper()
        return t * 2 if len(t) == 1 else t

    def product(self, key: str) -> dict:
        for p in self.products:
            if p["key"] == key:
                return p
        raise KeyError(key)

    def material(self, key: str) -> str:
        return f"{self.team_code}-{key}"

    def base_tax(self, round_no: int) -> float:
        sched = list(self.rules.tax_by_round) or [0.10]
        i = max(1, int(round_no)) - 1
        return float(sched[i] if i < len(sched) else sched[-1] + 0.05 * (i - len(sched) + 1))

    def chat_model(self) -> str:
        m = (self.model or "").strip()
        if self.provider == "claude":
            return m if m.startswith("claude") else DEFAULT_MODELS["claude"]
        return m if m.startswith("gemini") else DEFAULT_MODELS["gemini"]

    def chat_key_name(self) -> str:
        return "ANTHROPIC_API_KEY" if self.provider == "claude" else "GEMINI_API_KEY"

    def has_chat_key(self) -> bool:
        if self.provider == "claude":
            return bool(os.getenv("ANTHROPIC_API_KEY"))
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))


# Chat models. Names change often: check https://ai.google.dev/gemini-api/docs/models
# Nov 2026: gemini-3.5-flash-lite is current and stable. Gemini 4 (gemini-4-argon) is paid-tier only, so it fails on a
# free key; the agent falls back to other free models automatically (agent.GEMINI_FALLBACKS).
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "claude": "claude-sonnet-5-5"}


def load_settings(path: str | Path | None = None) -> Settings:
    s = Settings()
    path = Path(path) if path else ROOT / "config.yaml"
    if path.exists():
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for section, target in (("rules", s.rules), ("logistics", s.logistics)):
            for k, v in (cfg.get(section) or {}).items():
                if hasattr(target, k):
                    cur = getattr(target, k)
                    setattr(target, k, v if isinstance(cur, (list, dict)) else type(cur)(v))
        for p in cfg.get("products") or []:
            if p.get("key") in PRODUCT_KEYS:
                s.product(p["key"]).update({k: v for k, v in p.items() if v is not None})
        for v, vals in (cfg.get("vendors") or {}).items():
            if v in s.vendors:
                s.vendors[v].update(vals or {})
        s.vendor_choice = {k: str(v).upper() for k, v in (cfg.get("vendor_choice") or {}).items() if v}
        s.disruptions = list(cfg.get("disruptions") or [])
        s.columns = dict(cfg.get("columns") or {})
        for key in ("odata_url", "provider", "model"):
            if cfg.get(key):
                setattr(s, key, cfg[key])
        if cfg.get("memory_dir"):
            s.memory_dir = (ROOT / cfg["memory_dir"]).resolve()
        if cfg.get("history_dir"):
            s.history_dir = (ROOT / cfg["history_dir"]).resolve()
    s.odata_url = os.getenv("ERPSIM_ODATA_URL", s.odata_url)
    s.odata_user = os.getenv("ERPSIM_USER", s.odata_user)
    s.odata_password = os.getenv("ERPSIM_PASSWORD", s.odata_password)
    s.provider = os.getenv("COPILOT_PROVIDER", s.provider).strip().lower() or "gemini"
    s.model = os.getenv("COPILOT_MODEL", s.model)
    if os.getenv("ERPSIM_TEAM"):
        s.rules.team = os.getenv("ERPSIM_TEAM", s.rules.team)
    return s
