# Grafik Standartları ve Tasarım Kuralları (Mini Proje 6)

Bu belge, **Mini Proje 6: Plotly ile Üretim Dashboard Lite** kapsamında kullanılan grafik seçimi, veri sözleşmesi, görsel standartlaştırma, özet cümlesi (insight) ve otomatik standart kontrolü (`lint_figure`) kurallarını sade bir dille özetler. Kurallar `production_dashboard/standards.py`, `chart_catalog.py`, `data_access.py`, `insights.py` ve `lint.py` modüllerinde uygulanmıştır.

---

## 1. Grafik Seçimi ve Gerekçeleri

Dashboard'da 4 zorunlu (roadmap) ve 2 ek dağılım grafiği olmak üzere 6 grafik yer alır:

| # | `chart_id` | İşletme Sorusu | Grafik Türü | Neden Bu Tür? | Bilinçli Olarak Kullanılmayanlar |
|---|---|---|---|---|---|
| 1 | `daily_production_trend` | Üretim zaman içinde nasıl gidiyor? | Çizgi (`line`) | Zaman sürekliliğini ve 7 günlük hareketli ortalama ile trendi tek bakışta gösterir. | 120 sütunluk çubuk grafik (okunmaz). |
| 2 | `machine_downtime_rate` | Hangi makine ne kadar duruyor? | Sütun (`bar`) | Kategoriler (makineler) arası oransal karşılaştırma için en net gösterimdir. | **Ham toplam duruş saati** (makinelerin kayıt sayıları farklıdır; örn. M2 günde 2 vardiya ile 220 kayıt, M1 107 kayıt ürettiği için ham saat yanıltıcıdır), pasta grafik. |
| 3 | `weekly_planned_vs_actual` | Planlanan (talep) ile gerçekleşen ne kadar uyuşuyor? | Gruplanmış sütun (`grouped_bar`) | İki büyüklüğü aynı ölçek ve aynı eksende yan yana karşılaştırır. | İkinci y ekseni (ölçek çarpıtması), yığılmış sütun (plan ile gerçekleşen toplanmaz). |
| 4 | `machine_capacity_utilization` | Makine kapasitesi ne kadar kullanılıyor? | Azalan sıralı sütun (`bar`) + %100 referans çizgisi | Makineleri kullanım oranına göre sıralar ve %100 kapasite sınırına uzaklığı gösterir. | Gösterge kadranı (yer israfı), pasta grafik. |
| 5 | `attainment_distribution` | Gerçekleşme oranları nasıl dağılıyor? | Histogram görünümlü sütun (`histogram_bar`) | Tek bir ortalama yerine dağılım şeklini ve %100 altı yığılmayı gösterir (ek grafik). | Tek ortalama değer. |
| 6 | `downtime_vs_attainment` | Duruş ile gerçekleşme arasında ilişki var mı? | Dağılım (`scatter`) | İki sürekli değişken arasındaki ilişkiyi makine kırılımında gösterir (ek grafik). | Çizgi grafik (kayıtlar sıralı zaman serisi değil). |

**Genel yasaklar:** 3B grafikler, pasta grafikler, çift y ekseni (`yaxis2`), sıfırdan başlamayan (kesik) sütun eksenleri ve animasyonlar kullanılmaz.

---

## 2. Veri Sözleşmesi Kuralları

- Grafik katmanı KPI formüllerini yeniden yazmaz; tüm temel KPI değerleri MP5 çıktılarından (`analysis_dataset.csv`, `daily_series.csv`, `kpi_by_machine.csv` ve MP5 `build_weekly_summary` / `summarize_kpi`) gelir.
- İzin verilen tek türetilmiş grafik alanı `downtime_rate_pct = 100 - availability_pct` değeridir; MP5 CSV dosyalarına geri yazılmaz.
- **Eksik günler:** Kaydı olmayan günlerde `total_actual_units` ve `actual_units_ma7` değeri `0` değil `NaN` yapılır; böylece çizgi grafiğinde üretim sıfırmış gibi yanlış bir düşüş yerine gerçek bir boşluk görünür.
- **Eksik kayıtlı günler:** Kaydı olan ancak `record_count < expected_record_count` (örnek fabrikada `< 5`) olan günler `is_incomplete_day = True` olarak işaretlenir ve grafikte `x` sembolüyle vurgulanır.
- **Kısmi haftalar:** 7 günden az verisi bulunan (`is_complete_week == False`) ilk ve son kısmi haftalar haftalık sütun grafiğinden çıkarılır; aksi hâlde eksik haftalar yapay bir üretim düşüşü gibi görünür.
- **Histogram aralıkları:** Gerçekleşme oranı dağılımı 5 puanlık sabit genişlikle (`floor(min/5)*5` – `ceil(max/5)*5`) `numpy.histogram` ile hesaplanır; böylece çubuk yükseklikleri testlerde birebir doğrulanabilir.

---

## 3. Metin, Sayı Biçimi, Renk ve Düzen Standartları

### Metin ve Başlıklar
- **Başlık sınırı:** En fazla **70 karakter**; kalıp *"Ne – Kapsam"* (örn. `Günlük Üretim Trendi (2026-10-01 – 2027-01-28)`). Uzun başlıklar mobil/dar görünümde taşar ve okumayı zorlaştırır.
- **Eksen başlıkları ve birimler:** Sayısal eksenlerin başlığı mutlaka parantez içinde birimle biter (örn. `Gerçekleşen üretim (adet/gün)`, `Duruş oranı (%)`). Tarih (`Tarih`, `Hafta başlangıcı`) ve kategori (`Makine`) eksenleri birimsizdir.
- **Üç satırlık açıklama:** Her figürün altında sabit biçimli üç satır bulunur:
  1. `Nasıl okunur:` (sabit tek cümlelik okuma rehberi)
  2. `Özet:` (veriden dinamik hesaplanan tek cümle)
  3. `Kaynak:` (MP5 kaynak dosya adı)
- **Lejant:** Yalnızca 2 veya daha fazla iz varsa görünür; tek izli grafiklerde gereksiz kalabalık yapmaz. Her izin Türkçe `name` değeri bulunur.

### Sayı Biçimi
- Ondalık ayracı nokta (`.`), binlik ayırıcı **yok** (`2254`, `92.32`), yüzde öneki metinde `%` (`%92.32`), negatif sayılar ASCII eksi (`-20934`).
- Plotly biçim tanımlarında binlik gruplama (`:,` / `:,.0f`) yasaktır; `:.0f` ve `:.2f` kullanılır.
- Yuvarlama yalnızca metin ve etiket gösteriminde yapılır; figür izlerindeki ham veriler yuvarlanmaz.

### Renk Paletleri (Renk Körlüğüne Uygun, Tek Kaynak)
- **Makineler (`MACHINE_COLORS`):**
  - `M1`: `#009E73` | `M2`: `#E69F00` | `M3`: `#CC79A7` | `M4`: `#D55E00` | `M5`: `#56B4E9`
  - Aynı makine tüm grafiklerde aynı renkte görünür; böylece okuyucu grafikler arasında renk eşleştirme yükü yaşamaz.
- **Seriler (`SERIES_COLORS`):**
  - `planned_units`: `#9AA0A6` (gri) | `actual_units`: `#0B5CAD` (mavi) | `moving_average`: `#E8710A` (turuncu)
- **Eksik kayıtlı gün işareti:** `#D55E00`, `x` sembolü.

### Düzen
- Şablon: `plotly_white`, yazı tipi: `Arial, sans-serif` (gövde 12 pt, başlık 18 pt).
- Yükseklik: `520` piksel, genişlik otomatik (`autosize=True`), başlık sol hizalı (`x=0`).
- Sütun eksenleri her zaman sıfırdan başlar (`rangemode="tozero"` veya `range=[0, 100]`); sıfırdan başlamayan sütunlar farkları olduğundan büyük gösterir.
- Çizgi izlerinde `connectgaps=False` zorunludur; boşlukların üzerinden çizgi çekilmesi eksik veriyi gizler.

---

## 4. Özet Cümleleri (Insight) Kuralları

- `build_insight(chart_id, chart_data, context)` her grafik için gerçek tablo verilerinden hesaplanan tek bir Türkçe cümle üretir; hiçbir değer sabit metin olarak kodlanmaz.
- Korelasyon grafiğinde (`downtime_vs_attainment`) Pearson `r` katsayısı için güç eşikleri:
  - `|r| >= 0.7` → **güçlü**
  - `0.4 <= |r| < 0.7` → **orta**
  - `|r| < 0.4` → **zayıf**
- İlişki cümlesi her zaman **"bu ilişki nedensellik kanıtlamaz"** uyarısını içerir; korelasyonun tek başına neden-sonuç ilişkisi kanıtlamadığı kullanıcıya açıkça hatırlatılır.

---

## 5. Otomatik Standart Kontrolü (`lint_figure`)

`lint_figure(fig, spec)` bir figürü aşağıdaki 12 kurala göre denetler ve sorun kodlarını bu sırayla döndürür. Standartlara tam uyan bir figür boş liste (`[]`) döndürür.

| Sıra | Kod | Ne Zaman Verilir? |
|---|---|---|
| 1 | `missing_title` | Başlık yok veya boş. |
| 2 | `title_too_long` | Başlık 70 karakterden uzun. |
| 3 | `missing_axis_title` | x veya y ekseninde başlık yok. |
| 4 | `missing_unit` | Sayısal eksenin başlığı `(birim)` ile bitmiyor. |
| 5 | `bar_axis_not_zero_based` | Sütun grafiğinin y ekseni sıfırdan başlamıyor. |
| 6 | `secondary_axis_used` | İkinci y ekseni (`yaxis2`) tanımlı veya kullanılıyor. |
| 7 | `missing_legend_name` | 2 veya daha fazla iz var ve en az birinin adı boş/yok. |
| 8 | `missing_description` | `"Nasıl okunur"` ve `"Kaynak:"` içeren açıklama notu yok. |
| 9 | `grouped_number_format` | Hover şablonunda veya eksen biçiminde binlik gruplama (`:,` / `,`) var. |
| 10 | `wrong_font` | Yazı tipi ailesi `Arial` değil. |
| 11 | `gaps_connected` | Çizgi grafiğinde `connectgaps=False` ayarlı değil. |
| 12 | `missing_hover_template` | En az bir izde `hovertemplate` tanımlı değil. |
