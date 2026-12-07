# Ölçüm sonuçları

Üretildi: 2026-12-06T01:00:04+03:00 · enjeksiyon: 73 · gui olayı: 0 · ölçüm örneği: 200

Kaynaklar: `/var/log/network-healer/inject.jsonl`, `/root/.local/state/network-healer/gui.jsonl`, `/var/log/network-healer/service.jsonl`, `/var/log/network-healer/measure.jsonl`

## 1. Teşhis doğruluğu ve süresi (motor, `inject.py --verify`)

| Arıza | Beklenen katman | Doğru teşhis | Süre ms (ort/medyan/p95/maks) | ≤ 5 sn |
|---|---|---|---|---|
| dns | dns | 12/12 (%100.0) | 2142 / 2115 / 2466 / 2466 | 12/12 (%100.0) |
| dns-block | dns | 12/12 (%100.0) | 95 / 92 / 138 / 138 | 12/12 (%100.0) |
| gateway | gateway | 12/12 (%100.0) | 82 / 82 / 168 / 168 | 12/12 (%100.0) |
| internet | internet | 12/12 (%100.0) | 2116 / 2110 / 2213 / 2213 | 12/12 (%100.0) |
| ip | ip | 12/12 (%100.0) | 90 / 80 / 224 / 224 | 12/12 (%100.0) |
| link | link | 12/12 (%100.0) | 86 / 80 / 153 / 153 | 12/12 (%100.0) |
| **Toplam** |  | **72/72 (%100.0)** | 769 / 101 / 2130 / 2466 | 72/72 (%100.0) |

## 2. Arayüzde görünme süresi

_gui.jsonl'de enjeksiyon penceresine düşen `fault_shown` yok — servis + arayüz ile ölçülmedi._

## 3. Onarım

_gui.jsonl'de enjeksiyon sırasında `repair_clicked` → `repair_result_shown` yok — onarım ölçülmedi._

## 4. Sağlıklı ağda yanlış alarm

| Kaynak | Örnek | Yanlış "arıza" | Belirsiz | Teşhis süresi ms (ort/medyan/p95/maks) |
|---|---|---|---|---|
| Teşhis motoru (`measure.py healthy`) | 200 | 0/200 (%0.0) | 0/200 (%0.0) | 179 / 180 / 289 / 685 |

Arayüzde enjeksiyon dışı `fault_shown`: **0**

## 5. Kaynak kullanımı

_`measure.py resources` çalıştırılmadı._
