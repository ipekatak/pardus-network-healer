# Pardus Ağ Onarım ve Teşhis Asistanı (Pardus Network Healer)

Pardus masaüstünde ağ kopmalarını katman katman teşhis eden (bağlantı → IP/DHCP → ağ geçidi → DNS →
internet) ve tek tıkla onarmayı hedefleyen, PyQt5 arayüzü + arka plan servisinden oluşan araç.
BİL 461 dönem projesi — TOBB ETÜ.

```
Arayüz (PyQt5, yetkisiz) ──D-Bus──▶ Servis (systemd, polkit) ──▶ NetworkManager / ağ yığını
```

## Hızlı başlangıç

```bash
make run-mock                 # arayüzü sahte servisle aç (D-Bus gerekmez, Pardus dışında da çalışır)
make run-mock SCENARIO=gateway
make test
```

Geliştirme ortamı ve Pardus'ta çalıştırma: **[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)**
Bileşenler arası sözleşme (D-Bus, JSON, günlük): **[docs/CONTRACT.md](docs/CONTRACT.md)** — *taslak, grup onayı bekliyor*

## Dizin yapısı ve sahiplik

| Yol | İçerik | Sorumlu |
|---|---|---|
| `network_healer/common/` | Sözleşme sabitleri ve veri yapıları, ortak günlük | Tüm grup |
| `network_healer/gui/` | PyQt5 arayüzü, “Ağ Onar” akışı, onay/iptal pencereleri, metinler | İpek |
| `network_healer/gui/texts.py` | Arayüzdeki tüm metinler (kullanılabilirlik için tek yerde) | İpek |
| `network_healer/diagnosis/` | Teşhis motoru, katman yoklamaları | Defne |
| `network_healer/service/` | Onarım servisi, polkit, geri alma | Tenay |
| `network_healer/mock/` | Sahte servis motoru (Qt/D-Bus'tan bağımsız) | İpek |
| `tools/mock_dbus_service.py` | Sözleşmeyi gerçek D-Bus'ta sunan sahte servis — gerçek servisin iskeleti | İpek → Tenay |
| `tools/screenshots.py` | Senaryoların ekran görüntüleri | İpek |
| `data/` | `.desktop` girişi ve simge | İpek |
| `tests/` | Sözleşme, arayüz akışı ve D-Bus uçtan uca testleri | Tüm grup |

## Sahte servis senaryoları

`--mock --scenario <ad>` ya da arayüzdeki sarı banttaki “Senaryo” listesi:

| Senaryo | Ne olur |
|---|---|
| `healthy` | Tüm katmanlar sağlıklı |
| `dns` | DNS arızası; “DNS ayarlarını yenile” çözer |
| `link`, `ip` | Bağlantı / DHCP arızası; “Bağlantıyı yeniden kur” çözer |
| `gateway` | Ağ geçidi arızası; yalnızca onaylı “Ağ hizmetini yeniden başlat” çözer |
| `internet`, `unfixable` | Hiçbir adım çözmez → başarısızlık doğru bildirilmeli |
| `rollback` | Bir adım ağı bozar → önceki ayara dönülür |
| `not_authorized` | polkit yetkisi yok |
| `service_down` | Servis çalışmıyor |
