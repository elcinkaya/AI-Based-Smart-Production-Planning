"""
test_export.py - Unit tests for production_dashboard/export.py (Kişi C).

Covers:
- export_figures_html: six standalone HTML files with include_plotlyjs='directory',
  shared plotly.min.js in the same directory, no external CDN script tags,
  deterministic div ids (chart-<chart_id>), dashboard order.
- export_figures_json: six JSON files loadable with plotly.io.from_json into
  valid go.Figure instances matching source traces.
- save_lint_report: CSV format (chart_id,issue), header-only when clean,
  one row per issue when violations exist.
- run_dashboard_pipeline: full end-to-end execution inside TemporaryDirectory,
  lint failure raises ValueError BEFORE any output file is written, missing
  factory file raises ValueError, wrong argument types raise TypeError.

All file tests run strictly inside tempfile.TemporaryDirectory() and never
touch the real data/ or output/ folders.

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import plotly.graph_objects as go
import plotly.io as pio

from production_dashboard.chart_catalog import CHART_IDS
from production_dashboard.export import (
    CHARTS_HTML_DIRNAME,
    CHARTS_JSON_DIRNAME,
    DASHBOARD_FILENAME,
    FACTORY_FILENAME,
    LINT_REPORT_COLUMNS,
    LINT_REPORT_FILENAME,
    PLOTLY_JS_FILENAME,
    export_figures_html,
    export_figures_json,
    lint_all_figures,
    run_dashboard_pipeline,
    save_lint_report,
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
SAMPLE_FACTORY_PATH = PROJECT_DIR / "data" / FACTORY_FILENAME


def _dummy_figures() -> dict[str, go.Figure]:
    """Build six lightweight go.Figure objects for isolated export tests."""
    figures: dict[str, go.Figure] = {}
    for idx, chart_id in enumerate(CHART_IDS, start=1):
        fig = go.Figure(
            go.Bar(
                x=["M1", "M2"],
                y=[idx * 5, idx * 10],
                name=f"Örnek {idx}",
            )
        )
        fig.update_layout(title=f"Örnek Grafik {idx}")
        figures[chart_id] = fig
    return figures


class StrictWarningsTestCase(unittest.TestCase):
    """Base TestCase that turns Pandas and Plotly warnings into errors."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)


class TestExportFiguresHtml(StrictWarningsTestCase):
    """Tests for export_figures_html()."""

    def test_exports_six_html_files_and_local_plotly_js(self) -> None:
        figures = _dummy_figures()
        with tempfile.TemporaryDirectory() as tmp:
            charts_dir = os.path.join(tmp, "charts")
            paths = export_figures_html(figures, charts_dir)

            self.assertEqual(len(paths), 6)
            self.assertEqual(
                [os.path.basename(p) for p in paths],
                [f"{cid}.html" for cid in CHART_IDS],
            )
            plotly_js = os.path.join(charts_dir, PLOTLY_JS_FILENAME)
            self.assertTrue(os.path.isfile(plotly_js))
            self.assertGreater(os.path.getsize(plotly_js), 1_000_000)

            for cid, path in zip(CHART_IDS, paths):
                self.assertTrue(os.path.isfile(path))
                with open(path, encoding="utf-8") as handle:
                    content = handle.read()
                self.assertIn(f'id="chart-{cid}"', content)
                self.assertIn('src="plotly.min.js"', content)
                self.assertEqual(
                    re.findall(r'<script[^>]+src\s*=\s*["\']https?://', content, flags=re.IGNORECASE),
                    [],
                )

    def test_export_html_validation_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                export_figures_html("bad", tmp)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                export_figures_html({}, tmp)
            with self.assertRaises(ValueError):
                export_figures_html(_dummy_figures(), "   ")
            with self.assertRaises(TypeError):
                export_figures_html(_dummy_figures(), 123)  # type: ignore[arg-type]


class TestExportFiguresJson(StrictWarningsTestCase):
    """Tests for export_figures_json()."""

    def test_exports_six_valid_plotly_json_files(self) -> None:
        figures = _dummy_figures()
        with tempfile.TemporaryDirectory() as tmp:
            json_dir = os.path.join(tmp, "charts_json")
            paths = export_figures_json(figures, json_dir)

            self.assertEqual(len(paths), 6)
            self.assertEqual(
                [os.path.basename(p) for p in paths],
                [f"{cid}.json" for cid in CHART_IDS],
            )

            for cid, path in zip(CHART_IDS, paths):
                self.assertTrue(os.path.isfile(path))
                with open(path, encoding="utf-8") as handle:
                    raw = handle.read()
                parsed = json.loads(raw)
                self.assertIn("data", parsed)
                self.assertIn("layout", parsed)

                restored = pio.from_json(raw)
                self.assertIsInstance(restored, go.Figure)
                self.assertEqual(len(restored.data), len(figures[cid].data))
                self.assertEqual(list(restored.data[0].x), list(figures[cid].data[0].x))
                self.assertEqual(list(restored.data[0].y), list(figures[cid].data[0].y))

    def test_export_json_validation_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                export_figures_json({"unknown": go.Figure()}, tmp)
            with self.assertRaises(TypeError):
                export_figures_json({CHART_IDS[0]: "not-a-fig"}, tmp)  # type: ignore[dict-item]


class TestSaveLintReport(StrictWarningsTestCase):
    """Tests for save_lint_report() and lint_all_figures()."""

    def test_clean_lint_report_contains_header_only(self) -> None:
        clean = {cid: [] for cid in CHART_IDS}
        with tempfile.TemporaryDirectory() as tmp:
            report_path = os.path.join(tmp, "lint_report.csv")
            save_lint_report(report_path, clean)
            with open(report_path, encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(rows, [LINT_REPORT_COLUMNS])

    def test_lint_report_writes_one_row_per_issue(self) -> None:
        issues = {
            CHART_IDS[0]: ["missing_title", "gaps_connected"],
            CHART_IDS[1]: [],
            CHART_IDS[2]: ["bar_axis_not_zero_based"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            report_path = os.path.join(tmp, "sub", "lint_report.csv")
            save_lint_report(report_path, issues)
            with open(report_path, encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(
                rows,
                [
                    LINT_REPORT_COLUMNS,
                    [CHART_IDS[0], "missing_title"],
                    [CHART_IDS[0], "gaps_connected"],
                    [CHART_IDS[2], "bar_axis_not_zero_based"],
                ],
            )

    def test_save_lint_report_validation_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "lint.csv")
            with self.assertRaises(TypeError):
                save_lint_report(path, [])  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                save_lint_report(path, {"unknown_id": []})
            with self.assertRaises(TypeError):
                save_lint_report(path, {CHART_IDS[0]: "missing_title"})  # type: ignore[dict-item]

    def test_lint_all_figures_detects_issues(self) -> None:
        results = lint_all_figures(_dummy_figures())
        self.assertEqual(list(results.keys()), CHART_IDS)
        # Dummy figures have no standard layout / description / hovertemplate
        for cid in CHART_IDS:
            self.assertTrue(len(results[cid]) > 0)


class TestRunDashboardPipeline(StrictWarningsTestCase):
    """Tests for run_dashboard_pipeline()."""

    def test_pipeline_writes_all_outputs_when_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = os.path.join(tmp, "data")
            out_dir = os.path.join(tmp, "output")
            os.makedirs(data_dir)
            shutil.copy2(SAMPLE_FACTORY_PATH, os.path.join(data_dir, FACTORY_FILENAME))

            result = run_dashboard_pipeline(data_dir, out_dir)

            self.assertEqual(result["chart_ids"], CHART_IDS)
            self.assertEqual(result["lint"], {cid: [] for cid in CHART_IDS})
            # 1 dashboard + 6 html + 6 json + 1 lint_report = 14 paths
            self.assertEqual(len(result["paths"]), 14)
            for path in result["paths"]:
                self.assertTrue(os.path.isfile(path), f"Beklenen dosya yok: {path}")

            self.assertTrue(os.path.isfile(os.path.join(out_dir, DASHBOARD_FILENAME)))
            self.assertTrue(
                os.path.isfile(os.path.join(out_dir, CHARTS_HTML_DIRNAME, PLOTLY_JS_FILENAME))
            )
            self.assertEqual(
                len([f for f in os.listdir(os.path.join(out_dir, CHARTS_JSON_DIRNAME)) if f.endswith(".json")]),
                6,
            )
            with open(os.path.join(out_dir, LINT_REPORT_FILENAME), encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(rows, [LINT_REPORT_COLUMNS])

    def test_pipeline_raises_on_lint_failure_and_writes_no_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = os.path.join(tmp, "data")
            out_dir = os.path.join(tmp, "output")
            os.makedirs(data_dir)
            shutil.copy2(SAMPLE_FACTORY_PATH, os.path.join(data_dir, FACTORY_FILENAME))

            # Patch build_all_figures inside export.py to return non-compliant figures
            with mock.patch(
                "production_dashboard.export.build_all_figures",
                return_value=_dummy_figures(),
            ):
                with self.assertRaises(ValueError) as ctx:
                    run_dashboard_pipeline(data_dir, out_dir)

            self.assertIn("lint", str(ctx.exception).lower())
            # Critical requirement: NO output file or directory should be written on lint failure
            self.assertFalse(os.path.exists(out_dir))

    def test_pipeline_missing_factory_and_bad_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_data = os.path.join(tmp, "empty_data")
            out_dir = os.path.join(tmp, "out")
            os.makedirs(empty_data)
            with self.assertRaises(ValueError):
                run_dashboard_pipeline(empty_data, out_dir)
            with self.assertRaises(TypeError):
                run_dashboard_pipeline(empty_data, out_dir, force="yes")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
