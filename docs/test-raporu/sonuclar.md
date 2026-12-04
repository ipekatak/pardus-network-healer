# Ölçüm sonuçları

Üretildi: 2026-12-04T14:50:48+03:00 · enjeksiyon: 1 · gui olayı: 15 · ölçüm örneği: 49

Kaynaklar: `/var/log/network-healer/inject.jsonl`, `/home/tenay/.local/state/network-healer/gui.jsonl`, `/var/log/network-healer/service.jsonl`, `/var/log/network-healer/measure.jsonl`

## 1. Teşhis doğruluğu ve süresi (motor, `inject.py --verify`)

| Arıza | Beklenen katman | Doğru teşhis | Süre ms (ort/medyan/p95/maks) | ≤ 5 sn |
|---|---|---|---|---|
| dns | dns | 1/1 (%100.0) | 2188 / 2188 / 2188 / 2188 | 1/1 (%100.0) |
| **Toplam** |  | **1/1 (%100.0)** | 2188 / 2188 / 2188 / 2188 | 1/1 (%100.0) |

## 2. Arayüzde görünme süresi (`fault_shown.ts − fault_injected.ts`)

| Arıza | Arayüz gösterdi | Doğru katman | Süre ms (ort/medyan/p95/maks) |
|---|---|---|---|
| dns | 1/1 (%100.0) | 1/1 (%100.0) | 3695 / 3695 / 3695 / 3695 |

## 3. Onarım başarısı ve süresi (`repair_clicked` → `repair_result_shown`)

| Arıza | Beklenen | fixed | Sonuçlar | Onarım süresi ms (ort/medyan/p95/maks) |
|---|---|---|---|---|
| dns | fixed | 1/1 (%100.0) | fixed×1 | 2880 / 2880 / 2880 / 2880 |

**Yanlış "başarılı": 0** (çözülemez arızada `fixed` gösterilen onarım sayısı; 0 olmalı)

## 4. Sağlıklı ağda yanlış alarm

| Kaynak | Örnek | Yanlış "arıza" | Belirsiz | Teşhis süresi ms (ort/medyan/p95/maks) |
|---|---|---|---|---|
| Teşhis motoru (`measure.py healthy`) | 20 | 0/20 (%0.0) | 0/20 (%0.0) | 302 / 250 / 457 / 655 |

Arayüzde enjeksiyon dışı `fault_shown`: **2**

## 5. Kaynak kullanımı

| Süreç | Örnek | CPU % (ort/maks) | Bellek MB (ort/maks) |
|---|---|---|---|
| service | 29 | 0.45 / 1.95 | 24.8 / 24.8 |
