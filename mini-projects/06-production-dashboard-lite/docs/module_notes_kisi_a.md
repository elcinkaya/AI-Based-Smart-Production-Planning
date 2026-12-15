# Mini Proje 6 – Modül Notları (Kişi A Bölümü)

> **Birleştirme Notu (Kişi C için):** Bu dosya, ortak `docs/module_notes.md` içinde yer alacak **"Standartlar, veri erişimi ve kontrol (Kişi A)"** bölümüdür. Birleştirme (merge) aşamasında doğrudan `docs/module_notes.md` dosyasına eklenebilir.

---

## 1. Standartlar, Veri Erişimi ve Kontrol (Kişi A)

### 1.1 Sorumluluk Kapsamı
- `production_dashboard/standards.py`: Görsel sabitler, renk körlüğüne uygun paletler, sayı/yüzde biçimleme yardımcıları ve `apply_standard_layout`.
- `production_dashboard/chart_catalog.py`: `ChartSpec` sınıfı, 6 grafik tanımı (`CHART_SPECS`), 4 zorunlu grafik listesi (`REQUIRED_CHART_IDS`), 6 grafik tablosunun sütun sözleşmesi (`CHART_TABLE_COLUMNS`) ve `get_chart_spec`.
- `production_dashboard/data_access.py`: MP5 hattını gerektiğinde çalıştıran `prepare_input_data`, MP5 CSV dosyalarını şema doğrulamasıyla yükleyen `load_dashboard_data`, 6 grafik tablosunu üreten `build_chart_data` ve ortak `context` sözlüğünü oluşturan `build_chart_context`.
- `production_dashboard/insights.py`: Her 6 grafik için veriden dinamik hesaplanan Türkçe tek cümlelik özet üreticisi (`build_insight`, `correlation_strength`).
- `production_dashboard/lint.py`: Bölüm 3.6'daki 12 kuralı tablo sırasıyla denetleyen `lint_figure` ve `LINT_CODES`.
- `docs/chart_standards.md`: Bölüm 3.2–3.6 kurallarının gerekçeli tasarım rehberi.
- `tests/test_standards_catalog.py`, `tests/test_data_access.py`, `tests/test_insights_lint.py`: 42 birim testi (Pandas/Plotly uyarıları hata sayılacak şekilde `-W error` ile doğrulanmış).

---

### 1.2 Görsel Standartlar (`standards.py`)
```python
FONT_FAMILY = "Arial, sans-serif"
MAX_TITLE_LENGTH = 70
FIGURE_HEIGHT = 520
MACHINE_COLORS = {"M1": "#009E73", "M2": "#E69F00", "M3": "#CC79A7", "M4": "#D55E00", "M5": "#56B4E9"}
SERIES_COLORS = {"planned_units": "#9AA0A6", "actual_units": "#0B5CAD", "moving_average": "#E8710A"}
INCOMPLETE_DAY_COLOR = "#D55E00"

format_number(value: float, decimals: int = 0) -> str
format_percent(value: float, decimals: int = 2) -> str
get_machine_color(machine_id: str) -> str
map_machine_colors(machine_ids) -> list[str]
apply_standard_layout(fig: go.Figure, spec: ChartSpec, title: str, insight: str) -> go.Figure
```
- `format_number` ve `format_percent`, MP1–MP5 rapor biçimiyle uyumludur: ondalık nokta, binlik ayırıcı yok, yüzde öneki `%`, ASCII eksi (`-0` normalize edilerek `0` yazılır).
- `apply_standard_layout` figüre `plotly_white` şablonunu, Arial 12/18 yazı tipini, `separators="."` ayarını, 520 px yüksekliği, `autosize=True` düzenini, sol hizalı başlığı, `spec` eksen başlıklarını, `len(fig.data) >= 2` lejant kuralını, sütun/çizgi grafiklerde açık aralık verilmemişse `rangemode="tozero"` tabanını ve grafik altındaki 3 satırlık açıklamayı (`Nasıl okunur:` / `Özet:` / `Kaynak:`) uygular. Aynı figür nesnesini döndürür; tekrar çağrıldığında açıklama notunu çoğaltmadan günceller.

---

### 1.3 Grafik Kataloğu (`chart_catalog.py`)
```python
class ChartSpec:
    def __init__(self, chart_id, chart_type, title_template, x_title, y_title,
                 x_kind, how_to_read, source, required)
    def render_title(self, **values) -> str
    def to_dict(self) -> dict
    @classmethod
    def from_dict(cls, data: dict) -> "ChartSpec"
    def __repr__(self) -> str

CHART_SPECS: dict[str, ChartSpec]
CHART_IDS: list[str]
REQUIRED_CHART_IDS: list[str]
CHART_TABLE_COLUMNS: dict[str, list[str]]
get_chart_spec(chart_id: str) -> ChartSpec
```
- MP2/MP4 nesne sözleşmesine uyar: tüm doğrulamalar `__init__` içindedir, alanlar salt okunurdur, `to_dict()` JSON uyumludur ve `from_dict()` birebir geri kurar.
- Sayısal eksenlerin `(birim)` ile bitmesi, tarih/kategori eksenlerinin birimsiz olması ve başlığın 70 karakteri aşmaması `ChartSpec` düzeyinde de garanti altına alınır.
- `CHART_SPECS` dashboard sırasındadır: `daily_production_trend`, `machine_downtime_rate`, `weekly_planned_vs_actual`, `machine_capacity_utilization` (zorunlu) ve `attainment_distribution`, `downtime_vs_attainment` (ek).

---

### 1.4 Veri Erişimi ve Grafik Tabloları (`data_access.py`)
```python
prepare_input_data(data_dir: str, factory: dict, force: bool = False) -> dict
load_dashboard_data(data_dir: str, factory: dict) -> dict
build_chart_data(data: dict) -> dict
build_chart_context(data: dict) -> dict
```
- **MP5 Entegrasyonu:** Hiçbir KPI formülü yeniden yazılmaz. `prepare_input_data`, MP5 analiz dosyaları (`MP5_INPUT_FILES`) eksikse veya `force=True` ise doğrudan MP5'in `write_raw_datasets`, `load_records_dataframe`, `clean_records`, `add_derived_columns`, `build_kpi_tables`, `build_daily_series`, `build_weekly_summary` ve `save_analysis_outputs` fonksiyonlarını çalıştırır; dosyalar mevcutsa ve `force=False` ise gereksiz yere yeniden üretmez.
- `load_dashboard_data`, MP5 `schema.py` sabitleriyle sütun doğrulaması yapar; `analysis_dataset.csv` dosyasını `parse_dates=['production_date', 'week_start']` ile okur; `weekly_summary` tablosunu MP5 `build_weekly_summary`, `summary` sözlüğünü `summarize_kpi`, `machine_master` tablosunu `build_machine_master` ile üretir; `expected_record_count` değerini uygun makinelerin `shift_count` toplamından hesaplar (örnek fabrikada `5`).
- `build_chart_data` tamamen vektörel çalışır, girdi DataFrame'lerini değiştirmez ve Bölüm 3.3'teki 6 tabloyu döndürür. Tek türetilmiş alan `downtime_rate_pct = 100 - availability_pct` değeridir.

---

### 1.5 Özet Cümleleri ve Otomatik Standart Kontrolü (`insights.py`, `lint.py`)
```python
build_insight(chart_id: str, chart_data: pd.DataFrame, context: dict) -> str
correlation_strength(r: float) -> str
lint_figure(fig: go.Figure, spec: ChartSpec) -> list[str]
```
- `build_insight` her grafik için gerçek tablo verilerinden dinamik olarak Türkçe tek cümle üretir; `downtime_vs_attainment` grafiğinde Pearson `r` eşiklerini (`|r| >= 0.7` güçlü, `0.4 <= |r| < 0.7` orta, `|r| < 0.4` zayıf) uygular ve her zaman `"bu ilişki nedensellik kanıtlamaz"` uyarısını ekler.
- `lint_figure`, Bölüm 3.6 tablo sırasındaki 12 kuralın tamamını denetler, girdi figürünü değiştirmez ve sorunsuz figürde `[]` döndürür.

---

### 1.6 Ana Projeye Taşınacak Bileşenler (MP19 Streamlit / MP21 FastAPI)
- `standards.py` + `chart_catalog.py`: Streamlit (`st.plotly_chart`) ve FastAPI (`fig.to_json()`) arayüzlerinde tek kaynaklı görsel tema, renk tutarlılığı ve başlık/eksen sözleşmesi olarak doğrudan yeniden kullanılabilir.
- `lint_figure`: CI/CD ve otomatik kalite kapısında üretim dashboard'larına yeni eklenen tüm Plotly figürlerini doğrulamak için doğrudan taşınabilir.
- `build_chart_data` ve `build_insight`: Veri hazırlama ile sunum katmanını ayırdığı için hem statik HTML hem de etkileşimli web/API servislerinde değişmeden kullanılabilir.
