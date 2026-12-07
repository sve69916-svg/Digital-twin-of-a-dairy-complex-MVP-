import numpy as np
import pandas as pd
from src.models import Cow, MilkingParlor
from src.economics import calculate_farm_economics


def initialize_herd(herd_params: dict, total_cows: int, rng: np.random.Generator) -> list:
    """Создаёт начальное стадо из заданного количества коров."""
    total_cows = max(1, int(total_cows))

    n_fresh = int(round(total_cows * herd_params["fresh_share"]))
    n_dry = int(round(total_cows * herd_params["dry_share"]))
    n_lact = max(0, total_cows - n_fresh - n_dry)

    lact_days = max(35, int(herd_params["lactation_days"]))
    dry_days = max(10, int(herd_params["dry_period_days"]))

    cows = []
    cid = 1

    for _ in range(n_fresh):
        cows.append(
            Cow(
                cow_id=cid,
                stage="fresh",
                days_in_stage=int(rng.integers(0, 30)),
                lactation_num=int(rng.choice([1, 2, 3, 4], p=[0.30, 0.25, 0.25, 0.20])),
            )
        )
        cid += 1

    for _ in range(n_lact):
        cows.append(
            Cow(
                cow_id=cid,
                stage="lactating",
                days_in_stage=int(rng.integers(30, lact_days)),
                lactation_num=int(rng.choice([1, 2, 3, 4], p=[0.30, 0.25, 0.25, 0.20])),
                is_pregnant=bool(rng.random() < 0.6),
            )
        )
        cid += 1

    for _ in range(n_dry):
        cows.append(
            Cow(
                cow_id=cid,
                stage="dry",
                days_in_stage=int(rng.integers(0, dry_days)),
                lactation_num=int(rng.choice([2, 3, 4], p=[0.35, 0.35, 0.30])),
                is_pregnant=True,
            )
        )
        cid += 1

    return cows


def run_scenario(
    scenario_name: str,
    herd_params: dict,
    equip_params: dict,
    econ_params: dict,
    herd_multiplier: float = 1.0,
    cull_rate_override=None,
    horizon_days: int = 365,
    seed: int = 42,
    enforce_parlor_cap: bool = False,
) -> dict:
    """Запускает расчёт работы комплекса по дням на выбранный период."""
    rng = np.random.default_rng(int(seed))

    total_cows = max(1, int(round(herd_params["total_cows"] * herd_multiplier)))
    annual_cull = cull_rate_override if cull_rate_override is not None else herd_params["cull_rate_annual"]
    annual_cull = min(0.95, max(0.0, float(annual_cull)))
    daily_cull_prob = 1.0 - (1.0 - annual_cull) ** (1.0 / 365.0)

    cows = initialize_herd(herd_params, total_cows, rng)
    next_cow_id = total_cows + 1

    parlor = MilkingParlor(
        capacity_cows_per_hour=float(equip_params["parlor_capacity_cows_per_hour"]),
        sessions_per_day=int(equip_params["milking_sessions_per_day"]),
        working_hours_per_day=float(equip_params["working_hours_per_day"]),
        session_duration_hours=float(equip_params.get("session_duration_hours", 6.0)),
    )

    daily_records = []
    culled_total = 0

    for day in range(1, int(horizon_days) + 1):
        raw_milk_liters = sum(
            c.daily_yield(herd_params["avg_yield_lactating"], herd_params["avg_yield_fresh"])
            for c in cows
        )

        n_fresh = sum(1 for c in cows if c.stage == "fresh")
        n_lact = sum(1 for c in cows if c.stage == "lactating")
        n_dry = sum(1 for c in cows if c.stage == "dry")
        milking_cows = n_fresh + n_lact

        load_info = parlor.evaluate_daily_load(milking_cows)

        if enforce_parlor_cap:
            effective_milk = raw_milk_liters * load_info["milkable_ratio"]
        else:
            effective_milk = raw_milk_liters

        daily_records.append({
            "День": day,
            "Всего коров": len(cows),
            "Новотельные коровы": n_fresh,
            "Дойные коровы": n_lact,
            "Сухостойные коровы": n_dry,
            "Дойное стадо всего": milking_cows,
            "Потенциал молока, л": raw_milk_liters,
            "Факт молока, л": effective_milk,
            "Загрузка зала, %": load_info["utilization_pct"],
            "Перегрузка": load_info["overloaded"],
        })

        for idx, cow in enumerate(cows):
            culled = cow.step_day(
                rng=rng,
                lactation_days=int(herd_params["lactation_days"]),
                dry_period_days=int(herd_params["dry_period_days"]),
                conception_rate=float(herd_params["conception_rate"]),
                daily_cull_prob=daily_cull_prob,
            )
            if culled:
                culled_total += 1
                cows[idx] = Cow(
                    cow_id=next_cow_id,
                    stage="fresh",
                    days_in_stage=0,
                    lactation_num=1,
                )
                next_cow_id += 1

    ts_df = pd.DataFrame(daily_records)

    total_milk = float(ts_df["Факт молока, л"].sum())
    avg_milking_cows = float(ts_df["Дойное стадо всего"].mean())
    if avg_milking_cows > 0 and horizon_days > 0:
        avg_daily_yield = total_milk / (avg_milking_cows * horizon_days)
    else:
        avg_daily_yield = 0.0

    avg_utilization = float(ts_df["Загрузка зала, %"].mean())
    max_utilization = float(ts_df["Загрузка зала, %"].max())
    overload_days = int(ts_df["Перегрузка"].sum())

    econ = calculate_farm_economics(
        total_milk_liters=total_milk,
        total_cows=total_cows,
        days=horizon_days,
        econ_params=econ_params,
        culled_count=culled_total,
    )

    warnings = []
    if overload_days > 0:
        warnings.append(
            f"Перегрузка доильного зала: {overload_days} из {horizon_days} дн. "
            f"(средняя загрузка {avg_utilization:.1f}%, пиковая {max_utilization:.1f}% > 100%)."
        )

    sample_queue = parlor.schedule_queue(
        cows, herd_params["avg_yield_lactating"], herd_params["avg_yield_fresh"]
    )[:10]

    kpi = {
        "scenario": scenario_name,
        "total_cows": total_cows,
        "avg_milking_cows": round(avg_milking_cows, 1),
        "total_milk_l": round(total_milk, 1),
        "avg_daily_milk_l": round(total_milk / max(1, horizon_days), 1),
        "avg_yield_l_head_day": round(avg_daily_yield, 2),
        "parlor_utilization_pct": round(avg_utilization, 1),
        "overload_days": overload_days,
        "culled_cows": culled_total,
        **econ,
    }

    return {
        "kpi": kpi,
        "timeseries": ts_df,
        "warnings": warnings,
        "sample_priority_queue": sample_queue,
    }