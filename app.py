import pandas as pd
import plotly.express as px
import streamlit as st
from src.data_loader import DataValidationError, load_all_inputs
from src.simulation import run_scenario
from src.economics import calculate_implementation_roi

st.set_page_config(page_title="Цифровой двойник молочного комплекса", layout="wide")
st.title("Цифровой двойник молочного комплекса (MVP)")

try:
    inputs = load_all_inputs("data")
except (FileNotFoundError, DataValidationError) as exc:
    st.error(f"Ошибка загрузки исходных данных: {exc}")
    st.stop()

st.sidebar.header("Параметры симуляции")
horizon_days = st.sidebar.slider("Горизонт расчёта (дней)", 30, 365, 365, step=5)
seed = st.sidebar.number_input("Случайное зерно (seed)", min_value=1, max_value=99999, value=42)
enforce_cap = st.sidebar.checkbox(
    "Жёстко ограничивать выпуск пропускной способностью зала",
    value=False,
    help="Если включено, молоко сверх пропускной способности зала не учитывается в реализации.",
)

st.sidebar.subheader("Корректировка входов (What-If)")
custom_cows = st.sidebar.number_input(
    "Базовое поголовье (голов)",
    min_value=300,
    max_value=600,
    value=int(inputs["herd"]["total_cows"]),
    step=10,
)
custom_hours = st.sidebar.slider(
    "Часов работы доильного зала в сутки",
    min_value=10,
    max_value=20,
    value=int(inputs["equipment"]["working_hours_per_day"]),
)
custom_milk_price = st.sidebar.slider(
    "Цена реализации молока (руб./л)",
    min_value=25.0,
    max_value=40.0,
    value=float(inputs["economics"]["milk_price"]),
    step=0.5,
)

herd_cfg = dict(inputs["herd"], total_cows=custom_cows)
equip_cfg = dict(inputs["equipment"], working_hours_per_day=custom_hours)
econ_cfg = dict(inputs["economics"], milk_price=custom_milk_price)

results = {}
for _, row in inputs["scenarios"].iterrows():
    cull_ov = float(row["cull_rate_override"]) if pd.notna(row["cull_rate_override"]) else None
    res = run_scenario(
        scenario_name=row["name"],
        herd_params=herd_cfg,
        equip_params=equip_cfg,
        econ_params=econ_cfg,
        herd_multiplier=float(row["herd_multiplier"]),
        cull_rate_override=cull_ov,
        horizon_days=horizon_days,
        seed=int(seed),
        enforce_parlor_cap=enforce_cap,
    )
    results[row["scenario_id"]] = res

base_res = results["base"]

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Обзор",
    "2. Параметры и ограничения",
    "3. Сравнение сценариев",
    "4. Экономика и ROI",
    "5. Допущения и проверки",
])

with tab1:
    selected_id = st.selectbox(
        "Выберите сценарий для детального обзора:",
        options=list(results.keys()),
        format_func=lambda k: results[k]["kpi"]["scenario"],
    )
    cur = results[selected_id]
    kpi = cur["kpi"]

    for w in cur["warnings"]:
        st.warning(w)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Поголовье, гол.", f"{kpi['total_cows']}")
    c2.metric("Объём молока, тыс. л", f"{kpi['total_milk_l'] / 1000:,.1f}")
    c3.metric("Загрузка зала, %", f"{kpi['parlor_utilization_pct']}%")
    c4.metric("Выручка, млн руб.", f"{kpi['revenue_rub'] / 1e6:,.2f}")
    c5.metric("Прибыль, млн руб.", f"{kpi['profit_rub'] / 1e6:,.2f}")

    st.subheader("Динамика структуры стада по дням")
    ts = cur["timeseries"]
    fig_herd = px.area(
        ts,
        x="day",
        y=["lactating_cows", "fresh_cows", "dry_cows"],
        labels={"value": "Голов", "day": "День симуляции", "variable": "Группа"},
    )
    st.plotly_chart(fig_herd, use_container_width=True)

with tab2:
    st.subheader("Исходные таблицы параметров (CSV)")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Параметры стада (`herd_params.csv`)**")
        st.dataframe(inputs["raw_tables"]["herd"], use_container_width=True)
    with col_b:
        st.markdown("**Параметры оборудования (`equipment_params.csv`)**")
        st.dataframe(inputs["raw_tables"]["equipment"], use_container_width=True)

    st.markdown("**Топ-10 коров в очереди на доение (приоритетная очередь `heapq`)**")
    q_df = pd.DataFrame(base_res["sample_priority_queue"], columns=["Вес приоритета", "ID коровы"])
    st.dataframe(q_df, use_container_width=True)

with tab3:
    st.subheader("Сравнение базового и альтернативных сценариев")
    comp_rows = []
    for sid, r in results.items():
        k = r["kpi"]
        diff_milk = k["total_milk_l"] - base_res["kpi"]["total_milk_l"]
        diff_profit = k["profit_rub"] - base_res["kpi"]["profit_rub"]
        comp_rows.append({
            "Сценарий": k["scenario"],
            "Поголовье, гол.": k["total_cows"],
            "Молоко, л": k["total_milk_l"],
            "Δ Молока, л": round(diff_milk, 1),
            "Загрузка зала, %": k["parlor_utilization_pct"],
            "Дней перегрузки": k["overload_days"],
            "Себестоимость, руб./л": k["unit_cost_rub_l"],
            "Прибыль, руб.": k["profit_rub"],
            "Δ Прибыли, руб.": round(diff_profit, 2),
        })
    comp_df = pd.DataFrame(comp_rows)
    st.dataframe(comp_df, use_container_width=True)

    load_frames = []
    for sid, r in results.items():
        df_tmp = r["timeseries"][["day", "parlor_utilization_pct"]].copy()
        df_tmp["Сценарий"] = r["kpi"]["scenario"]
        load_frames.append(df_tmp)
    all_loads = pd.concat(load_frames, ignore_index=True)

    fig_load = px.line(
        all_loads,
        x="day",
        y="parlor_utilization_pct",
        color="Сценарий",
        title="Загрузка доильного зала по дням (%)",
        labels={"day": "День", "parlor_utilization_pct": "Загрузка, %"},
    )
    fig_load.add_hline(y=100, line_dash="dash", line_color="red", annotation_text="Лимит мощности 100%")
    st.plotly_chart(fig_load, use_container_width=True)

with tab4:
    st.subheader("Производственная экономика комплекса и ROI внедрения ПО")
    st.info("Согласно разделу 6.1 ТЗ, прибыль фермы и инвестиционная окупаемость ПО считаются раздельно.")

    benefit_slider = st.slider(
        "Ожидаемый годовой эффект от внедрения двойника (руб./год)",
        min_value=60000,
        max_value=600000,
        value=int(inputs["implementation"]["expected_annual_effect"]),
        step=20000,
    )
    roi_data = calculate_implementation_roi(inputs["implementation"], annual_effect_override=benefit_slider)

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("CAPEX (разработка + ПО)", f"{roi_data['capex_total_rub']:,.0f} руб.")
    r2.metric("Чистый эффект в год", f"{roi_data['net_annual_effect_rub']:,.0f} руб.")
    r3.metric("ROI за 3 года", f"{roi_data['roi_3y_pct']}%")
    payback_str = f"{roi_data['payback_years']} лет" if roi_data["payback_years"] else "Не окупается"
    r4.metric("Срок окупаемости", payback_str)

with tab5:
    st.subheader("Допущения модели и статус контрольных проверок")
    st.markdown("""
    - **Источники данных:** все числовые значения в CSV помечены как `synthetic` / `assumption` (учебные синтетические данные).
    - **Воспроизводимость:** фиксированный `seed` гарантирует идентичность результатов при повторном запуске (NFR-002).
    - **Границы MVP:** интеграция с RFID/MQTT, LoRaWAN, TimescaleDB и 1С/ERP описана архитектурно и не требуется для локального запуска.
    """)