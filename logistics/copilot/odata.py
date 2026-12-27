"""Read ERPsim game data: live from the OData feed, or from a saved Excel export.

Live:   ODataSource("https://<server>/odata/<client>", user, password)
Replay: ExcelSource("my_game.xlsx")  (sheet names = table names)

The feed is SAP's OData v2 service (ZCDS_ODATA_SIMULATION_SRV). Live mode (live.py) asks two small questions,
tested on the Manufacturing server in Nov 2026 (client 418):
  latest day      Company_Valuation?$top=1&$orderby=SIM_ROUND desc,SIM_STEP desc
  one day's rows  Sales?$filter=SIM_ROUND eq '04' and SIM_STEP eq '10'
Round and day arrive as text ('04'), so filters quote them exactly as the server sent them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

from .schema import ENTITIES, ENTITY_ALIASES, REQUIRED

NUMERIC = {"SIM_ROUND", "SIM_STEP", "SIM_PERIOD", "SIM_ELAPSED_STEPS", "QUANTITY", "NET_VALUE", "NET_PRICE", "COST",
           "GOODS_RECEIPT_ROUND", "GOODS_RECEIPT_STEP", "INVENTORY_OPENING_BALANCE", "PRICE", "AMOUNT",
           "DISTRIBUTION_CHANNEL", "COMPANY_VALUATION", "PROFIT", "BANK_CASH_ACCOUNT", "BANK_LOAN",
           "ACCOUNTS_RECEIVABLE", "ACCOUNTS_PAYABLE", "COMPANY_RISK_RATE_PCT", "MARKET_RISK_RATE_PCT", "UNIT_PRICE",
           "CO2E_KG", "CARBON_TAX_EUR", "AVERAGE_PRICE"}
NUMERIC_ENDINGS = ("QUANTITY", "VALUE", "PRICE", "AMOUNT", "BALANCE", "_STEPS", "_ROUND", "_STEP", "_PERIOD", "_KG")
KEEP_TEXT = {"STORAGE_LOCATION", "MATERIAL_NUMBER", "COMPANY_CODE", "VENDOR", "AREA"}


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Turn text numbers ('950', '25.25', '') into real numbers. Codes such as '03' stay text."""
    if df is None or df.empty:
        return df
    df = df.copy()
    for col in df.columns:
        c = str(col).upper()
        if c in KEEP_TEXT:
            df[col] = df[col].astype(str)
            continue
        if c in NUMERIC or (df[col].dtype == object and c.endswith(NUMERIC_ENDINGS)):
            df[col] = pd.to_numeric(df[col].replace({"": np.nan, " ": np.nan}), errors="coerce").fillna(0)
    return df


ALIASES = {"Marketing Expense": "Marketing_Expenses"}


@dataclass(frozen=True)
class GameDay:
    """One game day, with round and step exactly as the server sent them (used in filters)."""
    day: int
    round: object
    step: object

    @classmethod
    def from_row(cls, row: dict, days_per_round: int = 10) -> "GameDay":
        rnd, step, day = row.get("SIM_ROUND"), row.get("SIM_STEP"), row.get("SIM_ELAPSED_STEPS")
        if day in (None, ""):
            day = (int(float(rnd)) - 1) * days_per_round + int(float(step))
        return cls(int(float(day)), rnd, step)


def literal(value) -> str:
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return str(int(value))


def day_filter(day: GameDay) -> str:
    return f"SIM_ROUND eq {literal(day.round)} and SIM_STEP eq {literal(day.step)}"


def query_string(params: dict) -> str:
    """Every space written as %20: a raw space cuts the address, and '+' isn't safe in OData."""
    return "&".join(f"{k}={quote(str(v), safe=chr(39) + ',()')}" for k, v in params.items())


class ODataSource:
    """Live OData feed with HTTP Basic login (your ERPsim user, e.g. E_1, and its password)."""
    replay = False

    def __init__(self, url: str, user: str, password: str, timeout: int = 25, days_per_round: int = 10):
        if not url:
            raise ValueError("No OData URL. Set ERPSIM_ODATA_URL in .env or type it in the sidebar.")
        self.url = url.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (user, password)
        self.session.headers["Accept"] = "application/json"
        self.timeout = timeout
        self.days_per_round = days_per_round
        self.requests = 0
        self.bytes = 0
        self.missing: set[str] = set()
        self.names: dict[str, str] = {}      # our table name -> the name this server uses
        self._listed: list[str] | None = None

    def _get(self, url: str, timeout=None) -> requests.Response:
        r = self.session.get(url, timeout=timeout or self.timeout)
        self.requests += 1
        self.bytes += len(r.content)
        return r

    # ---------------------------------------------------------------- discovery
    def entity_sets(self) -> list[str]:
        """The tables this server offers (service document). Empty list if the server won't say."""
        if self._listed is None:
            try:
                r = self._get(f"{self.url}/?$format=json", timeout=15)
                r.raise_for_status()
                d = r.json().get("d", {})
                self._listed = list(d.get("EntitySets", [])) or [x.get("name") for x in r.json().get("value", [])]
            except Exception:
                self._listed = []
        return self._listed

    def metadata(self) -> str:
        """The full map of tables and columns ($metadata, XML). Save it at the first practice."""
        r = self._get(f"{self.url}/$metadata", timeout=30)
        r.raise_for_status()
        return r.text

    def server_name(self, entity: str) -> str:
        if entity in self.names:
            return self.names[entity]
        listed = self.entity_sets()
        for n in ENTITY_ALIASES.get(entity, [entity]):
            if not listed or n in listed:
                self.names[entity] = n
                return n
        return ENTITY_ALIASES.get(entity, [entity])[0]

    # ---------------------------------------------------------------- reading
    def rows(self, entity: str, params: dict | None = None, timeout=None) -> list | None:
        name = self.server_name(entity)
        next_url = f"{self.url}/{name}?{query_string({'$format': 'json', **(params or {})})}"
        rows = []
        while next_url:
            if not next_url.startswith("http"):
                next_url = f"{self.url}/{next_url.lstrip('/')}"
            r = self._get(next_url, timeout)
            if r.status_code == 404:
                self.missing.add(entity)
                return None
            r.raise_for_status()
            body = r.json()
            if "value" in body:
                rows += body["value"]
                next_url = body.get("@odata.nextLink")
            else:
                d = body.get("d", {})
                rows += d.get("results", d if isinstance(d, list) else [])
                next_url = d.get("__next") if isinstance(d, dict) else None
        return rows

    @staticmethod
    def frame(rows) -> pd.DataFrame:
        df = pd.DataFrame(rows or [])
        return clean(df.drop(columns=[c for c in df.columns if str(c).startswith(("__", "@"))], errors="ignore"))

    def fetch(self, entity: str, params: dict | None = None, timeout=None) -> pd.DataFrame:
        return self.frame(self.rows(entity, params, timeout))

    def load(self, entities=None) -> dict:
        out = {}
        for e in entities or ENTITIES:
            try:
                out[e] = self.fetch(e)
            except requests.HTTPError:
                if e in REQUIRED:
                    raise
                self.missing.add(e)
                out[e] = pd.DataFrame()
        return out

    # ---------------------------------------------------------------- small questions (live mode)
    def latest(self, timeout=8) -> GameDay | None:
        rows = self.rows("Company_Valuation", {"$top": 1, "$orderby": "SIM_ROUND desc,SIM_STEP desc"}, timeout)
        return GameDay.from_row(rows[0], self.days_per_round) if rows else None

    def recent(self, n: int, timeout=None) -> tuple[list[GameDay], pd.DataFrame]:
        """The last n game days (each once) and their Company_Valuation rows (every team's).

        During a Data Breach the table has one row per TEAM per day, so `$top n` returned n rows of the same day.
        Dec 2 friendly: the day list read [30, 30], every daily table was downloaded twice for day 30, and the app
        showed 5,922 units of stock (really 2,961). So: ask for enough rows, keep each day once, then read each
        day's valuation rows with a day filter (all teams, nothing cut off)."""
        rows = self.rows("Company_Valuation", {"$top": max(1, n) * 12, "$orderby": "SIM_ROUND desc,SIM_STEP desc"},
                         timeout) or []
        by_day: dict[int, GameDay] = {}
        for r in rows:
            d = GameDay.from_row(r, self.days_per_round)
            by_day.setdefault(d.day, d)
        days = sorted(by_day.values(), key=lambda d: d.day)[-max(1, n):]
        parts = []
        for d in days:
            try:
                parts.append(self.fetch_day("Company_Valuation", d, timeout))
            except requests.HTTPError:
                parts = None
                break
        if parts is None:   # this server refuses day filters: keep the rows we have for these days
            keep = {d.day for d in days}
            frame = self.frame([r for r in rows if GameDay.from_row(r, self.days_per_round).day in keep])
        else:
            parts = [p for p in parts if p is not None and not p.empty]
            frame = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
        return days, frame

    def fetch_day(self, entity: str, day: GameDay, timeout=None) -> pd.DataFrame:
        return self.fetch(entity, {"$filter": day_filter(day)}, timeout)


def metadata_tables(xml: str) -> dict:
    """{EntityType name: [property names]} from a $metadata document (quick parse, no XML library needed)."""
    out = {}
    for m in re.finditer(r'<EntityType Name="([^"]+)"(.*?)</EntityType>', xml, flags=re.S):
        out[m.group(1)] = re.findall(r'<Property Name="([^"]+)"', m.group(2))
    return out


class ExcelSource:
    """A saved workbook with one sheet per table (a saved game, a demo game, or an export)."""

    def __init__(self, path):
        self.path = Path(path) if isinstance(path, str) else path

    def load(self, entities=None) -> dict:
        sheets = pd.read_excel(self.path, sheet_name=None, dtype={"STORAGE_LOCATION": str})
        out = {ALIASES.get(name, name): clean(df) for name, df in sheets.items()}
        for e in entities or ENTITIES:
            if not any(n in out for n in ENTITY_ALIASES.get(e, [e])):
                out[e] = pd.DataFrame()
        return out


def day_column(df: pd.DataFrame, days_per_round: int = 10):
    for c in ("SIM_ELAPSED_STEPS", "SIM_ELAPSED_STEP"):   # Carbon_Emissions uses the singular
        if c in df:
            return pd.to_numeric(df[c], errors="coerce")
    if {"SIMULATION_ROUND", "SIMULATION_STEP"} <= set(df.columns):   # Financial_Postings
        return (pd.to_numeric(df["SIMULATION_ROUND"]) - 1) * days_per_round + pd.to_numeric(df["SIMULATION_STEP"])
    if {"SIM_ROUND", "SIM_STEP"} <= set(df.columns):
        return (pd.to_numeric(df["SIM_ROUND"]) - 1) * days_per_round + pd.to_numeric(df["SIM_STEP"])
    return None


def cut_to_day(frames: dict, day: int, days_per_round: int = 10) -> dict:
    """Replay helper: hide everything that happened after `day`."""
    out = {}
    for name, df in frames.items():
        if df is None or df.empty:
            out[name] = df
            continue
        if name == "Market" and "SIM_PERIOD" in df:
            out[name] = df[df["SIM_PERIOD"] <= day // 5]
            continue
        col = day_column(df, days_per_round)
        if col is None and name in ("Current_Pricing_Conditions", "Current_Inventory", "Current_Inventory_KPI"):
            out[name] = df.iloc[0:0]   # "current" tables show the END of a saved game: hide them in replay
            continue
        out[name] = df[col <= day] if col is not None else df
    return out
