from pathlib import Path
from streamlit.testing.v1 import AppTest
from src.data_loader import load_all_inputs
from src.models import MilkingParlor
from src.simulation import run_scenario
from src.economics import calculate_farm_economics, calculate_implementation_roi

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_load_all_inputs_and_keys():
    inputs = load_all_inputs(ROOT_DIR / "data")
    for key in ("herd", "equipment", "economics", "implementation", "scenarios", "excel_farms", "excel_summary", "data_gaps"):
        assert key in inputs

    assert inputs["herd"]["total_cows"] == 800
    assert inputs["equipment"]["parlor_capacity_cows_per_hour"] == 100
    assert inputs["economics"]["milk_price"] == 35.0


def test_economics_formulas_and_tz_control():
    inputs = load_all_inputs(ROOT_DIR / "data")
    econ = inputs["economics"]
    equip = inputs["equipment"]

    res_base = calculate_farm_economics(total_milk_liters=20000.0, total_cows=800, days=1, econ_params=econ)
    expected_rev = 20000.0 * econ["milk_price"]
    expected_cost = 800 * econ["feed_cost_per_head_day"] + 20000.0 * econ["other_var_cost_per_liter"] + econ["fixed_costs_per_day"]
    assert res_base["revenue_rub"] == expected_rev
    assert res_base["total_costs_rub"] == expected_cost
    assert res_base["profit_rub"] == expected_rev - expected_cost
    assert res_base["unit_cost_rub_l"] == round(expected_cost / 20000.0, 2)

    roi_default = calculate_implementation_roi(inputs["implementation"])
    assert roi_default["capex_total_rub"] == 900000.0
    assert roi_default["initial_with_reserve_rub"] == 990000.0
    assert roi_default["payback_years"] == 1.88

    roi_low = calculate_implementation_roi(inputs["implementation"], annual_effect_override=360000.0)
    assert roi_low["payback_years"] == 3.75
    assert roi_low["roi_1y_pct"] == 26.67

    parlor = MilkingParlor(
        capacity_cows_per_hour=equip["parlor_capacity_cows_per_hour"],
        sessions_per_day=int(equip["milking_sessions_per_day"]),
        working_hours_per_day=equip["working_hours_per_day"],
    )
    assert round(parlor.evaluate_daily_load(800)["utilization_pct"], 1) == 88.9
    assert round(parlor.evaluate_daily_load(880)["utilization_pct"], 1) == 97.8


def test_parlor_overload_reduces_milk_and_profit():
    inputs = load_all_inputs(ROOT_DIR / "data")
    tight_equip = dict(inputs["equipment"], working_hours_per_day=10.0)

    unconstrained = run_scenario(
        "Без лимита", inputs["herd"], tight_equip, inputs["economics"],
        horizon_days=30, seed=42, enforce_parlor_cap=False
    )
    constrained = run_scenario(
        "С лимитом", inputs["herd"], tight_equip, inputs["economics"],
        horizon_days=30, seed=42, enforce_parlor_cap=True
    )

    assert constrained["kpi"]["overload_days"] > 0
    assert constrained["kpi"]["total_milk_l"] < unconstrained["kpi"]["total_milk_l"]
    assert constrained["kpi"]["profit_rub"] < unconstrained["kpi"]["profit_rub"]


def test_simulation_reproducibility():
    inputs = load_all_inputs(ROOT_DIR / "data")
    r1 = run_scenario("База", inputs["herd"], inputs["equipment"], inputs["economics"], horizon_days=30, seed=42)
    r2 = run_scenario("База", inputs["herd"], inputs["equipment"], inputs["economics"], horizon_days=30, seed=42)
    assert r1["kpi"]["total_milk_l"] == r2["kpi"]["total_milk_l"]
    assert r1["kpi"]["profit_rub"] == r2["kpi"]["profit_rub"]


def test_app_entrypoint_starts_without_errors():
    at = AppTest.from_file(str(ROOT_DIR / "app.py"))
    at.run(timeout=30)
    assert not at.exception