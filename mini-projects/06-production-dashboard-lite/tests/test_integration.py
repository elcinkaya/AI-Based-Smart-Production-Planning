"""
test_integration.py - End-to-end integration tests for Mini Project 6 (Kişi C).

Verifies full compatibility across MP1 (get_number), MP2 (factory_model),
MP3 (production_records), MP4 (capacity_simulation), MP5 (production_analysis)
and MP6 (Kişi A + Kişi B + Kişi C):
- MP5 pipeline produces 546 clean records, 4 machines (M1, M2, M3, M5),
  120 daily rows, date range 2026-10-01 - 2027-01-28, expected_record_count = 5.
- Four KPI summary tiles match MP5 summarize_kpi() verbatim (no recomputation).
- Chart data tables and Plotly figure traces match MP5 KPI tables
  (daily_series, kpi_by_machine, weekly_summary, analysis_df).
- All six figures pass lint_figure() with [].
- Dashboard HTML is offline, embeds Plotly.js once, is deterministic across
  runs, and contains all six chart-<chart_id> divs in dashboard order.
- Exported JSON files round-trip cleanly with plotly.io.from_json().
- Public package exports in production_dashboard/__init__.py are complete.
- Console menu in main.py executes all 7 options cleanly using MP1 get_number.

Note: Section 7 golden reference tables were not included in the delivered
plan document; integration assertions verify exact agreement with the live
MP5 outputs and Section 3-5 contracts.

All tests run strictly inside tempfile.TemporaryDirectory().

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np
import plotly.io as pio

import main as app_main
import production_dashboard
from factory_model.serialization import load_factory_json
from production_analysis.kpi import summarize_kpi
from production_dashboard import (
    CHART_IDS,
    REQUIRED_CHART_IDS,
    build_all_figures,
    build_chart_context,
    build_chart_data,
    build_dashboard_html,
    build_summary_tiles,
    export_figures_html,
    export_figures_json,
    lint_figure,
    load_dashboard_data,
    prepare_input_data,
    run_dashboard_pipeline,
)
from production_dashboard.chart_catalog import get_chart_spec
from production_dashboard.export import (
    CHARTS_HTML_DIRNAME,
    CHARTS_JSON_DIRNAME,
    DASHBOARD_FILENAME,
    FACTORY_FILENAME,
    LINT_REPORT_FILENAME,
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
SAMPLE_FACTORY_PATH = PROJECT_DIR / "data" / FACTORY_FILENAME


class StrictWarningsTestCase(unittest.TestCase):
    """Base TestCase that turns Pandas and Plotly warnings into errors."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)


class TestMP5ToMP6Integration(StrictWarningsTestCase):
    """End-to-end integration tests with the live MP5 dataset (546 clean records)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.data_dir = os.path.join(cls._tmp.name, "data")
        cls.out_dir = os.path.join(cls._tmp.name, "output")
        os.makedirs(cls.data_dir)
        shutil.copy2(SAMPLE_FACTORY_PATH, os.path.join(cls.data_dir, FACTORY_FILENAME))
        cls.factory = load_factory_json(os.path.join(cls.data_dir, FACTORY_FILENAME))
        cls.result = run_dashboard_pipeline(cls.data_dir, cls.out_dir)
        cls.data = load_dashboard_data(cls.data_dir, cls.factory)
        cls.chart_data = build_chart_data(cls.data)
        cls.context = build_chart_context(cls.data)
        cls.figures = build_all_figures(cls.chart_data, cls.context)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_mp5_dataset_contract(self) -> None:
        self.assertEqual(len(self.data["analysis_df"]), 546)
        self.assertEqual(len(self.data["daily_series"]), 120)
        self.assertEqual(sorted(self.data["kpi_by_machine"].index.tolist()), ["M1", "M2", "M3", "M5"])
        self.assertEqual(self.data["expected_record_count"], 5)
        self.assertEqual(self.data["summary"]["record_count"], 546)
        self.assertEqual(self.data["summary"]["date_from"], "2026-10-01")
        self.assertEqual(self.data["summary"]["date_to"], "2027-01-28")

    def test_summary_tiles_match_mp5_summarize_kpi(self) -> None:
        mp5_summary = summarize_kpi(self.data["analysis_df"])
        self.assertEqual(self.data["summary"], mp5_summary)

        tiles = build_summary_tiles(mp5_summary)
        self.assertEqual(len(tiles), 4)
        self.assertEqual(tiles[0]["value"], f"{mp5_summary['total_planned_units']:.0f} adet")
        self.assertEqual(tiles[1]["value"], f"{mp5_summary['total_actual_units']:.0f} adet")
        self.assertEqual(tiles[2]["value"], f"{mp5_summary['production_gap']:.0f} adet")
        self.assertEqual(tiles[3]["value"], f"%{mp5_summary['attainment_pct']:.2f}")

        with open(os.path.join(self.out_dir, DASHBOARD_FILENAME), encoding="utf-8") as handle:
            html = handle.read()
        for tile in tiles:
            self.assertIn(tile["value"], html)

    def test_chart_figures_match_mp5_kpi_tables(self) -> None:
        # 1. Daily production trend vs daily_series
        daily_fig = self.figures["daily_production_trend"]
        daily_df = self.chart_data["daily_production_trend"]
        self.assertEqual(len(daily_fig.data[0].y), len(daily_df))
        np.testing.assert_allclose(
            np.asarray(daily_fig.data[0].y, dtype=float),
            daily_df["total_actual_units"].to_numpy(dtype=float),
            equal_nan=True,
        )

        # 2. Machine downtime rate = 100 - availability_pct (alphabetical)
        dt_fig = self.figures["machine_downtime_rate"]
        kpi_m = self.data["kpi_by_machine"].sort_index()
        expected_dt = 100.0 - kpi_m["availability_pct"].to_numpy(dtype=float)
        self.assertEqual(list(dt_fig.data[0].x), kpi_m.index.tolist())
        np.testing.assert_allclose(np.asarray(dt_fig.data[0].y, dtype=float), expected_dt)

        # 3. Weekly planned vs actual (complete weeks only)
        wk_fig = self.figures["weekly_planned_vs_actual"]
        complete_weeks = self.data["weekly_summary"].loc[
            self.data["weekly_summary"]["is_complete_week"].astype(bool)
        ]
        np.testing.assert_allclose(
            np.asarray(wk_fig.data[0].y, dtype=float),
            complete_weeks["total_planned_units"].to_numpy(dtype=float),
        )
        np.testing.assert_allclose(
            np.asarray(wk_fig.data[1].y, dtype=float),
            complete_weeks["total_actual_units"].to_numpy(dtype=float),
        )

        # 4. Machine capacity utilization (descending)
        util_fig = self.figures["machine_capacity_utilization"]
        sorted_m = self.data["kpi_by_machine"].sort_values("capacity_utilization_pct", ascending=False)
        self.assertEqual(list(util_fig.data[0].x), sorted_m.index.tolist())
        np.testing.assert_allclose(
            np.asarray(util_fig.data[0].y, dtype=float),
            sorted_m["capacity_utilization_pct"].to_numpy(dtype=float),
        )

        # 5. Attainment distribution counts sum to 546
        dist_fig = self.figures["attainment_distribution"]
        self.assertEqual(int(np.sum(dist_fig.data[0].y)), 546)

        # 6. Downtime vs attainment total scatter points == 546
        scat_fig = self.figures["downtime_vs_attainment"]
        self.assertEqual(sum(len(trace.x) for trace in scat_fig.data), 546)

    def test_all_six_figures_pass_lint(self) -> None:
        self.assertEqual(self.result["lint"], {cid: [] for cid in CHART_IDS})
        for cid in CHART_IDS:
            self.assertEqual(lint_figure(self.figures[cid], get_chart_spec(cid)), [])

    def test_dashboard_html_offline_deterministic_and_single_plotlyjs(self) -> None:
        dashboard_path = os.path.join(self.out_dir, DASHBOARD_FILENAME)
        with open(dashboard_path, encoding="utf-8") as handle:
            html_one = handle.read()

        out_dir_2 = os.path.join(self._tmp.name, "output_run_2")
        run_dashboard_pipeline(self.data_dir, out_dir_2)
        with open(os.path.join(out_dir_2, DASHBOARD_FILENAME), encoding="utf-8") as handle:
            html_two = handle.read()

        self.assertEqual(html_one, html_two)
        self.assertEqual(html_one.count("window.PlotlyConfig"), 1)
        self.assertLess(len(html_one.encode("utf-8")), 8 * 1024 * 1024)
        self.assertEqual(re.findall(r"<script[^>]+src\s*=", html_one, flags=re.IGNORECASE), [])
        self.assertEqual(re.findall(r"<link[^>]+href\s*=", html_one, flags=re.IGNORECASE), [])

        found_ids = [
            div_id
            for div_id in re.findall(r'id="(chart-[a-z0-9_]+)"', html_one)
            if div_id != "chart-grid"
        ]
        self.assertEqual(found_ids, [f"chart-{cid}" for cid in CHART_IDS])

    def test_exported_json_figures_roundtrip(self) -> None:
        json_dir = os.path.join(self.out_dir, CHARTS_JSON_DIRNAME)
        for cid in CHART_IDS:
            json_path = os.path.join(json_dir, f"{cid}.json")
            self.assertTrue(os.path.isfile(json_path))
            with open(json_path, encoding="utf-8") as handle:
                restored = pio.from_json(handle.read())
            self.assertEqual(len(restored.data), len(self.figures[cid].data))
            self.assertEqual(lint_figure(restored, get_chart_spec(cid)), [])

    def test_package_public_exports(self) -> None:
        for name in (
            "CHART_IDS",
            "REQUIRED_CHART_IDS",
            "prepare_input_data",
            "load_dashboard_data",
            "build_chart_data",
            "build_insight",
            "lint_figure",
            "build_all_figures",
            "build_summary_tiles",
            "build_dashboard_html",
            "save_dashboard",
            "export_figures_html",
            "export_figures_json",
            "save_lint_report",
            "run_dashboard_pipeline",
        ):
            self.assertTrue(hasattr(production_dashboard, name), f"Eksik export: {name}")
        self.assertEqual(len(REQUIRED_CHART_IDS), 4)
        self.assertEqual(len(CHART_IDS), 6)


class TestConsoleMenuIntegration(StrictWarningsTestCase):
    """Tests all 7 options of main.py using mocked user input (MP1 get_number)."""

    def test_all_seven_menu_options_and_invalid_input_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = os.path.join(tmp, "data")
            out_dir = os.path.join(tmp, "output")
            os.makedirs(data_dir)
            shutil.copy2(SAMPLE_FACTORY_PATH, os.path.join(data_dir, FACTORY_FILENAME))

            # Sequence exercises:
            # - invalid menu input ("abc", "9", "2.5") -> re-prompted by MP1 get_number / ask_integer
            # - 1: prepare input data (missing -> runs MP5 pipeline)
            # - 1 + 2: prepare input data again (files exist -> chooses 2 = Hayır)
            # - 2: build figures & lint
            # - 3: build dashboard.html
            # - 4: export HTML/JSON + lint_report.csv
            # - 6: show chart catalogue
            # - 5: run full pipeline (1 -> 4)
            # - 7: exit
            inputs = iter(["abc", "9", "2.5", "1", "1", "2", "2", "3", "4", "6", "5", "7"])
            buffer = io.StringIO()
            with mock.patch("builtins.input", side_effect=lambda _prompt="": next(inputs)):
                with redirect_stdout(buffer):
                    app_main.main(data_dir=data_dir, out_dir=out_dir)

            output = buffer.getvalue()
            self.assertIn("Girdi verisi hazır", output)
            self.assertIn("6 grafik oluşturuldu", output)
            self.assertIn("Dashboard sayfası kaydedildi", output)
            self.assertIn("6 HTML, 6 JSON dosyası", output)
            self.assertIn("Grafik kataloğu", output)
            self.assertIn("Tüm hat tamamlandı", output)
            self.assertIn("Programdan çıkılıyor", output)
            for cid in CHART_IDS:
                self.assertIn(cid, output)

            self.assertTrue(os.path.isfile(os.path.join(out_dir, DASHBOARD_FILENAME)))
            self.assertTrue(os.path.isfile(os.path.join(out_dir, LINT_REPORT_FILENAME)))
            self.assertEqual(
                len([f for f in os.listdir(os.path.join(out_dir, CHARTS_HTML_DIRNAME)) if f.endswith(".html")]),
                6,
            )
            self.assertEqual(
                len([f for f in os.listdir(os.path.join(out_dir, CHARTS_JSON_DIRNAME)) if f.endswith(".json")]),
                6,
            )


if __name__ == "__main__":
    unittest.main()
