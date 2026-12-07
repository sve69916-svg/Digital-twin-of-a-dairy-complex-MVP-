import pandas as pd
import plotly.express as px
import streamlit as st
from src.data_loader import DataValidationError, load_all_inputs
from src.simulation import run_scenario
from src.economics import calculate_implementation_roi

st.set_page_config(page_title="Цифровой двойник молочного комплекса", layout="wide")
st.title("Цифровой двойник молочного комплекса")

try:
    inputs = load_all_inputs("data")
except (FileNotFoundError, DataValidationError) as exc:
    st.error(f"Ошибка загрузки исходных данных: {exc}")
    st.stop()

# --- Боковая панель управления ---
st.sidebar.header("Источник исходных данных")

farm_options = ["Базовые нормативы (из таблиц)"] + sorted(list(inputs["excel_farms"].keys()))
default_idx = farm_options.index("ЖК Бобров") if "ЖК Бобров" in farm_options else 0

selected_farm = st.sidebar.selectbox(
    "Выберите хозяйство из новой базы:",
    options=farm_options,
    index=default_idx,
)

# Берём базовые параметры и при выборе хозяйства подставляем реальные цифры из Excel
base_herd = dict(inputs["herd"])
if selected_farm != "Базовые нормативы (из таблиц)":
    farm_info = inputs["excel_farms"][selected_farm]
    base_herd.update({
        "total_cows": farm_info["total_cows"],
        "lactating_share": farm_info["lactating_share"],
        "fresh_share": farm_info["fresh_share"],
        "dry_share": farm_info["dry_share"],
        "avg_yield_lactating": farm_info["avg_yield_lactating"],
        "avg_yield_fresh": farm_info["avg_yield_fresh"],
        "cull_rate_annual": farm_info["cull_rate_annual"],
    })

st.sidebar.header("Параметры расчёта")
horizon_days = st.sidebar.slider("Горизонт расчёта (дней)", min_value=30, max_value=365, value=365, step=5)
seed = st.sidebar.number_input("Начальное значение генератора", min_value=1, max_value=99999, value=42, step=1)
enforce_cap = st.sidebar.checkbox(
    "Жёстко ограничивать выпуск пропускной способностью зала",
    value=False,
    help="Если галочка включена, молоко сверх мощности доильного зала не попадает в реализацию.",
)

st.sidebar.subheader("Ручная настройка параметров")
custom_cows = st.sidebar.number_input(
    "Поголовье коров (голов)",
    min_value=10,
    max_value=100000,
    value=int(base_herd["total_cows"]),
    step=50,
    help="Можно ввести любое количество коров с клавиатуры.",
)

# Для крупных комплексов из новой базы (2000–7000 голов) автоматически масштабируем базовую мощность зала
default_parlor_cap = float(inputs["equipment"]["parlor_capacity_cows_per_hour"])
if custom_cows > 800 and default_parlor_cap < 100:
    default_parlor_cap = round(custom_cows / 12.0, 0)

custom_parlor_cap = st.sidebar.number_input(
    "Пропускная способность зала (голов/час)",
    min_value=10.0,
    max_value=2000.0,
    value=float(default_parlor_cap),
    step=10.0,
)
custom_hours = st.sidebar.slider(
    "Часов работы доильного зала в сутки",
    min_value=8,
    max_value=24,
    value=int(inputs["equipment"]["working_hours_per_day"]),
)
custom_milk_price = st.sidebar.slider(
    "Цена реализации молока (руб./л)",
    min_value=20.0,
    max_value=60.0,
    value=float(inputs["economics"]["milk_price"]),
    step=0.5,
)

herd_cfg = dict(base_herd, total_cows=int(custom_cows))
equip_cfg = dict(
    inputs["equipment"],
    parlor_capacity_cows_per_hour=float(custom_parlor_cap),
    working_hours_per_day=float(custom_hours),
)
econ_cfg = dict(inputs["economics"], milk_price=float(custom_milk_price))

# --- Прогон всех сценариев ---
results = {}
for _, row in inputs["scenarios"].iterrows():
    cull_ov = float(row["cull_rate_override"]) if pd.notna(row["cull_rate_override"]) else None
    res = run_scenario(
        scenario_name=str(row["name"]),
        herd_params=herd_cfg,
        equip_params=equip_cfg,
        econ_params=econ_cfg,
        herd_multiplier=float(row["herd_multiplier"]),
        cull_rate_override=cull_ov,
        horizon_days=int(horizon_days),
        seed=int(seed),
        enforce_parlor_cap=enforce_cap,
    )
    results[str(row["scenario_id"])] = res

base_key = "base" if "base" in results else list(results.keys())[0]
base_res = results[base_key]

# --- Вкладки интерфейса ---
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Обзор комплекса",
    "2. Данные и параметры",
    "3. Сравнение сценариев",
    "4. Экономика и окупаемость",
    "5. Допущения и пробелы данных",
])

with tab1:
    selected_id = st.selectbox(
        "Выберите сценарий для просмотра:",
        options=list(results.keys()),
        format_func=lambda k: results[k]["kpi"]["scenario"],
    )
    cur = results[selected_id]
    kpi = cur["kpi"]

    for warning_text in cur["warnings"]:
        st.warning(warning_text)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Поголовье, гол.", f"{kpi['total_cows']:,}".replace(",", " "))
    c2.metric("Объём молока, тыс. л", f"{kpi['total_milk_l'] / 1000:,.1f}".replace(",", " "))
    c3.metric("Загрузка зала, %", f"{kpi['parlor_utilization_pct']}%")
    c4.metric("Выручка, млн руб.", f"{kpi['revenue_rub'] / 1e6:,.2f}".replace(",", " "))
    c5.metric("Прибыль, млн руб.", f"{kpi['profit_rub'] / 1e6:,.2f}".replace(",", " "))

    st.subheader("Динамика структуры стада по дням")
    ts = cur["timeseries"]
    fig_herd = px.area(
        ts,
        x="День",
        y=["Дойные коровы", "Новотельные коровы", "Сухостойные коровы"],
        labels={
            "value": "Количество животных, голов",
            "День": "День расчёта",
            "variable": "Группа стада",
        },
    )
    st.plotly_chart(fig_herd, use_container_width=True)

with tab2:
    if not inputs["excel_summary"].empty:
        st.subheader("Реальные показатели хозяйств из новой базы данных")
        st.dataframe(inputs["excel_summary"], use_container_width=True)

    st.subheader("Базовые нормативные таблицы")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Нормативы по стаду**")
        st.dataframe(inputs["raw_tables"]["herd"], use_container_width=True)
    with col_b:
        st.markdown("**Нормативы по оборудованию**")
        st.dataframe(inputs["raw_tables"]["equipment"], use_container_width=True)

    st.markdown("**Первые 10 коров в очереди на доение (по приоритету)**")
    q_df = pd.DataFrame(
        base_res["sample_priority_queue"],
        columns=["Балл приоритета", "Номер коровы", "Группа стада"],
    )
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
            "Изменение молока, л": round(diff_milk, 1),
            "Загрузка зала, %": k["parlor_utilization_pct"],
            "Дней перегрузки": k["overload_days"],
            "Себестоимость, руб./л": k["unit_cost_rub_l"],
            "Прибыль, руб.": k["profit_rub"],
            "Изменение прибыли, руб.": round(diff_profit, 2),
        })
    comp_df = pd.DataFrame(comp_rows)
    st.dataframe(comp_df, use_container_width=True)

    load_frames = []
    for sid, r in results.items():
        df_tmp = r["timeseries"][["День", "Загрузка зала, %"]].copy()
        df_tmp["Сценарий"] = r["kpi"]["scenario"]
        load_frames.append(df_tmp)
    all_loads = pd.concat(load_frames, ignore_index=True)

    fig_load = px.line(
        all_loads,
        x="День",
        y="Загрузка зала, %",
        color="Сценарий",
        title="Загрузка доильного зала по дням (%)",
        labels={"День": "День расчёта", "Загрузка зала, %": "Загрузка, %"},
    )
    fig_load.add_hline(y=100, line_dash="dash", line_color="red", annotation_text="Предел мощности 100%")
    st.plotly_chart(fig_load, use_container_width=True)

with tab4:
    st.subheader("Экономика производства и окупаемость внедрения программы")
    st.info("Операционная прибыль фермы и окупаемость затрат на цифровой двойник рассчитываются раздельно.")

    benefit_slider = st.slider(
        "Ожидаемый годовой эффект от внедрения системы (руб./год)",
        min_value=60000,
        max_value=2000000,
        value=int(inputs["implementation"]["expected_annual_effect"]),
        step=20000,
    )
    roi_data = calculate_implementation_roi(inputs["implementation"], annual_effect_override=benefit_slider)

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Капитальные затраты", f"{roi_data['capex_total_rub']:,.0f} руб.".replace(",", " "))
    r2.metric("Чистый годовой эффект", f"{roi_data['net_annual_effect_rub']:,.0f} руб.".replace(",", " "))
    r3.metric("Доходность за 3 года", f"{roi_data['roi_3y_pct']}%")
    payback_str = f"{roi_data['payback_years']} лет" if roi_data["payback_years"] else "Не окупается"
    r4.metric("Срок окупаемости", payback_str)

with tab5:
    st.subheader("Допущения модели и анализ полноты исходных данных")
    st.markdown("""
- **Источники данных:** показатели поголовья, удоев и выбытия загружаются из реальной базы предприятий (`digital_twin_data2.xlsx`), а отсутствующие в выгрузке тарифы и характеристики оборудования восполняются нормативными таблицами.
- **Воспроизводимость:** при одинаковых входных параметрах и начальном значении генератора модель выдаёт полностью повторяемый результат.
- **Масштабирование:** модель корректно пересчитывает нагрузку и экономику для стада любого размера — от малых ферм до крупных комплексов на несколько тысяч голов.
    """)

    if not inputs["data_gaps"].empty:
        st.markdown("**Протокол проверки полноты данных (из листа пробелов):**")
        st.dataframe(inputs["data_gaps"], use_container_width=True)