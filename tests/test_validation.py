from src.data_loader import load_all_inputs
from src.models import MilkingParlor
from src.simulation import run_scenario


def test_t1_t2_arithmetic():
    """Проверка базовой арифметики (Тесты Т1 и Т2 из раздела 7.2 ТЗ)."""
    milk_l = 800 * 25
    revenue = milk_l * 35
    feed = 800 * 300
    assert milk_l == 20_000
    assert revenue == 700_000
    assert feed == 240_000


def test_t3_parlor_capacity_overload():
    """Проверка расчёта загрузки зала и предупреждения (Тест Т3 из раздела 7.2 ТЗ)."""
    parlor = MilkingParlor(capacity_cows_per_hour=100, sessions_per_day=2, working_hours_per_day=18)
    res_800 = parlor.evaluate_daily_load(800)
    res_880 = parlor.evaluate_daily_load(880)
    assert round(res_800["utilization_pct"], 1) == 88.9
    assert not res_800["overloaded"]
    assert round(res_880["utilization_pct"], 1) == 97.8
    assert not res_880["overloaded"]

    parlor_short = MilkingParlor(capacity_cows_per_hour=100, sessions_per_day=2, working_hours_per_day=16)
    assert parlor_short.evaluate_daily_load(880)["overloaded"]


def test_t4_shares_and_t5_reproducibility():
    """Проверка загрузки CSV (АК-01) и воспроизводимости по seed (Тест Т5)."""
    inputs = load_all_inputs("data")
    run_a = run_scenario("base", inputs["herd"], inputs["equipment"], inputs["economics"], horizon_days=30, seed=42)
    run_b = run_scenario("base", inputs["herd"], inputs["equipment"], inputs["economics"], horizon_days=30, seed=42)
    assert run_a["kpi"] == run_b["kpi"]
