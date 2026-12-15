# production_dashboard package - public exports managed by Kişi C.
"""
production_dashboard - Plotly dashboard layer of Mini Project 06.

Data flow (plan Section 3.1):

    MP5 pipeline (only if needed) -> data/*.csv -> load_dashboard_data
      -> build_chart_data (6 tables) -> build_all_figures (6 figures)
      -> lint_figure (all clean) -> dashboard.html + charts/*.html
      + charts_json/*.json + lint_report.csv

Modules and owners:
    standards, chart_catalog, data_access, insights, lint  (Kişi A)
    charts                                                 (Kişi B)
    dashboard, export                                      (Kişi C)

Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

# Standards, catalog, data access, insights and lint (Kişi A)
from production_dashboard.standards import (
    FIGURE_HEIGHT,
    FONT_FAMILY,
    INCOMPLETE_DAY_COLOR,
    MACHINE_COLORS,
    MAX_TITLE_LENGTH,
    SERIES_COLORS,
    apply_standard_layout,
    format_number,
    format_percent,
)
from production_dashboard.chart_catalog import (
    CHART_IDS,
    CHART_SPECS,
    CHART_TABLE_COLUMNS,
    REQUIRED_CHART_IDS,
    ChartSpec,
    get_chart_spec,
)
from production_dashboard.data_access import (
    build_chart_context,
    build_chart_data,
    load_dashboard_data,
    prepare_input_data,
)
from production_dashboard.insights import build_insight
from production_dashboard.lint import LINT_CODES, lint_figure

# Figure builders (Kişi B)
from production_dashboard.charts import (
    FIGURE_BUILDERS,
    build_all_figures,
    build_attainment_distribution_figure,
    build_daily_production_figure,
    build_downtime_vs_attainment_figure,
    build_figure,
    build_machine_downtime_figure,
    build_machine_utilization_figure,
    build_weekly_planned_vs_actual_figure,
)

# Dashboard page, export and pipeline (Kişi C)
from production_dashboard.dashboard import (
    build_dashboard_html,
    build_summary_tiles,
    chart_div_id,
    save_dashboard,
)
from production_dashboard.export import (
    build_dashboard_state,
    export_figures_html,
    export_figures_json,
    lint_all_figures,
    run_dashboard_pipeline,
    save_lint_report,
)

__all__ = [
    # Standards
    "FONT_FAMILY",
    "MAX_TITLE_LENGTH",
    "FIGURE_HEIGHT",
    "MACHINE_COLORS",
    "SERIES_COLORS",
    "INCOMPLETE_DAY_COLOR",
    "format_number",
    "format_percent",
    "apply_standard_layout",
    # Catalog
    "ChartSpec",
    "CHART_SPECS",
    "CHART_IDS",
    "REQUIRED_CHART_IDS",
    "CHART_TABLE_COLUMNS",
    "get_chart_spec",
    # Data access
    "prepare_input_data",
    "load_dashboard_data",
    "build_chart_data",
    "build_chart_context",
    # Insights and lint
    "build_insight",
    "LINT_CODES",
    "lint_figure",
    # Figure builders
    "FIGURE_BUILDERS",
    "build_daily_production_figure",
    "build_machine_downtime_figure",
    "build_weekly_planned_vs_actual_figure",
    "build_machine_utilization_figure",
    "build_attainment_distribution_figure",
    "build_downtime_vs_attainment_figure",
    "build_figure",
    "build_all_figures",
    # Dashboard and export
    "build_summary_tiles",
    "build_dashboard_html",
    "save_dashboard",
    "chart_div_id",
    "export_figures_html",
    "export_figures_json",
    "save_lint_report",
    "lint_all_figures",
    "build_dashboard_state",
    "run_dashboard_pipeline",
]
