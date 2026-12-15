"""
export.py - HTML / JSON export, lint report and the end-to-end pipeline (plan Section 5, Kişi C).

Functions:
    export_figures_html(figures, out_dir) -> list[str]
        One HTML file per chart (``<chart_id>.html``) with
        ``include_plotlyjs='directory'``: every file references the shared
        ``plotly.min.js`` written once next to them (offline, no CDN).
    export_figures_json(figures, out_dir) -> list[str]
        One JSON file per chart (``<chart_id>.json``) = ``fig.to_json()``,
        loadable with ``plotly.io.from_json`` (MP19 Streamlit / MP21 FastAPI).
    save_lint_report(path, lint_results) -> None
        CSV with the columns chart_id, issue (header only when clean).
    lint_all_figures(figures) -> dict
        ``{chart_id: lint_figure(fig, spec)}`` in dashboard order.
    run_dashboard_pipeline(data_dir, out_dir, force=False) -> dict
        prepare -> load -> chart data -> figures -> lint (ValueError with the
        issue list if any figure is not clean, before ANY file is written)
        -> dashboard.html + charts/*.html + charts_json/*.json +
        lint_report.csv.

Output layout (Section 4):
    <out_dir>/dashboard.html          single file, Plotly.js embedded once
    <out_dir>/charts/<chart_id>.html  + charts/plotly.min.js
    <out_dir>/charts_json/<chart_id>.json
    <out_dir>/lint_report.csv         chart_id, issue

Rules: deterministic file names and div ids (``chart-<chart_id>``), files
are written as UTF-8, figures are not modified, no print/input, Turkish
error messages.

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import csv
import os

import plotly.graph_objects as go

from factory_model.serialization import load_factory_json
from production_dashboard.chart_catalog import get_chart_spec
from production_dashboard.charts import build_all_figures
from production_dashboard.dashboard import (
    PLOTLY_CONFIG,
    build_dashboard_html,
    chart_div_id,
    check_figures,
    save_dashboard,
)
from production_dashboard.data_access import (
    build_chart_context,
    build_chart_data,
    load_dashboard_data,
    prepare_input_data,
)
from production_dashboard.lint import lint_figure
from production_dashboard.standards import FIGURE_HEIGHT

# ---------------------------------------------------------------------------
# File and folder names (Section 4)
# ---------------------------------------------------------------------------

#: Dashboard page file name.
DASHBOARD_FILENAME: str = "dashboard.html"

#: Folder of the per-chart HTML files.
CHARTS_HTML_DIRNAME: str = "charts"

#: Folder of the per-chart JSON files.
CHARTS_JSON_DIRNAME: str = "charts_json"

#: Lint report file name.
LINT_REPORT_FILENAME: str = "lint_report.csv"

#: Columns of the lint report.
LINT_REPORT_COLUMNS: list[str] = ["chart_id", "issue"]

#: Shared Plotly.js file written by ``include_plotlyjs='directory'``.
PLOTLY_JS_FILENAME: str = "plotly.min.js"

#: Name of the MP2 factory file inside data_dir.
FACTORY_FILENAME: str = "sample_factory.json"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_dir(value, name: str) -> str:
    """Return a folder path as str after type / emptiness checks."""
    if not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{name} metin (str) olmalıdır.")
    folder = str(os.fspath(value))
    if not folder.strip():
        raise ValueError(f"{name} boş olamaz.")
    return folder


def _write_text(path: str, text: str) -> None:
    """Write UTF-8 text with LF line endings (deterministic bytes)."""
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


# ---------------------------------------------------------------------------
# Public API - exports
# ---------------------------------------------------------------------------

def export_figures_html(figures: dict, out_dir: str) -> list[str]:
    """Write one standalone HTML file per figure into *out_dir*.

    Each file is ``<chart_id>.html`` with div id ``chart-<chart_id>`` and
    ``include_plotlyjs='directory'`` (the page loads ``plotly.min.js`` from
    the same folder, so it works offline).  Plotly writes
    ``plotly.min.js`` into *out_dir* once.

    Args:
        figures: ``{chart_id: go.Figure}`` (any subset of CHART_IDS).
        out_dir: Target folder (created when missing).

    Returns:
        Paths of the written chart HTML files in dashboard order
        (plotly.min.js is not listed).

    Raises:
        TypeError: If figures / out_dir has a wrong type.
        ValueError: If figures is empty, a chart id is unknown or out_dir is
            empty.
    """
    chart_ids = check_figures(figures, require_all=False)
    folder = _check_dir(out_dir, "out_dir")
    os.makedirs(folder, exist_ok=True)
    paths = []
    for chart_id in chart_ids:
        path = os.path.join(folder, f"{chart_id}.html")
        figures[chart_id].write_html(
            path,
            include_plotlyjs="directory",
            include_mathjax=False,
            full_html=True,
            div_id=chart_div_id(chart_id),
            config=dict(PLOTLY_CONFIG),
            default_width="100%",
            default_height=f"{FIGURE_HEIGHT}px",
            validate=True,
        )
        paths.append(path)
    return paths


def export_figures_json(figures: dict, out_dir: str) -> list[str]:
    """Write ``fig.to_json()`` of every figure to ``<chart_id>.json``.

    The files are valid Plotly figure JSON (``plotly.io.from_json``), the
    format used later by MP19 (Streamlit) and MP21 (FastAPI).

    Args:
        figures: ``{chart_id: go.Figure}`` (any subset of CHART_IDS).
        out_dir: Target folder (created when missing).

    Returns:
        Paths of the written JSON files in dashboard order.

    Raises:
        TypeError / ValueError: Same rules as export_figures_html.
    """
    chart_ids = check_figures(figures, require_all=False)
    folder = _check_dir(out_dir, "out_dir")
    os.makedirs(folder, exist_ok=True)
    paths = []
    for chart_id in chart_ids:
        path = os.path.join(folder, f"{chart_id}.json")
        _write_text(path, figures[chart_id].to_json(validate=True))
        paths.append(path)
    return paths


def _check_lint_results(lint_results) -> None:
    """Validate a ``{chart_id: [issue, ...]}`` dictionary."""
    if not isinstance(lint_results, dict):
        raise TypeError("lint_results bir sözlük (dict) olmalıdır ({chart_id: [sorun kodu]}).")
    for chart_id, issues in lint_results.items():
        get_chart_spec(chart_id)  # TypeError / ValueError for unknown ids
        if not isinstance(issues, (list, tuple)) or not all(isinstance(i, str) for i in issues):
            raise TypeError(f"'{chart_id}' için lint sonucu metin listesi olmalıdır.")


def save_lint_report(path: str, lint_results: dict) -> None:
    """Write the lint report CSV (UTF-8): columns chart_id, issue.

    One row per (chart_id, issue) in the given order; a clean result
    (all lists empty) produces a file with only the header line.

    Args:
        path: Target CSV path (parent folders are created).
        lint_results: ``{chart_id: [issue code, ...]}``.

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If path is empty or a chart id is unknown.
    """
    target = _check_dir(path, "path")
    _check_lint_results(lint_results)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(LINT_REPORT_COLUMNS)
        for chart_id, issues in lint_results.items():
            for issue in issues:
                writer.writerow([chart_id, issue])


def lint_all_figures(figures: dict) -> dict:
    """Return ``{chart_id: lint_figure(fig, get_chart_spec(chart_id))}``.

    Raises:
        TypeError / ValueError: Same rules as check_figures.
    """
    chart_ids = check_figures(figures, require_all=False)
    return {chart_id: lint_figure(figures[chart_id], get_chart_spec(chart_id)) for chart_id in chart_ids}


def format_lint_issues(lint_results: dict) -> str:
    """Return the issues as Turkish text: 'chart_id: code1, code2; ...'."""
    parts = [
        f"{chart_id}: {', '.join(issues)}" for chart_id, issues in lint_results.items() if issues
    ]
    return "; ".join(parts)


def save_all_outputs(
    out_dir: str, figures: dict, summary: dict, context: dict, lint_results: dict
) -> list[str]:
    """Write every output file of the dashboard into *out_dir*.

    Written files: dashboard.html, charts/<chart_id>.html (+ plotly.min.js),
    charts_json/<chart_id>.json and lint_report.csv.  Refuses to write when
    a lint issue exists.

    Returns:
        Paths in the order dashboard, chart HTML files, chart JSON files,
        lint report.

    Raises:
        ValueError: If lint_results contains an issue (nothing is written).
    """
    folder = _check_dir(out_dir, "out_dir")
    _check_lint_results(lint_results)
    if any(lint_results.values()):
        raise ValueError(
            "Standart kontrolü (lint) başarısız; çıktı dosyaları yazılmadı. Sorunlar: "
            + format_lint_issues(lint_results)
        )
    html = build_dashboard_html(figures, summary, context)  # validate before writing
    os.makedirs(folder, exist_ok=True)
    dashboard_path = os.path.join(folder, DASHBOARD_FILENAME)
    save_dashboard(dashboard_path, html)
    html_paths = export_figures_html(figures, os.path.join(folder, CHARTS_HTML_DIRNAME))
    json_paths = export_figures_json(figures, os.path.join(folder, CHARTS_JSON_DIRNAME))
    lint_path = os.path.join(folder, LINT_REPORT_FILENAME)
    save_lint_report(lint_path, lint_results)
    return [dashboard_path, *html_paths, *json_paths, lint_path]


# ---------------------------------------------------------------------------
# Public API - end-to-end pipeline
# ---------------------------------------------------------------------------

def build_dashboard_state(data_dir: str, force: bool = False) -> dict:
    """Run the in-memory part of the pipeline (no output file is written).

    Steps (Section 3.1): load the MP2 factory -> prepare_input_data (runs
    the MP5 pipeline only when its files are missing or force=True) ->
    load_dashboard_data -> build_chart_data -> build_chart_context ->
    build_all_figures -> lint_all_figures.

    Returns:
        ``{'factory', 'prepared_paths', 'data', 'chart_data', 'context',
        'figures', 'lint'}``.

    Raises:
        TypeError / ValueError: From the called steps (Turkish messages);
        ValueError if data_dir/sample_factory.json is missing.
    """
    folder = _check_dir(data_dir, "data_dir")
    if not isinstance(force, bool):
        raise TypeError("force True veya False (bool) olmalıdır.")
    factory_path = os.path.join(folder, FACTORY_FILENAME)
    if not os.path.isfile(factory_path):
        raise ValueError(f"Fabrika dosyası bulunamadı: {factory_path} (MP2 sample_factory.json).")
    factory = load_factory_json(factory_path)
    prepared_paths = prepare_input_data(folder, factory, force=force)
    data = load_dashboard_data(folder, factory)
    chart_data = build_chart_data(data)
    context = build_chart_context(data)
    figures = build_all_figures(chart_data, context)
    lint_results = lint_all_figures(figures)
    return {
        "factory": factory,
        "prepared_paths": prepared_paths,
        "data": data,
        "chart_data": chart_data,
        "context": context,
        "figures": figures,
        "lint": lint_results,
    }


def run_dashboard_pipeline(data_dir: str, out_dir: str, force: bool = False) -> dict:
    """Run the whole dashboard pipeline and write every output file.

    prepare -> load -> chart data -> figures -> lint -> save.  If any
    figure has a lint issue a ValueError listing the issues is raised and
    no output file is written (the lint check happens before the first
    write).

    Args:
        data_dir: Folder with sample_factory.json and the MP5 files (the
            MP5 pipeline is run when its files are missing or force=True).
        out_dir: Output folder (dashboard.html, charts/, charts_json/,
            lint_report.csv).
        force: Regenerate the MP5 files even if they exist.

    Returns:
        ``{'paths': [...], 'lint': {chart_id: [...]}, 'chart_ids': [...]}``.

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If an input file / column is missing or lint fails.
    """
    folder = _check_dir(out_dir, "out_dir")
    state = build_dashboard_state(data_dir, force=force)
    lint_results = state["lint"]
    if any(lint_results.values()):
        raise ValueError(
            "Standart kontrolü (lint) başarısız; çıktı dosyaları yazılmadı. Sorunlar: "
            + format_lint_issues(lint_results)
        )
    paths = save_all_outputs(
        folder, state["figures"], state["data"]["summary"], state["context"], lint_results
    )
    return {"paths": paths, "lint": lint_results, "chart_ids": list(state["figures"])}


__all__ = [
    "DASHBOARD_FILENAME",
    "CHARTS_HTML_DIRNAME",
    "CHARTS_JSON_DIRNAME",
    "LINT_REPORT_FILENAME",
    "LINT_REPORT_COLUMNS",
    "PLOTLY_JS_FILENAME",
    "FACTORY_FILENAME",
    "export_figures_html",
    "export_figures_json",
    "save_lint_report",
    "lint_all_figures",
    "format_lint_issues",
    "save_all_outputs",
    "build_dashboard_state",
    "run_dashboard_pipeline",
]
