"""
test_data_access.py - Unit tests for data_access.py.

Covers:
- Automatic MP5 pipeline execution in prepare_input_data (inside a
  TemporaryDirectory), no unnecessary regeneration when force=False, and
  regeneration when force=True.
- load_dashboard_data: schema validation, MP5 table consistency (546 clean
  records, 120 daily rows, 4 machines, weekly_summary, summary,
  expected_record_count = 5), missing file and missing column errors.
- build_chart_data: exact Section 3.3 tables and columns, missing-day NaN
  handling and incomplete-day flagging, complete-week filtering,
  downtime_rate_pct = 100 - availability_pct, sorting rules, width-5
  histogram bins, input DataFrame immutability, and error handling.
- build_chart_context validation.

Note: Section 7.1 golden value tables were not included in the delivered
plan document; assertions verify exact Section 3.3 contracts and consistency
with the live MP5 outputs rather than inventing missing golden values.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

# Resolve MP2-MP5 packages from the project folder first; fall back to MP5
# until Kişi C copies the upstream packages into 06-production-dashboard-lite.
PROJECT_DIR = Path(__file__).resolve().parent.parent
MP5_DIR = PROJECT_DIR.parent / "05-production-data-analysis"
if not (PROJECT_DIR / "production_analysis").is_dir() and MP5_DIR.is_dir():
    if str(MP5_DIR) not in sys.path:
        sys.path.insert(0, str(MP5_DIR))

from factory_model.serialization import load_factory_json
from production_dashboard.chart_catalog import CHART_IDS, CHART_TABLE_COLUMNS
from production_dashboard.data_access import (
    ANALYSIS_DATASET_FILENAME,
    ATTAINMENT_BIN_WIDTH,
    DASHBOARD_DATA_KEYS,
    MP5_INPUT_FILES,
    build_chart_context,
    build_chart_data,
    load_dashboard_data,
    prepare_input_data,
)


def _find_sample_factory() -> Path:
    local_path = PROJECT_DIR / "data" / "sample_factory.json"
    if local_path.is_file():
        return local_path
    return MP5_DIR / "data" / "sample_factory.json"


class TestDataAccessPipeline(unittest.TestCase):
    """Integration-level unit tests for prepare_input_data, load and build_chart_data."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.factory = load_factory_json(str(_find_sample_factory()))
        cls._tmp = tempfile.TemporaryDirectory()
        cls.data_dir = cls._tmp.name
        cls.prepared_paths = prepare_input_data(cls.data_dir, cls.factory)
        cls.dashboard_data = load_dashboard_data(cls.data_dir, cls.factory)
        cls.chart_data = build_chart_data(cls.dashboard_data)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_prepare_input_data_generates_required_mp5_files(self) -> None:
        for filename in MP5_INPUT_FILES:
            self.assertIn(filename, self.prepared_paths)
            self.assertTrue(os.path.isfile(self.prepared_paths[filename]))

    def test_prepare_input_data_skips_when_present_and_regenerates_on_force(self) -> None:
        target = self.prepared_paths[ANALYSIS_DATASET_FILENAME]
        original_mtime = os.path.getmtime(target)

        time.sleep(0.05)
        result_cached = prepare_input_data(self.data_dir, self.factory, force=False)
        self.assertEqual(os.path.getmtime(result_cached[ANALYSIS_DATASET_FILENAME]), original_mtime)

        # Verify force=True runs cleanly in an isolated folder without touching class data.
        with tempfile.TemporaryDirectory() as tmp_dir:
            first = prepare_input_data(tmp_dir, self.factory, force=False)
            first_path = first[ANALYSIS_DATASET_FILENAME]
            old_mtime = os.path.getmtime(first_path)
            os.utime(first_path, (old_mtime - 10, old_mtime - 10))
            stale_mtime = os.path.getmtime(first_path)

            second = prepare_input_data(tmp_dir, self.factory, force=True)
            self.assertGreater(os.path.getmtime(second[ANALYSIS_DATASET_FILENAME]), stale_mtime)

    def test_load_dashboard_data_structure_and_mp5_alignment(self) -> None:
        self.assertEqual(list(self.dashboard_data.keys()), DASHBOARD_DATA_KEYS)
        self.assertEqual(len(self.dashboard_data["analysis_df"]), 546)
        self.assertEqual(len(self.dashboard_data["daily_series"]), 120)
        self.assertEqual(list(self.dashboard_data["kpi_by_machine"].index), ["M1", "M2", "M3", "M5"])
        self.assertEqual(self.dashboard_data["expected_record_count"], 5)
        self.assertEqual(self.dashboard_data["summary"]["record_count"], 546)
        self.assertTrue(
            pd.api.types.is_datetime64_any_dtype(self.dashboard_data["analysis_df"]["production_date"])
        )
        self.assertTrue(
            pd.api.types.is_datetime64_any_dtype(self.dashboard_data["analysis_df"]["week_start"])
        )

    def test_build_chart_data_keys_and_columns_match_contract(self) -> None:
        self.assertEqual(list(self.chart_data.keys()), CHART_IDS)
        for chart_id, expected_cols in CHART_TABLE_COLUMNS.items():
            self.assertEqual(list(self.chart_data[chart_id].columns), expected_cols)

    def test_daily_production_trend_rules(self) -> None:
        table = self.chart_data["daily_production_trend"]
        self.assertEqual(len(table), 120)
        expected_dates = pd.date_range(
            table["production_date"].min(), table["production_date"].max(), freq="D"
        )
        self.assertTrue(table["production_date"].reset_index(drop=True).equals(pd.Series(expected_dates)))

        # Every incomplete day must not be missing and must have record_count < 5.
        incomplete = table.loc[table["is_incomplete_day"]]
        self.assertTrue((~incomplete["is_missing_day"]).all())
        self.assertTrue((incomplete["record_count"] < 5).all())

    def test_machine_downtime_rate_formula_and_order(self) -> None:
        table = self.chart_data["machine_downtime_rate"]
        self.assertEqual(table["machine_id"].tolist(), ["M1", "M2", "M3", "M5"])
        kpi_machine = self.dashboard_data["kpi_by_machine"]
        expected_rates = (100.0 - kpi_machine.loc[table["machine_id"], "availability_pct"]).to_numpy()
        np.testing.assert_allclose(table["downtime_rate_pct"].to_numpy(), expected_rates, rtol=1e-12)

    def test_weekly_planned_vs_actual_excludes_partial_weeks(self) -> None:
        table = self.chart_data["weekly_planned_vs_actual"]
        weekly = self.dashboard_data["weekly_summary"]
        complete_count = int(weekly["is_complete_week"].sum())
        self.assertEqual(len(table), complete_count)
        self.assertLess(len(table), len(weekly))  # first and last partial weeks excluded
        self.assertTrue(table["week_start"].is_monotonic_increasing)

    def test_machine_capacity_utilization_descending(self) -> None:
        table = self.chart_data["machine_capacity_utilization"]
        self.assertEqual(len(table), 4)
        self.assertTrue(table["capacity_utilization_pct"].is_monotonic_decreasing)

    def test_attainment_distribution_bins_and_totals(self) -> None:
        table = self.chart_data["attainment_distribution"]
        values = self.dashboard_data["analysis_df"]["attainment_pct"]
        expected_min = math.floor(values.min() / ATTAINMENT_BIN_WIDTH) * ATTAINMENT_BIN_WIDTH
        expected_max = math.ceil(values.max() / ATTAINMENT_BIN_WIDTH) * ATTAINMENT_BIN_WIDTH
        self.assertEqual(table["bin_start"].iloc[0], expected_min)
        self.assertEqual(table["bin_end"].iloc[-1], expected_max)
        self.assertTrue(((table["bin_end"] - table["bin_start"]) == ATTAINMENT_BIN_WIDTH).all())
        self.assertEqual(int(table["record_count"].sum()), len(values))

    def test_downtime_vs_attainment_rows_and_order(self) -> None:
        table = self.chart_data["downtime_vs_attainment"]
        self.assertEqual(len(table), 546)
        self.assertTrue(table["record_id"].is_monotonic_increasing)

    def test_build_chart_data_does_not_mutate_inputs(self) -> None:
        snapshots = {
            key: self.dashboard_data[key].copy(deep=True)
            for key in ("analysis_df", "daily_series", "kpi_by_machine", "weekly_summary")
        }
        _ = build_chart_data(self.dashboard_data)
        for key, before in snapshots.items():
            pd.testing.assert_frame_equal(self.dashboard_data[key], before)

    def test_build_chart_context(self) -> None:
        ctx = build_chart_context(self.dashboard_data)
        self.assertEqual(ctx["date_from"], self.dashboard_data["summary"]["date_from"])
        self.assertEqual(ctx["date_to"], self.dashboard_data["summary"]["date_to"])
        self.assertEqual(ctx["expected_record_count"], 5)


class TestDataAccessEdgeCasesAndErrors(unittest.TestCase):
    """Tests for missing days, missing files, missing columns and invalid inputs."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")
        self.factory = load_factory_json(str(_find_sample_factory()))

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_missing_day_produces_nan_not_zero_and_incomplete_flag(self) -> None:
        daily = pd.DataFrame(
            {
                "production_date": pd.to_datetime(["2026-10-01", "2026-10-02", "2026-10-04"]),
                "record_count": [5, 0, 3],
                "total_actual_units": [2500, 0, 1400],
                "actual_units_ma7": [2400.0, 2100.0, 2000.0],
                "is_missing_day": [False, True, False],
            }
        ).set_index("production_date")

        kpi_machine = pd.DataFrame(
            {
                "machine_id": ["M2", "M1"],
                "record_count": [10, 5],
                "total_actual_units": [5000, 3000],
                "total_downtime_hours": [4.0, 2.0],
                "availability_pct": [95.0, 95.0],
                "capacity_utilization_pct": [80.0, 85.0],
            }
        ).set_index("machine_id")

        weekly = pd.DataFrame(
            {
                "week_start": pd.to_datetime(["2026-09-28", "2026-10-05"]),
                "record_count": [10, 35],
                "total_planned_units": [5000, 18000],
                "total_actual_units": [4500, 17000],
                "attainment_pct": [90.0, 94.44],
                "is_complete_week": [False, True],
            }
        ).set_index("week_start")

        analysis = pd.DataFrame(
            {
                "record_id": [2, 1],
                "machine_id": ["M2", "M1"],
                "shift": ["morning", "morning"],
                "downtime_hours": [1.0, 0.0],
                "attainment_pct": [88.0, 96.0],
            }
        )

        tables = build_chart_data(
            {
                "analysis_df": analysis,
                "daily_series": daily,
                "kpi_by_machine": kpi_machine,
                "weekly_summary": weekly,
                "expected_record_count": 5,
            }
        )

        # 2026-10-02 (flagged missing) and 2026-10-03 (absent -> reindexed) must both be NaN.
        d = tables["daily_production_trend"]
        self.assertEqual(len(d), 4)
        self.assertEqual(d["is_missing_day"].tolist(), [False, True, True, False])
        self.assertEqual(d["is_incomplete_day"].tolist(), [False, False, False, True])
        self.assertTrue(pd.isna(d.loc[1, "total_actual_units"]))
        self.assertTrue(pd.isna(d.loc[1, "actual_units_ma7"]))
        self.assertTrue(pd.isna(d.loc[2, "total_actual_units"]))
        self.assertTrue(pd.isna(d.loc[2, "actual_units_ma7"]))
        self.assertEqual(d.loc[3, "total_actual_units"], 1400.0)

        # Complete weeks only
        self.assertEqual(len(tables["weekly_planned_vs_actual"]), 1)
        self.assertEqual(
            tables["weekly_planned_vs_actual"]["week_start"].iloc[0],
            pd.Timestamp("2026-10-05"),
        )

    def test_missing_file_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as empty_dir:
            with self.assertRaises(ValueError):
                load_dashboard_data(empty_dir, self.factory)

    def test_missing_column_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            paths = prepare_input_data(tmp_dir, self.factory)
            # Drop one required column from kpi_by_machine.csv
            machine_path = paths["kpi_by_machine.csv"]
            df = pd.read_csv(machine_path)
            df.drop(columns=["availability_pct"]).to_csv(machine_path, index=False)

            with self.assertRaises(ValueError):
                load_dashboard_data(tmp_dir, self.factory)

    def test_invalid_arguments_raise_expected_errors(self) -> None:
        with self.assertRaises(TypeError):
            prepare_input_data(123, self.factory)
        with self.assertRaises(ValueError):
            prepare_input_data("   ", self.factory)
        with self.assertRaises(TypeError):
            prepare_input_data("tmp", "not_a_dict")
        with self.assertRaises(TypeError):
            prepare_input_data("tmp", self.factory, force="yes")
        with self.assertRaises(TypeError):
            build_chart_data("not_a_dict")
        with self.assertRaises(ValueError):
            build_chart_data({})
        with self.assertRaises(TypeError):
            build_chart_context("not_a_dict")
        with self.assertRaises(ValueError):
            build_chart_context({"summary": {}, "expected_record_count": 5})


if __name__ == "__main__":
    unittest.main()
