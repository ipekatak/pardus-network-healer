# Hata enjeksiyonu — Defne

**Yalnızca Pardus VM'de, `temiz-kurulum` snapshot'ı alındıktan sonra çalıştırın.**
Betik sanal makine dışında çalışmayı reddeder (`systemd-detect-virt`).

```bash
sudo python3 scripts/inject/inject.py list                  # arızalar
sudo python3 scripts/inject/inject.py break dns --verify    # boz + teşhisi doğrula
sudo python3 scripts/inject/inject.py restore dns           # geri al
sudo python3 scripts/inject/inject.py restore all           # her şeyi geri al
```

| Arıza | Nasıl | Beklenen `failed_layer` | Çözmesi beklenen onarım adımı |
|---|---|---|---|
| `link` | `nmcli device disconnect` | `link` | `reactivate_connection` |
| `ip` | `ip -4 addr flush` | `ip` | `reactivate_connection` |
| `gateway` | `ip route del default` | `gateway` | `reactivate_connection` |
| `dns` | `/etc/resolv.conf` → `127.0.0.2` | `dns` | `dns_reload` |
| `dns-block` | nftables: port 53 düşür | `dns` | — (çözülemez → `not_fixed`) |
| `internet` | nftables: dışarıya TCP/ICMP düşür | `internet` | — (çözülemez → `not_fixed`) |

`dns` arızası dış bir adres yerine loopback (`127.0.0.2`) kullanır: bazı modem/sağlayıcılar 53. porttaki
her sorguyu kendisi yanıtladığı için dış adresle arıza oluşmuyordu. Betik bozmadan önce bu adresin yanıt
vermediğini denetler; yanıt verirse hiçbir şeyi değiştirmeden durur (ölçüme yanlış "teşhis edilemedi" satırı girmesin).

Her işlem `/var/log/network-healer/inject.jsonl` dosyasına yazılır (`docs/CONTRACT.md §4`):

```json
{"ts": "...", "component": "inject", "event": "fault_injected", "fault": "dns", "layer": "dns", ...}
{"ts": "...", "component": "inject", "event": "diagnosis_detected", "failed_layer": "dns", "correct": true, "elapsed_ms": 2040}
{"ts": "...", "component": "inject", "event": "fault_restored", "fault": "dns"}
```

- Teşhis süresi (arayüzle): `gui.jsonl` `fault_shown.ts − fault_injected.ts`
- Teşhis süresi (motor doğrudan, `--verify`): `diagnosis_detected.elapsed_ms`

Bir şey ters giderse: `sudo python3 scripts/inject/inject.py restore all`, olmazsa VM'i yeniden başlatın
(nftables kuralları ve `ip` değişiklikleri kalıcı değildir), o da olmazsa snapshot'a dönün.
