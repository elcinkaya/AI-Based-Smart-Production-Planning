"""
standards.py - Shared visual standards of Mini Project 6 (plan Section 3.4).

This module is the single place for every visual constant used by the
figure builders (Kişi B), the dashboard page (Kişi C) and the lint checks:

- Text and layout constants: FONT_FAMILY, font sizes, MAX_TITLE_LENGTH,
  FIGURE_HEIGHT, PLOTLY_TEMPLATE.
- Colour-blind safe palettes: MACHINE_COLORS, SERIES_COLORS,
  INCOMPLETE_DAY_COLOR (+ marker symbol, reference line style).
- Number formatting helpers: format_number, format_percent (decimal point,
  no thousands separator, ASCII minus) and the Plotly format specifiers
  that never use grouping (``:.0f``, ``:.2f``; ``:,.0f`` is forbidden).
- apply_standard_layout: applies template, font, height, autosize,
  left-aligned title, axis titles from the ChartSpec and the three-line
  description (Nasıl okunur / Özet / Kaynak) below the plot.

Rules:
- Values are never rounded here except when they are turned into text.
- No print/input, no file writing, no ``fig.show()``.
- Error messages are Turkish.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import math
import numbers
from typing import TYPE_CHECKING

import pandas as pd
import plotly.graph_objects as go

if TYPE_CHECKING:  # pragma: no cover - import only for type checkers
    from production_dashboard.chart_catalog import ChartSpec

# ---------------------------------------------------------------------------
# Text and layout constants (Section 3.4 "Düzen")
# ---------------------------------------------------------------------------

#: Font family of every text in every figure (lint code ``wrong_font``).
FONT_FAMILY: str = "Arial, sans-serif"

#: Base font size (axis labels, legend, hover, description).
FONT_SIZE: int = 12

#: Figure title font size.
TITLE_FONT_SIZE: int = 18

#: Maximum length of a rendered figure title (lint code ``title_too_long``).
MAX_TITLE_LENGTH: int = 70

#: Figure height in pixels; the width is automatic (autosize).
FIGURE_HEIGHT: int = 520

#: Plotly template of every figure.
PLOTLY_TEMPLATE: str = "plotly_white"

#: Plotly number separators: decimal point and *no* thousands separator,
#: so axis ticks read 15000 (not 15,000).
NUMBER_SEPARATORS: str = "."

#: Margins (pixels); the bottom margin leaves room for the description.
FIGURE_MARGIN: dict = {"l": 70, "r": 30, "t": 70, "b": 150}

#: Paper-relative y position of the description block (below the x axis).
DESCRIPTION_Y: float = -0.24

#: Name of the description annotation (used to replace it on re-apply).
DESCRIPTION_ANNOTATION_NAME: str = "chart_description"

#: Fixed prefixes of the three description lines (lint ``missing_description``).
HOW_TO_READ_PREFIX: str = "Nasıl okunur:"
INSIGHT_PREFIX: str = "Özet:"
SOURCE_PREFIX: str = "Kaynak:"

# ---------------------------------------------------------------------------
# Colour palettes (Section 3.4 "Renk") - colour-blind safe, single source
# ---------------------------------------------------------------------------

#: One fixed colour per machine; a machine has the same colour in all charts.
MACHINE_COLORS: dict[str, str] = {
    "M1": "#009E73",
    "M2": "#E69F00",
    "M3": "#CC79A7",
    "M4": "#D55E00",
    "M5": "#56B4E9",
}

#: Series colours: planned (talep) grey, actual blue, moving average orange.
SERIES_COLORS: dict[str, str] = {
    "planned_units": "#9AA0A6",
    "actual_units": "#0B5CAD",
    "moving_average": "#E8710A",
}

#: Marker colour of the days whose record count is below the expected count.
INCOMPLETE_DAY_COLOR: str = "#D55E00"

#: Marker symbol of the incomplete-day trace.
INCOMPLETE_DAY_SYMBOL: str = "x"

#: Reference line (e.g. %100 capacity limit) colour and dash style.
REFERENCE_LINE_COLOR: str = "#5F6368"
REFERENCE_LINE_DASH: str = "dash"

#: Capacity limit drawn on the utilization chart (percent).
CAPACITY_LIMIT_PCT: float = 100.0

#: Axis range of percentage axes that are bounded by 100 (utilization).
PERCENT_AXIS_RANGE: list[float] = [0.0, 100.0]

#: Marker opacity of the scatter chart.
SCATTER_OPACITY: float = 0.5

# ---------------------------------------------------------------------------
# Plotly format specifiers - never grouped (lint ``grouped_number_format``)
# ---------------------------------------------------------------------------

#: Hover / text format of integer quantities (units, record counts).
INTEGER_FORMAT: str = ":.0f"

#: Hover / text format of percentages and hours (two decimals).
DECIMAL_FORMAT: str = ":.2f"

#: Hover format of dates.
DATE_FORMAT: str = "|%Y-%m-%d"

#: Chart types whose value axis must start at zero.
BAR_CHART_TYPES: tuple[str, ...] = ("bar", "grouped_bar", "histogram_bar")


# ---------------------------------------------------------------------------
# Number formatting helpers (Section 3.4 "Sayı biçimi")
# ---------------------------------------------------------------------------

def _check_number(value, name: str = "value") -> float:
    """Return *value* as float after type and finiteness checks.

    Raises:
        TypeError: If value is not a real number (bool is rejected).
        ValueError: If value is NaN or infinite.
    """
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} bir sayı olmalıdır; verilen tür: {type(value).__name__}.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} sonlu bir sayı olmalıdır (NaN veya sonsuz olamaz).")
    return number


def _check_decimals(decimals) -> int:
    """Validate the number of decimals (non-negative int)."""
    if isinstance(decimals, bool) or not isinstance(decimals, numbers.Integral):
        raise TypeError("decimals bir tam sayı (int) olmalıdır.")
    if decimals < 0:
        raise ValueError("decimals negatif olamaz.")
    return int(decimals)


def format_number(value: float, decimals: int = 0) -> str:
    """Format a number for display: '2254', '7.25', '-20934'.

    Rules (MP1-MP5 report format): '.' as decimal separator, no thousands
    separator, ASCII minus, rounding only here (half-even, Python ``format``).
    A value that rounds to zero is written without a minus sign ('-0' -> '0').

    Args:
        value: Real number (int, float, NumPy scalar).
        decimals: Number of decimals (default 0).

    Returns:
        Formatted text.

    Raises:
        TypeError: If value is not a number or decimals is not an int.
        ValueError: If value is NaN/infinite or decimals is negative.
    """
    number = _check_number(value)
    places = _check_decimals(decimals)
    text = f"{number:.{places}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def format_percent(value: float, decimals: int = 2) -> str:
    """Format a percentage with the Turkish prefix sign: '%92.32', '%-3.50'.

    Args:
        value: Percentage on the 0-100 scale.
        decimals: Number of decimals (default 2).

    Returns:
        Formatted text.

    Raises:
        TypeError / ValueError: Same rules as format_number.
    """
    return "%" + format_number(value, decimals)


def get_machine_color(machine_id: str) -> str:
    """Return the fixed colour of *machine_id* from MACHINE_COLORS.

    Raises:
        TypeError: If machine_id is not a str.
        ValueError: If the machine has no colour.
    """
    if not isinstance(machine_id, str):
        raise TypeError("machine_id metin (str) olmalıdır.")
    if machine_id not in MACHINE_COLORS:
        raise ValueError(f"'{machine_id}' makinesi için tanımlı renk yok (MACHINE_COLORS).")
    return MACHINE_COLORS[machine_id]


def map_machine_colors(machine_ids) -> list[str]:
    """Return the colours of a sequence of machine ids (vectorized map).

    Args:
        machine_ids: Sequence / Series of machine id texts.

    Returns:
        List of hex colours in the same order.

    Raises:
        ValueError: If an id has no colour.
    """
    ids = pd.Series(machine_ids, dtype="object")
    colors = ids.map(MACHINE_COLORS)
    unknown = ids[colors.isna()]
    if not unknown.empty:
        names = ", ".join(sorted(unknown.astype(str).unique()))
        raise ValueError(f"Şu makineler için tanımlı renk yok (MACHINE_COLORS): {names}")
    return colors.tolist()


# ---------------------------------------------------------------------------
# Standard layout
# ---------------------------------------------------------------------------

def build_description_text(how_to_read: str, insight: str, source: str) -> str:
    """Return the three-line description shown under every figure.

    Lines: 'Nasıl okunur: ...', 'Özet: ...', 'Kaynak: ...' joined with
    ``<br>`` (Plotly line break).
    """
    return "<br>".join(
        [
            f"{HOW_TO_READ_PREFIX} {how_to_read}",
            f"{INSIGHT_PREFIX} {insight}",
            f"{SOURCE_PREFIX} {source}",
        ]
    )


def apply_standard_layout(fig: go.Figure, spec: "ChartSpec", title: str, insight: str) -> go.Figure:
    """Apply the Section 3.4 layout to *fig* and return the same figure.

    Applied settings: plotly_white template; Arial 12 font (title 18);
    height 520 px with autosize; left-aligned title; x / y axis titles from
    *spec*; no thousands separator; legend only when the figure has two or
    more traces; value axis ``rangemode='tozero'`` for bar and line charts
    (an explicit range set by the builder is kept); ``axis type`` 'date' or
    'category' from ``spec.x_kind``; one description annotation below the
    plot with three lines (Nasıl okunur / Özet / Kaynak).  Calling it again
    replaces the description instead of adding a second one.

    The figure is modified in place (the builder owns it) and returned so
    that the call can be chained; nothing is shown or written.

    Args:
        fig: Plotly figure created by a builder.
        spec: ChartSpec of the chart.
        title: Rendered title (``spec.render_title(...)``), at most 70 chars.
        insight: Summary sentence (``build_insight(...)``).

    Returns:
        The same ``go.Figure``.

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If title / insight is empty or the title is too long.
    """
    from production_dashboard.chart_catalog import ChartSpec  # avoid import cycle

    if not isinstance(fig, go.Figure):
        raise TypeError("fig bir plotly.graph_objects.Figure olmalıdır.")
    if not isinstance(spec, ChartSpec):
        raise TypeError("spec bir ChartSpec olmalıdır.")
    if not isinstance(title, str) or not isinstance(insight, str):
        raise TypeError("title ve insight metin (str) olmalıdır.")
    if not title.strip():
        raise ValueError("Grafik başlığı boş olamaz.")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(
            f"Grafik başlığı en fazla {MAX_TITLE_LENGTH} karakter olabilir "
            f"({len(title)} karakter): {title}"
        )
    if not insight.strip():
        raise ValueError("Özet cümlesi (insight) boş olamaz.")

    font = {"family": FONT_FAMILY, "size": FONT_SIZE}
    xaxis: dict = {"title": {"text": spec.x_title}, "exponentformat": "none"}
    yaxis: dict = {"title": {"text": spec.y_title}, "exponentformat": "none"}
    if spec.x_kind == "date":
        xaxis["type"] = "date"
    elif spec.x_kind == "category":
        xaxis["type"] = "category"
    if spec.chart_type in BAR_CHART_TYPES or spec.chart_type == "line":
        if fig.layout.yaxis.range is None:
            yaxis["rangemode"] = "tozero"

    kept = tuple(
        annotation
        for annotation in fig.layout.annotations
        if annotation.name != DESCRIPTION_ANNOTATION_NAME
    )
    description = go.layout.Annotation(
        name=DESCRIPTION_ANNOTATION_NAME,
        text=build_description_text(spec.how_to_read, insight, spec.source),
        xref="paper",
        yref="paper",
        x=0.0,
        y=DESCRIPTION_Y,
        xanchor="left",
        yanchor="top",
        align="left",
        showarrow=False,
        font=font,
    )

    fig.update_layout(
        template=PLOTLY_TEMPLATE,
        font=font,
        separators=NUMBER_SEPARATORS,
        height=FIGURE_HEIGHT,
        autosize=True,
        margin=dict(FIGURE_MARGIN),
        title={
            "text": title,
            "x": 0.0,
            "xanchor": "left",
            "font": {"family": FONT_FAMILY, "size": TITLE_FONT_SIZE},
        },
        showlegend=len(fig.data) >= 2,
        hoverlabel={"font": font},
        xaxis=xaxis,
        yaxis=yaxis,
        annotations=kept + (description,),
    )
    return fig


__all__ = [
    "FONT_FAMILY",
    "FONT_SIZE",
    "TITLE_FONT_SIZE",
    "MAX_TITLE_LENGTH",
    "FIGURE_HEIGHT",
    "PLOTLY_TEMPLATE",
    "NUMBER_SEPARATORS",
    "DESCRIPTION_ANNOTATION_NAME",
    "HOW_TO_READ_PREFIX",
    "INSIGHT_PREFIX",
    "SOURCE_PREFIX",
    "MACHINE_COLORS",
    "SERIES_COLORS",
    "INCOMPLETE_DAY_COLOR",
    "INCOMPLETE_DAY_SYMBOL",
    "REFERENCE_LINE_COLOR",
    "REFERENCE_LINE_DASH",
    "CAPACITY_LIMIT_PCT",
    "PERCENT_AXIS_RANGE",
    "SCATTER_OPACITY",
    "INTEGER_FORMAT",
    "DECIMAL_FORMAT",
    "DATE_FORMAT",
    "BAR_CHART_TYPES",
    "format_number",
    "format_percent",
    "get_machine_color",
    "map_machine_colors",
    "build_description_text",
    "apply_standard_layout",
]
