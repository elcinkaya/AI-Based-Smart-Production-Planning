# Mini Proje 6 – Modül Notları (Kişi B Bölümü)

> **Birleştirme Notu (Kişi C için):** Bu dosya, ortak `docs/module_notes.md` içinde yer alacak **"Grafik oluşturucular (Kişi B)"** bölümüdür. Birleştirme aşamasında doğrudan eklenebilir.

---

## 2. Grafik Oluşturucular (Kişi B)

### 2.1 Sorumluluk Kapsamı
- `production_dashboard/charts.py`: Altı figür oluşturucu, `FIGURE_BUILDERS` kaydı, `build_figure` ve `build_all_figures`.
- `tests/test_charts.py`: 43 birim testi (Pandas/Plotly uyarıları hata sayılır, `-W error`).

### 2.2 Dışa Açık Fonksiyonlar
```python
build_daily_production_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_machine_downtime_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_weekly_planned_vs_actual_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_machine_utilization_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_attainment_distribution_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_downtime_vs_attainment_figure(chart_data: pd.DataFrame, context: dict) -> go.Figure
build_all_figures(chart_data: dict, context: dict) -> dict      # {chart_id: go.Figure}, CHART_IDS sırası
build_figure(chart_id: str, chart_data: pd.DataFrame, context: dict) -> go.Figure   # tek grafik (yardımcı)
FIGURE_BUILDERS: dict[str, Callable]                            # chart_id -> oluşturucu
```
- `chart_data`: `data_access.build_chart_data(data)` çıktısı; `context`: `data_access.build_chart_context(data)` çıktısı (`date_from`, `date_to`, `expected_record_count`).
- Kişi C kullanımı: `figures = build_all_figures(build_chart_data(data), build_chart_context(data))` → her figür `lint_figure(fig, get_chart_spec(chart_id))` ile `[]` vermelidir.

### 2.3 Ortak Akış (her oluşturucu)
1. Girdi doğrulama: `DataFrame` değilse `TypeError`; Bölüm 3.3 sütunu eksikse, tablo boşsa veya `context` anahtarı eksikse Türkçe `ValueError`.
2. `get_chart_spec(chart_id)` → başlık şablonu, eksen adları, kaynak dosya.
3. `build_insight(chart_id, chart_data, context)` → “Özet:” cümlesi.
4. İzler sütun dizilerinden (`to_numpy(copy=True)`) çizilir; satır döngüsü yoktur (yalnızca grafik 6'da makine başına `groupby` döngüsü – Bölüm 5 izni).
5. En son `apply_standard_layout(fig, spec, title, insight)`.

Fonksiyonlar saftır: girdi tablosu değişmez (testle doğrulanır), dosya yazılmaz, `show()` çağrılmaz, rastgelelik yoktur (aynı girdi → aynı `to_json()`).

### 2.4 Grafikler
| # | chart_id | İzler | Önemli kurallar |
|---|----------|-------|-----------------|
| 1 | `daily_production_trend` | 2 çizgi (+1 işaret izi) | `connectgaps=False`; `is_missing_day` satırları her durumda NaN çizilir (boşluk); eksik kayıtlı günler `#D55E00` x işareti, hiç yoksa iz eklenmez; tarih dizisi ardışık/tekrarsız değilse `ValueError`; ipucu: tarih, değer, kayıt sayısı |
| 2 | `machine_downtime_rate` | 1 sütun | `machine_id` alfabetik; her çubuk `MACHINE_COLORS`; ipucu: toplam duruş saati ve kayıt sayısı; y ekseni `tozero` |
| 3 | `weekly_planned_vs_actual` | 2 sütun | “Planlanan (talep)” gri, “Gerçekleşen” mavi; `barmode='group'`; tek y ekseni; ipucu: gerçekleşme oranı, kayıt sayısı |
| 4 | `machine_capacity_utilization` | 1 sütun + referans çizgisi | Azalan sıra (eşitlikte `machine_id`); makine renkleri; `range=[0, 100]`; %100'de kesikli çizgi “Kapasite sınırı (%100)” |
| 5 | `attainment_distribution` | 1 sütun | A'nın NumPy bin'leri (Plotly histogramı değil); `bin_label` kategori ekseninde `bin_start` sırasıyla; `bargap=0`; renk `SERIES_COLORS['actual_units']` |
| 6 | `downtime_vs_attainment` | makine başına 1 dağılım izi | Makine rengi, saydamlık 0.5; ipucu: kayıt no, vardiya (Sabah/Öğleden sonra/Gece), duruş saati, gerçekleşme oranı |

- Yüzdeler ipuçlarında Türkçe önekle yazılır (`%%{y:.2f}` → `%92.32`); biçimlerde gruplama yoktur (`:.0f`, `:.2f`).
- Grafiklerde KPI hesaplanmaz; değerler yuvarlanmadan çizilir.

### 2.5 Bilinçli Kararlar ve Sınırlar
- **Grafik 4 üst sınırı:** Şartname `range=[0, 100]` ister. Bir makine %100'ü aşarsa çubuk kırpılmasın diye üst sınır o değere yükseltilir (eksen yine sıfırdan başlar). Mevcut MP5 verisinde en yüksek değer %82.79 olduğundan aralık `[0, 100]`'dür.
- **Savunmacı sıralama:** Grafik 2, 3, 4, 5 ve 6 sıralamayı oluşturucu içinde de (kopya üzerinde) uygular; `build_chart_data` zaten sıralı verdiği için sonuç değişmez, sırası bozuk tablo gelirse de standart korunur.
- **Vardiya adları:** MP3 kodları (`morning/afternoon/night`) yalnızca ipucunda Türkçeye çevrilir; veri değişmez.
- **Bölüm 7 altın değerleri** teslim edilen belgede yoktu; testler figür verisini kaynak tabloyla ve doğrulanmış MP5 çıktısıyla (546 kayıt, M1/M2/M3/M5) karşılaştırır, uydurma değer içermez.

### 2.6 Ana Projeye Taşınacak Bileşenler
- `build_all_figures` / `build_figure`: MP19'da `st.plotly_chart(fig)`, MP21'de `fig.to_json()` ile değişmeden kullanılır.
- `FIGURE_BUILDERS`: Yeni grafik eklemek için tek kayıt noktası (ChartSpec + tablo + oluşturucu aynı `chart_id` ile).
