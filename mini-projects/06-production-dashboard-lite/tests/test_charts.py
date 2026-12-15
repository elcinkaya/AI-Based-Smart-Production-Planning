"""
test_charts.py - Unit tests for charts.py (Kişi B figure builders).

Covers:
- All six builders return ``go.Figure``; build_all_figures returns the six
  chart ids in dashboard order and dispatches every chart_id to the right
  builder (trace types / counts per chart).
- Figure data equals the source chart tables (fig.data[i].x / .y), both for
  small hand-written tables and for the real MP5 pipeline output (546 clean
  records, run inside a TemporaryDirectory).
- Chart-specific rules of Sections 3.2 - 3.4 and 5: connectgaps=False and
  NaN gaps on missing days, incomplete-day marker trace, grouped bars,
  descending utilization with a dashed %100 reference line and a [0, 100]
  axis, histogram bars from the prepared bins with bargap=0, per-machine
  scatter traces with palette colours and opacity 0.5.
- Machine colour consistency across charts 2, 4 and 6 (MACHINE_COLORS).
- Turkish titles, axis titles, legend names and hover texts; no thousands
  grouping in hover templates.
- Zero-based value axes, single y axis (no yaxis2), no pie / 3D / animation.
- ``lint_figure`` returns [] for every figure.
- Input tables are not modified; builders do not call show() or write files.
- Turkish TypeError / ValueError messages for wrong / missing / empty data.

Note: the Section 7 golden tables were not included in the delivered plan
document.  Expected values are therefore taken from the input tables
themselves (figure == table) and from the verified MP5 outputs (546 records,
machines M1/M2/M3/M5); no golden number is invented.

Warnings (Pandas / Plotly) are turned into errors inside every test.

Author: Kişi B
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import plotly.graph_objects as go

# Resolve MP2-MP5 packages from the project folder first; fall back to MP5
# until Kişi C copies the upstream packages into 06-production-dashboard-lite.
PROJECT_DIR = Path(__file__).resolve().parent.parent
MP5_DIR = PROJECT_DIR.parent / "05-production-data-analysis"
if not (PROJECT_DIR / "production_analysis").is_dir() and MP5_DIR.is_dir():
    if str(MP5_DIR) not in sys.path:
        sys.path.insert(0, str(MP5_DIR))

from production_dashboard.chart_catalog import CHART_IDS, get_chart_spec
from production_dashboard.charts import (
    ACTUAL_NAME,
    CAPACITY_LIMIT_LABEL,
    DAILY_ACTUAL_NAME,
    FIGURE_BUILDERS,
    INCOMPLETE_DAY_NAME,
    MOVING_AVERAGE_NAME,
    PLANNED_NAME,
    build_all_figures,
    build_attainment_distribution_figure,
    build_daily_production_figure,
    build_downtime_vs_attainment_figure,
    build_figure,
    build_machine_downtime_figure,
    build_machine_utilization_figure,
    build_weekly_planned_vs_actual_figure,
)
from production_dashboard.lint import lint_figure
from production_dashboard.standards import (
    FONT_FAMILY,
    INCOMPLETE_DAY_COLOR,
    INCOMPLETE_DAY_SYMBOL,
    MACHINE_COLORS,
    REFERENCE_LINE_DASH,
    SCATTER_OPACITY,
    SERIES_COLORS,
)

#: Expected trace types per chart (Section 3.2 / Section 5), sample data.
EXPECTED_TRACES = {
    "daily_production_trend": ["scatter", "scatter", "scatter"],
    "machine_downtime_rate": ["bar"],
    "weekly_planned_vs_actual": ["bar", "bar"],
    "machine_capacity_utilization": ["bar"],
    "attainment_distribution": ["bar"],
    "downtime_vs_attainment": ["scatter", "scatter", "scatter", "scatter"],
}

#: Turkish characters that must survive in titles / hover texts.
TURKISH_CHARS = set("çğıöşüÇĞİÖŞÜ")


# ---------------------------------------------------------------------------
# Sample tables (Section 3.3 columns; values copied from the verified MP5
# pipeline output of the sample factory, first rows / machine rows)
# ---------------------------------------------------------------------------

def sample_context() -> dict:
    return {"date_from": "2026-10-01", "date_to": "2026-10-07", "expected_record_count": 5}


def sample_daily() -> pd.DataFrame:
    """Seven days; 2026-10-04 has no record (NaN), 2026-10-06 is incomplete."""
    return pd.DataFrame(
        {
            "production_date": pd.date_range("2026-10-01", periods=7, freq="D"),
            "total_actual_units": [2420.0, 2641.0, 2488.0, np.nan, 2472.0, 1857.0, 2350.0],
            "actual_units_ma7": [np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, 2371.333333],
            "record_count": [5, 5, 5, 0, 5, 4, 5],
            "is_missing_day": [False, False, False, True, False, False, False],
            "is_incomplete_day": [False, False, False, False, False, True, False],
        }
    )


def sample_downtime() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "machine_id": pd.array(["M1", "M2", "M3", "M5"], dtype="string"),
            "downtime_rate_pct": [4.818925, 3.600852, 7.253440, 6.306818],
            "total_downtime_hours": [41.25, 63.375, 63.25, 55.5],
            "record_count": [107, 220, 109, 110],
        }
    )


def sample_weekly() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "week_start": pd.to_datetime(["2026-10-05", "2026-10-12", "2026-10-19"]),
            "total_planned_units": [15241, 19119, 16078],
            "total_actual_units": [14022, 17419, 14358],
            "attainment_pct": [92.001837, 91.108322, 89.302152],
            "record_count": [29, 35, 30],
        }
    )


def sample_utilization() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "machine_id": pd.array(["M2", "M1", "M5", "M3"], dtype="string"),
            "capacity_utilization_pct": [82.788037, 80.678486, 79.132339, 77.318152],
            "total_actual_units": [104909, 70442, 66851, 28317],
        }
    )


def sample_distribution() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "bin_start": [55.0, 60.0, 65.0, 70.0],
            "bin_end": [60.0, 65.0, 70.0, 75.0],
            "bin_label": pd.array(["55–60", "60–65", "65–70", "70–75"], dtype="string"),
            "record_count": [5, 8, 16, 19],
        }
    )


def sample_scatter() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "record_id": [1, 2, 3, 4, 5, 6, 7],
            "machine_id": pd.array(["M1", "M2", "M2", "M3", "M5", "M1", "M5"], dtype="string"),
            "shift": pd.array(
                ["morning", "morning", "afternoon", "morning", "morning", "morning", "night"],
                dtype="string",
            ),
            "downtime_hours": [0.0, 1.5, 1.5, 0.0, 0.0, 0.0, 2.25],
            "attainment_pct": [97.407913, 76.620825, 76.574803, 96.815287, 96.290572, 94.553707, 70.1],
        }
    )


def sample_tables() -> dict:
    return {
        "daily_production_trend": sample_daily(),
        "machine_downtime_rate": sample_downtime(),
        "weekly_planned_vs_actual": sample_weekly(),
        "machine_capacity_utilization": sample_utilization(),
        "attainment_distribution": sample_distribution(),
        "downtime_vs_attainment": sample_scatter(),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def as_dates(values) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(np.asarray(values)))


def as_floats(values) -> np.ndarray:
    return np.asarray(values, dtype="float64")


def as_texts(values) -> list:
    return [str(value) for value in np.asarray(values, dtype=object)]


class WarningsAsErrors(unittest.TestCase):
    """Base class: Pandas / Plotly warnings are test errors (Section 3.7)."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# Tests with the sample tables
# ---------------------------------------------------------------------------

class TestAllFiguresSample(WarningsAsErrors):
    """build_all_figures / build_figure with the hand-written tables."""

    def setUp(self) -> None:
        super().setUp()
        self.tables = sample_tables()
        self.context = sample_context()
        self.figures = build_all_figures(self.tables, self.context)

    def test_returns_six_figures_in_dashboard_order(self) -> None:
        self.assertEqual(list(self.figures), CHART_IDS)
        for chart_id, fig in self.figures.items():
            self.assertIsInstance(fig, go.Figure, chart_id)

    def test_each_chart_id_gets_the_right_figure(self) -> None:
        for chart_id, fig in self.figures.items():
            self.assertEqual([trace.type for trace in fig.data], EXPECTED_TRACES[chart_id], chart_id)
            spec = get_chart_spec(chart_id)
            self.assertEqual(fig.layout.title.text, spec.render_title(**self.context))
            self.assertEqual(fig.layout.xaxis.title.text, spec.x_title)
            self.assertEqual(fig.layout.yaxis.title.text, spec.y_title)
            self.assertIn(spec.source, fig.layout.annotations[-1].text)

    def test_build_figure_dispatch_matches_direct_builders(self) -> None:
        for chart_id in CHART_IDS:
            direct = FIGURE_BUILDERS[chart_id](self.tables[chart_id], self.context)
            self.assertEqual(
                build_figure(chart_id, self.tables[chart_id], self.context).to_json(),
                direct.to_json(),
            )

    def test_lint_is_clean_for_every_figure(self) -> None:
        for chart_id, fig in self.figures.items():
            self.assertEqual(lint_figure(fig, get_chart_spec(chart_id)), [], chart_id)

    def test_single_y_axis_no_pie_3d_or_animation(self) -> None:
        forbidden = {"pie", "scatter3d", "surface", "mesh3d", "funnelarea", "sunburst"}
        for chart_id, fig in self.figures.items():
            layout = fig.layout.to_plotly_json()
            self.assertNotIn("yaxis2", layout, chart_id)
            self.assertEqual(len(fig.frames), 0, chart_id)
            self.assertNotIn("updatemenus", layout, chart_id)
            self.assertNotIn("sliders", layout, chart_id)
            for trace in fig.data:
                self.assertNotIn(trace.type, forbidden, chart_id)
                self.assertIn(trace.yaxis, (None, "y"), chart_id)

    def test_value_axes_start_at_zero(self) -> None:
        for chart_id in (
            "daily_production_trend",
            "machine_downtime_rate",
            "weekly_planned_vs_actual",
            "attainment_distribution",
        ):
            self.assertEqual(self.figures[chart_id].layout.yaxis.rangemode, "tozero", chart_id)
        y_range = self.figures["machine_capacity_utilization"].layout.yaxis.range
        self.assertEqual(list(y_range), [0.0, 100.0])

    def test_turkish_texts_titles_axes_hover_and_names(self) -> None:
        for chart_id, fig in self.figures.items():
            spec = get_chart_spec(chart_id)
            texts = fig.layout.title.text + fig.layout.yaxis.title.text + spec.how_to_read
            self.assertTrue(TURKISH_CHARS & set(texts), chart_id)
            self.assertEqual(fig.layout.font.family, FONT_FAMILY)
            description = fig.layout.annotations[-1].text
            for prefix in ("Nasıl okunur:", "Özet:", "Kaynak:"):
                self.assertIn(prefix, description, chart_id)
            for trace in fig.data:
                self.assertTrue(trace.name and trace.name.strip(), chart_id)
                self.assertIn("<extra></extra>", trace.hovertemplate)
                self.assertNotIn(":,", trace.hovertemplate)
        self.assertEqual(
            [trace.name for trace in self.figures["weekly_planned_vs_actual"].data],
            [PLANNED_NAME, ACTUAL_NAME],
        )

    def test_legend_only_with_two_or_more_traces(self) -> None:
        for chart_id, fig in self.figures.items():
            self.assertEqual(fig.layout.showlegend, len(fig.data) >= 2, chart_id)

    def test_inputs_are_not_modified(self) -> None:
        originals = {chart_id: table.copy(deep=True) for chart_id, table in sample_tables().items()}
        tables = sample_tables()
        build_all_figures(tables, dict(self.context))
        for chart_id, table in tables.items():
            pd.testing.assert_frame_equal(table, originals[chart_id], check_exact=True)

    def test_builders_do_not_show_or_write(self) -> None:
        blocked = mock.Mock(side_effect=AssertionError("show/write çağrılmamalı"))
        with mock.patch.object(go.Figure, "show", blocked), mock.patch.object(
            go.Figure, "write_html", blocked
        ), mock.patch.object(go.Figure, "write_json", blocked), mock.patch.object(
            go.Figure, "write_image", blocked
        ):
            build_all_figures(sample_tables(), sample_context())
        blocked.assert_not_called()

    def test_deterministic_output(self) -> None:
        again = build_all_figures(sample_tables(), sample_context())
        for chart_id in CHART_IDS:
            self.assertEqual(self.figures[chart_id].to_json(), again[chart_id].to_json())


class TestDailyProductionFigure(WarningsAsErrors):
    """Chart 1 - line, moving average, missing / incomplete days."""

    def test_traces_values_and_styles(self) -> None:
        table = sample_daily()
        fig = build_daily_production_figure(table, sample_context())
        actual, ma7, incomplete = fig.data
        self.assertEqual([actual.name, ma7.name, incomplete.name],
                         [DAILY_ACTUAL_NAME, MOVING_AVERAGE_NAME, INCOMPLETE_DAY_NAME])
        for trace in (actual, ma7):
            self.assertEqual(trace.mode, "lines")
            self.assertIs(trace.connectgaps, False)
            self.assertTrue(as_dates(trace.x).equals(pd.DatetimeIndex(table["production_date"])))
            np.testing.assert_array_equal(as_floats(trace.customdata), table["record_count"].to_numpy())
        np.testing.assert_array_equal(as_floats(actual.y), table["total_actual_units"].to_numpy())
        np.testing.assert_array_equal(as_floats(ma7.y), table["actual_units_ma7"].to_numpy())
        self.assertEqual(actual.line.color, SERIES_COLORS["actual_units"])
        self.assertEqual(ma7.line.color, SERIES_COLORS["moving_average"])
        self.assertEqual(incomplete.mode, "markers")
        self.assertEqual(incomplete.marker.symbol, INCOMPLETE_DAY_SYMBOL)
        self.assertEqual(incomplete.marker.color, INCOMPLETE_DAY_COLOR)
        self.assertTrue(as_dates(incomplete.x).equals(pd.DatetimeIndex(["2026-10-06"])))
        np.testing.assert_array_equal(as_floats(incomplete.y), [1857.0])

    def test_missing_day_is_a_gap_not_zero(self) -> None:
        fig = build_daily_production_figure(sample_daily(), sample_context())
        y = as_floats(fig.data[0].y)
        self.assertTrue(np.isnan(y[3]))
        self.assertNotIn(0.0, y[~np.isnan(y)])
        self.assertEqual(len(y), 7)

    def test_missing_day_value_is_masked_even_if_present(self) -> None:
        table = sample_daily()
        table.loc[3, "total_actual_units"] = 0.0
        table.loc[3, "actual_units_ma7"] = 100.0
        fig = build_daily_production_figure(table, sample_context())
        self.assertTrue(np.isnan(as_floats(fig.data[0].y)[3]))
        self.assertTrue(np.isnan(as_floats(fig.data[1].y)[3]))
        self.assertEqual(table.loc[3, "total_actual_units"], 0.0)  # input unchanged

    def test_no_incomplete_day_means_no_marker_trace(self) -> None:
        table = sample_daily()
        table["is_incomplete_day"] = False
        fig = build_daily_production_figure(table, sample_context())
        self.assertEqual(len(fig.data), 2)
        self.assertEqual(lint_figure(fig, get_chart_spec("daily_production_trend")), [])

    def test_hover_has_date_value_and_record_count(self) -> None:
        fig = build_daily_production_figure(sample_daily(), sample_context())
        for trace in fig.data:
            self.assertIn("Tarih: %{x|%Y-%m-%d}", trace.hovertemplate)
            self.assertIn("%{y:", trace.hovertemplate)
            self.assertIn("Kayıt sayısı: %{customdata:.0f}", trace.hovertemplate)
        self.assertIn("beklenen 5", fig.data[2].hovertemplate)

    def test_non_consecutive_dates_raise(self) -> None:
        table = sample_daily().drop(index=3).reset_index(drop=True)
        with self.assertRaisesRegex(ValueError, "eksiksiz günlük"):
            build_daily_production_figure(table, sample_context())

    def test_non_datetime_date_raises_type_error(self) -> None:
        table = sample_daily().assign(production_date=lambda df: df["production_date"].astype(str))
        with self.assertRaisesRegex(TypeError, "datetime64"):
            build_daily_production_figure(table, sample_context())


class TestMachineDowntimeFigure(WarningsAsErrors):
    """Chart 2 - downtime rate bars."""

    def test_values_order_colors_and_hover(self) -> None:
        table = sample_downtime()
        fig = build_machine_downtime_figure(table, sample_context())
        self.assertEqual(len(fig.data), 1)
        bar = fig.data[0]
        self.assertEqual(as_texts(bar.x), ["M1", "M2", "M3", "M5"])
        np.testing.assert_array_equal(as_floats(bar.y), table["downtime_rate_pct"].to_numpy())
        self.assertEqual(list(bar.marker.color), [MACHINE_COLORS[m] for m in ["M1", "M2", "M3", "M5"]])
        np.testing.assert_array_equal(
            as_floats(bar.customdata),
            table[["total_downtime_hours", "record_count"]].to_numpy(dtype="float64"),
        )
        self.assertIn("Toplam duruş: %{customdata[0]:.2f} saat", bar.hovertemplate)
        self.assertIn("Kayıt sayısı: %{customdata[1]:.0f}", bar.hovertemplate)
        self.assertIn("Duruş oranı: %%{y:.2f}", bar.hovertemplate)

    def test_shuffled_input_is_drawn_alphabetically(self) -> None:
        table = sample_downtime().iloc[[2, 0, 3, 1]]
        fig = build_machine_downtime_figure(table, sample_context())
        self.assertEqual(as_texts(fig.data[0].x), ["M1", "M2", "M3", "M5"])
        np.testing.assert_array_equal(
            as_floats(fig.data[0].y), sample_downtime()["downtime_rate_pct"].to_numpy()
        )

    def test_unknown_machine_colour_raises(self) -> None:
        table = sample_downtime()
        table["machine_id"] = pd.array(["M1", "M2", "M3", "M9"], dtype="string")
        with self.assertRaisesRegex(ValueError, "renk"):
            build_machine_downtime_figure(table, sample_context())


class TestWeeklyPlannedVsActualFigure(WarningsAsErrors):
    """Chart 3 - grouped planned vs actual bars."""

    def test_grouped_bars_values_colours_and_hover(self) -> None:
        table = sample_weekly()
        fig = build_weekly_planned_vs_actual_figure(table, sample_context())
        self.assertEqual(fig.layout.barmode, "group")
        planned, actual = fig.data
        self.assertEqual(planned.marker.color, SERIES_COLORS["planned_units"])
        self.assertEqual(actual.marker.color, SERIES_COLORS["actual_units"])
        for trace in (planned, actual):
            self.assertTrue(as_dates(trace.x).equals(pd.DatetimeIndex(table["week_start"])))
            self.assertIn("Gerçekleşme oranı: %%{customdata[0]:.2f}", trace.hovertemplate)
            self.assertIn("Kayıt sayısı: %{customdata[1]:.0f}", trace.hovertemplate)
            np.testing.assert_array_equal(
                as_floats(trace.customdata),
                table[["attainment_pct", "record_count"]].to_numpy(dtype="float64"),
            )
        np.testing.assert_array_equal(as_floats(planned.y), table["total_planned_units"].to_numpy())
        np.testing.assert_array_equal(as_floats(actual.y), table["total_actual_units"].to_numpy())
        self.assertNotIn("yaxis2", fig.layout.to_plotly_json())


class TestMachineUtilizationFigure(WarningsAsErrors):
    """Chart 4 - descending utilization with the %100 reference line."""

    def test_descending_order_colours_range_and_reference_line(self) -> None:
        table = sample_utilization()
        fig = build_machine_utilization_figure(table.iloc[::-1], sample_context())
        bar = fig.data[0]
        self.assertEqual(as_texts(bar.x), ["M2", "M1", "M5", "M3"])
        np.testing.assert_array_equal(as_floats(bar.y), table["capacity_utilization_pct"].to_numpy())
        self.assertTrue(np.all(np.diff(as_floats(bar.y)) <= 0))
        self.assertEqual(list(bar.marker.color), [MACHINE_COLORS[m] for m in ["M2", "M1", "M5", "M3"]])
        np.testing.assert_array_equal(as_floats(bar.customdata), table["total_actual_units"].to_numpy())
        self.assertEqual(list(fig.layout.yaxis.range), [0.0, 100.0])

        lines = [shape for shape in fig.layout.shapes if shape.type == "line"]
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual((line.y0, line.y1), (100, 100))
        self.assertEqual(line.line.dash, REFERENCE_LINE_DASH)
        labels = [a.text for a in fig.layout.annotations]
        self.assertIn(CAPACITY_LIMIT_LABEL, labels)
        self.assertIn("Kapasite sınırı", CAPACITY_LIMIT_LABEL)

    def test_value_above_limit_is_not_clipped(self) -> None:
        table = sample_utilization()
        table.loc[0, "capacity_utilization_pct"] = 104.5
        fig = build_machine_utilization_figure(table, sample_context())
        self.assertEqual(list(fig.layout.yaxis.range), [0.0, 104.5])
        self.assertEqual(lint_figure(fig, get_chart_spec("machine_capacity_utilization")), [])


class TestAttainmentDistributionFigure(WarningsAsErrors):
    """Chart 5 - histogram drawn as bars from the prepared bins."""

    def test_bins_counts_and_style(self) -> None:
        table = sample_distribution()
        fig = build_attainment_distribution_figure(table, sample_context())
        bar = fig.data[0]
        self.assertEqual(bar.type, "bar")  # not Plotly's own histogram
        self.assertEqual(as_texts(bar.x), list(table["bin_label"]))
        np.testing.assert_array_equal(as_floats(bar.y), table["record_count"].to_numpy())
        np.testing.assert_array_equal(
            as_floats(bar.customdata), table[["bin_start", "bin_end"]].to_numpy(dtype="float64")
        )
        self.assertEqual(fig.layout.bargap, 0)
        self.assertEqual(bar.marker.color, SERIES_COLORS["actual_units"])
        self.assertEqual(fig.layout.xaxis.type, "category")
        self.assertIn("Kayıt sayısı: %{y:.0f}", bar.hovertemplate)

    def test_negative_count_raises(self) -> None:
        table = sample_distribution()
        table.loc[0, "record_count"] = -1
        with self.assertRaisesRegex(ValueError, "negatif"):
            build_attainment_distribution_figure(table, sample_context())


class TestDowntimeVsAttainmentFigure(WarningsAsErrors):
    """Chart 6 - per-machine scatter."""

    def test_one_trace_per_machine_with_palette_colours(self) -> None:
        table = sample_scatter()
        fig = build_downtime_vs_attainment_figure(table, sample_context())
        self.assertEqual([trace.name for trace in fig.data], ["M1", "M2", "M3", "M5"])
        for trace in fig.data:
            subset = table[table["machine_id"] == trace.name].sort_values("record_id")
            self.assertEqual(trace.mode, "markers")
            self.assertEqual(trace.marker.color, MACHINE_COLORS[trace.name])
            self.assertEqual(trace.marker.opacity, SCATTER_OPACITY)
            np.testing.assert_array_equal(as_floats(trace.x), subset["downtime_hours"].to_numpy())
            np.testing.assert_array_equal(as_floats(trace.y), subset["attainment_pct"].to_numpy())
            customdata = np.asarray(trace.customdata, dtype=object)
            self.assertEqual([int(v) for v in customdata[:, 0]], subset["record_id"].tolist())
            for token in ("Kayıt no:", "Vardiya:", "Duruş süresi: %{x:.2f} saat",
                          "Gerçekleşme oranı: %%{y:.2f}"):
                self.assertIn(token, trace.hovertemplate)
        self.assertEqual(sum(len(trace.x) for trace in fig.data), len(table))
        shifts = np.asarray(fig.data[3].customdata, dtype=object)[:, 1].tolist()
        self.assertEqual(shifts, ["Sabah", "Gece"])

    def test_machine_colours_consistent_across_charts(self) -> None:
        figures = build_all_figures(sample_tables(), sample_context())
        seen: dict[str, set] = {}
        for chart_id in ("machine_downtime_rate", "machine_capacity_utilization"):
            bar = figures[chart_id].data[0]
            for machine, colour in zip(as_texts(bar.x), bar.marker.color):
                seen.setdefault(machine, set()).add(colour)
        for trace in figures["downtime_vs_attainment"].data:
            seen.setdefault(trace.name, set()).add(trace.marker.color)
        for machine, colours in seen.items():
            self.assertEqual(colours, {MACHINE_COLORS[machine]}, machine)


class TestErrorHandling(WarningsAsErrors):
    """Turkish TypeError / ValueError for wrong, missing and empty data."""

    def test_wrong_table_type_raises_type_error(self) -> None:
        for chart_id, builder in FIGURE_BUILDERS.items():
            with self.assertRaisesRegex(TypeError, "DataFrame olmalıdır"):
                builder(sample_tables()[chart_id].to_dict(), sample_context())

    def test_missing_column_raises_value_error(self) -> None:
        for chart_id, builder in FIGURE_BUILDERS.items():
            table = sample_tables()[chart_id]
            broken = table.drop(columns=[table.columns[1]])
            with self.assertRaisesRegex(ValueError, "gerekli sütun\\(lar\\) eksik"):
                builder(broken, sample_context())

    def test_empty_table_raises_value_error(self) -> None:
        for chart_id, builder in FIGURE_BUILDERS.items():
            empty = sample_tables()[chart_id].iloc[0:0]
            with self.assertRaisesRegex(ValueError, "boş"):
                builder(empty, sample_context())

    def test_nan_in_bar_values_raises_value_error(self) -> None:
        table = sample_downtime()
        table.loc[1, "downtime_rate_pct"] = np.nan
        with self.assertRaisesRegex(ValueError, "NaN"):
            build_machine_downtime_figure(table, sample_context())

    def test_context_errors(self) -> None:
        with self.assertRaisesRegex(TypeError, "context bir sözlük"):
            build_machine_downtime_figure(sample_downtime(), ["2026-10-01"])
        with self.assertRaisesRegex(ValueError, "eksik anahtar.*date_to"):
            build_machine_downtime_figure(
                sample_downtime(), {"date_from": "2026-10-01", "expected_record_count": 5}
            )

    def test_build_all_figures_errors(self) -> None:
        with self.assertRaisesRegex(TypeError, "chart_data bir sözlük"):
            build_all_figures([sample_daily()], sample_context())
        tables = sample_tables()
        del tables["attainment_distribution"]
        with self.assertRaisesRegex(ValueError, "eksik grafik tablosu: attainment_distribution"):
            build_all_figures(tables, sample_context())
        tables = sample_tables()
        tables["pie_chart"] = sample_downtime()
        with self.assertRaisesRegex(ValueError, "Bilinmeyen chart_id: pie_chart"):
            build_all_figures(tables, sample_context())

    def test_build_figure_unknown_chart_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "Bilinmeyen chart_id"):
            build_figure("pie_chart", sample_downtime(), sample_context())
        with self.assertRaises(TypeError):
            build_figure(3, sample_downtime(), sample_context())


# ---------------------------------------------------------------------------
# Tests with the real MP5 pipeline output
# ---------------------------------------------------------------------------

class TestFiguresWithMp5Data(WarningsAsErrors):
    """Figures built from the real MP5 tables (prepared in a temp folder)."""

    @classmethod
    def setUpClass(cls) -> None:
        from factory_model.serialization import load_factory_json
        from production_dashboard.data_access import (
            build_chart_context,
            build_chart_data,
            load_dashboard_data,
            prepare_input_data,
        )

        local = PROJECT_DIR / "data" / "sample_factory.json"
        factory_path = local if local.is_file() else MP5_DIR / "data" / "sample_factory.json"
        factory = load_factory_json(str(factory_path))
        with tempfile.TemporaryDirectory() as tmp:
            prepare_input_data(tmp, factory)
            data = load_dashboard_data(tmp, factory)
        cls.tables = build_chart_data(data)
        cls.context = build_chart_context(data)
        cls.originals = {key: table.copy(deep=True) for key, table in cls.tables.items()}
        cls.figures = build_all_figures(cls.tables, cls.context)

    def test_all_figures_lint_clean(self) -> None:
        self.assertEqual(list(self.figures), CHART_IDS)
        for chart_id, fig in self.figures.items():
            self.assertIsInstance(fig, go.Figure)
            self.assertEqual(lint_figure(fig, get_chart_spec(chart_id)), [], chart_id)

    def test_inputs_unchanged(self) -> None:
        for chart_id, table in self.tables.items():
            pd.testing.assert_frame_equal(table, self.originals[chart_id], check_exact=True)

    def test_daily_figure_matches_table(self) -> None:
        table = self.tables["daily_production_trend"]
        fig = self.figures["daily_production_trend"]
        self.assertTrue(as_dates(fig.data[0].x).equals(pd.DatetimeIndex(table["production_date"])))
        np.testing.assert_array_equal(as_floats(fig.data[0].y), table["total_actual_units"].to_numpy())
        np.testing.assert_array_equal(as_floats(fig.data[1].y), table["actual_units_ma7"].to_numpy())
        incomplete = table["is_incomplete_day"].to_numpy(dtype=bool)
        if incomplete.any():
            self.assertEqual(len(fig.data), 3)
            self.assertEqual(len(fig.data[2].x), int(incomplete.sum()))
            self.assertTrue(
                as_dates(fig.data[2].x).equals(pd.DatetimeIndex(table.loc[incomplete, "production_date"]))
            )
        else:
            self.assertEqual(len(fig.data), 2)

    def test_machine_bar_figures_match_tables(self) -> None:
        downtime = self.tables["machine_downtime_rate"]
        bar = self.figures["machine_downtime_rate"].data[0]
        self.assertEqual(as_texts(bar.x), ["M1", "M2", "M3", "M5"])
        self.assertEqual(as_texts(bar.x), downtime["machine_id"].astype(str).tolist())
        np.testing.assert_array_equal(as_floats(bar.y), downtime["downtime_rate_pct"].to_numpy())

        utilization = self.tables["machine_capacity_utilization"]
        bar = self.figures["machine_capacity_utilization"].data[0]
        self.assertEqual(as_texts(bar.x), utilization["machine_id"].astype(str).tolist())
        np.testing.assert_array_equal(as_floats(bar.y), utilization["capacity_utilization_pct"].to_numpy())
        self.assertTrue(np.all(np.diff(as_floats(bar.y)) <= 0))

    def test_weekly_figure_matches_table(self) -> None:
        table = self.tables["weekly_planned_vs_actual"]
        planned, actual = self.figures["weekly_planned_vs_actual"].data
        self.assertTrue(as_dates(planned.x).equals(pd.DatetimeIndex(table["week_start"])))
        np.testing.assert_array_equal(as_floats(planned.y), table["total_planned_units"].to_numpy())
        np.testing.assert_array_equal(as_floats(actual.y), table["total_actual_units"].to_numpy())

    def test_distribution_figure_matches_bins(self) -> None:
        table = self.tables["attainment_distribution"]
        bar = self.figures["attainment_distribution"].data[0]
        self.assertEqual(as_texts(bar.x), table["bin_label"].astype(str).tolist())
        np.testing.assert_array_equal(as_floats(bar.y), table["record_count"].to_numpy())
        self.assertEqual(int(as_floats(bar.y).sum()), 546)  # MP5: 546 clean records

    def test_scatter_figure_matches_records(self) -> None:
        table = self.tables["downtime_vs_attainment"]
        fig = self.figures["downtime_vs_attainment"]
        self.assertEqual([trace.name for trace in fig.data], ["M1", "M2", "M3", "M5"])
        self.assertEqual(sum(len(trace.x) for trace in fig.data), 546)
        for trace in fig.data:
            subset = table[table["machine_id"].astype(str) == trace.name]
            np.testing.assert_array_equal(as_floats(trace.x), subset["downtime_hours"].to_numpy())
            np.testing.assert_array_equal(as_floats(trace.y), subset["attainment_pct"].to_numpy())
            self.assertEqual(trace.marker.color, MACHINE_COLORS[trace.name])

    def test_figures_serialize_to_json(self) -> None:
        for chart_id, fig in self.figures.items():
            self.assertIsInstance(fig.to_json(), str, chart_id)


if __name__ == "__main__":
    unittest.main()
