"""
dashboard.py - Summary tiles and the single-page dashboard HTML (plan Section 5, Kişi C).

Functions:
    build_summary_tiles(summary) -> list[dict]
        Four KPI tiles taken from the MP5 ``summarize_kpi`` dictionary:
        total_planned_units, total_actual_units, production_gap,
        attainment_pct.  No KPI is recomputed; values are only formatted.
    build_dashboard_html(figures, summary, context) -> str
        One self-contained Turkish HTML page: title, period, 4 tiles,
        6 charts in a 2-column grid (dashboard order), footnotes.  Plotly.js
        is embedded ONCE (with the first figure); every chart div has the
        deterministic id ``chart-<chart_id>``.
    save_dashboard(path, html) -> None
        Writes the page as UTF-8.

Rules (Sections 3.1, 3.7 and 5):
    - The page works offline: no script, style sheet or font is loaded over
      ``https://`` (no CDN); Plotly.js is inlined once.
    - Deterministic output: fixed div ids, no random ids, no date/time stamp.
    - Figures and the summary dictionary are not modified.
    - build_* returns, save_* writes; no print/input, no ``fig.show()``.
    - Errors: TypeError for wrong types, ValueError (Turkish) for missing
      keys, empty values and unknown chart ids.

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import html as html_lib
import os

import plotly.graph_objects as go

from production_analysis.dataset import DEFAULT_DATASET_SEED
from production_dashboard.chart_catalog import CHART_IDS, get_chart_spec
from production_dashboard.standards import (
    FIGURE_HEIGHT,
    FONT_FAMILY,
    INCOMPLETE_DAY_COLOR,
    SERIES_COLORS,
    format_number,
    format_percent,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Summary keys shown as tiles, in tile order (Section 5, Kişi C).
SUMMARY_TILE_KEYS: tuple[str, ...] = (
    "total_planned_units",
    "total_actual_units",
    "production_gap",
    "attainment_pct",
)

#: Turkish tile labels (MP3 / MP5 report wording).
SUMMARY_TILE_LABELS: dict[str, str] = {
    "total_planned_units": "Planlanan üretim (talep)",
    "total_actual_units": "Gerçekleşen üretim",
    "production_gap": "Üretim farkı (gerçekleşen - plan)",
    "attainment_pct": "Plan gerçekleşme oranı",
}

#: Keys of the context dictionary used by the page.
DASHBOARD_CONTEXT_KEYS: tuple[str, ...] = ("date_from", "date_to", "expected_record_count")

#: Page title (Turkish).
DASHBOARD_TITLE: str = "Üretim Dashboard Lite"

#: Page subtitle (Turkish).
DASHBOARD_SUBTITLE: str = (
    "AI Tabanlı Akıllı Üretim Planlama ve Karar Destek Sistemi – Mini Proje 6"
)

#: Prefix of every chart div id (``chart-<chart_id>``).
CHART_DIV_PREFIX: str = "chart-"

#: Plotly config of the embedded charts (no logo, responsive width).
PLOTLY_CONFIG: dict = {"responsive": True, "displaylogo": False}

#: Unit suffix of the quantity tiles.
UNIT_SUFFIX: str = " adet"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def chart_div_id(chart_id: str) -> str:
    """Return the deterministic HTML id of a chart: ``chart-<chart_id>``.

    Raises:
        TypeError: If chart_id is not a str.
        ValueError: If chart_id is unknown.
    """
    get_chart_spec(chart_id)
    return f"{CHART_DIV_PREFIX}{chart_id}"


def _check_summary(summary) -> None:
    """Validate the MP5 summary dictionary (tile keys must be present)."""
    if not isinstance(summary, dict):
        raise TypeError("summary bir sözlük (dict) olmalıdır (MP5 summarize_kpi çıktısı).")
    missing = [key for key in SUMMARY_TILE_KEYS if key not in summary]
    if missing:
        raise ValueError(f"summary sözlüğünde eksik anahtar(lar): {', '.join(missing)}")


def _check_context(context) -> None:
    """Validate the dashboard context dictionary."""
    if not isinstance(context, dict):
        raise TypeError("context bir sözlük (dict) olmalıdır.")
    missing = [key for key in DASHBOARD_CONTEXT_KEYS if key not in context]
    if missing:
        raise ValueError(f"context sözlüğünde eksik anahtar(lar): {', '.join(missing)}")


def check_figures(figures, require_all: bool = True) -> list[str]:
    """Validate a ``{chart_id: go.Figure}`` dictionary.

    Args:
        figures: Figure dictionary (build_all_figures output).
        require_all: If True, all six chart ids of CHART_IDS must be present.

    Returns:
        The chart ids of *figures* in dashboard order (CHART_IDS).

    Raises:
        TypeError: If figures is not a dict or a value is not a go.Figure.
        ValueError: If the dictionary is empty, a chart id is unknown or
            (require_all) a chart id is missing.
    """
    if not isinstance(figures, dict):
        raise TypeError("figures bir sözlük (dict) olmalıdır ({chart_id: go.Figure}).")
    if not figures:
        raise ValueError("figures sözlüğü boş; en az bir grafik gereklidir.")
    unknown = [str(key) for key in figures if key not in CHART_IDS]
    if unknown:
        raise ValueError(
            f"Bilinmeyen chart_id: {', '.join(unknown)}. Geçerli değerler: {', '.join(CHART_IDS)}."
        )
    wrong = [key for key, fig in figures.items() if not isinstance(fig, go.Figure)]
    if wrong:
        raise TypeError(
            f"Şu grafikler plotly.graph_objects.Figure değil: {', '.join(wrong)}"
        )
    if require_all:
        missing = [chart_id for chart_id in CHART_IDS if chart_id not in figures]
        if missing:
            raise ValueError(f"Dashboard için eksik grafik(ler): {', '.join(missing)}")
    return [chart_id for chart_id in CHART_IDS if chart_id in figures]


def _esc(text) -> str:
    """HTML-escape a value converted to text."""
    return html_lib.escape(str(text), quote=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_summary_tiles(summary: dict) -> list[dict]:
    """Return the four KPI tiles from the MP5 summary dictionary.

    Tiles (in order), each ``{'label': str, 'value': str}``:
        1. total_planned_units -> 'Planlanan üretim (talep)', e.g. '293032 adet'
        2. total_actual_units  -> 'Gerçekleşen üretim', e.g. '270519 adet'
        3. production_gap      -> 'Üretim farkı (gerçekleşen - plan)',
           e.g. '-22513 adet' (negative = shortfall, ASCII minus)
        4. attainment_pct      -> 'Plan gerçekleşme oranı', e.g. '%92.32'

    Values come unchanged from ``summarize_kpi`` (MP5); they are only
    formatted (decimal point, no thousands separator, rounding on display).

    Args:
        summary: MP5 ``summarize_kpi`` dictionary (not modified).

    Returns:
        List of four tile dictionaries.

    Raises:
        TypeError: If summary is not a dict or a value is not a number.
        ValueError: If a key is missing or a value is NaN / infinite.
    """
    _check_summary(summary)
    values = {
        "total_planned_units": format_number(summary["total_planned_units"]) + UNIT_SUFFIX,
        "total_actual_units": format_number(summary["total_actual_units"]) + UNIT_SUFFIX,
        "production_gap": format_number(summary["production_gap"]) + UNIT_SUFFIX,
        "attainment_pct": format_percent(summary["attainment_pct"]),
    }
    return [{"label": SUMMARY_TILE_LABELS[key], "value": values[key]} for key in SUMMARY_TILE_KEYS]


_PAGE_CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: #F3F4F6; color: #202124;
       font-family: %(font)s; font-size: 14px; line-height: 1.45; }
header { background: #FFFFFF; border-bottom: 4px solid %(accent)s; padding: 20px 32px; }
header h1 { margin: 0 0 4px 0; font-size: 26px; color: %(accent)s; }
header .subtitle { margin: 0; color: #5F6368; }
header .period { margin: 8px 0 0 0; font-weight: bold; }
main { padding: 20px 32px 8px 32px; }
h2 { font-size: 18px; margin: 4px 0 12px 0; }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px;
         margin-bottom: 24px; }
.tile { background: #FFFFFF; border-radius: 8px; padding: 16px 18px;
        border-left: 6px solid %(accent)s; box-shadow: 0 1px 3px rgba(0,0,0,0.12); }
.tile-label { color: #5F6368; font-size: 13px; }
.tile-value { font-size: 28px; font-weight: bold; margin-top: 6px; }
.tile-value.negative { color: %(negative)s; }
.chart-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }
.chart-card { background: #FFFFFF; border-radius: 8px; padding: 10px 12px 4px 12px;
              box-shadow: 0 1px 3px rgba(0,0,0,0.12); min-width: 0; }
.chart-meta { display: flex; justify-content: space-between; color: #5F6368;
              font-size: 12px; padding: 2px 4px 0 4px; }
.badge { border-radius: 10px; padding: 1px 8px; background: #E8F0FE; color: %(accent)s; }
.badge.extra { background: #F1F3F4; color: #5F6368; }
footer { padding: 16px 32px 28px 32px; color: #5F6368; font-size: 12px; }
footer ul { margin: 6px 0 0 18px; padding: 0; }
@media (max-width: 1000px) {
  .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .chart-grid { grid-template-columns: minmax(0, 1fr); }
}
"""


def _tiles_html(tiles: list[dict]) -> str:
    """Return the HTML of the summary tiles."""
    parts = []
    for tile in tiles:
        value = tile["value"]
        css = "tile-value negative" if value.startswith("-") else "tile-value"
        parts.append(
            '    <div class="tile">\n'
            f'      <div class="tile-label">{_esc(tile["label"])}</div>\n'
            f'      <div class="{css}">{_esc(value)}</div>\n'
            "    </div>"
        )
    return "\n".join(parts)


def _chart_card_html(position: int, chart_id: str, fig: go.Figure, include_plotlyjs: bool) -> str:
    """Return one chart card (Plotly div + script) of the grid."""
    spec = get_chart_spec(chart_id)
    plot_html = fig.to_html(
        full_html=False,
        include_plotlyjs=include_plotlyjs,
        include_mathjax=False,
        div_id=chart_div_id(chart_id),
        config=dict(PLOTLY_CONFIG),
        default_width="100%",
        default_height=f"{FIGURE_HEIGHT}px",
        validate=True,
    )
    badge = (
        '<span class="badge">Zorunlu grafik</span>'
        if spec.required
        else '<span class="badge extra">Ek grafik</span>'
    )
    return (
        f'    <section class="chart-card" id="card-{_esc(chart_id)}">\n'
        f'      <div class="chart-meta"><span>Grafik {position}</span>{badge}</div>\n'
        f"{plot_html}\n"
        "    </section>"
    )


def build_dashboard_html(figures: dict, summary: dict, context: dict) -> str:
    """Return one self-contained, offline Turkish dashboard page.

    Page structure: header (title, subtitle, period), the four summary
    tiles (build_summary_tiles), the six charts in a two-column grid in
    dashboard order (CHART_IDS) and footnotes (data source = MP5 pipeline
    with seed 42, record count, date range, expected daily record count).
    Plotly.js is inlined once, with the first figure; the other figures
    reuse it.  Every chart div id is ``chart-<chart_id>``.  The page has no
    date/time stamp, so the same input always gives the same HTML.

    Args:
        figures: ``{chart_id: go.Figure}`` with all six chart ids
            (build_all_figures output); not modified.
        summary: MP5 ``summarize_kpi`` dictionary (needs the tile keys;
            record_count is shown in the footnote when present).
        context: ``{'date_from', 'date_to', 'expected_record_count'}``.

    Returns:
        The HTML document as text.

    Raises:
        TypeError: If an argument has a wrong type.
        ValueError: If a figure / key is missing or a chart id is unknown.
    """
    chart_ids = check_figures(figures, require_all=True)
    tiles = build_summary_tiles(summary)
    _check_context(context)

    date_from = _esc(context["date_from"])
    date_to = _esc(context["date_to"])
    record_count = summary.get("record_count")
    record_text = (
        f"{format_number(record_count)} temiz kayıt" if record_count is not None else "bilinmiyor"
    )
    cards = "\n".join(
        _chart_card_html(position, chart_id, figures[chart_id], include_plotlyjs=(position == 1))
        for position, chart_id in enumerate(chart_ids, start=1)
    )
    css = _PAGE_CSS % {
        "font": FONT_FAMILY,
        "accent": SERIES_COLORS["actual_units"],
        "negative": INCOMPLETE_DAY_COLOR,
    }
    expected = _esc(context["expected_record_count"])

    return (
        "<!DOCTYPE html>\n"
        '<html lang="tr">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{_esc(DASHBOARD_TITLE)} ({date_from} – {date_to})</title>\n"
        f"  <style>{css}</style>\n"
        "</head>\n"
        "<body>\n"
        "<header>\n"
        f"  <h1>{_esc(DASHBOARD_TITLE)}</h1>\n"
        f'  <p class="subtitle">{_esc(DASHBOARD_SUBTITLE)}</p>\n'
        f'  <p class="period">Dönem: {date_from} – {date_to} · Kayıt sayısı: {_esc(record_text)}</p>\n'
        "</header>\n"
        "<main>\n"
        '  <h2>Genel KPI Özeti</h2>\n'
        '  <div class="tiles" id="summary-tiles">\n'
        f"{_tiles_html(tiles)}\n"
        "  </div>\n"
        "  <h2>Grafikler</h2>\n"
        '  <div class="chart-grid" id="chart-grid">\n'
        f"{cards}\n"
        "  </div>\n"
        "</main>\n"
        "<footer>\n"
        "  <strong>Dipnotlar</strong>\n"
        "  <ul>\n"
        f"    <li>Veri kaynağı: Mini Proje 5 veri hattı (MP4 simülasyonu + MP3 kayıt deposu, "
        f"sentetik veri, tohum {_esc(DEFAULT_DATASET_SEED)}); temizlenmiş veri: {_esc(record_text)}.</li>\n"
        f"    <li>Tarih aralığı: {date_from} – {date_to}; beklenen günlük kayıt sayısı: {expected}.</li>\n"
        "    <li>KPI kutuları MP5 summarize_kpi sonucudur; grafikler MP5 KPI tablolarından "
        "üretilmiştir, KPI yeniden hesaplanmaz.</li>\n"
        "    <li>Fark = gerçekleşen - plan (negatif değer açığı gösterir). Sayılarda ondalık "
        "nokta kullanılır, binlik ayırıcı yoktur.</li>\n"
        "    <li>Bu sayfa tek dosyadır ve internet bağlantısı olmadan çalışır "
        "(Plotly.js sayfaya gömülüdür).</li>\n"
        "  </ul>\n"
        "</footer>\n"
        "</body>\n"
        "</html>\n"
    )


def save_dashboard(path: str, html: str) -> None:
    """Write the dashboard page to *path* (UTF-8); parent folders are created.

    Args:
        path: Target file path (e.g. 'output/dashboard.html').
        html: build_dashboard_html output.

    Raises:
        TypeError: If path or html is not a str.
        ValueError: If path or html is empty.
    """
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError("path metin (str) olmalıdır.")
    if not isinstance(html, str):
        raise TypeError("html metin (str) olmalıdır.")
    target = os.fspath(path)
    if not str(target).strip():
        raise ValueError("path boş olamaz.")
    if not html.strip():
        raise ValueError("html boş olamaz; önce build_dashboard_html ile sayfa oluşturun.")
    folder = os.path.dirname(os.path.abspath(target))
    os.makedirs(folder, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(html)


__all__ = [
    "SUMMARY_TILE_KEYS",
    "SUMMARY_TILE_LABELS",
    "DASHBOARD_CONTEXT_KEYS",
    "DASHBOARD_TITLE",
    "CHART_DIV_PREFIX",
    "PLOTLY_CONFIG",
    "chart_div_id",
    "check_figures",
    "build_summary_tiles",
    "build_dashboard_html",
    "save_dashboard",
]
