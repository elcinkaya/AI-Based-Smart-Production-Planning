# Mini Proje 6: Plotly ile Üretim Dashboard Lite

**Ana Proje:** AI-Based Smart Production Planning and Decision Support System (23 Mini Projenin 6.sı – Sprint 1)  
**Dil ve Sürümler:** Python 3.12 · NumPy 2.4.4 · Pandas 3.0.2 · Plotly 7.2.0

Bu mini proje, Mini Proje 5'te (MP5) üretilen temizlenmiş üretim verilerini ve KPI tablolarını standartlara uygun, etkileşimli Plotly grafiklerine dönüştürür; otomatik görsel standart kontrolünden (`lint_figure`) geçirir ve **internet bağlantısı olmadan çalışan tek sayfalık bir HTML dashboard** ile ayrı HTML/JSON grafik çıktıları üretir.

---

## 1. Kurulum

Proje klasörüne geçip sanal ortam oluşturarak sabitlenmiş bağımlılıkları kurun:

```powershell
cd mini-projects/06-production-dashboard-lite
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` içeriği:
- `numpy==2.4.4`
- `pandas==3.0.2`
- `plotly==7.2.0`

---

## 2. Çalıştırma

### Etkileşimli Konsol Uygulaması (7 Seçenekli Türkçe Menü)

```powershell
python main.py
```

Menü seçenekleri (girişler MP1'in `get_number()` fonksiyonuyla doğrulanır):
1. Girdi verisini hazırla (MP5 hattını çalıştır; dosyalar mevcutsa yeniden üretme sorusu sorar)
2. Grafikleri oluştur ve standart kontrolünden (`lint`) geçir
3. Dashboard sayfasını oluştur (`output/dashboard.html`)
4. Grafik dosyalarını (HTML ve JSON) dışa aktar
5. Tüm hattı çalıştır (`1 -> 4`)
6. Grafik kataloğunu göster
7. Çıkış

### Python Üzerinden Uçtan Uca Çalıştırma

```python
from production_dashboard import run_dashboard_pipeline

result = run_dashboard_pipeline("data", "output", force=False)
print(result["lint"])
```

### Testleri Çalıştırma

```powershell
python -m unittest discover -s tests -v
```

---

## 3. Veri Kaynakları ve Önceki Mini Projelerle Uyum

Bu proje, önceki mini projelerin paketlerini **değiştirmeden** yeniden kullanır:
- `factory_model/` (MP2) ve `data/sample_factory.json`
- `production_records/` (MP3 — özellikle `inputs.get_number`)
- `capacity_simulation/` (MP4)
- `production_analysis/` (MP5)

MP5 çıktı dosyaları (`clean_records.csv`, `analysis_dataset.csv`, `kpi_by_*.csv`, `daily_series.csv`) Git deposuna eklenmez; eksik olduklarında `prepare_input_data()` MP5 veri hattını otomatik çalıştırır (tohum `42`, **546 temiz kayıt**, `2026-10-01 – 2027-01-28`, 4 aktif makine: `M1`, `M2`, `M3`, `M5`, beklenen günlük kayıt sayısı `5`).

### Dashboard KPI Özet Kutuları (MP5 `summarize_kpi` Çıktısı)

KPI değerleri yeniden hesaplanmaz; doğrudan MP5 özet sözlüğünden alınır:

| KPI Kutusu | Değer |
|------------|-------|
| Planlanan üretim (talep) | `293032 adet` |
| Gerçekleşen üretim | `270519 adet` |
| Üretim farkı (gerçekleşen - plan) | `-22513 adet` |
| Plan gerçekleşme oranı | `%92.32` |

---

## 4. Kullanılan Grafik Türleri ve Gerekçeleri

Dashboard iki sütunlu düzende **4 zorunlu + 2 ek** olmak üzere toplam **6 grafik** içerir:

| # | `chart_id` | Tür | Kaynak | Neden Bu Tür? |
|---|------------|-----|--------|---------------|
| 1 | `daily_production_trend` | Çizgi (zorunlu) | `daily_series.csv` | Zaman sürekliliği, 7 günlük hareketli ortalama ve eksik gün boşlukları |
| 2 | `machine_downtime_rate` | Sütun (zorunlu) | `kpi_by_machine.csv` | Makinelerin kayıt sayıları farklı olduğu için ham saat yerine `100 - availability_pct` oranı |
| 3 | `weekly_planned_vs_actual` | Gruplanmış sütun (zorunlu) | `analysis_dataset.csv` | Tam haftalarda planlanan (talep) ve gerçekleşen üretimi aynı y ekseninde yan yana karşılaştırma |
| 4 | `machine_capacity_utilization` | Sütun + %100 çizgisi (zorunlu) | `kpi_by_machine.csv` | Azalan sıralama ve %100 kapasite sınırına uzaklık |
| 5 | `attainment_distribution` | Histogram / sütun (ek) | `analysis_dataset.csv` | 5 puanlık NumPy aralıklarıyla gerçekleşme oranlarının dağılım şekli |
| 6 | `downtime_vs_attainment` | Dağılım / scatter (ek) | `analysis_dataset.csv` | İki sürekli değişken ilişkisi (makine renkli; nedensellik uyarılı) |

---

## 5. Görsel Standartlar ve Otomatik Kontrol (`lint_figure`)

Detaylı tasarım rehberi [docs/chart_standards.md](docs/chart_standards.md) dosyasındadır. Temel kurallar:
- `plotly_white` şablonu, `Arial, sans-serif` (12 pt metin, 18 pt başlık), yükseklik `520 px`, sol hizalı başlık (en fazla 70 karakter).
- Sayısal eksenlerde birim parantez içinde (`(adet/gün)`, `(%)`, `(saat)`); tarih ve kategori eksenleri birimsiz.
- Binlik ayırıcı kullanılmaz, ondalık nokta ve ASCII eksi kullanılır (`2254`, `%92.32`, `-22513`).
- Sütun grafiklerinin y ekseni sıfırdan başlar; ikinci y ekseni, pasta grafik, 3B ve animasyon yasaktır.
- Renk körlüğüne uygun sabit palet (`MACHINE_COLORS`, `SERIES_COLORS`) tüm grafiklerde tutarlıdır.
- Her grafiğin altında 3 satırlık standart açıklama (`Nasıl okunur:`, `Özet:`, `Kaynak:`) bulunur.
- `run_dashboard_pipeline()`, 12 kuraldan herhangi biri ihlal edilirse **hiçbir çıktı dosyası yazmadan** `ValueError` verir.

---

## 6. Üretilen Çıktı Dosyaları

Hattın çalıştırılmasıyla `output/` altında şu dosyalar üretilir (Git'e eklenmez):
- `output/dashboard.html`: Tek başına ve internetsiz çalışan ana dashboard sayfası (Plotly.js yalnızca bir kez gömülü, ~4.69 MB, deterministik `chart-<chart_id>` kimlikleri).
- `output/charts/<chart_id>.html` + `output/charts/plotly.min.js`: Her grafik için ayrı çevrimdışı HTML dosyası (`include_plotlyjs='directory'`).
- `output/charts_json/<chart_id>.json`: MP19 (Streamlit) ve MP21 (FastAPI) için geçerli Plotly figür JSON dosyaları (`plotly.io.from_json` ile doğrudan yüklenebilir).
- `output/lint_report.csv`: `chart_id,issue` biçiminde standart kontrol raporu (tüm grafikler temiz olduğunda yalnızca başlık satırı).

### Dashboard Önizlemesi

![Üretim Dashboard Lite](docs/screenshot.png)
