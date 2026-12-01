from typing import Dict


def calculate_farm_economics(
    total_milk_liters: float,
    total_cows: int,
    days: int,
    econ_params: Dict[str, float],
    culled_count: int = 0,
    replacement_heifer_net_cost: float = 45000.0,
) -> dict:
    """
    Расчёт финансовых показателей молочного комплекса за период (раздел 6.1 ТЗ).
    Все статьи из economics_params.csv учтены без двойного счёта.
    """
    revenue = total_milk_liters * econ_params["milk_price"]

    per_head_day_rate = (
        econ_params["feed_cost_per_head_day"]
        + econ_params["labor_cost_per_head_day"]
        + econ_params["energy_cost_per_head_day"]
        + econ_params["maintenance_cost_per_head_day"]
    )
    head_day_costs = total_cows * days * per_head_day_rate

    replacement_costs = culled_count * replacement_heifer_net_cost

    fixed_costs = econ_params["fixed_costs_per_day"] * days

    total_costs = head_day_costs + replacement_costs + fixed_costs
    profit = revenue - total_costs
    unit_cost = total_costs / total_milk_liters if total_milk_liters > 0 else 0.0
    profitability_pct = (profit / revenue * 100.0) if revenue > 0 else 0.0

    return {
        "revenue_rub": round(revenue, 2),
        "feed_costs_rub": round(total_cows * days * econ_params["feed_cost_per_head_day"], 2),
        "other_op_costs_rub": round(
            total_cows * days * (per_head_day_rate - econ_params["feed_cost_per_head_day"])
            + replacement_costs,
            2,
        ),
        "fixed_costs_rub": round(fixed_costs, 2),
        "total_costs_rub": round(total_costs, 2),
        "profit_rub": round(profit, 2),
        "unit_cost_rub_l": round(unit_cost, 2),
        "profitability_pct": round(profitability_pct, 2),
    }


def calculate_implementation_roi(
    impl_params: Dict[str, float],
    annual_effect_override: float | None = None,
) -> dict:
    """
    Отдельный расчёт окупаемости внедрения самого цифрового двойника (раздел 6.3 ТЗ, FR-014).
    """
    capex = impl_params["capex_development"] + impl_params["capex_infrastructure"]
    opex = impl_params["opex_annual"]
    annual_benefit = (
        annual_effect_override
        if annual_effect_override is not None
        else impl_params["expected_annual_effect"]
    )

    net_annual_effect = annual_benefit - opex
    roi_1y_pct = (net_annual_effect / capex * 100.0) if capex > 0 else 0.0
    roi_3y_pct = ((net_annual_effect * 3.0 - capex) / capex * 100.0) if capex > 0 else 0.0
    payback_years = (capex / net_annual_effect) if net_annual_effect > 0 else float("inf")

    return {
        "capex_total_rub": round(capex, 2),
        "opex_annual_rub": round(opex, 2),
        "annual_benefit_rub": round(annual_benefit, 2),
        "net_annual_effect_rub": round(net_annual_effect, 2),
        "roi_1y_pct": round(roi_1y_pct, 2),
        "roi_3y_pct": round(roi_3y_pct, 2),
        "payback_years": round(payback_years, 2) if payback_years != float("inf") else None,
    }
