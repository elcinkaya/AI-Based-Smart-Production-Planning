"""
test_insights_lint.py - Unit tests for insights.py and lint.py.

Covers:
- build_insight for all six charts: data-driven computation (changing inputs
  changes outputs), Section 3.4 number formatting, correlation strength
  thresholds (strong/medium/weak) and mandatory causality warning, input
  immutability, and invalid chart_id / missing column / empty table errors.
- lint_figure: clean figures for all six chart specs return [], every one
  of the 12 Section 3.6 issue codes is individually triggered and verified,
  multi-issue ordering matches the Section 3.6 table, and input figures are
  not modified.

Note: Section 7.2 and 7.3 golden examples were not included in the delivered
plan document; tests validate all Section 3.4, 3.5 and 3.6 rules directly.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import unittest
import warnings

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from production_dashboard.chart_catalog import CHART_SPECS, get_chart_spec
from production_dashboard.insights import (
    CAUSALITY_WARNING,
    build_insight,
    correlation_strength,
)
from production_dashboard.lint import LINT_CODES, lint_figure
from production_dashboard.standards import (
    INCOMPLETE_DAY_COLOR,
    INCOMPLETE_DAY_SYMBOL,
    MACHINE_COLORS,
    PERCENT_AXIS_RANGE,
    SCATTER_OPACITY,
    SERIES_COLORS,
    apply_standard_layout,
)


def _sample_context() -> dict:
    return {
        "date_from": "2026-10-01",
        "date_to": "2026-10-14",
        "expected_record_count": 5,
    }


def _sample_chart_tables() -> dict[str, pd.DataFrame]:
    return {
        "daily_production_trend": pd.DataFrame(
            {
                "production_date": pd.to_datetime(
                    ["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04"]
                ),
                "total_actual_units": [2400.0, np.nan, 1800.0, 2700.0],
                "actual_units_ma7": [np.nan, np.nan, np.nan, 2300.0],
                "record_count": [5, 0, 3, 5],
                "is_missing_day": [False, True, False, False],
                "is_incomplete_day": [False, False, True, False],
            }
        ),
        "machine_downtime_rate": pd.DataFrame(
            {
                "machine_id": ["M1", "M2", "M3", "M5"],
                "downtime_rate_pct": [4.82, 3.60, 7.25, 6.31],
                "total_downtime_hours": [41.25, 63.375, 63.25, 55.5],
                "record_count": [107, 220, 109, 110],
            }
        ),
        "weekly_planned_vs_actual": pd.DataFrame(
            {
                "week_start": pd.to_datetime(["2026-10-05", "2026-10-12"]),
                "total_planned_units": [15241, 19119],
                "total_actual_units": [14022, 17419],
                "attainment_pct": [92.0018, 91.1083],
                "record_count": [29, 35],
            }
        ),
        "machine_capacity_utilization": pd.DataFrame(
            {
                "machine_id": ["M2", "M1", "M5", "M3"],
                "capacity_utilization_pct": [82.79, 80.68, 79.13, 77.32],
                "total_actual_units": [104909, 70442, 66851, 28317],
            }
        ),
        "attainment_distribution": pd.DataFrame(
            {
                "bin_start": [85.0, 90.0, 95.0, 100.0],
                "bin_end": [90.0, 95.0, 100.0, 105.0],
                "bin_label": pd.array(["85–90", "90–95", "95–100", "100–105"], dtype="string"),
                "record_count": [10, 30, 40, 20],
            }
        ),
        "downtime_vs_attainment": pd.DataFrame(
            {
                "record_id": [1, 2, 3, 4, 5],
                "machine_id": ["M1", "M2", "M3", "M5", "M1"],
                "shift": ["morning", "afternoon", "morning", "night", "morning"],
                "downtime_hours": [0.0, 0.5, 1.0, 1.5, 2.0],
                "attainment_pct": [99.0, 95.0, 90.0, 84.0, 78.0],
            }
        ),
    }


def _build_compliant_figure(chart_id: str, tables: dict, context: dict) -> go.Figure:
    """Build a minimal standards-compliant figure for each of the six specs."""
    spec = get_chart_spec(chart_id)
    table = tables[chart_id]
    title = spec.render_title(**context)
    insight = build_insight(chart_id, table, context)

    fig = go.Figure()
    if chart_id == "daily_production_trend":
        fig.add_trace(
            go.Scatter(
                x=table["production_date"],
                y=table["total_actual_units"],
                mode="lines",
                name="Günlük gerçekleşen",
                line={"color": SERIES_COLORS["actual_units"]},
                connectgaps=False,
                hovertemplate="Tarih: %{x|%Y-%m-%d}<br>Üretim: %{y:.0f}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=table["production_date"],
                y=table["actual_units_ma7"],
                mode="lines",
                name="7 günlük hareketli ortalama",
                line={"color": SERIES_COLORS["moving_average"]},
                connectgaps=False,
                hovertemplate="Tarih: %{x|%Y-%m-%d}<br>HO7: %{y:.2f}<extra></extra>",
            )
        )
        inc = table.loc[table["is_incomplete_day"]]
        if not inc.empty:
            fig.add_trace(
                go.Scatter(
                    x=inc["production_date"],
                    y=inc["total_actual_units"],
                    mode="markers",
                    name="Kayıt sayısı eksik gün",
                    marker={"color": INCOMPLETE_DAY_COLOR, "symbol": INCOMPLETE_DAY_SYMBOL},
                    hovertemplate="Tarih: %{x|%Y-%m-%d}<br>Üretim: %{y:.0f}<extra></extra>",
                )
            )
    elif chart_id == "machine_downtime_rate":
        fig.add_trace(
            go.Bar(
                x=table["machine_id"],
                y=table["downtime_rate_pct"],
                name="Duruş oranı",
                marker={"color": [MACHINE_COLORS[m] for m in table["machine_id"]]},
                hovertemplate="Makine: %{x}<br>Duruş oranı: %{y:.2f}%<extra></extra>",
            )
        )
    elif chart_id == "weekly_planned_vs_actual":
        fig.add_trace(
            go.Bar(
                x=table["week_start"],
                y=table["total_planned_units"],
                name="Planlanan (talep)",
                marker={"color": SERIES_COLORS["planned_units"]},
                hovertemplate="Hafta: %{x|%Y-%m-%d}<br>Plan: %{y:.0f}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                x=table["week_start"],
                y=table["total_actual_units"],
                name="Gerçekleşen",
                marker={"color": SERIES_COLORS["actual_units"]},
                hovertemplate="Hafta: %{x|%Y-%m-%d}<br>Gerçekleşen: %{y:.0f}<extra></extra>",
            )
        )
        fig.update_layout(barmode="group")
    elif chart_id == "machine_capacity_utilization":
        fig.add_trace(
            go.Bar(
                x=table["machine_id"],
                y=table["capacity_utilization_pct"],
                name="Kapasite kullanım oranı",
                marker={"color": [MACHINE_COLORS[m] for m in table["machine_id"]]},
                hovertemplate="Makine: %{x}<br>Kullanım: %{y:.2f}%<extra></extra>",
            )
        )
        fig.update_yaxes(range=PERCENT_AXIS_RANGE)
    elif chart_id == "attainment_distribution":
        fig.add_trace(
            go.Bar(
                x=table["bin_label"],
                y=table["record_count"],
                name="Kayıt sayısı",
                marker={"color": SERIES_COLORS["actual_units"]},
                hovertemplate="Aralık: %{x}<br>Kayıt: %{y:.0f}<extra></extra>",
            )
        )
        fig.update_layout(bargap=0)
    elif chart_id == "downtime_vs_attainment":
        for machine_id, group in table.groupby("machine_id", sort=True):
            fig.add_trace(
                go.Scatter(
                    x=group["downtime_hours"],
                    y=group["attainment_pct"],
                    mode="markers",
                    name=str(machine_id),
                    marker={"color": MACHINE_COLORS[str(machine_id)], "opacity": SCATTER_OPACITY},
                    hovertemplate="Duruş: %{x:.2f}<br>Gerçekleşme: %{y:.2f}%<extra></extra>",
                )
            )

    return apply_standard_layout(fig, spec, title, insight)


class TestInsights(unittest.TestCase):
    """Tests for build_insight and correlation_strength."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")
        self.context = _sample_context()
        self.tables = _sample_chart_tables()

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_all_six_insights_computed_from_data(self) -> None:
        daily = build_insight("daily_production_trend", self.tables["daily_production_trend"], self.context)
        self.assertIn("2300", daily)  # mean of 2400, 1800, 2700
        self.assertIn("2026-10-04", daily)
        self.assertIn("2026-10-03", daily)
        self.assertIn("1", daily)

        downtime = build_insight("machine_downtime_rate", self.tables["machine_downtime_rate"], self.context)
        self.assertIn("%7.25", downtime)
        self.assertIn("M3", downtime)
        self.assertIn("%3.60", downtime)
        self.assertIn("M2", downtime)
        self.assertIn("3.65", downtime)

        weekly = build_insight("weekly_planned_vs_actual", self.tables["weekly_planned_vs_actual"], self.context)
        self.assertIn("-2919", weekly)  # (14022+17419) - (15241+19119)
        self.assertIn("2026-10-12", weekly)
        self.assertIn("%91.11", weekly)

        util = build_insight(
            "machine_capacity_utilization",
            self.tables["machine_capacity_utilization"],
            self.context,
        )
        self.assertIn("%82.79", util)
        self.assertIn("M2", util)
        self.assertIn("%77.32", util)
        self.assertIn("M3", util)

        dist = build_insight("attainment_distribution", self.tables["attainment_distribution"], self.context)
        self.assertIn("80", dist)  # 10 + 30 + 40 below 100
        self.assertIn("%80.00", dist)
        self.assertIn("95–100", dist)

        scatter = build_insight("downtime_vs_attainment", self.tables["downtime_vs_attainment"], self.context)
        self.assertIn("güçlü", scatter)
        self.assertIn("negatif", scatter)
        self.assertIn(CAUSALITY_WARNING, scatter)

    def test_insight_reflects_changed_data_not_hardcoded(self) -> None:
        modified = self.tables["machine_downtime_rate"].copy()
        modified.loc[modified["machine_id"] == "M1", "downtime_rate_pct"] = 12.50
        text = build_insight("machine_downtime_rate", modified, self.context)
        self.assertIn("%12.50", text)
        self.assertIn("M1", text)

    def test_correlation_strength_thresholds(self) -> None:
        self.assertEqual(correlation_strength(-0.70), "güçlü")
        self.assertEqual(correlation_strength(0.85), "güçlü")
        self.assertEqual(correlation_strength(-0.40), "orta")
        self.assertEqual(correlation_strength(0.69), "orta")
        self.assertEqual(correlation_strength(-0.39), "zayıf")
        self.assertEqual(correlation_strength(0.0), "zayıf")

    def test_scatter_constant_series_still_warns_causality(self) -> None:
        constant = self.tables["downtime_vs_attainment"].copy()
        constant["downtime_hours"] = 0.0
        text = build_insight("downtime_vs_attainment", constant, self.context)
        self.assertIn(CAUSALITY_WARNING, text)

    def test_build_insight_does_not_mutate_input(self) -> None:
        for chart_id, df in self.tables.items():
            before = df.copy(deep=True)
            _ = build_insight(chart_id, df, self.context)
            pd.testing.assert_frame_equal(df, before)

    def test_build_insight_error_handling(self) -> None:
        with self.assertRaises(TypeError):
            build_insight(123, self.tables["machine_downtime_rate"], self.context)
        with self.assertRaises(ValueError):
            build_insight("unknown_id", self.tables["machine_downtime_rate"], self.context)
        with self.assertRaises(TypeError):
            build_insight("machine_downtime_rate", "not_a_df", self.context)
        with self.assertRaises(TypeError):
            build_insight("machine_downtime_rate", self.tables["machine_downtime_rate"], "not_a_dict")
        with self.assertRaises(ValueError):
            build_insight("machine_downtime_rate", self.tables["machine_downtime_rate"], {"date_from": "x"})
        with self.assertRaises(ValueError):
            build_insight(
                "machine_downtime_rate",
                self.tables["machine_downtime_rate"].drop(columns=["downtime_rate_pct"]),
                self.context,
            )
        with self.assertRaises(ValueError):
            build_insight(
                "machine_downtime_rate",
                self.tables["machine_downtime_rate"].iloc[0:0],
                self.context,
            )


class TestLintFigure(unittest.TestCase):
    """Tests for lint_figure across clean and deliberately broken figures."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")
        self.context = _sample_context()
        self.tables = _sample_chart_tables()

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_all_six_compliant_figures_return_empty_list(self) -> None:
        for chart_id, spec in CHART_SPECS.items():
            fig = _build_compliant_figure(chart_id, self.tables, self.context)
            self.assertEqual(lint_figure(fig, spec), [], msg=f"{chart_id} beklenmedik lint hatası verdi")

    def test_each_lint_code_individually(self) -> None:
        bar_spec = get_chart_spec("machine_downtime_rate")
        line_spec = get_chart_spec("daily_production_trend")
        grouped_spec = get_chart_spec("weekly_planned_vs_actual")
        scatter_spec = get_chart_spec("downtime_vs_attainment")

        # 1. missing_title
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_layout(title={"text": ""})
        self.assertEqual(lint_figure(fig, bar_spec), ["missing_title"])

        # 2. title_too_long
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_layout(title={"text": "A" * 71})
        self.assertEqual(lint_figure(fig, bar_spec), ["title_too_long"])

        # 3. missing_axis_title
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_xaxes(title_text="")
        self.assertEqual(lint_figure(fig, bar_spec), ["missing_axis_title"])

        # 4. missing_unit (y axis and numeric x axis)
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_yaxes(title_text="Duruş oranı")
        self.assertEqual(lint_figure(fig, bar_spec), ["missing_unit"])

        fig = _build_compliant_figure("downtime_vs_attainment", self.tables, self.context)
        fig.update_xaxes(title_text="Duruş süresi")
        self.assertEqual(lint_figure(fig, scatter_spec), ["missing_unit"])

        # 5. bar_axis_not_zero_based
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_yaxes(range=[2, 10])
        self.assertEqual(lint_figure(fig, bar_spec), ["bar_axis_not_zero_based"])

        # 6. secondary_axis_used
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_layout(yaxis2={"overlaying": "y", "side": "right"})
        self.assertEqual(lint_figure(fig, bar_spec), ["secondary_axis_used"])

        # 7. missing_legend_name
        fig = _build_compliant_figure("weekly_planned_vs_actual", self.tables, self.context)
        fig.data[1].name = ""
        self.assertEqual(lint_figure(fig, grouped_spec), ["missing_legend_name"])

        # 8. missing_description
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.layout.annotations = ()
        self.assertEqual(lint_figure(fig, bar_spec), ["missing_description"])

        # 9. grouped_number_format (hovertemplate and tickformat)
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.data[0].hovertemplate = "Değer: %{y:,.2f}<extra></extra>"
        self.assertEqual(lint_figure(fig, bar_spec), ["grouped_number_format"])

        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_yaxes(tickformat=",.0f")
        self.assertEqual(lint_figure(fig, bar_spec), ["grouped_number_format"])

        # 10. wrong_font
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.update_layout(font={"family": "Times New Roman"})
        self.assertEqual(lint_figure(fig, bar_spec), ["wrong_font"])

        # 11. gaps_connected (True and default None)
        fig = _build_compliant_figure("daily_production_trend", self.tables, self.context)
        fig.data[0].connectgaps = True
        self.assertEqual(lint_figure(fig, line_spec), ["gaps_connected"])

        fig = _build_compliant_figure("daily_production_trend", self.tables, self.context)
        fig.data[0].connectgaps = None
        self.assertEqual(lint_figure(fig, line_spec), ["gaps_connected"])

        # 12. missing_hover_template
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        fig.data[0].hovertemplate = None
        self.assertEqual(lint_figure(fig, bar_spec), ["missing_hover_template"])

    def test_multiple_issues_follow_section_3_6_table_order(self) -> None:
        line_spec = get_chart_spec("daily_production_trend")
        bad_fig = go.Figure(
            [
                go.Scatter(x=["2026-10-01", "2026-10-02"], y=[100, 200], mode="lines"),
                go.Scatter(x=["2026-10-01", "2026-10-02"], y=[110, 190], mode="lines"),
            ]
        )
        issues = lint_figure(bad_fig, line_spec)
        expected_order = [code for code in LINT_CODES if code in issues]
        self.assertEqual(issues, expected_order)
        self.assertIn("missing_title", issues)
        self.assertIn("missing_axis_title", issues)
        self.assertIn("missing_legend_name", issues)
        self.assertIn("missing_description", issues)
        self.assertIn("wrong_font", issues)
        self.assertIn("gaps_connected", issues)
        self.assertIn("missing_hover_template", issues)

    def test_lint_does_not_mutate_figure_and_checks_types(self) -> None:
        spec = get_chart_spec("machine_downtime_rate")
        fig = _build_compliant_figure("machine_downtime_rate", self.tables, self.context)
        before = fig.to_json()
        _ = lint_figure(fig, spec)
        self.assertEqual(fig.to_json(), before)

        with self.assertRaises(TypeError):
            lint_figure("not_a_figure", spec)
        with self.assertRaises(TypeError):
            lint_figure(fig, "not_a_spec")


if __name__ == "__main__":
    unittest.main()
