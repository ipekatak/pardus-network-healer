# debian/ — .deb paketi

Standart debhelper paketi. Dosyaları kökteki `make install` kurar (`DESTDIR` ile); systemd birimini
`dh_installsystemd` kurulumda etkinleştirip başlatır, kaldırırken durdurur.

| Dosya | Ne yapar |
|---|---|
| `control` | Paket adı (`pardus-network-healer`) ve bağımlılıklar |
| `rules` | `dh` + iki istisna: derlemede test yok, `dh_python3` özel dizine (`/usr/lib/pardus-network-healer`) |
| `postinst` | D-Bus politikasını yeniden okutur (servis başlamadan önce) |
| `postrm` | `apt purge`'da günlükleri (`/var/log/network-healer`) ve yedekleri (`/var/lib/network-healer`) siler |
| `changelog` | Sürüm; `network_healer/__init__.py`'deki `__version__` ile aynı tutun |

## Pardus VM'de derleme

```bash
sudo apt install build-essential debhelper dh-python   # bir kez
cd ~/pnh
make deb                                               # → dist/pardus-network-healer_0.1.0_all.deb
```

`make deb` kaynağı `/tmp/pnh-deb` altına kopyalayıp orada derler: paylaşılan klasörde (vboxsf) dosya
izinleri doğru görünmez, ayrıca derleme artıkları depoya yazılmaz.

## Deneme (temiz snapshot'ta)

```bash
sudo apt install ./dist/pardus-network-healer_0.1.0_all.deb
systemctl status pardus-network-healer      # active (running)
network-healer                              # ya da menüden "Ağ Onarım Asistanı"
sudo apt remove pardus-network-healer       # servis durur, günlükler kalır
sudo apt purge pardus-network-healer        # günlükler ve yedekler de silinir
```

CI (`.github/workflows/ci.yml`, `deb` işi) her PR'da paketi Debian 12'de derler, kurar, modülleri yükler ve
tamamen kaldırır.
