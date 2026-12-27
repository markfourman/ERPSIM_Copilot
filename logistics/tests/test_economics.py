"""The arithmetic everything else rests on. Expected values worked out by hand from the Job Aid (ERPsim Lab, 2023)
and the Disruptors deck (ERPsim Lab, 2026).  Run:  pytest -q"""
import pytest

from copilot import economics as eco
from copilot.config import PRODUCTS, Settings
from copilot.disruptions import effective


def params(tax=0.20, disruptions=None):
    s = Settings()
    s.rules.tax_by_round = [tax] * 8
    s.disruptions = disruptions or []
    return s, effective(s, 1)


def test_starting_stock_is_worth_140244_at_initial_prices():
    # = total sales of the 20 teams that never reordered in HEC's 2024 Leap Year results
    assert round(sum(p["initial_stock"] * p["initial_price"] for p in PRODUCTS), 2) == 140244.00


def test_v08_is_five_percent_dearer_on_every_product():
    for p in PRODUCTS:
        assert p["V08"] / p["V04"] == pytest.approx(1.05, abs=0.0005)


def test_break_even_tax_v04_vs_v08():
    s, p = params()
    be = {r["name"]: r["break_even_tax"] for r in eco.vendor_table(s, p)}
    assert be == pytest.approx({"Milk": 2.875, "Cream": 9.0, "Yoghurt": 3.225, "Cheese": 10.325, "Butter": 7.475,
                                "Ice Cream": 5.4}, abs=0.001)
    assert all(r["cheaper_per_unit"] == "V04" for r in eco.vendor_table(s, p))


def test_supplier_disruption_on_v04_flips_milk_near_040():
    """Dec 2 measured a V04 hit at +2.5 kg a unit and +200 kg a delivery (the deck's numbers): V08 wins on Milk only
    above €0.40/kg. With the bigger hit seen at V08 on Dec 1 (+5 kg), it would flip at €0.21."""
    s, p = params(tax=0.30, disruptions=[{"type": "supplier", "vendor": "V04"}])
    rows = {r["name"]: r for r in eco.vendor_table(s, p)}
    assert rows["Milk"]["break_even_tax"] == pytest.approx(1.15 / 2.9, abs=0.001)
    assert rows["Yoghurt"]["break_even_tax"] == pytest.approx(1.29 / 2.9, abs=0.001)
    assert rows["Milk"]["cheaper_per_unit"] == "V04"          # 0.30 < 0.397 (Dec 2, round 5)
    assert p.po_kg["V04"] == pytest.approx(300)
    s, p = params(tax=0.50, disruptions=[{"type": "supplier", "vendor": "V04"}])
    rows = {r["name"]: r for r in eco.vendor_table(s, p)}
    assert rows["Milk"]["cheaper_per_unit"] == "V08" and rows["Cheese"]["cheaper_per_unit"] == "V04"
    s, p = params(tax=0.20, disruptions=[{"type": "supplier", "vendor": "V04", "kg_unit": 5.0, "kg_po": 400.0}])
    rows = {r["name"]: r for r in eco.vendor_table(s, p)}
    assert rows["Milk"]["break_even_tax"] == pytest.approx(1.15 / 5.4, abs=0.001)
    s, p = params(tax=0.20, disruptions=[{"type": "supplier", "vendor": "V08"}])
    assert p.unit_kg["V08"]["T01"] == pytest.approx(5.8) and p.po_kg["V08"] == pytest.approx(800)


def test_po_and_central_order_costs():
    s, p = params(0.20)
    assert eco.po_cost(p, "V04") == pytest.approx(1020)
    assert eco.po_cost(p, "V08") == pytest.approx(680)
    assert eco.central_order_cost(p) == pytest.approx(410)
    assert eco.central_break_even_units(p, 25.25 - 22.95) == pytest.approx(178.26, abs=0.01)


def test_storage_is_billed_per_started_thousand():
    s, p = params(0.20)
    assert eco.storage_cost(p, 4000, 4000) == (0, 0)
    assert eco.storage_cost(p, 4001, 4000) == (300, 500)
    assert eco.storage_cost(p, 6023, 4000) == (900, 1500)


def test_valuation_multiplier_and_report_value():
    s, _ = params()
    assert eco.valuation_multiplier(s) == pytest.approx(16.0)
    assert eco.report_unlock_value() == pytest.approx(50000)


def test_disruptions_stack():
    s = Settings()
    s.rules.tax_by_round = [0.10, 0.15, 0.20, 0.25, 0.30]
    s.disruptions = [{"type": "cold_spell", "round": 2, "products": ["T01", "T03"]},
                     {"type": "carbon_decree", "round": 3},
                     {"type": "hub_gridlock", "round": 4},
                     {"type": "supplier", "round": 5, "vendor": "V04"}]
    p1, p2, p3, p4, p5 = (effective(s, r) for r in range(1, 6))
    assert p1.tax == pytest.approx(0.10) and p1.unit_kg["V04"]["T01"] == pytest.approx(1.2)
    assert p2.unit_kg["V04"]["T01"] == pytest.approx(6.2) and p2.unit_kg["V08"]["T03"] == pytest.approx(5.8)
    assert p2.unit_kg["V04"]["T04"] == pytest.approx(1.2)               # Cheese is never hit by Cold Spell
    assert p2.overflow_kg == pytest.approx(200) and p2.energy_kg_day == pytest.approx(75)
    assert p3.tax == pytest.approx(0.40) and p3.energy_kg_day == pytest.approx(25)
    assert p4.transfer_kg == pytest.approx(150) and p4.central_kg == pytest.approx(600)
    assert p4.po_kg["V04"] == pytest.approx(200) and p4.po_kg["V08"] == pytest.approx(500)
    # Supplier hit at V04 (measured Dec 2): +2.5 kg a unit and +200 kg a delivery, on top of Cold Spell and Gridlock
    assert p5.unit_kg["V04"]["T01"] == pytest.approx(8.7) and p5.po_kg["V04"] == pytest.approx(400)


def test_split_suppliers_only_when_it_beats_the_extra_po():
    """V04 hit the Dec 1 size (+5 kg), tax €0.60: V08 is €2.09 cheaper a unit on Milk, €0.89 dearer on Cheese; a
    second PO costs €1,300."""
    s, p = params(tax=0.60, disruptions=[{"type": "supplier", "vendor": "V04", "kg_unit": 5.0, "kg_po": 400.0}])
    for units in ({"T04": 1000}, {"T01": 3000, "T04": 1000}, {"T01": 3000, "T04": 2000}, {"T01": 100, "T04": 300}):
        plan = eco.supplier_plan(s, p, units)
        assert plan["costs"][plan["best"]] == min(plan["costs"].values())   # always the cheapest incl. PO fees
    assert eco.supplier_plan(s, p, {"T04": 1000})["best"] == "all V04"
    assert eco.supplier_plan(s, p, {"T01": 3000, "T04": 1000})["best"] == "all V08"     # cheese loss < extra PO
    assert eco.supplier_plan(s, p, {"T01": 3000, "T04": 2000})["best"].startswith("split")  # now it beats it


def test_true_cost_sits_above_purchase_and_carbon():
    s, p = params(0.20)
    tc = eco.true_cost(s, p, "T01", "V04", eco.Volumes(units_per_po=4000, units_per_truck=400, units_per_order=25))
    assert tc["true_cost"] == pytest.approx(22.95 + 0.24 + 1020 / 4000 + 110 / 400 + 15 / 25, abs=0.01)
