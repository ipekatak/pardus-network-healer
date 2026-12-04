# Arayüz Sözleşmesi (D-Bus + JSON + Günlük)

> **Durum: v1 (ONAYLANDI).** Sözleşme v1; bus adı, teşhis periyodu, `60 sn` onay zaman aşımı ve Polkit grup politikası mevcut uygulamayla (`contract.py`, `healer_service.py`, `repair_engine.py`, `50-tr.edu.etu.networkhealer.rules`) uyumlu olarak kesinleştirilmiştir.
> Değişiklik yaparken `network_healer/common/contract.py` dosyasını da güncelleyin;
> testler (`make test`) iki tarafın uyumunu denetler.

Mimari: `Arayüz (PyQt5, yetkisiz) ⟶ system bus ⟶ Servis (systemd, polkit) ⟶ NetworkManager`

## 1. D-Bus adları

| Alan | Değer |
|---|---|
| Bus | **system bus** (geliştirmede `--session` ile session bus) |
| Bus adı | `tr.edu.etu.NetworkHealer1` |
| Nesne yolu | `/tr/edu/etu/NetworkHealer1` |
| Arayüz | `tr.edu.etu.NetworkHealer1` |
| polkit eylemleri | `tr.edu.etu.networkhealer.repair`, `tr.edu.etu.networkhealer.restart-networkmanager` |

Tüm karmaşık veriler **JSON string** (`s`) olarak taşınır. Böylece D-Bus imzaları sabit kalır,
alan eklemek sözleşmeyi bozmaz (istemciler bilmedikleri alanları yok sayar).

### Metotlar

| Metot | İmza | Yetki | Açıklama |
|---|---|---|---|
| `Diagnose()` | `→ s report_json` | yok | Teşhisi hemen çalıştırır, raporu döndürür. ≤ 5 sn sürebilir; istemci **asenkron** çağırmalı. |
| `GetLastReport()` | `→ s report_json` | yok | Son periyodik raporu döndürür. Henüz yoksa `""`. |
| `StartRepair()` | `→ s repair_id` | `…repair` | Onarımı başlatır, hemen döner. İlerleme `RepairEvent` sinyalleriyle gelir. |
| `Confirm(s repair_id, b approved)` | `→ ()` | `…restart-networkmanager` (onaylanırsa) | `confirmation_required` olayına kullanıcının cevabı. |
| `CancelRepair(s repair_id)` | `→ ()` | yok | Çalışan adım bitince durur, önceki ayarı geri yükler, `finished(cancelled)` yayar. |

### Sinyaller

| Sinyal | İmza | Ne zaman |
|---|---|---|
| `StatusChanged` | `s report_json` | Her teşhisten sonra (periyodik ya da `Diagnose()`). |
| `RepairEvent` | `s repair_id, s event_json` | Onarım sırasında her olayda (§3). |

### Hatalar

| Hata adı | Ne zaman | Arayüzün davranışı |
|---|---|---|
| `tr.edu.etu.NetworkHealer1.Error.NotAuthorized` | polkit yetkisi alınamadı | "Yetki alınamadı, yöneticiye başvurun" |
| `tr.edu.etu.NetworkHealer1.Error.Busy` | Zaten bir onarım sürüyor | Mevcut onarımı göstermeye devam eder |
| `tr.edu.etu.NetworkHealer1.Error.UnknownRepair` | Geçersiz `repair_id` | Hata mesajı |
| `org.freedesktop.DBus.Error.ServiceUnknown` | Servis çalışmıyor | "Servis çalışmıyor" uyarısı, Ağ Onar devre dışı |

## 2. Teşhis raporu (`report_json`)

Katmanlar **sabit sırayla** sınanır; ilk başarısız katman `failed_layer` olur, sonrakiler `skipped`.

```json
{
  "version": 1,
  "timestamp": "2026-11-28T12:00:00.123+03:00",
  "overall": "fault",
  "failed_layer": "dns",
  "duration_ms": 812,
  "layers": [
    {"id": "link",     "status": "ok",      "detail": "enp0s3 bağlı",            "duration_ms": 4},
    {"id": "ip",       "status": "ok",      "detail": "10.0.2.15/24 (DHCP)",     "duration_ms": 3},
    {"id": "gateway",  "status": "ok",      "detail": "10.0.2.2 yanıt verdi",    "duration_ms": 21},
    {"id": "dns",      "status": "fail",    "detail": "8.8.8.8 zaman aşımı (2 sn)", "duration_ms": 2001},
    {"id": "internet", "status": "skipped", "detail": "",                        "duration_ms": 0}
  ]
}
```

| Alan | Değerler |
|---|---|
| `overall` | `ok` · `fault` · `unknown` |
| `failed_layer` | `null` · `link` · `ip` · `gateway` · `dns` · `internet` |
| `layers[].status` | `ok` · `fail` · `skipped` · `unknown` (zaman aşımı/belirsiz) |
| `layers[].detail` | Teknik ayrıntı (Türkçe, kısa). Arayüz bunu "Ayrıntılar"da gösterir; ana mesajı kendisi üretir. |

## 3. Onarım olayları (`event_json`)

Adım sırası ve kararlar ara rapor Bölüm 4'teki tabloya göredir:

| Adım (`step`) | Karar |
|---|---|
| `dns_reload` | Otomatik |
| `reactivate_connection` | Otomatik, yalnızca önceki adım çözmediyse |
| `nm_restart` | **Kullanıcı onayıyla**, son çare → önce `confirmation_required` yayılır |

Her adımdan sonra servis teşhisi tekrarlar; sorun çözüldüyse sonraki adımlara geçmez.

```jsonc
{"type": "started",        "ts": "...", "initial_report": { /* §2 */ }}
{"type": "step_started",   "ts": "...", "step": "dns_reload"}
{"type": "step_finished",  "ts": "...", "step": "dns_reload", "result": "fail",
                           "duration_ms": 640, "message": "DNS hâlâ yanıt vermiyor", "report": { /* §2 */ }}
{"type": "confirmation_required", "ts": "...", "step": "nm_restart"}
{"type": "rollback_started", "ts": "...", "reason": "cancelled"}
{"type": "finished",       "ts": "...", "outcome": "fixed", "duration_ms": 3120,
                           "steps": [{"step": "dns_reload", "result": "ok", "duration_ms": 640}],
                           "final_report": { /* §2 */ }, "message": ""}
```

- `result`: `ok` (adım çalıştı **ve** yeniden test sorunu çözdü) · `fail` · `skipped`
- `outcome`: `fixed` · `not_fixed` · `cancelled` · `declined` (son çare onaylanmadı) · `rolled_back` · `not_authorized` · `error`
- **Kural:** `fixed` yalnızca `final_report.overall == "ok"` ise gönderilir. Arayüz yanlış "başarılı" mesajı vermemek için bunu ayrıca denetler.
- `confirmation_required` gönderildikten sonra servis `Confirm()` gelene kadar bekler (zaman aşımı önerisi: 60 sn → `declined`).

## 4. Günlük formatı (JSON Lines)

Her bileşen kendi dosyasına satır başına bir JSON yazar. Ölçüm için tüm bileşenler aynı `ts` formatını kullanır
(yerel saat, ms hassasiyetli ISO 8601). Yardımcı: `network_healer/common/eventlog.py`.

```json
{"ts": "2026-11-28T12:00:05.410+03:00", "component": "gui", "event": "fault_shown", "failed_layer": "dns"}
```

| Bileşen | Dosya |
|---|---|
| `service` | `/var/log/network-healer/service.jsonl` |
| `diagnosis` | servis içinde çalışıyorsa servis günlüğüne |
| `inject` (hata enjeksiyonu) | `/var/log/network-healer/inject.jsonl` |
| `gui` | `~/.local/state/network-healer/gui.jsonl` |

**Arayüzün yazdığı olaylar** (ölçüm düzeneği bunlara dayanır):

| `event` | Alanlar | Ölçümde kullanımı |
|---|---|---|
| `fault_shown` | `failed_layer` | Teşhis süresi = `fault_shown.ts − inject.ts` |
| `healthy_shown` | — | Yanlış alarm sayımı (sağlıklı ağda `fault_shown` sayısı) |
| `repair_clicked` | — | Onarım süresi başlangıcı |
| `confirmation_shown` / `confirmation_answered` | `step`, `approved` | Kullanılabilirlik |
| `repair_cancel_clicked` | — | Kullanılabilirlik |
| `repair_result_shown` | `outcome`, `duration_ms` | Onarım süresi bitişi, başarısız onarım testi |
| `backend_error` | `error` | Hata ayıklama |

## 5. Kararlaştırılan v1 Parametreleri 

1. **Bus adı:** `tr.edu.etu.NetworkHealer1` onaylandı.
2. **Periyodik teşhis aralığı:** `2 sn` (`2000 ms`) olarak onaylandı ve serviste uygulanıyor.
3. **Polkit grup politikası:** `50-tr.edu.etu.networkhealer.rules` ile netleştirildi; aktif ve yerel oturumlarda `tr.edu.etu.networkhealer.repair` için `netdev` veya `sudo` grubuna doğrudan izin (`Result.YES`), `tr.edu.etu.networkhealer.restart-networkmanager` için ise `sudo` grubuna yönetici doğrulaması (`Result.AUTH_ADMIN_KEEP`) uygulanır.
4. **Onay zaman aşımı:** `confirmation_required` için `60 sn` olarak sabitlendi; süre dolduğunda onarım `declined` sonucuyla sonlanır.
