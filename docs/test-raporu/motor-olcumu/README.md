# Teşhis motoru tekrarlı ölçümü

> Ölçüm: 30 Kasım – 2 Aralık 2026 · Özet: 6 Aralık 2026

## Kapsam

Yalnızca **teşhis motoru** ölçüldü. Her arıza `inject.py break <arıza> --verify` ile oluşturuldu ve motorun
bulduğu katman beklenen katmanla karşılaştırıldı. Arayüz, servis ve onarım bu koşuda ölçülmedi. Uçtan uca
sonuçlar (onarım dahil) için bkz. [`../sonuclar.md`](../sonuclar.md).

**Ortam:** Pardus 23.4 XFCE, VirtualBox VM, NAT ağ, `enp0s3`.

## Sonuç

| Ölçüm | Sonuç |
|---|---|
| Teşhis doğruluğu | 6 arıza × 12 deneme, **72/72 (%100)** |
| Teşhis süresi (motor) | En fazla 2466 ms, hepsi ≤ 5 sn |
| Sağlıklı ağda yanlış alarm | 200 teşhiste **0** yanlış arıza, 0 belirsiz (yaklaşık 10,5 dk) |

Ayrıntılı tablolar: [`sonuclar.md`](sonuclar.md).

## Dosyalar

| Dosya | İçerik |
|---|---|
| `sonuclar.md` | `measure.py report` çıktısı |
| `inject.jsonl` | Ham günlük: 73 enjeksiyon, 72 `--verify` teşhisi, 74 geri alma |
| `measure.jsonl` | Ham günlük: `measure.py healthy` ile 200 sağlıklı ağ örneği |

`inject.jsonl` ve `measure.jsonl`, VM'deki `/var/log/network-healer/` klasöründen olduğu gibi kopyalandı.
`dns` için 13 arıza oluşturuldu; bunlardan biri `--verify` olmadan çalıştırıldığı için doğruluk hesabına girmez.

## Yeniden üretme

Depo kökünde:

```bash
python3 scripts/measure/measure.py report \
  --inject docs/test-raporu/motor-olcumu/inject.jsonl \
  --measure docs/test-raporu/motor-olcumu/measure.jsonl \
  --gui /dev/null --service /dev/null
```

Çıktıdaki tablolar `sonuclar.md` ile aynıdır.
