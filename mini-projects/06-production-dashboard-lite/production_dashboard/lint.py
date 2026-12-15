"""
lint.py - Automatic visual standards check (plan Section 3.6).

``lint_figure(fig, spec)`` checks a Plotly figure against the rules of
Sections 3.4 and 3.6 and returns the list of issue codes in the Section 3.6
table order.  A compliant figure returns ``[]``.

Issue codes (in table order):
    1. ``missing_title``           - no title (None or blank)
    2. ``title_too_long``          - title longer than 70 characters
    3. ``missing_axis_title``      - x or y axis has no title
    4. ``missing_unit``            - numeric axis title does not end with (unit)
    5. ``bar_axis_not_zero_based`` - bar chart y axis does not start at 0
    6. ``secondary_axis_used``     - figure defines or uses yaxis2
    7. ``missing_legend_name``     - >= 2 traces and at least one has no name
    8. ``missing_description``     - no annotation with "Nasıl okunur" and "Kaynak:"
    9. ``grouped_number_format``   - thousands grouping (":," or ",") in hover / axis format
   10. ``wrong_font``              - font family is not Arial
   11. ``gaps_connected``          - line trace does not set connectgaps=False
   12. ``missing_hover_template``  - a trace has no hovertemplate

Input figures are never modified.  No print/input; error messages are Turkish.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import re

import plotly.graph_objects as go

from production_dashboard.chart_catalog import ChartSpec, has_unit
from production_dashboard.standards import (
    BAR_CHART_TYPES,
    MAX_TITLE_LENGTH,
    SOURCE_PREFIX,
)

#: All lint issue codes in the Section 3.6 table order.
LINT_CODES: tuple[str, ...] = (
    "missing_title",
    "title_too_long",
    "missing_axis_title",
    "missing_unit",
    "bar_axis_not_zero_based",
    "secondary_axis_used",
    "missing_legend_name",
    "missing_description",
    "grouped_number_format",
    "wrong_font",
    "gaps_connected",
    "missing_hover_template",
)

#: Substring required in the description annotation (Section 3.6).
_HOW_TO_READ_TOKEN: str = "Nasıl okunur"

#: Pattern detecting thousands grouping in hovertemplate (e.g. ":,.0f", ":,.2f").
_HOVER_GROUPING_PATTERN = re.compile(r":[^}]*,")


# ---------------------------------------------------------------------------
# Internal check helpers
# ---------------------------------------------------------------------------

def _get_text(value) -> str:
    """Return stripped text from a Plotly title/string value or ''."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    text = getattr(value, "text", None)
    return text.strip() if isinstance(text, str) else ""


def _has_grouped_tickformat(tickformat) -> bool:
    """Return True if an axis tickformat enables thousands grouping (',')."""
    if not isinstance(tickformat, str) or not tickformat:
        return False
    # Date format strings contain '%' (e.g. '%b %d, %Y'); ignore those.
    if "%" in tickformat:
        return False
    return "," in tickformat


def _has_grouped_number_format(fig: go.Figure, layout_json: dict) -> bool:
    """Check hovertemplates and axis tickformats for thousands grouping."""
    for axis_key in ("xaxis", "yaxis", "xaxis2", "yaxis2"):
        axis_dict = layout_json.get(axis_key)
        if isinstance(axis_dict, dict) and _has_grouped_tickformat(axis_dict.get("tickformat")):
            return True
    for trace in fig.data:
        template = getattr(trace, "hovertemplate", None)
        if isinstance(template, str) and _HOVER_GROUPING_PATTERN.search(template):
            return True
    return False


def _is_bar_axis_zero_based(fig: go.Figure, spec: ChartSpec) -> bool:
    """Return True if a bar chart's y axis starts at zero (or is not a bar chart)."""
    is_bar = spec.chart_type in BAR_CHART_TYPES or any(
        getattr(trace, "type", None) == "bar" for trace in fig.data
    )
    if not is_bar:
        return True

    yaxis = fig.layout.yaxis
    y_range = yaxis.range
    if y_range is not None and len(y_range) >= 2:
        try:
            low = float(y_range[0])
            high = float(y_range[1])
        except (TypeError, ValueError):
            return False
        return min(low, high) == 0.0

    # No explicit range: rangemode='tozero' guarantees a zero baseline.
    return yaxis.rangemode == "tozero"


def _uses_secondary_axis(fig: go.Figure, layout_json: dict) -> bool:
    """Return True if yaxis2 is configured in layout or referenced by any trace."""
    if "yaxis2" in layout_json and layout_json["yaxis2"]:
        return True
    for trace in fig.data:
        yaxis_ref = getattr(trace, "yaxis", None)
        if isinstance(yaxis_ref, str) and yaxis_ref != "y":
            return True
    return False


def _has_missing_legend_name(fig: go.Figure) -> bool:
    """Return True when there are >= 2 traces and at least one lacks a name."""
    if len(fig.data) < 2:
        return False
    for trace in fig.data:
        name = getattr(trace, "name", None)
        if not isinstance(name, str) or not name.strip():
            return True
    return False


def _has_description(fig: go.Figure) -> bool:
    """Return True if any annotation contains both 'Nasıl okunur' and 'Kaynak:'."""
    for annotation in fig.layout.annotations or ():
        text = getattr(annotation, "text", None)
        if isinstance(text, str) and _HOW_TO_READ_TOKEN in text and SOURCE_PREFIX in text:
            return True
    return False


def _is_arial_font(fig: go.Figure) -> bool:
    """Return True if the figure layout font family specifies Arial."""
    family = fig.layout.font.family if fig.layout.font is not None else None
    if not isinstance(family, str) or not family.strip():
        return False
    first_family = family.split(",")[0].strip().strip("'\"").lower()
    return first_family == "arial"


def _has_gaps_connected(fig: go.Figure, spec: ChartSpec) -> bool:
    """Return True if a line trace does not explicitly set connectgaps=False."""
    if spec.chart_type != "line":
        return False
    for trace in fig.data:
        if getattr(trace, "type", None) != "scatter":
            continue
        mode = getattr(trace, "mode", None)
        # Default scatter mode in Plotly includes lines when mode is None.
        is_line_trace = mode is None or "lines" in str(mode)
        if is_line_trace and getattr(trace, "connectgaps", None) is not False:
            return True
    return False


def _has_missing_hover_template(fig: go.Figure) -> bool:
    """Return True if any trace has an empty or missing hovertemplate."""
    for trace in fig.data:
        template = getattr(trace, "hovertemplate", None)
        if not isinstance(template, str) or not template.strip():
            return True
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def lint_figure(fig: go.Figure, spec: ChartSpec) -> list[str]:
    """Validate *fig* against the Mini Project 6 visual standards (Section 3.6).

    Checks are evaluated in the Section 3.6 table order and each triggered
    issue code appears at most once.  A compliant figure returns ``[]``.
    The input figure is never modified.

    Args:
        fig: Plotly ``go.Figure`` to validate.
        spec: ``ChartSpec`` describing the expected chart metadata and axis
            kinds.

    Returns:
        List of issue codes from ``LINT_CODES`` (empty if clean).

    Raises:
        TypeError: If *fig* is not a ``go.Figure`` or *spec* is not a
            ``ChartSpec``.
    """
    if not isinstance(fig, go.Figure):
        raise TypeError("fig bir plotly.graph_objects.Figure olmalıdır.")
    if not isinstance(spec, ChartSpec):
        raise TypeError("spec bir ChartSpec olmalıdır.")

    issues: list[str] = []
    layout_json = fig.layout.to_plotly_json()

    # 1. missing_title / 2. title_too_long
    title_text = _get_text(fig.layout.title)
    if not title_text:
        issues.append("missing_title")
    elif len(title_text) > MAX_TITLE_LENGTH:
        issues.append("title_too_long")

    # 3. missing_axis_title / 4. missing_unit
    x_title = _get_text(fig.layout.xaxis.title)
    y_title = _get_text(fig.layout.yaxis.title)
    if not x_title or not y_title:
        issues.append("missing_axis_title")

    unit_missing = False
    if y_title and not has_unit(y_title):
        unit_missing = True
    if spec.x_kind == "numeric" and x_title and not has_unit(x_title):
        unit_missing = True
    if unit_missing:
        issues.append("missing_unit")

    # 5. bar_axis_not_zero_based
    if not _is_bar_axis_zero_based(fig, spec):
        issues.append("bar_axis_not_zero_based")

    # 6. secondary_axis_used
    if _uses_secondary_axis(fig, layout_json):
        issues.append("secondary_axis_used")

    # 7. missing_legend_name
    if _has_missing_legend_name(fig):
        issues.append("missing_legend_name")

    # 8. missing_description
    if not _has_description(fig):
        issues.append("missing_description")

    # 9. grouped_number_format
    if _has_grouped_number_format(fig, layout_json):
        issues.append("grouped_number_format")

    # 10. wrong_font
    if not _is_arial_font(fig):
        issues.append("wrong_font")

    # 11. gaps_connected
    if _has_gaps_connected(fig, spec):
        issues.append("gaps_connected")

    # 12. missing_hover_template
    if _has_missing_hover_template(fig):
        issues.append("missing_hover_template")

    return issues


__all__ = [
    "LINT_CODES",
    "lint_figure",
]
