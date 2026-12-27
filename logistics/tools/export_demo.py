"""Writes demo.json for the project page: what the Logistics co-pilot says on each day of the SIMULATED sample game.
Run from the logistics folder: python tools/export_demo.py ../demo.json"""
import json, re, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]) if (Path(__file__).resolve().parents[1] / "copilot").exists() else ".")
from copilot import engine
from copilot.config import load_settings
from copilot.model import GameState
from copilot.odata import ExcelSource, cut_to_day

s = load_settings(None)
frames = ExcelSource("sample_data/demo_game_team_C.xlsx").load()
dpr = s.rules.days_per_round
tidy = lambda t: re.sub(r"\s*\(?Game \d[^.]*\.\)?", "", re.sub(r"\s*Then press '[^']*'\.?", "", t)).strip()
out = []
for d in range(2, 51):
    st = GameState(cut_to_day(frames, d, dpr), s, replay_day=d)
    al, sn, po = engine.daily_alerts(st), engine.snapshot(st), engine.purchase_plan(st)
    tr = engine.transfer_plan(st)
    out.append({
        "d": d, "r": sn["round"], "brief": engine.brief_line(al, d),
        "todo": [[a["level"], tidy(a["text"])] for a in al],
        "k": {k: sn[k] for k in ("valuation", "profit", "cash", "units_sold_today", "total_stock", "carbon_kg_today")},
        "why": sorted({x["name"] for x in engine.disruption_banner(st)}),
        "price": [[p["name"], p["price"], p["new_price"], p["signal"], tidy(p["why"])] for p in engine.price_advice(st)["products"]],
        "po": {"today": bool(po["order_today"]), "why": tidy(po["why"]), "next": po["next_po_day"],
               "rows": [[r["name"], r["order_qty"], r["vendor"]] for r in po["rows"] if r["order_qty"]]},
        "truck": {"next": po["next_truck_day"], "rows": [[g["name"], g["N"], g["S"], g["W"], g["N_stock"], g["S_stock"], g["W_stock"]] for g in tr["grid"]]},
    })
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=float), encoding="utf-8")
print(len(out), "days", Path(sys.argv[1]).stat().st_size // 1024, "KB")
