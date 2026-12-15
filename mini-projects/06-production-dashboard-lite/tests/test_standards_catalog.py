"""
test_standards_catalog.py - Unit tests for standards.py and chart_catalog.py.

Covers:
- Number and percentage formatting helpers (decimal point, no thousands
  separator, ASCII minus, rounding only on display, error handling).
- Colour palettes (MACHINE_COLORS, SERIES_COLORS, INCOMPLETE_DAY_COLOR) and
  consistent machine colour mapping across charts.
- ChartSpec object contract: validation in __init__, render_title (70-char
  limit), JSON-compatible to_dict / from_dict round-trip, __repr__, equality.
- CHART_SPECS (six charts in dashboard order), REQUIRED_CHART_IDS (four
  roadmap charts), CHART_TABLE_COLUMNS (exact Section 3.3 contract) and
  get_chart_spec.
- apply_standard_layout (template, Arial font, height 520, autosize,
  left-aligned title, axis titles, three-line description, legend rule,
  re-apply idempotence).

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import json
import math
import unittest
import warnings

import numpy as np
import plotly.graph_objects as go

from production_dashboard.chart_catalog import (
    CHART_IDS,
    CHART_SPECS,
    CHART_TABLE_COLUMNS,
    CHART_TYPES,
    REQUIRED_CHART_IDS,
    SPEC_FIELDS,
    X_KINDS,
    ChartSpec,
    get_chart_spec,
    has_unit,
)
from production_dashboard.standards import (
    DESCRIPTION_ANNOTATION_NAME,
    FIGURE_HEIGHT,
    FONT_FAMILY,
    FONT_SIZE,
    INCOMPLETE_DAY_COLOR,
    MACHINE_COLORS,
    MAX_TITLE_LENGTH,
    NUMBER_SEPARATORS,
    PLOTLY_TEMPLATE,
    SERIES_COLORS,
    TITLE_FONT_SIZE,
    apply_standard_layout,
    format_number,
    format_percent,
    get_machine_color,
    map_machine_colors,
)

EXPECTED_CHART_IDS = [
    "daily_production_trend",
    "machine_downtime_rate",
    "weekly_planned_vs_actual",
    "machine_capacity_utilization",
    "attainment_distribution",
    "downtime_vs_attainment",
]

EXPECTED_REQUIRED_IDS = [
    "daily_production_trend",
    "machine_downtime_rate",
    "weekly_planned_vs_actual",
    "machine_capacity_utilization",
]

EXPECTED_TABLE_COLUMNS = {
    "daily_production_trend": [
        "production_date",
        "total_actual_units",
        "actual_units_ma7",
        "record_count",
        "is_missing_day",
        "is_incomplete_day",
    ],
    "machine_downtime_rate": [
        "machine_id",
        "downtime_rate_pct",
        "total_downtime_hours",
        "record_count",
    ],
    "weekly_planned_vs_actual": [
        "week_start",
        "total_planned_units",
        "total_actual_units",
        "attainment_pct",
        "record_count",
    ],
    "machine_capacity_utilization": [
        "machine_id",
        "capacity_utilization_pct",
        "total_actual_units",
    ],
    "attainment_distribution": [
        "bin_start",
        "bin_end",
        "bin_label",
        "record_count",
    ],
    "downtime_vs_attainment": [
        "record_id",
        "machine_id",
        "shift",
        "downtime_hours",
        "attainment_pct",
    ],
}


class TestStandardsFormattingAndColors(unittest.TestCase):
    """Tests for number/percent formatting and colour palettes."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_constants_match_section_3_4(self) -> None:
        self.assertEqual(FONT_FAMILY, "Arial, sans-serif")
        self.assertEqual(MAX_TITLE_LENGTH, 70)
        self.assertEqual(FIGURE_HEIGHT, 520)
        self.assertEqual(PLOTLY_TEMPLATE, "plotly_white")
        self.assertEqual(NUMBER_SEPARATORS, ".")
        self.assertEqual(
            MACHINE_COLORS,
            {
                "M1": "#009E73",
                "M2": "#E69F00",
                "M3": "#CC79A7",
                "M4": "#D55E00",
                "M5": "#56B4E9",
            },
        )
        self.assertEqual(
            SERIES_COLORS,
            {
                "planned_units": "#9AA0A6",
                "actual_units": "#0B5CAD",
                "moving_average": "#E8710A",
            },
        )
        self.assertEqual(INCOMPLETE_DAY_COLOR, "#D55E00")

    def test_format_number_rules(self) -> None:
        self.assertEqual(format_number(2254), "2254")
        self.assertEqual(format_number(7.25, 2), "7.25")
        self.assertEqual(format_number(-20934), "-20934")
        self.assertEqual(format_number(-0.0001, 2), "0.00")
        self.assertEqual(format_number(np.int64(15000)), "15000")
        self.assertEqual(format_number(np.float64(92.316), 2), "92.32")
        self.assertNotIn(",", format_number(1234567))

    def test_format_percent_rules(self) -> None:
        self.assertEqual(format_percent(92.32), "%92.32")
        self.assertEqual(format_percent(96.014), "%96.01")
        self.assertEqual(format_percent(100, 0), "%100")
        self.assertEqual(format_percent(-3.5, 1), "%-3.5")

    def test_format_number_invalid_inputs(self) -> None:
        for bad in ("10", None, True, [1]):
            with self.assertRaises(TypeError):
                format_number(bad)
        for bad in (math.nan, math.inf, -math.inf):
            with self.assertRaises(ValueError):
                format_number(bad)
        with self.assertRaises(TypeError):
            format_number(10, decimals=1.5)
        with self.assertRaises(TypeError):
            format_number(10, decimals=True)
        with self.assertRaises(ValueError):
            format_number(10, decimals=-1)

    def test_machine_color_consistency(self) -> None:
        ids = ["M1", "M2", "M3", "M4", "M5"]
        first_call = map_machine_colors(ids)
        second_call = [get_machine_color(mid) for mid in ids]
        self.assertEqual(first_call, second_call)
        self.assertEqual(len(set(first_call)), len(ids))

        with self.assertRaises(TypeError):
            get_machine_color(123)
        with self.assertRaises(ValueError):
            get_machine_color("M99")
        with self.assertRaises(ValueError):
            map_machine_colors(["M1", "M99"])


class TestChartSpecAndCatalog(unittest.TestCase):
    """Tests for ChartSpec, CHART_SPECS, REQUIRED_CHART_IDS and get_chart_spec."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_six_specs_and_four_required_in_order(self) -> None:
        self.assertEqual(len(CHART_SPECS), 6)
        self.assertEqual(list(CHART_SPECS.keys()), EXPECTED_CHART_IDS)
        self.assertEqual(CHART_IDS, EXPECTED_CHART_IDS)
        self.assertEqual(REQUIRED_CHART_IDS, EXPECTED_REQUIRED_IDS)
        for chart_id, spec in CHART_SPECS.items():
            self.assertIsInstance(spec, ChartSpec)
            self.assertEqual(spec.chart_id, chart_id)
            self.assertEqual(spec.required, chart_id in EXPECTED_REQUIRED_IDS)
            self.assertIn(spec.chart_type, CHART_TYPES)
            self.assertIn(spec.x_kind, X_KINDS)

    def test_chart_table_columns_match_section_3_3(self) -> None:
        self.assertEqual(list(CHART_TABLE_COLUMNS.keys()), EXPECTED_CHART_IDS)
        self.assertEqual(CHART_TABLE_COLUMNS, EXPECTED_TABLE_COLUMNS)

    def test_all_specs_render_titles_within_70_chars(self) -> None:
        sample_context = {"date_from": "2026-10-01", "date_to": "2027-01-28"}
        for chart_id, spec in CHART_SPECS.items():
            title = spec.render_title(**sample_context)
            self.assertGreater(len(title), 0)
            self.assertLessEqual(
                len(title),
                MAX_TITLE_LENGTH,
                msg=f"{chart_id} başlığı 70 karakteri aştı: {len(title)}",
            )

    def test_render_title_too_long_and_missing_placeholder(self) -> None:
        spec = get_chart_spec("daily_production_trend")
        with self.assertRaises(ValueError):
            spec.render_title(date_from="2026-10-01")
        with self.assertRaises(ValueError):
            spec.render_title(date_from="2026-10-01", date_to="X" * 60)

    def test_json_compatible_to_dict_and_from_dict_roundtrip(self) -> None:
        for spec in CHART_SPECS.values():
            payload = spec.to_dict()
            self.assertEqual(tuple(payload.keys()), SPEC_FIELDS)
            encoded = json.dumps(payload, ensure_ascii=False)
            decoded = json.loads(encoded)
            rebuilt = ChartSpec.from_dict(decoded)
            self.assertEqual(rebuilt, spec)
            self.assertIn(spec.chart_id, repr(spec))

    def test_from_dict_validation(self) -> None:
        valid = get_chart_spec("machine_downtime_rate").to_dict()
        with self.assertRaises(TypeError):
            ChartSpec.from_dict(["not", "a", "dict"])
        missing = dict(valid)
        missing.pop("source")
        with self.assertRaises(ValueError):
            ChartSpec.from_dict(missing)
        extra = dict(valid, extra_field=1)
        with self.assertRaises(ValueError):
            ChartSpec.from_dict(extra)

    def test_chart_spec_init_validation(self) -> None:
        base = get_chart_spec("machine_downtime_rate").to_dict()
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "chart_id": "Invalid-ID"})
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "chart_type": "pie"})
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "x_kind": "polar"})
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "y_title": "Duruş oranı"})  # missing unit
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "x_title": "Makine (adet)"})  # unit on category axis
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "x_kind": "numeric", "x_title": "Duruş süresi"})  # numeric missing unit
        with self.assertRaises(ValueError):
            ChartSpec(**{**base, "title_template": "A" * 71})
        with self.assertRaises(TypeError):
            ChartSpec(**{**base, "required": "yes"})
        self.assertTrue(has_unit("Duruş oranı (%)"))
        self.assertFalse(has_unit("Makine"))

    def test_get_chart_spec_errors(self) -> None:
        with self.assertRaises(TypeError):
            get_chart_spec(123)
        with self.assertRaises(ValueError):
            get_chart_spec("unknown_chart")


class TestApplyStandardLayout(unittest.TestCase):
    """Tests for apply_standard_layout."""

    def setUp(self) -> None:
        self._warnings = warnings.catch_warnings()
        self._warnings.__enter__()
        warnings.simplefilter("error")

    def tearDown(self) -> None:
        self._warnings.__exit__(None, None, None)

    def test_applies_layout_and_returns_same_figure(self) -> None:
        spec = get_chart_spec("machine_downtime_rate")
        fig = go.Figure(
            go.Bar(
                x=["M1", "M2"],
                y=[4.8, 3.6],
                hovertemplate="Makine: %{x}<br>Oran: %{y:.2f}%<extra></extra>",
            )
        )
        title = spec.render_title(date_from="2026-10-01", date_to="2027-01-28")
        insight = "En yüksek duruş oranı M1 makinesindedir."

        returned = apply_standard_layout(fig, spec, title, insight)
        self.assertIs(returned, fig)
        self.assertEqual(fig.layout.font.family, FONT_FAMILY)
        self.assertEqual(fig.layout.font.size, FONT_SIZE)
        self.assertEqual(fig.layout.title.text, title)
        self.assertEqual(fig.layout.title.x, 0.0)
        self.assertEqual(fig.layout.title.font.size, TITLE_FONT_SIZE)
        self.assertEqual(fig.layout.height, FIGURE_HEIGHT)
        self.assertTrue(fig.layout.autosize)
        self.assertEqual(fig.layout.xaxis.title.text, spec.x_title)
        self.assertEqual(fig.layout.yaxis.title.text, spec.y_title)
        self.assertEqual(fig.layout.yaxis.rangemode, "tozero")
        self.assertFalse(fig.layout.showlegend)

        desc = [a for a in fig.layout.annotations if a.name == DESCRIPTION_ANNOTATION_NAME]
        self.assertEqual(len(desc), 1)
        self.assertIn("Nasıl okunur:", desc[0].text)
        self.assertIn("Özet:", desc[0].text)
        self.assertIn("Kaynak:", desc[0].text)

        # Re-applying replaces the description rather than duplicating it.
        apply_standard_layout(fig, spec, title, "Güncellenmiş özet cümlesi.")
        desc_after = [a for a in fig.layout.annotations if a.name == DESCRIPTION_ANNOTATION_NAME]
        self.assertEqual(len(desc_after), 1)
        self.assertIn("Güncellenmiş özet cümlesi.", desc_after[0].text)

    def test_legend_shown_only_for_two_or_more_traces(self) -> None:
        spec = get_chart_spec("weekly_planned_vs_actual")
        fig = go.Figure(
            [
                go.Bar(name="Planlanan (talep)", x=["2026-10-05"], y=[100], hovertemplate="%{y:.0f}<extra></extra>"),
                go.Bar(name="Gerçekleşen", x=["2026-10-05"], y=[90], hovertemplate="%{y:.0f}<extra></extra>"),
            ]
        )
        apply_standard_layout(fig, spec, spec.render_title(), "Özet metni.")
        self.assertTrue(fig.layout.showlegend)

    def test_apply_standard_layout_validation(self) -> None:
        spec = get_chart_spec("machine_downtime_rate")
        fig = go.Figure()
        with self.assertRaises(TypeError):
            apply_standard_layout({}, spec, "Başlık", "Özet")
        with self.assertRaises(TypeError):
            apply_standard_layout(fig, {}, "Başlık", "Özet")
        with self.assertRaises(ValueError):
            apply_standard_layout(fig, spec, "", "Özet")
        with self.assertRaises(ValueError):
            apply_standard_layout(fig, spec, "A" * 71, "Özet")
        with self.assertRaises(ValueError):
            apply_standard_layout(fig, spec, "Başlık", "   ")


if __name__ == "__main__":
    unittest.main()
