# Mini Proje 6 – Modül Notları (`production_dashboard`)

Bu belge, **Mini Proje 6: Plotly ile Üretim Dashboard Lite** kapsamında üç ekip üyesinin (Kişi A, Kişi B, Kişi C) geliştirdiği modüllerin teknik özetini, sözleşmelerini, entegrasyon kararlarını ve sonraki mini projelere (özellikle MP19 Streamlit ve MP21 FastAPI) aktarılacak bileşenleri bir araya getirir.

---

## 1. Standartlar, Veri Erişimi ve Kontrol (Kişi A)

### 1.1 Sorumluluk Kapsamı
- `production_dashboard/standards.py`: Görsel sabitler, renk körlüğüne uygun paletler, sayı/yüzde biçimleme yardımcıları ve `apply_standard_layout`.
- `production_dashboard/chart_catalog.py`: `ChartSpec` sınıfı, 6 grafik tanımı (`CHART_SPECS`), 4 zorunlu grafik listesi (`REQUIRED_CHART_IDS`), 6 grafik tablosunun sütun sözleşmesi (`CHART_TABLE_COLUMNS`) ve `get_chart_spec`.
- `production_dashboard/data_access.py`: MP5 hattını gerektiğinde çalıştıran `prepare_input_data`, MP5 CSV dosyalarını şema doğrulamasıyla yükleyen `load_dashboard_data`, 6 grafik tablosunu üreten `build_chart_data` ve ortak `context` sözlüğünü oluşturan `build_chart_context`.
- `production_dashboard/insights.py`: Her 6 grafik için veriden dinamik hesaplanan Türkçe tek cümlelik özet üreticisi (`build_insight`, `correlation_strength`).
- `production_dashboard/lint.py`: Bölüm 3.6'daki 12 kuralı tablo sırasıyla denetleyen `lint_figure` ve `LINT_CODES`.
- `docs/chart_standards.md`: Bölüm 3.2–3.6 kurallarının gerekçeli tasarım rehberi.
- `tests/test_standards_catalog.py`, `tests/test_data_access.py`, `tests/test_insights_lint.py`: 42 birim testi.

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
- `apply_standard_layout` figüre `plotly_white` şablonunu, Arial 12/18 yazı tipini, `separators="."` ayarını, 520 px yüksekliği, `autosize=True` düzenini, sol hizalı başlığı, `spec` eksen başlıklarını, `len(fig.data) >= 2` lejant kuralını, sütun/çizgi grafiklerde açık aralık verilmemişse `rangemode="tozero"` tabanını ve grafik altındaki 3 satırlık açıklamayı (`Nasıl okunur:` / `Özet:` / `Kaynak:`) uygular.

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
- `CHART_SPECS` dashboard sırasındadır: `daily_production_trend`, `machine_downtime_rate`, `weekly_planned_vs_actual`, `machine_capacity_utilization` (zorunlu) ve `attainment_distribution`, `downtime_vs_attainment` (ek).

### 1.4 Veri Erişimi ve Grafik Tabloları (`data_access.py`)
```python
prepare_input_data(data_dir: str, factory: dict, force: bool = False) -> dict
load_dashboard_data(data_dir: str, factory: dict) -> dict
build_chart_data(data: dict) -> dict
build_chart_context(data: dict) -> dict
```
- Hiçbir KPI formülü yeniden yazılmaz; tek türetilmiş alan `downtime_rate_pct = 100 - availability_pct` değeridir.
- `prepare_input_data`, MP5 çıktı dosyaları eksikse (veya `force=True` ise) MP5 veri hattını çalıştırır.
- `load_dashboard_data`, MP5 `schema.py` sabitleriyle sütun doğrulaması yapar; `weekly_summary` tablosunu `build_weekly_summary`, `summary` sözlüğünü `summarize_kpi`, `machine_master` tablosunu `build_machine_master` ile üretir; `expected_record_count` değerini uygun makinelerin `shift_count` toplamından hesaplar (örnek fabrikada `5`).

### 1.5 Özet Cümleleri ve Otomatik Standart Kontrolü (`insights.py`, `lint.py`)
```python
build_insight(chart_id: str, chart_data: pd.DataFrame, context: dict) -> str
correlation_strength(r: float) -> str
lint_figure(fig: go.Figure, spec: ChartSpec) -> list[str]
```
- `build_insight` her grafik için gerçek tablo verilerinden dinamik Türkçe tek cümle üretir; `downtime_vs_attainment` grafiğinde Pearson `r` eşiklerini (`|r| >= 0.7` güçlü, `0.4 <= |r| < 0.7` orta, `|r| < 0.4` zayıf) uygular ve her zaman `"bu ilişki nedensellik kanıtlamaz"` uyarısını ekler.
- `lint_figure`, Bölüm 3.6 tablo sırasındaki 12 kuralın tamamını denetler, girdi figürünü değiştirmez ve sorunsuz figürde `[]` döndürür.

---

## 2. Grafik Oluşturucular (Kişi B)

### 2.1 Sorumluluk Kapsamı
- `production_dashboard/charts.py`: Altı figür oluşturucu, `FIGURE_BUILDERS` kaydı, `build_figure` ve `build_all_figures`.
- `tests/test_charts.py`: 43 birim testi.

### 2.2 Dışa Açık Fonksiyonlar
```python
build_daily_production_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_machine_downtime_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_weekly_planned_vs_actual_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_machine_utilization_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_attainment_distribution_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_downtime_vs_attainment_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_all_figures(chart_data: dict, context: dict) -> dict
build_figure(chart_id: str, chart_data: pd.DataFrame, context: dict) -> go.Figure
FIGURE_BUILDERS: dict[str, Callable]
```

### 2.3 Ortak Akış ve Grafikler
Her oluşturucu saf fonksiyondur: girdi DataFrame'ini değiştirmez, dosya yazmaz, `show()` çağırmaz, `get_chart_spec` → `build_insight` → iz çizimi → `apply_standard_layout` sırasını izler.

| # | `chart_id` | İzler | Önemli Kurallar |
|---|------------|-------|-----------------|
| 1 | `daily_production_trend` | 2 çizgi (+1 işaret izi) | `connectgaps=False`; eksik günler `NaN` (boşluk); kayıt sayısı eksik günler `#D55E00` `x` işareti; y ekseni sıfırdan başlar |
| 2 | `machine_downtime_rate` | 1 sütun | `machine_id` alfabetik; her çubuk `MACHINE_COLORS`; ipucunda toplam duruş saati ve kayıt sayısı |
| 3 | `weekly_planned_vs_actual` | 2 sütun | "Planlanan (talep)" gri, "Gerçekleşen" mavi; `barmode='group'`; tek y ekseni; kısmi haftalar hariç |
| 4 | `machine_capacity_utilization` | 1 sütun + referans çizgisi | Azalan sıra; makine renkleri; `range=[0, 100]`; %100 kesikli "Kapasite sınırı (%100)" çizgisi |
| 5 | `attainment_distribution` | 1 sütun | NumPy histogram aralıkları; `bargap=0`; renk `SERIES_COLORS['actual_units']` |
| 6 | `downtime_vs_attainment` | Makine başına 1 dağılım izi | Makine rengi, saydamlık 0.5; ipucunda kayıt no, vardiya, duruş saati, gerçekleşme oranı |

---

## 3. Dashboard Sayfası, Dışa Aktarım, Uygulama ve Entegrasyon (Kişi C)

### 3.1 Sorumluluk Kapsamı
- `production_dashboard/dashboard.py`: 4 KPI özet kutusu (`build_summary_tiles`), tek sayfalık çevrimdışı Türkçe HTML dashboard (`build_dashboard_html`), UTF-8 dosya kaydı (`save_dashboard`) ve sabit div kimliği yardımcısı (`chart_div_id`).
- `production_dashboard/export.py`: Grafik başına HTML dışa aktarımı (`export_figures_html`, `include_plotlyjs='directory'`), JSON dışa aktarımı (`export_figures_json`, `fig.to_json()`), lint raporu CSV kaydı (`save_lint_report`), toplu lint (`lint_all_figures`) ve uçtan uca veri/dashboard hattı (`build_dashboard_state`, `run_dashboard_pipeline`).
- `production_dashboard/__init__.py`: Paketin tek yetkili dışa aktarım (public API) giriş noktası.
- `main.py`: MP1'in `get_number()` fonksiyonunu yeniden kullanan 7 seçenekli Türkçe konsol menüsü.
- `tests/test_dashboard.py`, `tests/test_export.py`, `tests/test_integration.py`: 27 birim ve uçtan uca entegrasyon testi (toplam proje genelinde 112 test).
- `requirements.txt`, `.gitignore`, `README.md`, `docs/screenshot.png`, nihai `docs/module_notes.md` ve MP2–MP5 paketlerinin değiştirilmeden entegrasyonu.

### 3.2 Dışa Açık Fonksiyonlar
```python
# dashboard.py
build_summary_tiles(summary: dict) -> list[dict]
build_dashboard_html(figures: dict, summary: dict, context: dict) -> str
save_dashboard(path: str, html: str) -> None
chart_div_id(chart_id: str) -> str

# export.py
export_figures_html(figures: dict, out_dir: str) -> list[str]
export_figures_json(figures: dict, out_dir: str) -> list[str]
save_lint_report(path: str, lint_results: dict) -> None
lint_all_figures(figures: dict) -> dict
build_dashboard_state(data_dir: str, force: bool = False) -> dict
run_dashboard_pipeline(data_dir: str, out_dir: str, force: bool = False) -> dict
```

### 3.3 Tasarım Kararları ve Entegrasyon Garantileri
- **KPI Yeniden Hesaplanmaz:** `build_summary_tiles()`, MP5 `summarize_kpi()` sözlüğündeki `total_planned_units`, `total_actual_units`, `production_gap` ve `attainment_pct` değerlerini yalnızca `standards.format_number` ve `standards.format_percent` ile biçimlendirir.
- **Tam Çevrimdışı ve Tek Dosya Dashboard:** `build_dashboard_html()` içinde hiçbir harici `<script src="http...">`, `<link href="http...">` veya `@import` bulunmaz. Plotly.js yalnızca ilk grafikle birlikte bir kez gömülür (`output/dashboard.html` boyutu 4.69 MB < 8 MB üst sınırı).
- **Deterministik Çıktı:** Tüm grafik kaplarının kimliği `chart-<chart_id>` biçiminde sabittir; rastgele kimlik veya tarih-saat damgası eklenmez. Aynı girdiden bayt düzeyinde birebir aynı HTML üretilir.
- **Sıfır-Dosya Lint Kapısı:** `run_dashboard_pipeline()` tüm altı figürü ürettikten sonra `lint_all_figures()` kontrolünü dosya yazımından önce çalıştırır. Herhangi bir figürde tek bir lint sorunu bile varsa hiçbir dosya/klasör yazmadan Türkçe `ValueError` fırlatır.
- **Bölüm 7 Eksikliği Notu:** Proje planı Word belgesi Bölüm 7 referanslarına atıf yapmakta, ancak teslim edilen belgede Bölüm 7 yer almamaktadır. Bu nedenle hiçbir altın sayısal değer uydurulmamış; testler Bölüm 3–5 kuralları ve MP5'in doğrulanmış gerçek çıktıları (546 temiz kayıt, 4 makine, 120 gün) üzerinden oluşturulmuştur.

---

## 4. Sonraki Mini Projelere Aktarılacak Bileşenler

| Bileşen | Hedef Proje | Kullanım Şekli |
|---------|-------------|----------------|
| `production_dashboard.standards` & `chart_catalog` | MP7+, MP19 (Streamlit), MP21 (FastAPI) | Tek kaynaklı görsel tema, renk körlüğüne uygun makine/seri paletleri, başlık ve eksen sözleşmesi |
| `production_dashboard.data_access.build_chart_data` | MP19, MP21 | Sunum katmanından bağımsız, vektörel grafik tablosu üretimi |
| `production_dashboard.charts.build_all_figures` / `build_figure` | MP19 (`st.plotly_chart`), MP21 (`fig.to_json()`) | Yan etkisiz saf `go.Figure` üreticileri |
| `production_dashboard.lint.lint_figure` | MP7+, CI/CD | Otomatik görsel kalite kapısı (12 kural) |
| `production_dashboard.dashboard.build_summary_tiles` | MP19, MP21 | MP5 özet sözlüğünden doğrudan KPI kart verisi üretimi |
| `production_dashboard.export.export_figures_json` & `run_dashboard_pipeline` | MP19, MP21 | API'ye servis edilebilir geçerli Plotly JSON çıktıları ve uçtan uca orkestrasyon |
