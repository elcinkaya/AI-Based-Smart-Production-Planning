"""
chart_catalog.py - ChartSpec and the six chart definitions (plan 3.2 - 3.4).

A chart is identified by one ``chart_id``; the same id names its ChartSpec
(this module), its data table (``data_access.build_chart_data``), its figure
builder (``charts.py``, Kişi B) and its insight (``insights.build_insight``).

- ChartSpec: immutable description of one chart (type, title template, axis
  titles, x axis kind, fixed "how to read" sentence, source file, required
  flag).  Object contract of MP2/MP4: validation in ``__init__``,
  ``to_dict`` / ``from_dict``, ``__repr__``.
- CHART_SPECS: the six specs in dashboard order (keys are chart_id).
- REQUIRED_CHART_IDS: the four roadmap charts (1-4).
- get_chart_spec: lookup with a Turkish ValueError for unknown ids.

User-facing texts (titles, axis titles, descriptions) are Turkish; ids are
English.  No print/input.

Author: Kişi A
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import re
import string

from production_dashboard.standards import MAX_TITLE_LENGTH

# ---------------------------------------------------------------------------
# Allowed values
# ---------------------------------------------------------------------------

#: Allowed chart types (Section 5, Kişi A).
CHART_TYPES: tuple[str, ...] = ("line", "bar", "grouped_bar", "histogram_bar", "scatter")

#: Allowed x axis kinds.
X_KINDS: tuple[str, ...] = ("date", "category", "numeric")

#: Field names of a ChartSpec, in constructor / to_dict order.
SPEC_FIELDS: tuple[str, ...] = (
    "chart_id",
    "chart_type",
    "title_template",
    "x_title",
    "y_title",
    "x_kind",
    "how_to_read",
    "source",
    "required",
)

_CHART_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

#: An axis title "has a unit" when it ends with a parenthesised unit, e.g.
#: 'Duruş oranı (%)', 'Gerçekleşen üretim (adet/gün)'.
UNIT_PATTERN = re.compile(r"\([^()]+\)\s*$")


def has_unit(axis_title: str) -> bool:
    """Return True if *axis_title* ends with a unit in parentheses."""
    return isinstance(axis_title, str) and bool(UNIT_PATTERN.search(axis_title))


# ---------------------------------------------------------------------------
# ChartSpec
# ---------------------------------------------------------------------------

class ChartSpec:
    """Standard description of one dashboard chart.

    Attributes (read-only):
        chart_id: English identifier (snake_case), e.g. 'daily_production_trend'.
        chart_type: 'line', 'bar', 'grouped_bar', 'histogram_bar' or 'scatter'.
        title_template: Turkish title, may contain ``{date_from}`` /
            ``{date_to}`` placeholders; pattern "Ne – Kapsam".
        x_title: Turkish x axis title; unit in parentheses only for numeric
            x axes (date and category axes are unitless).
        y_title: Turkish y axis title; always numeric, so it ends with a unit.
        x_kind: 'date', 'category' or 'numeric'.
        how_to_read: Fixed one-sentence reading guide (without the
            'Nasıl okunur:' prefix).
        source: Source data file name (MP5 output), e.g. 'daily_series.csv'.
        required: True for the four roadmap charts.
    """

    def __init__(
        self,
        chart_id: str,
        chart_type: str,
        title_template: str,
        x_title: str,
        y_title: str,
        x_kind: str,
        how_to_read: str,
        source: str,
        required: bool,
    ) -> None:
        """Create and validate a ChartSpec.

        Raises:
            TypeError: If a text field is not a str or required is not a bool.
            ValueError: If a value is empty, chart_id is not snake_case,
                chart_type / x_kind is unknown, an axis title breaks the unit
                rule or the template is invalid / too long without values.
        """
        texts = {
            "chart_id": chart_id,
            "chart_type": chart_type,
            "title_template": title_template,
            "x_title": x_title,
            "y_title": y_title,
            "x_kind": x_kind,
            "how_to_read": how_to_read,
            "source": source,
        }
        for name, value in texts.items():
            if not isinstance(value, str):
                raise TypeError(f"ChartSpec.{name} metin (str) olmalıdır.")
            if not value.strip():
                raise ValueError(f"ChartSpec.{name} boş olamaz.")
        if not isinstance(required, bool):
            raise TypeError("ChartSpec.required True veya False (bool) olmalıdır.")
        if not _CHART_ID_PATTERN.match(chart_id):
            raise ValueError(
                f"chart_id küçük harf, rakam ve alt çizgiden oluşmalıdır: '{chart_id}'."
            )
        if chart_type not in CHART_TYPES:
            raise ValueError(
                f"Bilinmeyen grafik türü: '{chart_type}'. Geçerli türler: {', '.join(CHART_TYPES)}."
            )
        if x_kind not in X_KINDS:
            raise ValueError(
                f"Bilinmeyen x ekseni türü: '{x_kind}'. Geçerli türler: {', '.join(X_KINDS)}."
            )
        if not has_unit(y_title):
            raise ValueError(f"Sayısal y ekseni başlığı birimle bitmelidir, örn. '(%)': '{y_title}'.")
        if x_kind == "numeric" and not has_unit(x_title):
            raise ValueError(f"Sayısal x ekseni başlığı birimle bitmelidir: '{x_title}'.")
        if x_kind != "numeric" and has_unit(x_title):
            raise ValueError(f"Tarih ve kategori eksenlerinin başlığı birimsizdir: '{x_title}'.")

        try:
            fields = [
                field for _, field, _, _ in string.Formatter().parse(title_template) if field is not None
            ]
        except ValueError as err:
            raise ValueError(f"Başlık şablonu geçersiz: '{title_template}'.") from err
        if any(not field.isidentifier() for field in fields):
            raise ValueError(f"Başlık şablonundaki alan adları geçersiz: '{title_template}'.")
        if not fields and len(title_template) > MAX_TITLE_LENGTH:
            raise ValueError(
                f"Grafik başlığı en fazla {MAX_TITLE_LENGTH} karakter olabilir: '{title_template}'."
            )

        self._chart_id = chart_id
        self._chart_type = chart_type
        self._title_template = title_template
        self._x_title = x_title
        self._y_title = y_title
        self._x_kind = x_kind
        self._how_to_read = how_to_read
        self._source = source
        self._required = required
        self._title_fields = tuple(dict.fromkeys(fields))

    # ------------------------------------------------------------------ #
    # Read-only properties
    # ------------------------------------------------------------------ #

    @property
    def chart_id(self) -> str:
        """English chart identifier."""
        return self._chart_id

    @property
    def chart_type(self) -> str:
        """Chart type ('line', 'bar', 'grouped_bar', 'histogram_bar', 'scatter')."""
        return self._chart_type

    @property
    def title_template(self) -> str:
        """Turkish title template."""
        return self._title_template

    @property
    def title_fields(self) -> tuple[str, ...]:
        """Placeholder names of the title template (e.g. ('date_from', 'date_to'))."""
        return self._title_fields

    @property
    def x_title(self) -> str:
        """Turkish x axis title."""
        return self._x_title

    @property
    def y_title(self) -> str:
        """Turkish y axis title (with unit)."""
        return self._y_title

    @property
    def x_kind(self) -> str:
        """x axis kind ('date', 'category', 'numeric')."""
        return self._x_kind

    @property
    def how_to_read(self) -> str:
        """Fixed reading-guide sentence."""
        return self._how_to_read

    @property
    def source(self) -> str:
        """Source data file name."""
        return self._source

    @property
    def required(self) -> bool:
        """True for the four roadmap charts."""
        return self._required

    # ------------------------------------------------------------------ #
    # Behaviour
    # ------------------------------------------------------------------ #

    def render_title(self, **values) -> str:
        """Fill the title template with *values* and return the title.

        Extra keyword values are ignored; values are converted with ``str``.

        Raises:
            ValueError: If a placeholder value is missing or the rendered
                title is longer than MAX_TITLE_LENGTH (70) characters.
        """
        missing = [field for field in self._title_fields if field not in values]
        if missing:
            raise ValueError(
                f"'{self._chart_id}' başlığı için eksik değer(ler): {', '.join(missing)}."
            )
        title = self._title_template.format(**values)
        if len(title) > MAX_TITLE_LENGTH:
            raise ValueError(
                f"Grafik başlığı en fazla {MAX_TITLE_LENGTH} karakter olabilir "
                f"({len(title)} karakter): {title}"
            )
        return title

    def to_dict(self) -> dict:
        """Return a JSON-compatible dictionary (keys in SPEC_FIELDS order)."""
        return {field: getattr(self, field) for field in SPEC_FIELDS}

    @classmethod
    def from_dict(cls, data: dict) -> "ChartSpec":
        """Create a ChartSpec from a ``to_dict`` dictionary.

        Raises:
            TypeError: If data is not a dict (or a field has a wrong type).
            ValueError: If a field is missing, unknown or invalid.
        """
        if not isinstance(data, dict):
            raise TypeError("ChartSpec.from_dict için sözlük (dict) gereklidir.")
        missing = [field for field in SPEC_FIELDS if field not in data]
        if missing:
            raise ValueError(f"ChartSpec sözlüğünde eksik alan(lar): {', '.join(missing)}.")
        unknown = [key for key in data if key not in SPEC_FIELDS]
        if unknown:
            raise ValueError(f"ChartSpec sözlüğünde bilinmeyen alan(lar): {', '.join(map(str, unknown))}.")
        return cls(**{field: data[field] for field in SPEC_FIELDS})

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ChartSpec):
            return NotImplemented
        return self.to_dict() == other.to_dict()

    def __hash__(self) -> int:
        return hash(tuple(self.to_dict().items()))

    def __repr__(self) -> str:
        return (
            f"ChartSpec(chart_id='{self._chart_id}', chart_type='{self._chart_type}', "
            f"x_kind='{self._x_kind}', required={self._required})"
        )


# ---------------------------------------------------------------------------
# The six charts (Section 3.2), dashboard order
# ---------------------------------------------------------------------------

_SPECS: list[ChartSpec] = [
    ChartSpec(
        chart_id="daily_production_trend",
        chart_type="line",
        title_template="Günlük Üretim Trendi ({date_from} – {date_to})",
        x_title="Tarih",
        y_title="Gerçekleşen üretim (adet/gün)",
        x_kind="date",
        how_to_read=(
            "Mavi çizgi günlük gerçekleşen üretimi, turuncu çizgi 7 günlük hareketli "
            "ortalamayı gösterir; çizgideki boşluklar kaydı olmayan günlerdir, "
            "x işaretleri kayıt sayısı eksik günlerdir."
        ),
        source="daily_series.csv",
        required=True,
    ),
    ChartSpec(
        chart_id="machine_downtime_rate",
        chart_type="bar",
        title_template="Makine Bazlı Duruş Oranı ({date_from} – {date_to})",
        x_title="Makine",
        y_title="Duruş oranı (%)",
        x_kind="category",
        how_to_read=(
            "Her sütun makinenin planlı vardiya süresinin yüzde kaçında durduğunu gösterir; "
            "kayıt sayıları farklı olduğu için ham duruş saati yerine oran kullanılır."
        ),
        source="kpi_by_machine.csv",
        required=True,
    ),
    ChartSpec(
        chart_id="weekly_planned_vs_actual",
        chart_type="grouped_bar",
        title_template="Haftalık Planlanan (Talep) ve Gerçekleşen Üretim – Tam Haftalar",
        x_title="Hafta başlangıcı",
        y_title="Üretim (adet/hafta)",
        x_kind="date",
        how_to_read=(
            "Her haftada gri sütun planlanan (talep), mavi sütun gerçekleşen üretimi gösterir; "
            "mavi sütun griden kısaysa plan karşılanmamıştır, kısmi haftalar gösterilmez."
        ),
        source="analysis_dataset.csv",
        required=True,
    ),
    ChartSpec(
        chart_id="machine_capacity_utilization",
        chart_type="bar",
        title_template="Makine Kapasite Kullanım Oranı ({date_from} – {date_to})",
        x_title="Makine",
        y_title="Kapasite kullanım oranı (%)",
        x_kind="category",
        how_to_read=(
            "Sütunlar makineleri kapasite kullanım oranına göre büyükten küçüğe sıralar; "
            "kesikli çizgi %100 kapasite sınırıdır."
        ),
        source="kpi_by_machine.csv",
        required=True,
    ),
    ChartSpec(
        chart_id="attainment_distribution",
        chart_type="histogram_bar",
        title_template="Gerçekleşme Oranı Dağılımı ({date_from} – {date_to})",
        x_title="Gerçekleşme oranı (%)",
        y_title="Kayıt sayısı (adet)",
        x_kind="numeric",
        how_to_read=(
            "Her sütun gerçekleşme oranı 5 puanlık aralıkta kalan kayıt sayısını gösterir; "
            "%100'ün solundaki aralıklar planın gerisinde kalan kayıtlardır."
        ),
        source="analysis_dataset.csv",
        required=False,
    ),
    ChartSpec(
        chart_id="downtime_vs_attainment",
        chart_type="scatter",
        title_template="Duruş ve Gerçekleşme Oranı İlişkisi ({date_from} – {date_to})",
        x_title="Duruş süresi (saat)",
        y_title="Gerçekleşme oranı (%)",
        x_kind="numeric",
        how_to_read=(
            "Her nokta bir üretim kaydıdır ve renk makineyi gösterir; noktalar sağa doğru "
            "aşağı iniyorsa duruş arttıkça gerçekleşme oranı düşmektedir."
        ),
        source="analysis_dataset.csv",
        required=False,
    ),
]

#: The six chart specs in dashboard order (keys are chart_id).
CHART_SPECS: dict[str, ChartSpec] = {spec.chart_id: spec for spec in _SPECS}

#: All chart ids in dashboard order.
CHART_IDS: list[str] = list(CHART_SPECS)

#: The four roadmap charts (required=True), in dashboard order.
REQUIRED_CHART_IDS: list[str] = [spec.chart_id for spec in _SPECS if spec.required]


#: Columns of the six chart tables, keys are chart_id (dashboard order).
CHART_TABLE_COLUMNS: dict[str, list[str]] = {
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
    "attainment_distribution": ["bin_start", "bin_end", "bin_label", "record_count"],
    "downtime_vs_attainment": [
        "record_id",
        "machine_id",
        "shift",
        "downtime_hours",
        "attainment_pct",
    ],
}


def get_chart_spec(chart_id: str) -> ChartSpec:
    """Return the ChartSpec of *chart_id*.

    Raises:
        TypeError: If chart_id is not a str.
        ValueError: If chart_id is unknown.
    """
    if not isinstance(chart_id, str):
        raise TypeError("chart_id metin (str) olmalıdır.")
    if chart_id not in CHART_SPECS:
        raise ValueError(
            f"Bilinmeyen chart_id: '{chart_id}'. Geçerli değerler: {', '.join(CHART_IDS)}."
        )
    return CHART_SPECS[chart_id]


__all__ = [
    "CHART_TYPES",
    "X_KINDS",
    "SPEC_FIELDS",
    "UNIT_PATTERN",
    "has_unit",
    "ChartSpec",
    "CHART_SPECS",
    "CHART_IDS",
    "REQUIRED_CHART_IDS",
    "CHART_TABLE_COLUMNS",
    "get_chart_spec",
]
