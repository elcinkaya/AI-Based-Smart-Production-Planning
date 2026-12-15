"""
charts.py - The six Plotly figure builders of Mini Project 6 (plan Section 5, Kişi B).

Every builder is a pure function ``(chart_data, context) -> go.Figure``:

    1. build_daily_production_figure          daily_production_trend
    2. build_machine_downtime_figure          machine_downtime_rate
    3. build_weekly_planned_vs_actual_figure  weekly_planned_vs_actual
    4. build_machine_utilization_figure       machine_capacity_utilization
    5. build_attainment_distribution_figure   attainment_distribution
    6. build_downtime_vs_attainment_figure    downtime_vs_attainment

    build_all_figures(chart_data, context) -> {chart_id: go.Figure}
        (dashboard order, CHART_IDS)

Common steps of every builder (Section 5 rules):
    - validate the input table (Section 3.3 columns) and the context,
    - ``get_chart_spec(chart_id)`` -> ChartSpec (titles, axis titles, source),
    - ``build_insight(chart_id, chart_data, context)`` -> summary sentence,
    - draw the traces from column arrays (no row loop; the only loop is the
      per-machine groupby loop of the scatter chart, allowed by Section 5),
    - finally ``apply_standard_layout`` (template, font, axis titles,
      three-line description).

Rules:
    - No KPI is computed here; values come from the build_chart_data tables
      (MP5 KPI tables) and are plotted unrounded.  Rounding happens only in
      hover templates (``:.0f`` / ``:.2f``, never grouped).
    - Colours come only from standards.py (MACHINE_COLORS, SERIES_COLORS,
      INCOMPLETE_DAY_COLOR, REFERENCE_LINE_COLOR).
    - Input tables are never modified; no file writing, no ``fig.show()``,
      no print/input.
    - Forbidden: secondary axis, pie, 3D, animation, broken (non-zero) bar axis.
    - Error messages are Turkish (TypeError for wrong types, ValueError for
      missing columns / keys, empty tables and unknown chart ids).

Author: Kişi B
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from production_dashboard.chart_catalog import (
    CHART_IDS,
    CHART_TABLE_COLUMNS,
    ChartSpec,
    get_chart_spec,
)
from production_dashboard.insights import CONTEXT_KEYS, build_insight
from production_dashboard.standards import (
    CAPACITY_LIMIT_PCT,
    DATE_FORMAT,
    DECIMAL_FORMAT,
    INCOMPLETE_DAY_COLOR,
    INCOMPLETE_DAY_SYMBOL,
    INTEGER_FORMAT,
    PERCENT_AXIS_RANGE,
    REFERENCE_LINE_COLOR,
    REFERENCE_LINE_DASH,
    SCATTER_OPACITY,
    SERIES_COLORS,
    apply_standard_layout,
    format_percent,
    get_machine_color,
    map_machine_colors,
)

# ---------------------------------------------------------------------------
# Turkish trace names (legend) - Section 3.4 / Section 5
# ---------------------------------------------------------------------------

#: Chart 1 trace names.
DAILY_ACTUAL_NAME: str = "Günlük gerçekleşen"
MOVING_AVERAGE_NAME: str = "7 günlük hareketli ortalama"
INCOMPLETE_DAY_NAME: str = "Kayıt sayısı eksik gün"

#: Chart 2 trace name.
DOWNTIME_RATE_NAME: str = "Duruş oranı"

#: Chart 3 trace names ("talep" = planned_units, Section 2).
PLANNED_NAME: str = "Planlanan (talep)"
ACTUAL_NAME: str = "Gerçekleşen"

#: Chart 4 trace name and reference line label.
UTILIZATION_NAME: str = "Kapasite kullanım oranı"
CAPACITY_LIMIT_LABEL: str = "Kapasite sınırı (" + format_percent(CAPACITY_LIMIT_PCT, 0) + ")"

#: Chart 5 trace name.
DISTRIBUTION_NAME: str = "Kayıt sayısı"

#: Legend title of the per-machine scatter chart.
MACHINE_LEGEND_TITLE: str = "Makine"

#: Turkish display names of the MP3 shift codes (hover text only).
SHIFT_LABELS: dict[str, str] = {
    "morning": "Sabah",
    "afternoon": "Öğleden sonra",
    "night": "Gece",
}

#: Bar outline used to separate the adjacent histogram bars (bargap = 0).
_HISTOGRAM_LINE = {"color": "#FFFFFF", "width": 1}

#: Hover format helpers (Plotly d3 syntax, no grouping).
_INT = INTEGER_FORMAT          # ':.0f'
_DEC = DECIMAL_FORMAT          # ':.2f'
_DATE = DATE_FORMAT            # '|%Y-%m-%d'


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _check_context(context) -> None:
    """Validate the context dictionary (date_from, date_to, expected_record_count).

    Raises:
        TypeError: If context is not a dict.
        ValueError: If a required key is missing.
    """
    if not isinstance(context, dict):
        raise TypeError("context bir sözlük (dict) olmalıdır.")
    missing = [key for key in CONTEXT_KEYS if key not in context]
    if missing:
        raise ValueError(f"context sözlüğünde eksik anahtar(lar): {', '.join(missing)}")


def _check_table(chart_id: str, chart_data) -> None:
    """Validate a chart table against the Section 3.3 contract.

    Raises:
        TypeError: If chart_data is not a DataFrame.
        ValueError: If a required column is missing or the table is empty.
    """
    if not isinstance(chart_data, pd.DataFrame):
        raise TypeError(f"'{chart_id}' grafik verisi bir pandas DataFrame olmalıdır.")
    missing = [column for column in CHART_TABLE_COLUMNS[chart_id] if column not in chart_data.columns]
    if missing:
        raise ValueError(
            f"'{chart_id}' grafik tablosunda gerekli sütun(lar) eksik: {', '.join(missing)}"
        )
    if chart_data.empty:
        raise ValueError(f"'{chart_id}' grafik tablosu boş; grafik oluşturulamaz.")


def _check_no_nan(chart_id: str, table: pd.DataFrame, columns: list[str]) -> None:
    """Raise ValueError if a column that must be complete contains NaN."""
    bad = [column for column in columns if table[column].isna().any()]
    if bad:
        raise ValueError(
            f"'{chart_id}' grafik tablosunda boş (NaN) değer olmamalıdır: {', '.join(bad)}"
        )


def _prepare(chart_id: str, chart_data, context) -> tuple[ChartSpec, str, str]:
    """Common first step of every builder.

    Validates the inputs and returns ``(spec, title, insight)``; the spec
    comes from ``get_chart_spec`` and the summary from ``build_insight``.
    """
    _check_context(context)
    _check_table(chart_id, chart_data)
    spec = get_chart_spec(chart_id)
    title = spec.render_title(**context)
    insight = build_insight(chart_id, chart_data, context)
    return spec, title, insight


def _values(series: pd.Series, dtype: str = "float64") -> np.ndarray:
    """Return a new NumPy array of *series* (never a view of the input)."""
    return series.to_numpy(dtype=dtype, copy=True)


def _texts(series: pd.Series) -> np.ndarray:
    """Return the text values of *series* as a new object array."""
    return series.astype(str).to_numpy(dtype=object, copy=True)


def _dates(series: pd.Series, chart_id: str, column: str) -> np.ndarray:
    """Return a datetime column as a new datetime64 array (TypeError otherwise)."""
    if not pd.api.types.is_datetime64_any_dtype(series):
        raise TypeError(f"'{chart_id}' tablosundaki {column} sütunu datetime64 türünde olmalıdır.")
    return series.to_numpy(copy=True)


# ---------------------------------------------------------------------------
# 1. Daily production trend (line)
# ---------------------------------------------------------------------------

def build_daily_production_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Line chart of the daily actual output and its 7-day moving average.

    Input table (daily_production_trend, Section 3.3): production_date,
    total_actual_units, actual_units_ma7, record_count, is_missing_day,
    is_incomplete_day - a complete daily range; on a missing day the two
    value columns are NaN.

    Traces:
        0. 'Günlük gerçekleşen' (lines, SERIES_COLORS['actual_units'],
           connectgaps=False)
        1. '7 günlük hareketli ortalama' (lines,
           SERIES_COLORS['moving_average'], connectgaps=False)
        2. 'Kayıt sayısı eksik gün' (markers, symbol 'x',
           INCOMPLETE_DAY_COLOR) - only when at least one day has
           is_incomplete_day True.
    Hover: date, value and record_count.  The y axis starts at zero.

    Missing days are drawn as gaps: values of rows with is_missing_day True
    are plotted as NaN even if the table carries a number.

    Raises:
        TypeError: Wrong input types or production_date is not datetime64.
        ValueError: Missing column / context key, empty table, duplicate or
            non-consecutive dates.
    """
    chart_id = "daily_production_trend"
    spec, title, insight = _prepare(chart_id, chart_data, context)

    dates = _dates(chart_data["production_date"], chart_id, "production_date")
    day_steps = np.diff(dates.astype("datetime64[D]").astype("int64"))
    if np.any(day_steps != 1):
        raise ValueError(
            f"'{chart_id}' tablosu artan sırada, tekrarsız ve eksiksiz günlük bir tarih "
            "aralığı olmalıdır (eksik günler NaN değerli satır olarak yer almalıdır)."
        )

    is_missing = _values(chart_data["is_missing_day"].fillna(False), "bool")
    is_incomplete = _values(chart_data["is_incomplete_day"].fillna(False), "bool")
    actual = np.where(is_missing, np.nan, _values(chart_data["total_actual_units"]))
    moving_average = np.where(is_missing, np.nan, _values(chart_data["actual_units_ma7"]))
    record_count = _values(chart_data["record_count"].fillna(0), "int64")
    expected = int(context["expected_record_count"])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=actual,
            mode="lines",
            name=DAILY_ACTUAL_NAME,
            line={"color": SERIES_COLORS["actual_units"], "width": 2},
            connectgaps=False,
            customdata=record_count,
            hovertemplate=(
                "Tarih: %{x" + _DATE + "}<br>"
                "Günlük gerçekleşen: %{y" + _INT + "} adet<br>"
                "Kayıt sayısı: %{customdata" + _INT + "}<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=moving_average,
            mode="lines",
            name=MOVING_AVERAGE_NAME,
            line={"color": SERIES_COLORS["moving_average"], "width": 2},
            connectgaps=False,
            customdata=record_count,
            hovertemplate=(
                "Tarih: %{x" + _DATE + "}<br>"
                "7 günlük hareketli ortalama: %{y" + _DEC + "} adet/gün<br>"
                "Kayıt sayısı: %{customdata" + _INT + "}<extra></extra>"
            ),
        )
    )
    if is_incomplete.any():
        fig.add_trace(
            go.Scatter(
                x=dates[is_incomplete],
                y=actual[is_incomplete],
                mode="markers",
                name=INCOMPLETE_DAY_NAME,
                marker={
                    "color": INCOMPLETE_DAY_COLOR,
                    "symbol": INCOMPLETE_DAY_SYMBOL,
                    "size": 9,
                },
                customdata=record_count[is_incomplete],
                hovertemplate=(
                    "Tarih: %{x" + _DATE + "}<br>"
                    "Günlük gerçekleşen: %{y" + _INT + "} adet<br>"
                    "Kayıt sayısı: %{customdata" + _INT + "} "
                    f"(beklenen {expected})<extra></extra>"
                ),
            )
        )
    fig.update_layout(xaxis={"tickformat": "%Y-%m-%d"}, hovermode="closest")
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# 2. Machine downtime rate (bar)
# ---------------------------------------------------------------------------

def build_machine_downtime_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Bar chart of downtime_rate_pct per machine (alphabetical machine_id).

    Input table (machine_downtime_rate, Section 3.3): machine_id,
    downtime_rate_pct (= 100 - availability_pct, prepared by
    build_chart_data), total_downtime_hours, record_count.

    One bar trace; every bar has its MACHINE_COLORS colour; the hover shows
    total_downtime_hours and record_count; the y axis starts at zero.

    Raises:
        TypeError: Wrong input types.
        ValueError: Missing column / context key, empty table, NaN values or
            a machine without a palette colour.
    """
    chart_id = "machine_downtime_rate"
    spec, title, insight = _prepare(chart_id, chart_data, context)
    _check_no_nan(chart_id, chart_data, CHART_TABLE_COLUMNS[chart_id])

    table = chart_data.assign(_machine=chart_data["machine_id"].astype(str)).sort_values(
        "_machine", kind="mergesort"
    )
    machines = _texts(table["_machine"])
    customdata = np.column_stack(
        [_values(table["total_downtime_hours"]), _values(table["record_count"])]
    )

    fig = go.Figure(
        go.Bar(
            x=machines,
            y=_values(table["downtime_rate_pct"]),
            name=DOWNTIME_RATE_NAME,
            marker={"color": map_machine_colors(machines)},
            customdata=customdata,
            hovertemplate=(
                "Makine: %{x}<br>"
                "Duruş oranı: %%{y" + _DEC + "}<br>"
                "Toplam duruş: %{customdata[0]" + _DEC + "} saat<br>"
                "Kayıt sayısı: %{customdata[1]" + _INT + "}<extra></extra>"
            ),
        )
    )
    fig.update_layout(xaxis={"categoryorder": "array", "categoryarray": machines.tolist()})
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# 3. Weekly planned (demand) vs actual (grouped bar)
# ---------------------------------------------------------------------------

def build_weekly_planned_vs_actual_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Grouped (side-by-side) bars of planned vs actual units per complete week.

    Input table (weekly_planned_vs_actual, Section 3.3): week_start,
    total_planned_units, total_actual_units, attainment_pct, record_count -
    complete weeks only, ascending week_start (filtered by build_chart_data).

    Traces: 'Planlanan (talep)' (grey) and 'Gerçekleşen' (blue),
    ``barmode='group'``, one y axis starting at zero; the hover shows
    attainment_pct and record_count.

    Raises:
        TypeError: Wrong input types or week_start is not datetime64.
        ValueError: Missing column / context key, empty table or NaN values.
    """
    chart_id = "weekly_planned_vs_actual"
    spec, title, insight = _prepare(chart_id, chart_data, context)
    _check_no_nan(chart_id, chart_data, CHART_TABLE_COLUMNS[chart_id])
    _dates(chart_data["week_start"], chart_id, "week_start")

    table = chart_data.sort_values("week_start", kind="mergesort")
    weeks = table["week_start"].to_numpy(copy=True)
    customdata = np.column_stack(
        [_values(table["attainment_pct"]), _values(table["record_count"])]
    )
    hover_tail = (
        "Gerçekleşme oranı: %%{customdata[0]" + _DEC + "}<br>"
        "Kayıt sayısı: %{customdata[1]" + _INT + "}<extra></extra>"
    )

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=weeks,
            y=_values(table["total_planned_units"]),
            name=PLANNED_NAME,
            marker={"color": SERIES_COLORS["planned_units"]},
            customdata=customdata,
            hovertemplate=(
                "Hafta başlangıcı: %{x" + _DATE + "}<br>"
                "Planlanan (talep): %{y" + _INT + "} adet<br>" + hover_tail
            ),
        )
    )
    fig.add_trace(
        go.Bar(
            x=weeks,
            y=_values(table["total_actual_units"]),
            name=ACTUAL_NAME,
            marker={"color": SERIES_COLORS["actual_units"]},
            customdata=customdata,
            hovertemplate=(
                "Hafta başlangıcı: %{x" + _DATE + "}<br>"
                "Gerçekleşen: %{y" + _INT + "} adet<br>" + hover_tail
            ),
        )
    )
    fig.update_layout(barmode="group", xaxis={"tickformat": "%Y-%m-%d"})
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# 4. Machine capacity utilization (bar, descending, %100 reference line)
# ---------------------------------------------------------------------------

def build_machine_utilization_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Descending bar chart of capacity_utilization_pct with a %100 limit line.

    Input table (machine_capacity_utilization, Section 3.3): machine_id,
    capacity_utilization_pct, total_actual_units - descending utilization.

    One bar trace in machine colours, drawn in descending order (ties by
    machine_id); y axis ``range=[0, 100]`` (Section 3.4 percentage axis);
    a dashed horizontal reference line at %100 labelled 'Kapasite sınırı'.
    If a machine exceeds %100 the upper bound is raised to that value so
    the bar is not clipped (the axis still starts at zero).

    Raises:
        TypeError: Wrong input types.
        ValueError: Missing column / context key, empty table, NaN values or
            a machine without a palette colour.
    """
    chart_id = "machine_capacity_utilization"
    spec, title, insight = _prepare(chart_id, chart_data, context)
    _check_no_nan(chart_id, chart_data, CHART_TABLE_COLUMNS[chart_id])

    table = chart_data.assign(_machine=chart_data["machine_id"].astype(str)).sort_values(
        ["capacity_utilization_pct", "_machine"], ascending=[False, True], kind="mergesort"
    )
    machines = _texts(table["_machine"])
    utilization = _values(table["capacity_utilization_pct"])
    y_range = [PERCENT_AXIS_RANGE[0], max(PERCENT_AXIS_RANGE[1], float(utilization.max()))]

    fig = go.Figure(
        go.Bar(
            x=machines,
            y=utilization,
            name=UTILIZATION_NAME,
            marker={"color": map_machine_colors(machines)},
            customdata=_values(table["total_actual_units"]),
            hovertemplate=(
                "Makine: %{x}<br>"
                "Kapasite kullanım oranı: %%{y" + _DEC + "}<br>"
                "Gerçekleşen üretim: %{customdata" + _INT + "} adet<extra></extra>"
            ),
        )
    )
    fig.add_hline(
        y=CAPACITY_LIMIT_PCT,
        line={"color": REFERENCE_LINE_COLOR, "dash": REFERENCE_LINE_DASH, "width": 2},
        annotation_text=CAPACITY_LIMIT_LABEL,
        annotation_position="bottom right",
        annotation_font={"color": REFERENCE_LINE_COLOR},
    )
    fig.update_layout(
        xaxis={"categoryorder": "array", "categoryarray": machines.tolist()},
        yaxis={"range": y_range},
    )
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# 5. Attainment distribution (histogram drawn as bars)
# ---------------------------------------------------------------------------

def build_attainment_distribution_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Histogram-style bar chart of the prepared attainment bins.

    Input table (attainment_distribution, Section 3.3): bin_start, bin_end,
    bin_label, record_count - width-5 bins counted by build_chart_data with
    ``numpy.histogram`` (Plotly's own histogram is not used so the counts
    stay testable).

    One bar trace: bin_label on the (category) x axis in bin_start order,
    record_count as height, ``bargap=0``, colour SERIES_COLORS['actual_units'];
    the hover shows the bin interval and the count; the y axis starts at 0.

    Raises:
        TypeError: Wrong input types.
        ValueError: Missing column / context key, empty table, NaN values or
            negative counts.
    """
    chart_id = "attainment_distribution"
    spec, title, insight = _prepare(chart_id, chart_data, context)
    _check_no_nan(chart_id, chart_data, CHART_TABLE_COLUMNS[chart_id])
    if (chart_data["record_count"] < 0).any():
        raise ValueError(f"'{chart_id}' tablosunda record_count negatif olamaz.")

    table = chart_data.sort_values("bin_start", kind="mergesort")
    labels = _texts(table["bin_label"])
    customdata = np.column_stack([_values(table["bin_start"]), _values(table["bin_end"])])

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=_values(table["record_count"], "int64"),
            name=DISTRIBUTION_NAME,
            marker={"color": SERIES_COLORS["actual_units"], "line": dict(_HISTOGRAM_LINE)},
            customdata=customdata,
            hovertemplate=(
                "Gerçekleşme aralığı: %%{customdata[0]" + _INT + "} – "
                "%%{customdata[1]" + _INT + "}<br>"
                "Kayıt sayısı: %{y" + _INT + "}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        bargap=0,
        xaxis={"type": "category", "categoryorder": "array", "categoryarray": labels.tolist()},
    )
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# 6. Downtime vs attainment (scatter, one trace per machine)
# ---------------------------------------------------------------------------

def build_downtime_vs_attainment_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Scatter chart of downtime_hours vs attainment_pct, one trace per machine.

    Input table (downtime_vs_attainment, Section 3.3): record_id, machine_id,
    shift, downtime_hours, attainment_pct - one row per clean record,
    record_id ascending.

    One marker trace per machine (alphabetical machine_id), colour from
    MACHINE_COLORS with opacity SCATTER_OPACITY (0.5); points keep the
    record_id order inside a machine.  Hover: record_id, shift (Turkish
    label), downtime_hours, attainment_pct.  The loop over the groupby
    result is the only loop allowed by Section 5.

    Raises:
        TypeError: Wrong input types.
        ValueError: Missing column / context key, empty table, missing
            machine_id or a machine without a palette colour.
    """
    chart_id = "downtime_vs_attainment"
    spec, title, insight = _prepare(chart_id, chart_data, context)
    _check_no_nan(chart_id, chart_data, ["record_id", "machine_id"])

    table = chart_data.assign(
        _machine=chart_data["machine_id"].astype(str),
        _shift=chart_data["shift"].astype(str).map(SHIFT_LABELS).fillna(
            chart_data["shift"].astype(str)
        ),
    ).sort_values("record_id", kind="mergesort")
    map_machine_colors(table["_machine"].unique())  # Turkish ValueError for unknown ids

    fig = go.Figure()
    for machine_id, group in table.groupby("_machine", sort=True):
        customdata = np.column_stack(
            [_values(group["record_id"], "int64").astype(object), _texts(group["_shift"])]
        )
        fig.add_trace(
            go.Scatter(
                x=_values(group["downtime_hours"]),
                y=_values(group["attainment_pct"]),
                mode="markers",
                name=machine_id,
                legendgroup=machine_id,
                marker={
                    "color": get_machine_color(machine_id),
                    "opacity": SCATTER_OPACITY,
                    "size": 8,
                },
                customdata=customdata,
                hovertemplate=(
                    f"Makine: {machine_id}<br>"
                    "Kayıt no: %{customdata[0]}<br>"
                    "Vardiya: %{customdata[1]}<br>"
                    "Duruş süresi: %{x" + _DEC + "} saat<br>"
                    "Gerçekleşme oranı: %%{y" + _DEC + "}<extra></extra>"
                ),
            )
        )
    fig.update_layout(legend={"title": {"text": MACHINE_LEGEND_TITLE}}, hovermode="closest")
    return apply_standard_layout(fig, spec, title, insight)


# ---------------------------------------------------------------------------
# Registry and build_all_figures
# ---------------------------------------------------------------------------

#: Figure builder of every chart_id, in dashboard order (CHART_IDS).
FIGURE_BUILDERS: dict[str, Callable[[pd.DataFrame, dict], go.Figure]] = {
    "daily_production_trend": build_daily_production_figure,
    "machine_downtime_rate": build_machine_downtime_figure,
    "weekly_planned_vs_actual": build_weekly_planned_vs_actual_figure,
    "machine_capacity_utilization": build_machine_utilization_figure,
    "attainment_distribution": build_attainment_distribution_figure,
    "downtime_vs_attainment": build_downtime_vs_attainment_figure,
}


def build_figure(chart_id: str, chart_data: pd.DataFrame, context: dict) -> go.Figure:
    """Build the figure of one chart_id (dispatch to FIGURE_BUILDERS).

    Raises:
        TypeError: If chart_id is not a str (or the builder rejects a type).
        ValueError: If chart_id is unknown (or the builder rejects the data).
    """
    get_chart_spec(chart_id)  # TypeError / Turkish ValueError for unknown ids
    return FIGURE_BUILDERS[chart_id](chart_data, context)


def build_all_figures(chart_data: dict, context: dict) -> dict:
    """Build the six figures from the build_chart_data tables.

    Args:
        chart_data: ``{chart_id: DataFrame}`` - output of
            ``data_access.build_chart_data`` (all six chart ids, Section 3.3
            columns).  Not modified.
        context: ``{'date_from', 'date_to', 'expected_record_count'}`` (e.g.
            ``data_access.build_chart_context``).

    Returns:
        ``{chart_id: go.Figure}`` in dashboard order (CHART_IDS).

    Raises:
        TypeError: If chart_data / context is not a dict or a table is not a
            DataFrame.
        ValueError: If a chart_id is missing or unknown, a context key or a
            column is missing, or a table is empty.
    """
    if not isinstance(chart_data, dict):
        raise TypeError("chart_data bir sözlük (dict) olmalıdır (build_chart_data çıktısı).")
    _check_context(context)
    unknown = [str(key) for key in chart_data if key not in FIGURE_BUILDERS]
    if unknown:
        raise ValueError(
            f"Bilinmeyen chart_id: {', '.join(unknown)}. Geçerli değerler: {', '.join(CHART_IDS)}."
        )
    missing = [chart_id for chart_id in CHART_IDS if chart_id not in chart_data]
    if missing:
        raise ValueError(f"chart_data sözlüğünde eksik grafik tablosu: {', '.join(missing)}")
    return {
        chart_id: FIGURE_BUILDERS[chart_id](chart_data[chart_id], context)
        for chart_id in CHART_IDS
    }


__all__ = [
    "DAILY_ACTUAL_NAME",
    "MOVING_AVERAGE_NAME",
    "INCOMPLETE_DAY_NAME",
    "DOWNTIME_RATE_NAME",
    "PLANNED_NAME",
    "ACTUAL_NAME",
    "UTILIZATION_NAME",
    "CAPACITY_LIMIT_LABEL",
    "DISTRIBUTION_NAME",
    "MACHINE_LEGEND_TITLE",
    "SHIFT_LABELS",
    "FIGURE_BUILDERS",
    "build_daily_production_figure",
    "build_machine_downtime_figure",
    "build_weekly_planned_vs_actual_figure",
    "build_machine_utilization_figure",
    "build_attainment_distribution_figure",
    "build_downtime_vs_attainment_figure",
    "build_figure",
    "build_all_figures",
]
