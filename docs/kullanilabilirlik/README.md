# Kullanılabilirlik değerlendirmesi: bilişsel adım adım değerlendirme (cognitive walkthrough)

**Sorumlu:** İpek Atak · **Değerlendirme tarihi:** 5 Aralık 2026 · **Değerlendirici:** İpek Atak

Bu belge değerlendirmeden **önce** sabitlenir (persona, görevler, doğru eylem dizileri, başarı ölçütleri),
değerlendirme sırasında doldurulur. Bulgular teknik rapora, teknik doğruluk testlerinden ayrı bir alt bölüm
olarak aktarılır (§6).

**Amaç:** Arayüzün kullanıcıdan karar ya da onay istediği noktaların anlaşılabilirliğini sınamak: arıza
mesajı, “Ağ Onar”, son çare onayı, iptal ve geri alma yolu.

**Kanıtlamadığı şey:** Teşhisin ve onarımın doğruluğunu kanıtlamaz; o, hata enjeksiyonu testlerinin işidir
(`docs/test-raporu/sonuclar.md`).

## 1. Yöntem

- **Bilişsel adım adım değerlendirme** (Wharton vd., 1994). Her görevin doğru eylem dizisindeki **her adım**
  için değerlendiriciler persona gözüyle dört soruyu yanıtlar:

  | | Soru |
  |---|---|
  | **S1** | Kullanıcı bu adımda doğru sonucu elde etmeye çalışacak mı? (Amacı bu mu?) |
  | **S2** | Kullanıcı doğru eylemin (düğme, satır, bağlantı) var olduğunu fark edecek mi? |
  | **S3** | Kullanıcı bu eylemi istediği sonuçla ilişkilendirecek mi? (Etiket ne yapacağını anlatıyor mu?) |
  | **S4** | Eylemden sonra kullanıcı ilerleme olduğunu ve ne olduğunu anlayacak mı? |

  Yanıtlardan biri “hayır” ya da “emin değilim” ise, nedenini anlatan kısa bir **başarısızlık hikâyesi**
  yazılır ve §5'e bulgu olarak eklenir.
- **Değerlendirici (1 kişi):** İpek (arayüzü yazan kişi); persona rolünde soruları yanıtlar ve not tutar.
  - Arayüzü yazan kişi metinleri ezbere bildiği için “anlaşılır” demeye yatkındır. Bu yanlılığı azaltmak için:
    her adımda yalnızca **ekranda yazanı** esas al, bildiğin arka plan bilgisini kullanma. Emin değilsen
    “?” yaz; “?” da bulgu sayılır.
- **Ortam:** Pardus 23.4 XFCE VM, sahte servis: `make run-mock SCENARIO=<senaryo>`. Gerçek ağa dokunulmaz.
  - Sarı “SAHTE SERVİS” bandı ve senaryo listesi değerlendirme dışıdır, görmezden gelinir.
  - Görünüm Pardus'ta değerlendirilir; Qt'nin macOS görünümü farklıdır.
- **Süre:** ~60 dk (görev başına ~10–12 dk + bulguları derleme).
- **Ciddiyet ölçeği (Nielsen):**

  | Puan | Anlamı |
  |---|---|
  | 0 | Sorun değil |
  | 1 | Görünüş |
  | 2 | Küçük |
  | 3 | Büyük: kullanıcı görevi tamamlayamayabilir ya da yanlış karar verebilir |
  | 4 | Felaket: teslimden önce düzeltilmeli |

## 2. Persona

**Kullanıcı: ortaokul öğretmeni.** Sınıfta Pardus kurulu ETAP akıllı tahtayı her gün kullanıyor. Web'de gezinmeyi,
dosya açmayı biliyor.

- Terminal kullanmaz; “DNS”, “ağ geçidi”, “NetworkManager” terimlerini bilmez.
- Yönetici parolasını bilmez.
- Ders sırasında 30 öğrenci beklerken sayfa açılmıyor; amacı **interneti hızla geri getirmek**, olmuyorsa
  kime başvuracağını bilmek.

## 3. Görevler

| No | Görev (persona ile) | Senaryo | Başarı ölçütü |
|---|---|---|---|
| G1 | Sorunun nerede olduğunu ve nedenini anla | `dns` | Öğretmen sorunu kendi cümleleriyle doğru anlatır (ör. “modem çalışıyor, site adları açılmıyor”). Teknik ayrıntının nerede olduğunu bulur. |
| G2a | Onarımı başlat, sonucu yorumla (çözülen arıza) | `dns` | Onarımı başlatır; hangi adımın çözdüğünü ve internetin geri geldiğini anlar. |
| G2b | Onarımı başlat, sonucu yorumla (çözülemeyen arıza) | `internet` | Onarımın **başarısız** olduğunu anlar, başarılı sanmaz; sonraki adımı (yönetici/BT) bilir. |
| G3 | Son çare onay penceresinde karar ver ve gerekçesini açıkla | `gateway` | Kararın sonucunu söyler (bağlantılar kısa süre kesilir, VPN düşer). Bilinçli seçer. “İptal” seçerse ne olduğunu anlar. |
| G4 | Onarımı yarıda durdur, geri alma yolunu göster | `gateway` | İptal yolunu bulur; ağın önceki ayarlarına döndüğünü anlar. |
| G5 *(isteğe bağlı)* | Yetkisi olmayan hesapla onarımı dene | `not_authorized` | Onarımın yapılamadığını ve yöneticiye başvurması gerektiğini anlar. |

## 4. Eylem dizileri ve değerlendirme formu

Her hücreye **E** (evet), **H** (hayır) ya da **?** yaz. H ve ? için not sütununa başarısızlık hikâyesini yaz.

### G1: Sorunu anlamak (`make run-mock SCENARIO=dns`)

| Adım (doğru eylem ve ekrandaki metin) | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. Ana penceredeki başlığı ve açıklamayı okur: **“DNS yanıt vermiyor”**, “Ağ geçidine ulaşılıyor ama site adları adrese çevrilemiyor; sayfalar bu yüzden açılmıyor.” | E | E | ? | E | “DNS” anlamsız (B1). |
| 2. Katman listesinde sorunlu satırı bulur: **“Ad çözümleme (DNS)”**, ipucu “Site adlarını adrese çevirme”, durumu **“Sorun burada”**. Altındaki “İnternet erişimi” satırı **“Denetlenmedi”**. | E | E | E | E | |
| 3. Teknik ayrıntı için **“Ayrıntıları göster”**e tıklar, katmanların teknik ayrıntısını görür. | E | E | E | E | |

Bu görevde özellikle bakılacaklar:
- Başlıktaki “DNS” kelimesi kullanıcı için anlamlı mı?
- Açıklamadaki “ağ geçidi” ile listedeki “Ağ geçidi (modem)” ifadeleri birbiriyle tutarlı mı?
- “Denetlenmedi” durumu “orada da sorun var” diye okunuyor mu?

### G2a: Onarım, çözülen arıza (`SCENARIO=dns`)

| Adım | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. **“Ağ Onar”**a tıklar (ipucu: “Sorunlu katmana uygun adımları en hafifinden başlayarak uygular.”) | E | E | E | E | | |
| 2. “Ağ onarılıyor” penceresinde adımları izler: “DNS ayarlarını yenile” **Uygulanıyor…**, ardından **Sorunu çözdü**; diğer iki adım **Gerek kalmadı**. | E | E | E | E | | |
| 3. Sonucu okur: **“Ağ onarıldı”**, “İnternet erişimi geri geldi (… sn). Sorunu çözen adım: DNS ayarlarını yenile.” | E | E | E | E | | |
| 4. **“Kapat”**a tıklar, ana pencerede **“Ağ sağlıklı”**yı görür. | E | E | E | E | | |

### G2b: Onarım, çözülemeyen arıza (`SCENARIO=internet`)

| Adım | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. Ana pencerede **“İnternete çıkılamıyor”**u görür, **“Ağ Onar”**a tıklar. | E | E | E | E |  |
| 2. İlk iki adım **“Sorun sürüyor”** olur. | E | E | E | E |  |
| 3. Onay penceresi açılır (ayrıntısı G3'te); **“Yeniden Başlat”**ı seçer. | E | E | E | E |  |
| 4. Sonucu okur: **“Onarım sorunu çözemedi”**, “Tüm adımlar denendi ama sorun sürüyor… Sorun bu bilgisayarın dışında olabilir (modem, okul ağı). Bir yöneticiye ya da BT sorumlusuna başvurun.” | E | E | E | E |  |
| 5. **“Kapat”**; ana pencerede arıza hâlâ görünür. | E | E | E | E |  |

Bu görevde özellikle bakılacaklar:
- Sonuç kullanıcıya başarı gibi görünebiliyor mu?
- Ne yapması gerektiği açık mı?

### G3: Son çare onayı (`SCENARIO=gateway`)

| Adım | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. **“Modeme ulaşılamıyor”**u görür, **“Ağ Onar”**a tıklar. | E | E | E | E |  |
| 2. İlk iki adım **“Sorun sürüyor”**; üçüncü adım **“Onayınız bekleniyor”** olur. | E | E | E | E |  |
| 3. Onay penceresini okur: **“Ağ hizmeti yeniden başlatılsın mı?”**, “Tüm ağ bağlantıları (VPN dahil) birkaç saniyeliğine kesilecek; VPN'e yeniden bağlanmanız gerekebilir.”, “Daha hafif adımlar sorunu çözmedi. Bu, denenecek son adımdır.” | E | E | E | ? | 60 sn içinde yanıt verilmezse ne olacağı yazmıyor (B3). |
| 4a. **“Yeniden Başlat”**ı seçer, sonucu okur: **“Ağ onarıldı”**. | E | E | E | E |  |
| 4b. *(ayrı deneme)* **“İptal”**i seçer, sonucu okur: **“Ağ hizmeti yeniden başlatılmadı”**, “Daha hafif adımlar sorunu çözmedi. İsterseniz daha sonra “Ağ Onar” ile yeniden deneyebilirsiniz.” | E | E | E | E |  |
| 5. *(kâğıt üzerinde; sahte serviste görünmez)* Gerçek serviste “Yeniden Başlat”tan sonra polkit **yönetici parolası** penceresi açılır (“NetworkManager servisini yeniden başlatmak için yönetici yetkisi gerekiyor.”). Öğretmen parolayı bilmiyor. | E | E | H | E | Parolayı bilmiyor; onay penceresi parola isteneceğini söylemiyor (B2). |

Bu görevde özellikle bakılacaklar:
- Kararını ve gerekçesini persona gözüyle Not sütununa yaz.
- Onay penceresi parola isteneceğini önceden söylüyor mu?
- 60 sn yanıt verilmezse ne olduğu anlaşılıyor mu?
- Bu penceredeki **“İptal”**, yalnızca son adımı atlar (sonuç: “yeniden başlatılmadı”). G4'teki **“İptal”** ise
  onarımı durdurup ayarları geri alır. Aynı etiketin iki farklı sonucu var: kullanıcı farkı anlıyor mu?

### G4: Durdurma ve geri alma (`SCENARIO=gateway`)

> Sahte serviste her adım ~1 sn sürer: “Ağ Onar”dan hemen sonra **“İptal”**e basın.
> Onay penceresi açıkken onarım penceresinin düğmelerine basılamaz.

| Adım | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. **“Ağ Onar”**a tıklar; onarım sürerken durdurmaya karar verir. | E | E | E | E |  |
| 2. Onarım penceresindeki **“İptal”**e (ya da pencere kapatma ×'ine) tıklar. | E | E | E | E |  |
| 3. **“Onarım durdurulsun mu?”** penceresini okur: “Yapılan değişiklikler geri alınacak ve ağ, onarımdan önceki ayarlarına dönecek.” **“Durdur ve Geri Al”**ı seçer. | E | E | E | ? | Soru açıkken onarım sürüyor, üstüne ikinci soru açılıyor (B4). |
| 4. **“Önceki ayarlar geri yükleniyor…”**, ardından sonucu okur: **“Onarım durduruldu”**, “Ağ, onarımdan önceki ayarlarına döndürüldü.” | E | E | E | E |  |
| 5. *(isteğe bağlı, `SCENARIO=rollback`)* Öğretmen hiçbir şeye basmadan sonucu yorumlar: **“Onarım geri alındı”**, “Bir onarım adımı bağlantıyı kötüleştirdi; ağ önceki ayarlarına döndürüldü. Sorun sürüyor.” | — | — | — | — | Yapılmadı (isteğe bağlı). |

Bu görevde özellikle bakılacaklar:
- Varsayılan düğme **“Onarıma Devam Et”**; bu beklenen davranışla uyumlu mu?
- “Önceki ayarlar” öğretmen için ne demek?

### G5: Yetki yok (`SCENARIO=not_authorized`, isteğe bağlı)

| Adım | S1 | S2 | S3 | S4 | Not |
|---|---|---|---|---|---|
| 1. **“Ağ Onar”**a tıklar, sonucu okur: **“Onarım için yetki alınamadı”**, “Bu hesabın ağ ayarlarını değiştirme izni yok. Bir yöneticiye başvurun.” | E | E | E | E |  |

## 5. Bulgular

| No | Görev/adım | Soru | Sorun (başarısızlık hikâyesi) | Ciddiyet (0–4) | Öneri | Durum |
|---|---|---|---|---|---|---|
| B1 | G1-1 | S3 | Başlıktaki “DNS” kullanıcı için anlamsız. | 2 | Başlık: “Site adları açılamıyor” | Teslim sonrasına bırakıldı |
| B2 | G3-5 | S3 | Onay penceresi “Yeniden Başlat”tan sonra yönetici parolası isteneceğini söylemiyor; parolayı bilmeyen kullanıcı bunu ancak parola penceresinde öğreniyor. | 2 | Onay metnine “Ardından yönetici parolası istenecek.” ekle | Teslim sonrasına bırakıldı |
| B3 | G3-3 | S4 | 60 sn içinde yanıt verilmezse onarımın kendiliğinden iptal olacağı yazmıyor. | 1 | Onay metnine süreyi ekle | Teslim sonrasına bırakıldı |
| B4 | G4-3 | S4 | “Onarım durdurulsun mu?” açıkken onarım sürüyor; son adıma gelince onay penceresi üstüne açılıyor, kullanıcı yanlış soruya cevap verebilir. | 2 | Soru cevaplanana kadar onay penceresini beklet | Düzeltildi (4e0bff2) |

- **Durum sütunu:** “Düzeltildi (commit)”, “Teslim sonrasına bırakıldı” ya da “Değişiklik gerekmiyor”.
- Metin düzeltmeleri yalnızca `network_healer/gui/texts.py`'de yapılır.

**Görev özeti:**

| Görev | Tamamlandı mı? | Tereddüt edilen adım | Not |
|---|---|---|---|
| G1 | Evet | G1-1 | |
| G2a | Evet | — | |
| G2b | Evet | — | |
| G3 | Evet | G3-3, G3-5 | |
| G4 | Evet | G4-3 | |
| G5 | Evet | — | |

## 6. Teknik rapora aktarma

Teknik raporda Bölüm 7'nin içine, teknik testlerden **ayrı** bir alt başlık olarak:

> **7.x Kullanılabilirlik değerlendirmesi (teknik doğruluk testlerinden ayrı).** Arayüzün karar ve onay
> istediği noktalar, bilişsel adım adım değerlendirme (cognitive walkthrough; Wharton vd., 1994) ile
> 5 Aralık 2026'da incelendi.
>
> - **Değerlendirici:** İpek Atak (arayüzü yazan grup üyesi), persona gözüyle.
> - **Persona:** Komut satırı bilmeyen, yönetici parolasını bilmeyen bir öğretmen.
> - **Ortam:** Pardus 23.4 VM'de sahte servis.
> - **Görevler (değerlendirmeden önce belirlendi):** Ara rapordaki dört görev; arızayı yorumlama, onarımı
>   başlatıp sonucu yorumlama (çözülen ve çözülemeyen arıza), son çare onayında karar verme, iptal/geri alma;
>   ek olarak yetkisi olmayan hesapla onarım denemesi.
> - **Değerlendirme:** Her adımda dört soru soruldu.
> - **Sonuçlar:** Altı görevin altısı da tamamlandı; üçünde (çözülen ve çözülemeyen arızada onarım, yetki
>   yok) hiçbir adımda tereddüt edilmedi. 4 bulgu kaydedildi (ciddiyet: üçü 2, biri 1; 3 ya da 4 yok).
>   Önemli olanlar: “Onarım durdurulsun mu?” sorusu açıkken onarımın sürüp son adımın onay penceresinin
>   üstüne açılması; son çare onayının ardından yönetici parolası isteneceğinin önceden söylenmemesi;
>   arıza başlığındaki “DNS” teriminin kullanıcıya bir şey anlatmaması. İki pencerenin üst üste açılması
>   arayüz kodunda düzeltildi; metinle ilgili 3 bulgu sonraki sürüme bırakıldı.
>   Ayrıntılar: `docs/kullanilabilirlik/README.md`.
> - **Sınırlılık:** Değerlendirmeyi arayüzü yazan tek kişi yaptı; metinleri bildiği için sorunları gözden
>   kaçırmaya yatkındır. Gerçek öğretmenlerle gözlem yapılmadı. Yöntem erken
>   sorun bulmaya yarar, gerçek kullanıcı gözleminin yerine geçmez. Polkit parola adımı sahte serviste
>   görünmediği için kâğıt üzerinde değerlendirildi. Bu değerlendirme teşhisin veya onarımın doğruluğunu
>   kanıtlamaz.

## Kaynaklar

- Wharton, C., Rieman, J., Lewis, C., Polson, P. (1994). *The cognitive walkthrough method: A practitioner's
  guide.* In J. Nielsen & R. L. Mack (Eds.), *Usability Inspection Methods*, Wiley.
- Nielsen, J. (1994). *Severity Ratings for Usability Problems.* Nielsen Norman Group.
