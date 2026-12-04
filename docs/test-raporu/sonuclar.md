# Ölçüm sonuçları

Üretildi: 2026-12-04T17:02:19+03:00 · enjeksiyon: 7 · gui olayı: 353 · ölçüm örneği: 49

Kaynaklar: `/var/log/network-healer/inject.jsonl`, `/home/tenay/.local/state/network-healer/gui.jsonl`, `/var/log/network-healer/service.jsonl`, `/var/log/network-healer/measure.jsonl`

## 1. Teşhis doğruluğu ve süresi (motor, `inject.py --verify`)

| Arıza | Beklenen katman | Doğru teşhis | Süre ms (ort/medyan/p95/maks) | ≤ 5 sn |
|---|---|---|---|---|
| dns | dns | 1/1 (%100.0) | 2188 / 2188 / 2188 / 2188 | 1/1 (%100.0) |
| dns-block | dns | 1/1 (%100.0) | 34 / 34 / 34 / 34 | 1/1 (%100.0) |
| gateway | gateway | 2/2 (%100.0) | 20 / 20 / 22 / 22 | 2/2 (%100.0) |
| internet | internet | 0/1 (%0.0) | — | — |
| ip | ip | 1/1 (%100.0) | 21 / 21 / 21 / 21 | 1/1 (%100.0) |
| link | link | 1/1 (%100.0) | 43 / 43 / 43 / 43 | 1/1 (%100.0) |
| **Toplam** |  | **6/7 (%85.7)** | 388 / 28 / 2188 / 2188 | 6/6 (%100.0) |

## 2. Arayüzde görünme süresi (`fault_shown.ts − fault_injected.ts`)

| Arıza | Arayüz gösterdi | Doğru katman | Süre ms (ort/medyan/p95/maks) |
|---|---|---|---|
| dns | 1/1 (%100.0) | 1/1 (%100.0) | 3695 / 3695 / 3695 / 3695 |
| dns-block | 1/1 (%100.0) | 1/1 (%100.0) | 453 / 453 / 453 / 453 |
| gateway | 2/2 (%100.0) | 2/2 (%100.0) | 804 / 804 / 1175 / 1175 |
| internet | 1/1 (%100.0) | 0/1 (%0.0) | — |
| ip | 1/1 (%100.0) | 1/1 (%100.0) | 1119 / 1119 / 1119 / 1119 |
| link | 1/1 (%100.0) | 1/1 (%100.0) | 1095 / 1095 / 1095 / 1095 |

## 3. Onarım başarısı ve süresi (`repair_clicked` → `repair_result_shown`)

| Arıza | Beklenen | fixed | Sonuçlar | Onarım süresi ms (ort/medyan/p95/maks) |
|---|---|---|---|---|
| dns | fixed | 1/1 (%100.0) | fixed×1 | 2880 / 2880 / 2880 / 2880 |
| dns-block | not_fixed | 0/1 (%0.0) | error×1 | — |
| gateway | fixed | 2/2 (%100.0) | fixed×2 | 1478 / 1478 / 1493 / 1493 |
| internet | not_fixed | 0/1 (%0.0) | error×1 | — |
| ip | fixed | 1/1 (%100.0) | fixed×1 | 1420 / 1420 / 1420 / 1420 |
| link | fixed | 0/1 (%0.0) | error×1 | — |

**Yanlış "başarılı": 0** (çözülemez arızada `fixed` gösterilen onarım sayısı; 0 olmalı)

## 4. Sağlıklı ağda yanlış alarm

| Kaynak | Örnek | Yanlış "arıza" | Belirsiz | Teşhis süresi ms (ort/medyan/p95/maks) |
|---|---|---|---|---|
| Teşhis motoru (`measure.py healthy`) | 20 | 0/20 (%0.0) | 0/20 (%0.0) | 302 / 250 / 457 / 655 |

Arayüzde enjeksiyon dışı `fault_shown`: **138**

## 5. Kaynak kullanımı

| Süreç | Örnek | CPU % (ort/maks) | Bellek MB (ort/maks) |
|---|---|---|---|
| service | 29 | 0.45 / 1.95 | 24.8 / 24.8 |
