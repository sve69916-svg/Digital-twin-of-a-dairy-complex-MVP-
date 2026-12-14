def calculate_farm_economics(
    total_milk_liters,
    total_cows,
    days,
    econ_params,
    culled_count=0,
):
    # Выручка и статьи затрат по формулам из ТЗ
    revenue = total_milk_liters * econ_params["milk_price"]
    feed_costs = total_cows * days * econ_params["feed_cost_per_head_day"]
    var_milk_costs = total_milk_liters * econ_params.get("other_var_cost_per_liter", 0.0)
    replacement_costs = culled_count * econ_params.get("replacement_heifer_net_cost", 0.0)
    fixed_costs = econ_params["fixed_costs_per_day"] * days

    total_costs = feed_costs + var_milk_costs + replacement_costs + fixed_costs
    profit = revenue - total_costs

    unit_cost = (total_costs / total_milk_liters) if total_milk_liters > 0 else 0.0
    profitability_pct = (profit / revenue * 100.0) if revenue > 0 else 0.0

    return {
        "revenue_rub": round(revenue, 2),
        "feed_costs_rub": round(feed_costs, 2),
        "other_op_costs_rub": round(var_milk_costs + replacement_costs, 2),
        "fixed_costs_rub": round(fixed_costs, 2),
        "total_costs_rub": round(total_costs, 2),
        "profit_rub": round(profit, 2),
        "unit_cost_rub_l": round(unit_cost, 2),
        "profitability_pct": round(profitability_pct, 2),
    }


def calculate_implementation_roi(impl_params, annual_effect_override=None):
    # Отдельно считаем окупаемость самого ПО с учётом резерва 10%
    capex = impl_params["capex_development"] + impl_params["capex_infrastructure"]
    hidden_rate = impl_params.get("hidden_costs_rate", 0.10)
    hidden_costs = capex * hidden_rate
    total_initial_investment = capex + hidden_costs

    opex = impl_params["opex_annual"]
    annual_benefit = (
        annual_effect_override
        if annual_effect_override is not None
        else impl_params["expected_annual_effect"]
    )

    net_annual_effect = annual_benefit - opex
    roi_1y_pct = (net_annual_effect / capex * 100.0) if capex > 0 else 0.0
    roi_3y_pct = ((net_annual_effect * 3.0 - capex) / capex * 100.0) if capex > 0 else 0.0
    payback_years = (capex / net_annual_effect) if net_annual_effect > 0 else None
    payback_with_reserve_years = (
        (total_initial_investment / net_annual_effect) if net_annual_effect > 0 else None
    )

    return {
        "capex_total_rub": round(capex, 2),
        "hidden_costs_rub": round(hidden_costs, 2),
        "initial_with_reserve_rub": round(total_initial_investment, 2),
        "opex_annual_rub": round(opex, 2),
        "annual_benefit_rub": round(annual_benefit, 2),
        "net_annual_effect_rub": round(net_annual_effect, 2),
        "roi_1y_pct": round(roi_1y_pct, 2),
        "roi_3y_pct": round(roi_3y_pct, 2),
        "payback_years": round(payback_years, 2) if payback_years is not None else None,
        "payback_with_reserve_years": (
            round(payback_with_reserve_years, 2) if payback_with_reserve_years is not None else None
        ),
    }