"""
data_access.py - MP5 input data and the six chart tables (plan 3.1 and 3.3).

Data flow (Section 3.1):

    MP5 pipeline (only if needed) -> data/*.csv -> load_dashboard_data
      -> build_chart_data (6 tables, keys = chart_id)

- prepare_input_data: runs the unchanged MP5 pipeline when the MP5 output
  files are missing (or ``force=True``): write_raw_datasets -> load_records
  _dataframe -> clean_records -> add_derived_columns -> build_kpi_tables /
  build_daily_series / build_weekly_summary -> save_analysis_outputs.
- load_dashboard_data: reads the MP5 CSV files, validates them with the MP5
  schema constants and returns the Section 3.3 input dictionary
  (weekly_summary via MP5 build_weekly_summary, summary via MP5
  summarize_kpi, machine_master via MP5 build_machine_master).
- build_chart_data: the six chart tables of Section 3.3.
- build_chart_context: helper that returns the ``context`` dictionary used by
  the insights and the figure builders (date_from, date_to,
  expected_record_count).

Rules:
- No KPI formula is rewritten; the only new value is
  ``downtime_rate_pct = 100 - availability_pct`` (build_chart_data only).
- Vectorized; no row loop.  Input frames are never modified.
- No print/input; error messages are Turkish (ValueError / TypeError).

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import math
import os

import numpy as np
import pandas as pd

from production_analysis.cleaning import clean_records
from production_analysis.dataset import DIRTY_CSV_FILENAME, write_raw_datasets
from production_analysis.features import (
    DAILY_SERIES_COLUMNS,
    WEEKLY_SUMMARY_COLUMNS,
    add_derived_columns,
    build_daily_series,
    build_weekly_summary,
)
from production_analysis.kpi import KPI_TABLE_GROUPS, build_kpi_tables, summarize_kpi
from production_analysis.loading import load_records_dataframe
from production_analysis.masters import build_machine_master, build_product_master
from production_analysis.report import (
    ANALYSIS_DATASET_FILENAME,
    CLEAN_RECORDS_FILENAME,
    CLEANING_LOG_FILENAME,
    DAILY_SERIES_FILENAME,
    KPI_FILENAME_TEMPLATE,
    WEEKLY_SUMMARY_FILENAME,
    save_analysis_outputs,
)
from production_analysis.schema import (
    DATE_COLUMN,
    DERIVED_COLUMNS,
    KPI_COLUMNS,
    RECORD_COLUMNS,
)
from production_dashboard.chart_catalog import CHART_IDS, CHART_TABLE_COLUMNS
from production_dashboard.standards import format_number

# ---------------------------------------------------------------------------
# File names (MP5 constants, Section 2.1)
# ---------------------------------------------------------------------------

#: MP5 machine KPI file name (kpi_by_machine.csv).
KPI_BY_MACHINE_FILENAME: str = KPI_FILENAME_TEMPLATE.format(key="machine")

#: MP5 output files whose absence triggers the MP5 pipeline (Section 2.1:
#: clean_records.csv, analysis_dataset.csv, kpi_by_*.csv, daily_series.csv).
MP5_INPUT_FILES: list[str] = [
    CLEAN_RECORDS_FILENAME,
    ANALYSIS_DATASET_FILENAME,
    *[KPI_FILENAME_TEMPLATE.format(key=key) for key in KPI_TABLE_GROUPS],
    DAILY_SERIES_FILENAME,
]

#: Every file written by MP5 ``save_analysis_outputs`` (in its order).
MP5_OUTPUT_FILES: list[str] = [
    CLEAN_RECORDS_FILENAME,
    CLEANING_LOG_FILENAME,
    ANALYSIS_DATASET_FILENAME,
    *[KPI_FILENAME_TEMPLATE.format(key=key) for key in KPI_TABLE_GROUPS],
    DAILY_SERIES_FILENAME,
    WEEKLY_SUMMARY_FILENAME,
]

#: Files read by load_dashboard_data.
DASHBOARD_INPUT_FILES: list[str] = [
    ANALYSIS_DATASET_FILENAME,
    DAILY_SERIES_FILENAME,
    KPI_BY_MACHINE_FILENAME,
]

# ---------------------------------------------------------------------------
# Data contract (Section 3.3)
# ---------------------------------------------------------------------------

#: Keys of the load_dashboard_data dictionary.
DASHBOARD_DATA_KEYS: list[str] = [
    "analysis_df",
    "daily_series",
    "kpi_by_machine",
    "weekly_summary",
    "machine_master",
    "summary",
    "expected_record_count",
]

#: Keys needed by build_chart_data.
CHART_DATA_INPUT_KEYS: list[str] = [
    "analysis_df",
    "daily_series",
    "kpi_by_machine",
    "weekly_summary",
    "expected_record_count",
]

#: Bin width of the attainment distribution (percentage points).
ATTAINMENT_BIN_WIDTH: int = 5

#: Text columns of analysis_df converted to the MP5 "string" dtype.
_ANALYSIS_TEXT_COLUMNS: list[str] = ["shift", "machine_id", "product_code", "line_id"]

#: Columns of the daily series needed by build_chart_data.
_DAILY_REQUIRED: list[str] = [
    DATE_COLUMN,
    "record_count",
    "total_actual_units",
    "actual_units_ma7",
    "is_missing_day",
]

#: Columns of kpi_by_machine needed by build_chart_data.
_MACHINE_REQUIRED: list[str] = [
    "machine_id",
    "record_count",
    "total_actual_units",
    "total_downtime_hours",
    "availability_pct",
    "capacity_utilization_pct",
]

#: Columns of weekly_summary needed by build_chart_data.
_WEEKLY_REQUIRED: list[str] = [
    "week_start",
    "record_count",
    "total_planned_units",
    "total_actual_units",
    "attainment_pct",
    "is_complete_week",
]

#: Columns of analysis_df needed by build_chart_data.
_ANALYSIS_REQUIRED: list[str] = [
    "record_id",
    "machine_id",
    "shift",
    "downtime_hours",
    "attainment_pct",
]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _check_dir(data_dir) -> str:
    """Return *data_dir* as str after type / emptiness checks."""
    if not isinstance(data_dir, (str, os.PathLike)):
        raise TypeError("data_dir metin (str) olmalıdır.")
    folder = os.fspath(data_dir)
    if not str(folder).strip():
        raise ValueError("data_dir boş olamaz.")
    return str(folder)


def _check_factory(factory) -> None:
    """Raise TypeError if *factory* is not the MP2 factory dictionary."""
    if not isinstance(factory, dict):
        raise TypeError("factory bir sözlük (dict) olmalıdır (MP2 load_factory_json çıktısı).")


def _require_frame(df, name: str) -> None:
    """Raise TypeError if *df* is not a DataFrame."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError(f"{name} bir pandas DataFrame olmalıdır.")


def _require_columns(df: pd.DataFrame, columns: list, name: str) -> None:
    """Raise ValueError if a required column is missing."""
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"{name} içinde gerekli sütun(lar) eksik: {', '.join(missing)}")


def _require_not_empty(df: pd.DataFrame, name: str) -> None:
    """Raise ValueError if *df* has no rows."""
    if df.empty:
        raise ValueError(f"{name} boş; en az bir satır gereklidir.")


def _index_to_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return a copy where *column* is a regular column (MP5 tables keep it as index)."""
    if column not in df.columns and df.index.name == column:
        return df.reset_index()
    return df.reset_index(drop=True)


def _read_csv(path: str, name: str, parse_dates: list | None = None) -> pd.DataFrame:
    """Read an MP5 CSV file (UTF-8) with Turkish errors."""
    if not os.path.isfile(path):
        raise ValueError(
            f"Gerekli dosya bulunamadı: {path}. Önce prepare_input_data ile MP5 hattını çalıştırın."
        )
    try:
        frame = pd.read_csv(path, encoding="utf-8", parse_dates=parse_dates)
    except pd.errors.EmptyDataError as err:
        raise ValueError(f"{name} dosyası boş: {path}") from err
    except (pd.errors.ParserError, UnicodeDecodeError) as err:
        raise ValueError(f"{name} dosyası okunamadı: {path} ({err})") from err
    except ValueError as err:  # e.g. a parse_dates column is missing
        raise ValueError(f"{name} içinde gerekli sütun(lar) eksik veya hatalı: {err}") from err
    _require_not_empty(frame, name)
    return frame


def _file_map(folder: str, names: list) -> dict:
    """Return ``{file name: path}`` for the existing files of *names*."""
    paths = {name: os.path.join(folder, name) for name in names}
    return {name: path for name, path in paths.items() if os.path.isfile(path)}


# ---------------------------------------------------------------------------
# Public API - preparing and loading the MP5 data
# ---------------------------------------------------------------------------

def prepare_input_data(data_dir: str, factory: dict, force: bool = False) -> dict:
    """Make sure the MP5 analysis files exist in *data_dir*.

    When a file of MP5_INPUT_FILES is missing, or ``force=True``, the
    unchanged MP5 pipeline is run (MP4 simulation + MP3 RecordStore + fault
    injection with seed 42 -> load -> clean -> derived columns -> KPI tables,
    daily series, weekly summary -> ``save_analysis_outputs``).  Otherwise
    nothing is generated or written.

    Args:
        data_dir: Data folder (created by MP5 when missing).
        factory: MP2 ``load_factory_json`` output.
        force: Regenerate even if the files exist.

    Returns:
        ``{file name: path}`` of the MP5 analysis files present in *data_dir*
        (MP5 ``save_analysis_outputs`` order).

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If data_dir is empty or an MP5 step fails.
    """
    folder = _check_dir(data_dir)
    _check_factory(factory)
    if not isinstance(force, bool):
        raise TypeError("force True veya False (bool) olmalıdır.")

    missing = [
        name for name in MP5_INPUT_FILES if not os.path.isfile(os.path.join(folder, name))
    ]
    if force or missing:
        raw_info = write_raw_datasets(factory, folder)
        machine_master = build_machine_master(factory)
        product_master = build_product_master(factory)
        raw_df = load_records_dataframe(
            raw_info.get("dirty_csv_path", os.path.join(folder, DIRTY_CSV_FILENAME))
        )
        clean_df, cleaning_log_df = clean_records(raw_df, machine_master, product_master)
        analysis_df = add_derived_columns(clean_df, machine_master, product_master)
        save_analysis_outputs(
            folder,
            clean_df,
            cleaning_log_df,
            analysis_df,
            build_kpi_tables(analysis_df),
            build_daily_series(analysis_df),
            build_weekly_summary(analysis_df),
        )
    return _file_map(folder, MP5_OUTPUT_FILES)


def load_dashboard_data(data_dir: str, factory: dict) -> dict:
    """Load the MP5 files and return the dashboard input dictionary.

    Keys (Section 3.3):
        analysis_df: analysis_dataset.csv - RECORD_COLUMNS + DERIVED_COLUMNS
            (production_date and week_start datetime64, text columns
            "string").
        daily_series: daily_series.csv - index production_date (datetime64),
            columns DAILY_SERIES_COLUMNS.
        kpi_by_machine: kpi_by_machine.csv - index machine_id, KPI_COLUMNS.
        weekly_summary: MP5 ``build_weekly_summary(analysis_df)`` - index
            week_start, WEEKLY_SUMMARY_COLUMNS.
        machine_master: MP5 ``build_machine_master(factory)``.
        summary: MP5 ``summarize_kpi(analysis_df)`` dictionary.
        expected_record_count (int): sum of shift_count of the available
            machines (5 for the sample factory).

    Args:
        data_dir: Folder with the MP5 analysis files.
        factory: MP2 ``load_factory_json`` output.

    Returns:
        Input dictionary (new objects; nothing is written).

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If a file is missing / empty or a column is missing.
    """
    folder = _check_dir(data_dir)
    _check_factory(factory)

    analysis_name = ANALYSIS_DATASET_FILENAME
    analysis_df = _read_csv(
        os.path.join(folder, analysis_name), analysis_name, parse_dates=[DATE_COLUMN, "week_start"]
    )
    _require_columns(analysis_df, RECORD_COLUMNS + DERIVED_COLUMNS, analysis_name)
    analysis_df = analysis_df[RECORD_COLUMNS + DERIVED_COLUMNS].astype(
        {column: "string" for column in _ANALYSIS_TEXT_COLUMNS}
    )

    daily_name = DAILY_SERIES_FILENAME
    daily = _read_csv(os.path.join(folder, daily_name), daily_name, parse_dates=[DATE_COLUMN])
    _require_columns(daily, [DATE_COLUMN] + DAILY_SERIES_COLUMNS, daily_name)
    daily_series = daily.set_index(DATE_COLUMN)[DAILY_SERIES_COLUMNS]

    machine_name = KPI_BY_MACHINE_FILENAME
    machine = _read_csv(os.path.join(folder, machine_name), machine_name)
    _require_columns(machine, ["machine_id"] + KPI_COLUMNS, machine_name)
    machine = machine.astype({"machine_id": "string", "status_message": "string"})
    kpi_by_machine = machine.set_index("machine_id")[KPI_COLUMNS]

    machine_master = build_machine_master(factory)
    available = machine_master["is_available"].astype(bool)
    expected_record_count = int(machine_master.loc[available, "shift_count"].sum())

    return {
        "analysis_df": analysis_df,
        "daily_series": daily_series,
        "kpi_by_machine": kpi_by_machine,
        "weekly_summary": build_weekly_summary(analysis_df),
        "machine_master": machine_master,
        "summary": summarize_kpi(analysis_df),
        "expected_record_count": expected_record_count,
    }


# ---------------------------------------------------------------------------
# Public API - chart tables
# ---------------------------------------------------------------------------

def _check_chart_input(data) -> None:
    """Validate the build_chart_data input dictionary."""
    if not isinstance(data, dict):
        raise TypeError("data bir sözlük (dict) olmalıdır (load_dashboard_data çıktısı).")
    missing = [key for key in CHART_DATA_INPUT_KEYS if key not in data]
    if missing:
        raise ValueError(f"data sözlüğünde eksik anahtar(lar): {', '.join(missing)}")
    for key in ("analysis_df", "daily_series", "kpi_by_machine", "weekly_summary"):
        _require_frame(data[key], key)
        _require_not_empty(data[key], key)
    expected = data["expected_record_count"]
    if isinstance(expected, bool) or not isinstance(expected, (int, np.integer)):
        raise TypeError("expected_record_count bir tam sayı (int) olmalıdır.")
    if expected <= 0:
        raise ValueError("expected_record_count pozitif olmalıdır.")


def _daily_table(daily_series: pd.DataFrame, expected_record_count: int) -> pd.DataFrame:
    """daily_production_trend: complete daily range, NaN on missing days."""
    daily = _index_to_column(daily_series, DATE_COLUMN)
    _require_columns(daily, _DAILY_REQUIRED, "daily_series")
    if not pd.api.types.is_datetime64_any_dtype(daily[DATE_COLUMN]):
        raise TypeError(f"daily_series.{DATE_COLUMN} datetime64 türünde olmalıdır.")

    daily = daily[_DAILY_REQUIRED].assign(**{DATE_COLUMN: daily[DATE_COLUMN].dt.normalize()})
    if daily[DATE_COLUMN].duplicated().any():
        raise ValueError("daily_series içinde aynı tarih birden fazla kez var.")
    full_range = pd.date_range(
        daily[DATE_COLUMN].min(), daily[DATE_COLUMN].max(), freq="D", name=DATE_COLUMN
    )
    daily = daily.set_index(DATE_COLUMN).reindex(full_range)

    # Days added by the reindex have no record: count 0, flagged missing.
    record_count = daily["record_count"].fillna(0).astype("int64")
    is_missing = daily["is_missing_day"].eq(True) | record_count.eq(0)
    table = pd.DataFrame(
        {
            DATE_COLUMN: full_range,
            "total_actual_units": daily["total_actual_units"]
            .astype("float64")
            .where(~is_missing)
            .to_numpy(),
            "actual_units_ma7": daily["actual_units_ma7"]
            .astype("float64")
            .where(~is_missing)
            .to_numpy(),
            "record_count": record_count.to_numpy(),
            "is_missing_day": is_missing.to_numpy(),
            "is_incomplete_day": (~is_missing & record_count.lt(expected_record_count)).to_numpy(),
        }
    )
    return table[CHART_TABLE_COLUMNS["daily_production_trend"]]


def _machine_frame(kpi_by_machine: pd.DataFrame) -> pd.DataFrame:
    """Return kpi_by_machine with machine_id as a column (validated)."""
    machine = _index_to_column(kpi_by_machine, "machine_id")
    _require_columns(machine, _MACHINE_REQUIRED, "kpi_by_machine")
    return machine.assign(machine_id=machine["machine_id"].astype(str))


def _downtime_table(machine: pd.DataFrame) -> pd.DataFrame:
    """machine_downtime_rate: downtime_rate_pct = 100 - availability_pct."""
    table = machine.assign(
        downtime_rate_pct=100.0 - machine["availability_pct"].astype("float64")
    ).sort_values("machine_id", kind="mergesort")
    return table[CHART_TABLE_COLUMNS["machine_downtime_rate"]].reset_index(drop=True)


def _utilization_table(machine: pd.DataFrame) -> pd.DataFrame:
    """machine_capacity_utilization: descending utilization (ties by machine_id)."""
    table = machine.sort_values(
        ["capacity_utilization_pct", "machine_id"], ascending=[False, True], kind="mergesort"
    )
    return table[CHART_TABLE_COLUMNS["machine_capacity_utilization"]].reset_index(drop=True)


def _weekly_table(weekly_summary: pd.DataFrame) -> pd.DataFrame:
    """weekly_planned_vs_actual: complete weeks only, ascending week_start."""
    weekly = _index_to_column(weekly_summary, "week_start")
    _require_columns(weekly, _WEEKLY_REQUIRED, "weekly_summary")
    complete = weekly.loc[weekly["is_complete_week"].astype(bool)]
    table = complete.sort_values("week_start", kind="mergesort")
    return table[CHART_TABLE_COLUMNS["weekly_planned_vs_actual"]].reset_index(drop=True)


def _distribution_table(analysis_df: pd.DataFrame) -> pd.DataFrame:
    """attainment_distribution: width-5 bins counted with numpy.histogram."""
    values = analysis_df["attainment_pct"].astype("float64").dropna().to_numpy()
    if values.size == 0:
        raise ValueError("analysis_df.attainment_pct içinde geçerli değer yok.")
    width = ATTAINMENT_BIN_WIDTH
    lower = math.floor(values.min() / width) * width
    upper = math.ceil(values.max() / width) * width
    if upper == lower:  # every value on one bin edge -> one bin
        upper = lower + width
    bin_count = int(round((upper - lower) / width))
    edges = lower + width * np.arange(bin_count + 1, dtype="float64")
    counts, _ = np.histogram(values, bins=edges)
    starts = pd.Series(edges[:-1])
    ends = pd.Series(edges[1:])
    labels = [f"{format_number(start)}–{format_number(end)}" for start, end in zip(edges[:-1], edges[1:])]
    return pd.DataFrame(
        {
            "bin_start": starts.astype("float64"),
            "bin_end": ends.astype("float64"),
            "bin_label": pd.array(labels, dtype="string"),
            "record_count": counts.astype("int64"),
        }
    )


def _scatter_table(analysis_df: pd.DataFrame) -> pd.DataFrame:
    """downtime_vs_attainment: one point per clean record, ordered by record_id."""
    table = analysis_df[CHART_TABLE_COLUMNS["downtime_vs_attainment"]].sort_values(
        "record_id", kind="mergesort"
    )
    return table.reset_index(drop=True)


def build_chart_data(data: dict) -> dict:
    """Return the six chart tables of Section 3.3 (keys are chart_id).

    Tables and columns:
        daily_production_trend: production_date, total_actual_units,
            actual_units_ma7, record_count, is_missing_day, is_incomplete_day
            - complete daily range; on a missing day total_actual_units and
            actual_units_ma7 are NaN (not 0); is_incomplete_day = not missing
            and record_count < expected_record_count.
        machine_downtime_rate: machine_id, downtime_rate_pct,
            total_downtime_hours, record_count - downtime_rate_pct =
            100 - availability_pct; machine_id alphabetical.
        weekly_planned_vs_actual: week_start, total_planned_units,
            total_actual_units, attainment_pct, record_count - only
            is_complete_week weeks, ascending.
        machine_capacity_utilization: machine_id, capacity_utilization_pct,
            total_actual_units - descending utilization.
        attainment_distribution: bin_start, bin_end, bin_label, record_count
            - width 5 between floor(min/5)*5 and ceil(max/5)*5, counted with
            ``numpy.histogram`` (last bin closed).
        downtime_vs_attainment: record_id, machine_id, shift, downtime_hours,
            attainment_pct - one row per clean record, record_id ascending.
    Every table has a 0..n-1 index; values are not rounded; KPIs are taken
    from the MP5 tables (no KPI formula is repeated).

    Args:
        data: load_dashboard_data dictionary (needs analysis_df,
            daily_series, kpi_by_machine, weekly_summary,
            expected_record_count).

    Returns:
        ``{chart_id: DataFrame}`` in dashboard order (CHART_IDS).

    Raises:
        TypeError: If data / a table / expected_record_count has a wrong type.
        ValueError: If a key or column is missing or a table is empty.
    """
    _check_chart_input(data)
    analysis_df = data["analysis_df"]
    _require_columns(analysis_df, _ANALYSIS_REQUIRED, "analysis_df")
    machine = _machine_frame(data["kpi_by_machine"])

    tables = {
        "daily_production_trend": _daily_table(
            data["daily_series"], int(data["expected_record_count"])
        ),
        "machine_downtime_rate": _downtime_table(machine),
        "weekly_planned_vs_actual": _weekly_table(data["weekly_summary"]),
        "machine_capacity_utilization": _utilization_table(machine),
        "attainment_distribution": _distribution_table(analysis_df),
        "downtime_vs_attainment": _scatter_table(analysis_df),
    }
    return {chart_id: tables[chart_id] for chart_id in CHART_IDS}


def build_chart_context(data: dict) -> dict:
    """Return the ``context`` dictionary of the insights and figure builders.

    Keys: date_from, date_to (ISO text, from the MP5 summary dictionary)
    and expected_record_count (int).

    Raises:
        TypeError: If data or summary is not a dict.
        ValueError: If a key is missing.
    """
    if not isinstance(data, dict):
        raise TypeError("data bir sözlük (dict) olmalıdır (load_dashboard_data çıktısı).")
    missing = [key for key in ("summary", "expected_record_count") if key not in data]
    if missing:
        raise ValueError(f"data sözlüğünde eksik anahtar(lar): {', '.join(missing)}")
    summary = data["summary"]
    if not isinstance(summary, dict):
        raise TypeError("summary bir sözlük (dict) olmalıdır (MP5 summarize_kpi çıktısı).")
    missing = [key for key in ("date_from", "date_to") if key not in summary]
    if missing:
        raise ValueError(f"summary sözlüğünde eksik anahtar(lar): {', '.join(missing)}")
    return {
        "date_from": str(summary["date_from"]),
        "date_to": str(summary["date_to"]),
        "expected_record_count": int(data["expected_record_count"]),
    }


__all__ = [
    "KPI_BY_MACHINE_FILENAME",
    "MP5_INPUT_FILES",
    "MP5_OUTPUT_FILES",
    "DASHBOARD_INPUT_FILES",
    "DASHBOARD_DATA_KEYS",
    "CHART_DATA_INPUT_KEYS",
    "CHART_TABLE_COLUMNS",
    "ATTAINMENT_BIN_WIDTH",
    "prepare_input_data",
    "load_dashboard_data",
    "build_chart_data",
    "build_chart_context",
]
