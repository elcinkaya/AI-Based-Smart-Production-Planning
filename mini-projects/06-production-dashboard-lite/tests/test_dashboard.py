"""
test_dashboard.py - Unit tests for production_dashboard/dashboard.py (Kişi C).

Covers:
- build_summary_tiles: exact four MP5 KPI tiles, Turkish labels, Section 3.4
  number formatting (decimal point, no thousands separator, ASCII minus, '%'
  prefix), input immutability and TypeError / ValueError handling.
- build_dashboard_html: standalone offline HTML page, Plotly.js embedded once,
  size under 8 MB, no external http(s) script/link/font resources, 2-column
  grid with all six charts in dashboard order, deterministic div ids
  (chart-<chart_id>), byte-identical output on repeated calls (no random ids
  or timestamps), Turkish header / tiles / footnotes, input immutability and
  error handling.
- save_dashboard: UTF-8 file creation inside TemporaryDirectory, parent
  directory creation and error handling.

Note: Section 7.5 golden examples were not included in the delivered plan
document; assertions verify Section 3.1, 3.4 and 5 rules using both
lightweight synthetic figures and verified MP5 summary values.

Warnings (Pandas / Plotly) are treated as errors in every test.

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import copy
import os
import re
import tempfile
import unittest
import warnings

import plotly.graph_objects as go

from production_dashboard.chart_catalog import CHART_IDS
from production_dashboard.dashboard import (
    CHART_DIV_PREFIX,
    DASHBOARD_TITLE,
    SUMMARY_TILE_KEYS,
    SUMMARY_TILE_LABELS,
    build_dashboard_html,
    build_summary_tiles,
    chart_div_id,
    save_dashboard,
)


def _sample_summary() -> dict:
    """Return a representative MP5 summarize_kpi dictionary."""
    return {
        "record_count": 546,
        "date_from": "2026-10-01",
        "date_to": "2027-01-28",
        "total_planned_units": 293032,
        "total_actual_units": 270519,
        "production_gap": -22513,
        "attainment_pct": 92.31722132736357,
        "total_downtime_hours": 223.375,
        "availability_pct": 94.88610347985347,
        "plan_met": False,
        "status_message": "Planın gerisinde",
    }


def _sample_context() -> dict:
    """Return a representative dashboard context dictionary."""
    return {
        "date_from": "2026-10-01",
        "date_to": "2027-01-28",
        "expected_record_count": 5,
    }


def _dummy_figures() -> dict[str, go.Figure]:
    """Build six lightweight go.Figure objects for isolated unit testing."""
    figures: dict[str, go.Figure] = {}
    for index, chart_id in enumerate(CHART_IDS, start=1):
        fig = go.Figure(
            go.Bar(
                x=["A", "B"],
                y=[index * 10, index * 20],
                name=f"Seri {index}",
            )
        )
        fig.update_layout(title=f"Test Grafik {index}")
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


class TestBuildSummaryTiles(StrictWarningsTestCase):
    """Tests for build_summary_tiles()."""

    def test_four_tiles_exact_order_and_formatting(self) -> None:
        summary = _sample_summary()
        snapshot = copy.deepcopy(summary)

        tiles = build_summary_tiles(summary)

        self.assertEqual(len(tiles), 4)
        self.assertEqual([t["label"] for t in tiles], [SUMMARY_TILE_LABELS[k] for k in SUMMARY_TILE_KEYS])
        self.assertEqual(
            [t["value"] for t in tiles],
            ["293032 adet", "270519 adet", "-22513 adet", "%92.32"],
        )
        # Input dictionary must not be mutated
        self.assertEqual(summary, snapshot)

    def test_positive_and_zero_gap_formatting(self) -> None:
        summary = _sample_summary()
        summary["production_gap"] = 1250
        summary["attainment_pct"] = 100.0
        tiles = build_summary_tiles(summary)
        self.assertEqual(tiles[2]["value"], "1250 adet")
        self.assertEqual(tiles[3]["value"], "%100.00")

        summary["production_gap"] = -0.0
        tiles_zero = build_summary_tiles(summary)
        self.assertEqual(tiles_zero[2]["value"], "0 adet")

    def test_invalid_summary_raises(self) -> None:
        with self.assertRaises(TypeError):
            build_summary_tiles("not-a-dict")  # type: ignore[arg-type]

        incomplete = _sample_summary()
        del incomplete["production_gap"]
        with self.assertRaises(ValueError):
            build_summary_tiles(incomplete)

        bad_type = _sample_summary()
        bad_type["attainment_pct"] = "92.32"
        with self.assertRaises(TypeError):
            build_summary_tiles(bad_type)

        bad_nan = _sample_summary()
        bad_nan["total_actual_units"] = float("nan")
        with self.assertRaises(ValueError):
            build_summary_tiles(bad_nan)


class TestBuildDashboardHtml(StrictWarningsTestCase):
    """Tests for build_dashboard_html() and chart_div_id()."""

    def test_chart_div_id_deterministic_and_validated(self) -> None:
        for chart_id in CHART_IDS:
            self.assertEqual(chart_div_id(chart_id), f"{CHART_DIV_PREFIX}{chart_id}")
        with self.assertRaises(TypeError):
            chart_div_id(123)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            chart_div_id("unknown_chart")

    def test_html_structure_offline_single_plotlyjs_and_deterministic(self) -> None:
        figures = _dummy_figures()
        summary = _sample_summary()
        context = _sample_context()
        summary_before = copy.deepcopy(summary)
        figs_before = {cid: fig.to_plotly_json() for cid, fig in figures.items()}

        html = build_dashboard_html(figures, summary, context)
        html_second = build_dashboard_html(figures, summary, context)

        # Deterministic: identical input -> byte-identical output
        self.assertEqual(html, html_second)

        # Basic Turkish structure
        self.assertIn('<html lang="tr">', html)
        self.assertIn(DASHBOARD_TITLE, html)
        self.assertIn("2026-10-01", html)
        self.assertIn("2027-01-28", html)
        self.assertIn("546 temiz kayıt", html)
        self.assertIn("tohum 42", html)

        # All 4 KPI tiles present
        for tile in build_summary_tiles(summary):
            self.assertIn(tile["label"], html)
            self.assertIn(tile["value"], html)

        # 2-column grid CSS
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", html)

        # All 6 chart div ids present, unique, and in dashboard order
        found_ids = re.findall(r'id="(chart-[a-z0-9_]+)"', html)
        expected_ids = [f"chart-{cid}" for cid in CHART_IDS]
        # Exclude the grid container id "chart-grid"
        chart_ids_in_html = [div_id for div_id in found_ids if div_id != "chart-grid"]
        self.assertEqual(chart_ids_in_html, expected_ids)

        # Plotly.js embedded ONCE
        self.assertEqual(html.count("window.PlotlyConfig"), 1)
        self.assertEqual(html.count("plotly.js v"), 1)

        # Offline check: no external script/link/font imports
        self.assertEqual(re.findall(r"<script[^>]+src\s*=", html, flags=re.IGNORECASE), [])
        self.assertEqual(re.findall(r"<link[^>]+href\s*=", html, flags=re.IGNORECASE), [])
        self.assertEqual(re.findall(r"@import\s+url\(", html, flags=re.IGNORECASE), [])

        # Size under 8 MB upper limit
        size_bytes = len(html.encode("utf-8"))
        self.assertLess(size_bytes, 8 * 1024 * 1024)
        self.assertGreater(size_bytes, 1_000_000)  # Plotly.js is genuinely embedded

        # Inputs not mutated
        self.assertEqual(summary, summary_before)
        for cid, fig in figures.items():
            self.assertEqual(fig.to_plotly_json(), figs_before[cid])

    def test_build_dashboard_html_validation_errors(self) -> None:
        figures = _dummy_figures()
        summary = _sample_summary()
        context = _sample_context()

        with self.assertRaises(TypeError):
            build_dashboard_html([], summary, context)  # type: ignore[arg-type]

        missing_one = dict(figures)
        del missing_one[CHART_IDS[-1]]
        with self.assertRaises(ValueError):
            build_dashboard_html(missing_one, summary, context)

        extra_unknown = dict(figures)
        extra_unknown["unknown_chart"] = go.Figure()
        with self.assertRaises(ValueError):
            build_dashboard_html(extra_unknown, summary, context)

        wrong_value = dict(figures)
        wrong_value[CHART_IDS[0]] = "not-a-figure"  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            build_dashboard_html(wrong_value, summary, context)

        bad_context = {"date_from": "2026-10-01"}
        with self.assertRaises(ValueError):
            build_dashboard_html(figures, summary, bad_context)

        with self.assertRaises(TypeError):
            build_dashboard_html(figures, summary, "bad-context")  # type: ignore[arg-type]


class TestSaveDashboard(StrictWarningsTestCase):
    """Tests for save_dashboard()."""

    def test_save_dashboard_writes_utf8_and_creates_parents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "nested", "output", "dashboard.html")
            content = "<!DOCTYPE html><html lang='tr'><body>Üretim Özeti</body></html>\n"
            save_dashboard(target, content)
            self.assertTrue(os.path.isfile(target))
            with open(target, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), content)

    def test_save_dashboard_validation_errors(self) -> None:
        with self.assertRaises(TypeError):
            save_dashboard(123, "<html></html>")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            save_dashboard("out.html", 123)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            save_dashboard("   ", "<html></html>")
        with self.assertRaises(ValueError):
            save_dashboard("out.html", "   ")


if __name__ == "__main__":
    unittest.main()
