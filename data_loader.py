from pathlib import Path
import pandas as pd


class DataValidationError(ValueError):
    """Ошибка при проверке входных таблиц с данными."""


def find_csv_file(data_dir: Path, base_name: str) -> Path:
    """Находит нужный CSV-файл в папке data по началу имени."""
    exact = data_dir / f"{base_name}.csv"
    if exact.exists():
        return exact

    matches = sorted(data_dir.glob(f"{base_name}*.csv"))
    if not matches:
        raise FileNotFoundError(f"Не найден файл {base_name}.csv в папке {data_dir}")
    return matches[0]


def load_param_table(filepath: Path):
    """Читает CSV-таблицу параметров и проверяет минимальные/максимальные границы."""
    df = pd.read_csv(filepath, sep=";", encoding="utf-8-sig")

    if "parameter" not in df.columns or "value" not in df.columns:
        raise DataValidationError(f"В файле {filepath.name} нет колонок parameter и value")

    params = {}
    for _, row in df.iterrows():
        name = str(row["parameter"]).strip()
        val = float(row["value"])

        if pd.notna(row.get("min")) and val < float(row["min"]):
            raise DataValidationError(f"Параметр '{name}' меньше минимума ({row['min']})")
        if pd.notna(row.get("max")) and val > float(row["max"]):
            raise DataValidationError(f"Параметр '{name}' больше максимума ({row['max']})")

        params[name] = val

    return params, df


def load_excel_farms(excel_path: Path):
    """
    Читает реальные данные по хозяйствам из файла digital_twin_data2.xlsx.
    Возвращает словарь с параметрами по каждому хозяйству и таблицу пробелов data_gaps.
    """
    if not excel_path.exists():
        return {}, pd.DataFrame(), pd.DataFrame()

    # Читаем лист со стадом (первая строка после заголовка содержит русские подписи колонок)
    hm = pd.read_excel(excel_path, sheet_name="herd_maintenance").iloc[1:].copy()

    num_cols = [
        "ls_capacity", "forage_cow", "milk_cow", "dry_cow",
        "forcow_milk_yeild", "milk_fat", "milk_protein",
        "somatic_cells", "cow_retired"
    ]
    for col in num_cols:
        if col in hm.columns:
            hm[col] = pd.to_numeric(hm[col], errors="coerce")

    # Оставляем строки, где заполнены поголовье и среднесуточный удой
    valid = hm[(hm["forage_cow"] > 0) & (hm["forcow_milk_yeild"] > 0)].copy()

    farms = {}
    for farm_name, group in valid.groupby("farm_name"):
        last = group.iloc[-1]
        total = float(last["forage_cow"])
        milk_cows = float(last["milk_cow"]) if pd.notna(last["milk_cow"]) else total * 0.85
        dry_cows = float(last["dry_cow"]) if pd.notna(last["dry_cow"]) else max(0.0, total - milk_cows)

        # Выделяем около 8% от дойных как новотельных (Д0), остальное — основное дойное стадо
        fresh_share = min(0.10, round((milk_cows * 0.08) / total, 4))
        dry_share = min(0.35, round(dry_cows / total, 4))
        lact_share = round(max(0.05, 1.0 - fresh_share - dry_share), 4)

        # Корректируем долю дойных, чтобы сумма долей была ровно 1.0
        lact_share = round(1.0 - fresh_share - dry_share, 4)

        yield_forage = float(last["forcow_milk_yeild"])
        # Удой на дойную корову выше, чем на фуражную, за счёт сухостойных
        yield_lact = round(yield_forage / max(0.5, (lact_share + fresh_share)), 2)
        yield_fresh = round(yield_lact * 1.12, 2)

        retired_month = float(last["cow_retired"]) if pd.notna(last["cow_retired"]) else 0.0
        cull_annual = min(0.45, max(0.05, round((retired_month * 12.0) / total, 3)))

        farms[str(farm_name)] = {
            "region": str(last.get("region", "Не указан")),
            "total_cows": int(round(total)),
            "lactating_share": lact_share,
            "fresh_share": fresh_share,
            "dry_share": dry_share,
            "avg_yield_lactating": yield_lact,
            "avg_yield_fresh": yield_fresh,
            "cull_rate_annual": cull_annual,
            "milk_fat": float(last["milk_fat"]) if pd.notna(last["milk_fat"]) else 3.9,
            "milk_protein": float(last["milk_protein"]) if pd.notna(last["milk_protein"]) else 3.4,
        }

    # Читаем лист с пробелами данных, если он есть
    xls = pd.ExcelFile(excel_path)
    gaps_df = pd.read_excel(excel_path, sheet_name="data_gaps") if "data_gaps" in xls.sheet_names else pd.DataFrame()

    # Формируем компактную витрину для отображения в интерфейсе
    summary_rows = []
    for fname, info in sorted(farms.items()):
        summary_rows.append({
            "Хозяйство": fname,
            "Регион": info["region"],
            "Фуражных коров, гол.": info["total_cows"],
            "Доля дойных, %": round((info["lactating_share"] + info["fresh_share"]) * 100, 1),
            "Доля сухостойных, %": round(info["dry_share"] * 100, 1),
            "Удой дойной, л/сут.": info["avg_yield_lactating"],
            "Жир, %": info["milk_fat"],
            "Белок, %": info["milk_protein"],
        })
    summary_df = pd.DataFrame(summary_rows)

    return farms, summary_df, gaps_df


def load_all_inputs(data_dir="data"):
    """Загружает все CSV-файлы проекта и новый Excel-файл с реальными хозяйствами."""
    base = Path(data_dir)

    herd_params, herd_df = load_param_table(find_csv_file(base, "herd_params"))
    equip_params, equip_df = load_param_table(find_csv_file(base, "equipment_params"))
    econ_params, econ_df = load_param_table(find_csv_file(base, "economics_params"))

    impl_path = find_csv_file(base, "implementation_economics")
    impl_df = pd.read_csv(impl_path, sep=";", encoding="utf-8-sig")
    impl_params = {}
    for _, row in impl_df.iterrows():
        impl_params[str(row["parameter"]).strip()] = float(row["value"])

    scenarios_path = find_csv_file(base, "scenarios")
    scenarios_df = pd.read_csv(scenarios_path, sep=";", encoding="utf-8-sig")

    shares_sum = (
        herd_params["lactating_share"]
        + herd_params["dry_share"]
        + herd_params["fresh_share"]
    )
    if abs(shares_sum - 1.0) > 1e-5:
        raise DataValidationError(f"Сумма долей стада должна равняться 1.0, сейчас: {shares_sum:.4f}")

    # Ищем новый Excel-файл сначала в папке data/, затем в корне проекта
    excel_path = base / "digital_twin_data2.xlsx"
    if not excel_path.exists():
        excel_path = Path("digital_twin_data2.xlsx")

    excel_farms, excel_summary_df, data_gaps_df = load_excel_farms(excel_path)

    return {
        "herd": herd_params,
        "equipment": equip_params,
        "economics": econ_params,
        "implementation": impl_params,
        "scenarios": scenarios_df,
        "excel_farms": excel_farms,
        "excel_summary": excel_summary_df,
        "data_gaps": data_gaps_df,
        "raw_tables": {
            "herd": herd_df,
            "equipment": equip_df,
            "economics": econ_df,
            "implementation": impl_df,
        },
    }