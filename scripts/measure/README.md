# Ölçüm düzeneği — Defne

Günlükleri (`inject.jsonl`, `gui.jsonl`, `service.jsonl`, `measure.jsonl`) okuyup ara rapor Bölüm 5'teki
ölçümleri hesaplar ve `docs/test-raporu/` için Markdown tablo üretir. Günlük biçimi: `docs/CONTRACT.md §4`.

## Ölçüm akışı (Pardus VM)

```bash
# 1) Teşhis doğruluğu ve süresi: her arızayı 10 kez boz → doğrula → geri al
for i in $(seq 10); do
  for f in link ip gateway dns dns-block internet; do
    sudo python3 scripts/inject/inject.py break $f --verify
    sudo python3 scripts/inject/inject.py restore $f
    sleep 10
  done
done

# 2) Yanlış alarm: sağlıklı ağda 100 teşhis (2 sn aralık ≈ 3–4 dk)
sudo python3 scripts/measure/measure.py healthy --count 100 --interval 2

# 3) Kaynak kullanımı: servis çalışırken 2 dk örnekle
sudo python3 scripts/measure/measure.py resources --match network_healer.service --name servis --seconds 120

# 4) Rapor
sudo python3 scripts/measure/measure.py report --gui ~/.local/state/network-healer/gui.jsonl \
    --out docs/test-raporu/sonuclar.md
```

`sudo` ile `report` çalıştırırken `--gui` verin; yoksa root'un ev dizinine bakar.

## Ne ölçülür

| Bölüm | Kaynak | Ölçüm |
|---|---|---|
| 1. Teşhis (motor) | `inject.jsonl` `diagnosis_detected` | Doğruluk, süre (ort/medyan/p95/maks), ≤ 5 sn oranı |
| 2. Teşhis (arayüz) | `fault_shown.ts − fault_injected.ts` | Arayüzün arızayı gösterme süresi ve doğruluğu |
| 3. Onarım | `repair_clicked` → `repair_result_shown` | Başarı oranı, süre, **yanlış "başarılı"** sayısı (0 olmalı) |
| 4. Yanlış alarm | `healthy_sample`, enjeksiyon dışı `fault_shown` | Sağlıklı ağda "arıza" denme oranı |
| 5. Kaynak | `resource_sample` | CPU % ve bellek (MB) |

Arıza geri alındıktan sonraki 15 sn toparlanma payıdır; bu sürede arayüzün gösterdiği arıza yanlış alarm sayılmaz.
2. ve 3. bölümler için servis ve arayüz birlikte çalışıyor olmalı; yoksa raporda "ölçülmedi" yazar.
