"""
insights.py - Data-driven one-sentence summaries (plan Section 3.5).

build_insight(chart_id, chart_data, context) returns one Turkish sentence
computed from the chart table of *chart_id* (Section 3.3 columns).  Numbers
follow Section 3.4: decimal point, no thousands separator, '%' prefix for
percentages, ASCII minus for negatives (e.g. -20934).

Sentence rules per chart:
    daily_production_trend: mean daily actual output of the recorded days,
        best / worst day, number of missing and incomplete days.
    machine_downtime_rate: highest / lowest downtime rate and the gap in
        percentage points.
    weekly_planned_vs_actual: complete weeks below plan, total difference
        (actual - planned, negative = shortfall), weakest week.
    machine_capacity_utilization: highest / lowest utilization and the
        number of machines at or above the %100 limit.
    attainment_distribution: share of records below %100 and the most
        frequent bin.
    downtime_vs_attainment: Pearson r with the strength rule
        |r| >= 0.7 strong, 0.4 <= |r| < 0.7 medium, |r| < 0.4 weak, and
        always the warning "bu ilişki nedensellik kanıtlamaz".

The values are never hard-coded; tables are not modified.  No print/input.

Note: the sentence templates and golden values of plan Section 7.2 were not
part of the delivered plan document; the templates below implement the
Section 3.4 / 3.5 rules and must be aligned with Section 7.2 when it is
available.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from production_dashboard.chart_catalog import CHART_IDS, CHART_TABLE_COLUMNS
from production_dashboard.standards import CAPACITY_LIMIT_PCT, format_number, format_percent

#: Keys every context dictionary must contain (Section 5, Kişi A).
CONTEXT_KEYS: tuple[str, ...] = ("date_from", "date_to", "expected_record_count")

#: Correlation strength thresholds (Section 3.5).
STRONG_CORRELATION: float = 0.7
MEDIUM_CORRELATION: float = 0.4

#: Mandatory warning of the correlation sentence (Section 3.5).
CAUSALITY_WARNING: str = "bu ilişki nedensellik kanıtlamaz"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _iso(value) -> str:
    """Return a timestamp as ISO date text (YYYY-MM-DD)."""
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def correlation_strength(r: float) -> str:
    """Return the Turkish strength word of a correlation coefficient.

    |r| >= 0.7 'güçlü', 0.4 <= |r| < 0.7 'orta', |r| < 0.4 'zayıf'.
    """
    magnitude = abs(float(r))
    if magnitude >= STRONG_CORRELATION:
        return "güçlü"
    if magnitude >= MEDIUM_CORRELATION:
        return "orta"
    return "zayıf"


def _daily_insight(table: pd.DataFrame, context: dict) -> str:
    recorded = table.loc[~table["is_missing_day"].astype(bool)]
    actual = recorded["total_actual_units"].astype("float64")
    if actual.dropna().empty:
        raise ValueError("Günlük tabloda kayıtlı gün yok; özet üretilemez.")
    best = recorded.loc[actual.idxmax()]
    worst = recorded.loc[actual.idxmin()]
    missing_days = int(table["is_missing_day"].astype(bool).sum())
    incomplete_days = int(table["is_incomplete_day"].astype(bool).sum())
    expected = int(context["expected_record_count"])
    return (
        f"Kayıtlı {len(recorded)} günde gerçekleşen üretim ortalaması "
        f"{format_number(actual.mean())} adet/gün; en yüksek gün {_iso(best['production_date'])} "
        f"({format_number(best['total_actual_units'])} adet), en düşük gün "
        f"{_iso(worst['production_date'])} ({format_number(worst['total_actual_units'])} adet); "
        f"kaydı olmayan gün sayısı {missing_days}, kayıt sayısı beklenen {expected} "
        f"değerinin altında kalan gün sayısı {incomplete_days}."
    )


def _downtime_insight(table: pd.DataFrame, context: dict) -> str:
    rate = table["downtime_rate_pct"].astype("float64")
    top = table.loc[rate.idxmax()]
    low = table.loc[rate.idxmin()]
    gap = float(top["downtime_rate_pct"]) - float(low["downtime_rate_pct"])
    return (
        f"En yüksek duruş oranı {format_percent(top['downtime_rate_pct'])} ile "
        f"{top['machine_id']} makinesinde ({format_number(top['total_downtime_hours'], 2)} saat, "
        f"{format_number(top['record_count'])} kayıt), en düşük oran "
        f"{format_percent(low['downtime_rate_pct'])} ile {low['machine_id']} makinesindedir; "
        f"aradaki fark {format_number(gap, 2)} yüzde puandır."
    )


def _weekly_insight(table: pd.DataFrame, context: dict) -> str:
    planned = table["total_planned_units"]
    actual = table["total_actual_units"]
    below = int(actual.lt(planned).sum())
    difference = int(actual.sum()) - int(planned.sum())
    weakest = table.loc[table["attainment_pct"].astype("float64").idxmin()]
    return (
        f"{len(table)} tam haftanın {below} haftasında gerçekleşen üretim planlanan (talep) "
        f"değerin altında kaldı; tam haftalarda toplam fark {format_number(difference)} adet, "
        f"en düşük gerçekleşme {_iso(weakest['week_start'])} haftasında "
        f"({format_percent(weakest['attainment_pct'])})."
    )


def _utilization_insight(table: pd.DataFrame, context: dict) -> str:
    utilization = table["capacity_utilization_pct"].astype("float64")
    top = table.loc[utilization.idxmax()]
    low = table.loc[utilization.idxmin()]
    at_limit = int(utilization.ge(CAPACITY_LIMIT_PCT).sum())
    limit_text = (
        f"hiçbir makine {format_percent(CAPACITY_LIMIT_PCT, 0)} kapasite sınırına ulaşmadı"
        if at_limit == 0
        else f"{at_limit} makine {format_percent(CAPACITY_LIMIT_PCT, 0)} kapasite sınırına "
        f"ulaştı veya aştı"
    )
    return (
        f"En yüksek kapasite kullanım oranı {format_percent(top['capacity_utilization_pct'])} ile "
        f"{top['machine_id']}, en düşük oran {format_percent(low['capacity_utilization_pct'])} ile "
        f"{low['machine_id']} makinesinde; {limit_text}."
    )


def _distribution_insight(table: pd.DataFrame, context: dict) -> str:
    counts = table["record_count"].astype("int64")
    total = int(counts.sum())
    if total == 0:
        raise ValueError("Dağılım tablosunda kayıt yok; özet üretilemez.")
    below = int(counts[table["bin_end"].astype("float64").le(CAPACITY_LIMIT_PCT)].sum())
    mode = table.loc[counts.idxmax()]
    return (
        f"{total} kaydın {below} tanesi ({format_percent(below / total * 100.0)}) "
        f"{format_percent(CAPACITY_LIMIT_PCT, 0)} gerçekleşmenin altındaki aralıklarda; "
        f"en kalabalık aralık %{mode['bin_label']} ({format_number(mode['record_count'])} kayıt)."
    )


def _scatter_insight(table: pd.DataFrame, context: dict) -> str:
    x = table["downtime_hours"].astype("float64").to_numpy()
    y = table["attainment_pct"].astype("float64").to_numpy()
    valid = ~(np.isnan(x) | np.isnan(y))
    x, y = x[valid], y[valid]
    n = int(x.size)
    if n < 2 or np.std(x) == 0.0 or np.std(y) == 0.0:
        return (
            f"Duruş süresi ile gerçekleşme oranı arasındaki ilişki hesaplanamadı "
            f"(n = {n}, değişkenlerden biri sabit veya veri yetersiz); {CAUSALITY_WARNING}."
        )
    r = float(np.corrcoef(x, y)[0, 1])
    direction = "negatif" if r < 0 else "pozitif"
    meaning = (
        "duruş arttıkça gerçekleşme oranı düşme eğiliminde"
        if r < 0
        else "duruş arttıkça gerçekleşme oranı artma eğiliminde"
    )
    return (
        f"Duruş süresi ile gerçekleşme oranı arasında {correlation_strength(r)} {direction} "
        f"ilişki var (r = {format_number(r, 2)}, n = {n}): {meaning}; {CAUSALITY_WARNING}."
    )


_BUILDERS = {
    "daily_production_trend": _daily_insight,
    "machine_downtime_rate": _downtime_insight,
    "weekly_planned_vs_actual": _weekly_insight,
    "machine_capacity_utilization": _utilization_insight,
    "attainment_distribution": _distribution_insight,
    "downtime_vs_attainment": _scatter_insight,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_insight(chart_id: str, chart_data: pd.DataFrame, context: dict) -> str:
    """Return the data-driven summary sentence of one chart.

    Args:
        chart_id: One of CHART_IDS.
        chart_data: The chart table of *chart_id* (build_chart_data output,
            Section 3.3 columns); not modified.
        context: Dictionary with date_from, date_to (ISO text) and
            expected_record_count (int).

    Returns:
        One Turkish sentence ending with a period.

    Raises:
        TypeError: If chart_id is not a str, chart_data is not a DataFrame
            or context is not a dict.
        ValueError: If chart_id is unknown, a context key or table column is
            missing or the table is empty.
    """
    if not isinstance(chart_id, str):
        raise TypeError("chart_id metin (str) olmalıdır.")
    if chart_id not in _BUILDERS:
        raise ValueError(
            f"Bilinmeyen chart_id: '{chart_id}'. Geçerli değerler: {', '.join(CHART_IDS)}."
        )
    if not isinstance(chart_data, pd.DataFrame):
        raise TypeError("chart_data bir pandas DataFrame olmalıdır.")
    if not isinstance(context, dict):
        raise TypeError("context bir sözlük (dict) olmalıdır.")
    missing_keys = [key for key in CONTEXT_KEYS if key not in context]
    if missing_keys:
        raise ValueError(f"context sözlüğünde eksik anahtar(lar): {', '.join(missing_keys)}")
    columns = CHART_TABLE_COLUMNS[chart_id]
    missing = [column for column in columns if column not in chart_data.columns]
    if missing:
        raise ValueError(
            f"'{chart_id}' grafik tablosunda gerekli sütun(lar) eksik: {', '.join(missing)}"
        )
    if chart_data.empty:
        raise ValueError(f"'{chart_id}' grafik tablosu boş; özet üretilemez.")
    return _BUILDERS[chart_id](chart_data.reset_index(drop=True), context)


__all__ = [
    "CONTEXT_KEYS",
    "STRONG_CORRELATION",
    "MEDIUM_CORRELATION",
    "CAUSALITY_WARNING",
    "correlation_strength",
    "build_insight",
]
