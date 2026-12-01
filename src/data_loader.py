from pathlib import Path
from typing import Dict, Tuple
import pandas as pd


class DataValidationError(ValueError):
    """Ошибка валидации входных параметров модели."""


def _find_file(data_dir: Path, base_name: str) -> Path:
    """Ищет CSV-файл по точному имени или с суффиксом вроде ' (1)' / ' (2)'."""
    exact = data_dir / f"{base_name}.csv"
    if exact.exists():
        return exact
    matches = sorted(data_dir.glob(f"{base_name}*.csv"))
    if not matches:
        raise FileNotFoundError(f"Не найден файл параметров: {base_name}.csv в {data_dir}")
    return matches[0]


def load_param_table(filepath: Path) -> Tuple[Dict[str, float], pd.DataFrame]:
    """Читает таблицу параметров с разделителем ';' и проверяет диапазоны min/max."""
    df = pd.read_csv(filepath, sep=";", encoding="utf-8-sig")
    required_cols = {"parameter", "value"}
    if not required_cols.issubset(df.columns):
        raise DataValidationError(f"В файле {filepath.name} отсутствуют колонки {required_cols}")

    params: Dict[str, float] = {}
    for _, row in df.iterrows():
        name = str(row["parameter"]).strip()
        val = float(row["value"])

        if pd.notna(row.get("min")) and val < float(row["min"]):
            raise DataValidationError(
                f"Параметр '{name}' = {val} меньше допустимого минимума ({row['min']})"
            )
        if pd.notna(row.get("max")) and val > float(row["max"]):
            raise DataValidationError(
                f"Параметр '{name}' = {val} больше допустимого максимума ({row['max']})"
            )
        params[name] = val

    return params, df


def load_all_inputs(data_dir: str | Path = "data") -> dict:
    """Загружает и валидирует все входные таблицы проекта."""
    base = Path(data_dir)

    herd_params, herd_df = load_param_table(_find_file(base, "herd_params"))
    equip_params, equip_df = load_param_table(_find_file(base, "equipment_params"))
    econ_params, econ_df = load_param_table(_find_file(base, "economics_params"))

    impl_path = _find_file(base, "implementation_economics")
    impl_df = pd.read_csv(impl_path, sep=";", encoding="utf-8-sig")
    impl_params = {
        str(r["parameter"]).strip(): float(r["value"]) for _, r in impl_df.iterrows()
    }

    scenarios_path = _find_file(base, "scenarios")
    scenarios_df = pd.read_csv(scenarios_path, sep=";", encoding="utf-8-sig")

    shares_sum = (
        herd_params["lactating_share"]
        + herd_params["dry_share"]
        + herd_params["fresh_share"]
    )
    if abs(shares_sum - 1.0) > 1e-6:
        raise DataValidationError(
            f"Сумма долей стада должна быть равна 1.0, получено: {shares_sum:.4f}"
        )

    return {
        "herd": herd_params,
        "equipment": equip_params,
        "economics": econ_params,
        "implementation": impl_params,
        "scenarios": scenarios_df,
        "raw_tables": {
            "herd": herd_df,
            "equipment": equip_df,
            "economics": econ_df,
            "implementation": impl_df,
        },
    }
