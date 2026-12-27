"""Settings for ERPsim Co-pilot.

Everything team-specific lives in config.yaml (copy config.example.yaml).
Secrets come from environment variables or a .env file, never from the repo.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

try:  # optional: load a local .env file if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent

# Default ERPsim muesli products (names as they appear in the OData feed).
# plan: core | reserve | never | "" (blank = let the data decide)
DEFAULT_PRODUCTS = [
    {"name": "1kg Mixed Fruit Muesli", "code": "F16", "size": "1kg", "list_price": 5.06},
    {"name": "1kg Nut Muesli", "code": "F11", "size": "1kg", "list_price": 4.61},
    {"name": "1kg Blueberry Muesli", "code": "F12", "size": "1kg", "list_price": 5.26},
    {"name": "1kg Strawberry Muesli", "code": "F13", "size": "1kg", "list_price": 5.27},
    {"name": "1kg Raisin Muesli", "code": "F14", "size": "1kg", "list_price": 4.38},
    {"name": "1kg Original Muesli", "code": "F15", "size": "1kg", "list_price": 4.35},
    {"name": "500g Nut Muesli", "code": "F01", "size": "500g", "list_price": 3.90},
    {"name": "500g Blueberry Muesli", "code": "F02", "size": "500g", "list_price": 4.23},
    {"name": "500g Strawberry Muesli", "code": "F03", "size": "500g", "list_price": 4.23},
    {"name": "500g Raisin Muesli", "code": "F04", "size": "500g", "list_price": 3.79},
    {"name": "500g Original Muesli", "code": "F05", "size": "500g", "list_price": 3.770},
    {"name": "500g Mixed Fruit Muesli", "code": "F06", "size": "500g", "list_price": 4.13},
]

# Chat models. Names change often: check https://ai.google.dev/gemini-api/docs/models
# and pick one marked free on https://ai.google.dev/gemini-api/docs/pricing
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "claude": "claude-sonnet-5-5"}

MATERIALS = ["Oats", "Wheat", "Nuts", "Blueberries", "Strawberries", "Raisins",
             "Large Box (1kg)", "Large Bag (1kg)", "Small Box (500g)", "Small Bag (500g)"]

# The game's starting recipe (kg per box), as the game's own BOM_Changes table showed it at day 0 (client 416, 2026):
# 1kg: oats 0.6 + wheat 0.2 + fruit 0.2 (Original: oats 0.8 + wheat 0.2; Mixed: oats 0.5, wheat 0.2, nuts 0.1,
# blueberries 0.05, strawberries 0.05, raisins 0.1). 500g = half. The co-pilot reads the live BOM_Changes table
# when it is in the feed, so a game with other recipes is picked up automatically. Teams change recipes in ZCS02.
FRUIT = {"Nut": "Nuts", "Blueberry": "Blueberries", "Strawberry": "Strawberries", "Raisin": "Raisins"}


def default_recipe(name: str) -> dict:
    big = name.startswith("1kg")
    w = 1.0 if big else 0.5
    pack = {"Large Box (1kg)": 1, "Large Bag (1kg)": 1} if big else {"Small Box (500g)": 1, "Small Bag (500g)": 1}
    if "Mixed" in name:
        r = {"Oats": 0.5 * w, "Wheat": 0.2 * w, "Nuts": 0.1 * w, "Blueberries": 0.05 * w, "Strawberries": 0.05 * w,
             "Raisins": 0.1 * w}
    elif "Original" in name:
        r = {"Oats": 0.8 * w, "Wheat": 0.2 * w}
    else:
        r = {"Oats": 0.6 * w, "Wheat": 0.2 * w}
        for key, mat in FRUIT.items():
            if key in name:
                r[mat] = 0.2 * w
    r = {k: round(v, 4) for k, v in r.items()}
    r.update(pack)
    return r


# Supplier prices (EUR per kg or per unit) seen in ZME13 / Current_Suppliers_Prices in the 2026 games (clients 416, 418).
# Used only until the feed shows this game's own prices (Current_Suppliers_Prices, or the latest purchase orders).
REFERENCE_PRICES = {"Oats": 0.65, "Wheat": 1.12, "Nuts": 2.13, "Blueberries": 4.65, "Strawberries": 5.40, "Raisins": 0.87,
                    "Large Box (1kg)": 0.33, "Large Bag (1kg)": 0.16, "Small Box (500g)": 0.25, "Small Bag (500g)": 0.14}

# Which channels buy which size: DC10 hypermarkets (1kg), DC12 grocery chains (both), DC14 independent grocers (500g).
CHANNELS = {10: "Hypermarket", 12: "Grocery chains", 14: "Indept. grocers"}


def channels_for(name: str) -> list[int]:
    return [10, 12] if name.startswith("1kg") else [12, 14]


@dataclass
class Rules:
    capacity: int = 24000            # boxes per day (detected from the feed; raise it if you buy capacity)
    days_per_round: int = 20         # detected from the feed (SIM_STEP)
    rounds: int = 4
    seconds_per_day: float = 45      # until the timer has measured the real pace
    day1_batches: int = 8            # day-1 MD61: this many 48,000 batches in all (8 = 16 days at 24,000/day)
    open_markup: float = 1.55        # opening DC12 price = list price x this (rounded to €0.25) when no price is set
    setup_hours: float = 8           # hours lost per product change (5 after the €250k ZFB50 setup reduction)
    storage_free_fg: int = 250000    # free storage (detected from Current_Game_Rules when loaded)
    storage_free_raw: int = 250000
    storage_free_pack: int = 750000
    storage_step: int = 50000        # extra cost per day for each started 50,000 over the free space
    storage_cost_fg: float = 500
    storage_cost_raw: float = 1000
    storage_cost_pack: float = 100
    market_per_team_week: float = 570000   # €/team/week across DC10+DC12+DC14 (Current_Game_Rules: 90k + 360k + 120k)
    batch: int = 48000               # max production order (lot size)
    target_use: float = 0.90         # planned factory use
    cover_days: int = 12             # forecast covers this many days of sales
    fg_low: int = 80000              # finished-goods gauge
    fg_target: int = 110000
    fg_high: int = 140000
    raise_at: float = 1.2            # pace vs share that triggers a raise
    slow_share: float = 0.75         # pace below this (while in stock) triggers a cut
    max_move: float = 1.00           # largest price move suggested at once
    rival_premium: float = 0.50      # never more than this above rivals' average (Dec 9: €1+ above rivals lost share)
    raise_max_days: float = 7        # no raise with this many days of stock
    min_stock_to_cut: int = 5000     # no "not selling" cut below this many boxes
    overstock_batches: float = 1.25  # more than this many batches on hand = cut
    small_batch_days: float = 5      # small order only below this many days of stock
    total_days: int = 80
    last_forecast_day: int = 71
    last_po_day: int = 74
    last_convert_day: int = 75
    sell_down_from: int = 76
    cost_per_box_1kg: float = 1.50   # ingredients + packaging, used for margins
    cost_per_box_500g: float = 1.05
    brake_fg: int = 250000           # production brake: finished goods above this ...
    brake_days: float = 10           # ... and every product above this many days of stock -> pause the line
    undercut_gap: float = 0.75       # rivals this much cheaper (and our stock rising) -> cut every day
    undercut_target: float = 0.50    # ... until we are within this of rivals
    max_products: int = 5            # warn when making more products than this
    floor_x_list: float = 1.25       # floor = list price x this
    ceiling_x_list: float = 2.00     # ceiling = list price x this


@dataclass
class Settings:
    odata_url: str = ""
    odata_user: str = ""
    odata_password: str = ""
    provider: str = "gemini"         # gemini (free tier) or claude
    model: str = ""                  # blank = the default for the provider (see chat_model)
    memory_dir: Path = ROOT / "memory" / "private"
    history_dir: Path = ROOT / "history"
    teams_active: int = 6
    strategy: str = ""               # strategy picker choice ("" = your config.yaml plan, or the recommended one)
    rules: Rules = field(default_factory=Rules)
    products: list = field(default_factory=lambda: [dict(p) for p in DEFAULT_PRODUCTS])

    def chat_model(self) -> str:
        """The chat model to use. A model from the other provider is ignored (avoids mix-ups)."""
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

    def product(self, name: str) -> dict:
        for p in self.products:
            if p["name"] == name:
                return p
        return {"name": name, "code": "?", "size": "1kg" if name.startswith("1kg") else "500g", "list_price": 4.5}

    def recipe(self, name: str) -> dict:
        """The recipe the factory uses now: the game's BOM (detected from the feed) > your plan > the game's default."""
        p = self.product(name)
        return p.get("recipe_game") or p.get("recipe") or default_recipe(name)

    def planned_recipe(self, name: str) -> dict:
        """The recipe you want in ZCS02: config.yaml (your plan) > what the game uses now > the game's default."""
        p = self.product(name)
        return p.get("recipe") or p.get("recipe_game") or default_recipe(name)

    def planned_source(self, name: str) -> str:
        p = self.product(name)
        return "your config.yaml" if p.get("recipe") else ("game BOM (feed)" if p.get("recipe_game") else "game default")

    def recipe_source(self, name: str) -> str:
        p = self.product(name)
        return "game BOM (feed)" if p.get("recipe_game") else ("your config.yaml" if p.get("recipe") else "game default")

    def floor(self, name: str) -> float:
        return round(self.product(name)["list_price"] * self.rules.floor_x_list, 2)

    def ceiling(self, name: str) -> float:
        return round(self.product(name)["list_price"] * self.rules.ceiling_x_list, 2)

    def cost(self, name: str) -> float:
        p = self.product(name)
        if p.get("cost_per_box"):
            return float(p["cost_per_box"])
        return self.rules.cost_per_box_1kg if name.startswith("1kg") else self.rules.cost_per_box_500g


def load_settings(path: str | Path | None = None) -> Settings:
    s = Settings()
    path = Path(path) if path else ROOT / "config.yaml"
    if path.exists():
        cfg = yaml.safe_load(path.read_text()) or {}
        for k, v in (cfg.get("rules") or {}).items():
            if hasattr(s.rules, k):
                setattr(s.rules, k, type(getattr(s.rules, k))(v))
        if cfg.get("products"):
            by_name = {p["name"]: p for p in s.products}
            for p in cfg["products"]:
                by_name.setdefault(p["name"], {"name": p["name"], "code": "?", "size": "1kg", "list_price": 4.5}).update(p)
                by_name[p["name"]]["_from_config"] = True
            s.products = list(by_name.values())
        for key in ("odata_url", "provider", "model", "teams_active", "strategy"):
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
    return s
