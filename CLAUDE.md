# CLAUDE.md — Pardus Network Healer

Bu dosya, bu depoda çalışan Claude Code (ve yeni gelen insanlar) için proje bağlamıdır.
Üç kişi paralel çalışır; herkes kendi klasöründe kalır, ortak noktalar sözleşmeyle sabitlenir.

## Proje

Pardus 23.4 (Debian 12, Python 3.11) masaüstünde ağ arızasını katman katman teşhis edip
(link → ip → gateway → dns → internet) tek tıkla onaran araç. BİL 461 dönem projesi, teslim 7 Aralık 2026.

```
Arayüz (PyQt5, yetkisiz) ──system bus──▶ Servis (systemd + polkit) ──▶ NetworkManager
```

## Sahiplik — başkasının klasörünü değiştirmeden önce sor

| Yol | Sahip |
|---|---|
| `network_healer/gui/`, `network_healer/mock/`, `tools/screenshots.py`, `data/*.desktop`, `data/icons/` | İpek Atak |
| `network_healer/service/`, `data/dbus/`, `data/polkit/`, `data/systemd/`, `debian/` | Tenay Giray |
| `network_healer/diagnosis/`, `scripts/inject/`, `scripts/measure/`, `docs/test-raporu/` | Defne Saracel |
| `network_healer/common/`, `docs/CONTRACT.md`, `tests/test_contract.py`, `CLAUDE.md` | Tüm grup (PR'da üç onay) |

## Değişmez kurallar

1. **Sözleşme önce gelir.** Bileşenler yalnızca `docs/CONTRACT.md` ve
   `network_healer/common/contract.py` üzerinden konuşur. Birini değiştiren diğerini de aynı PR'da değiştirir.
   Metot/sinyal adı, JSON alanı, katman ya da adım adı eklemek/değiştirmek sözleşme değişikliğidir.
2. **Arayüz asla root çalışmaz** ve ağ ayarına doğrudan dokunmaz; yetkili her şey servis + polkit üzerinden.
3. **Hedef Python 3.11.** 3.12+ sözdizimi kullanma (`type X = ...`, PEP 695 generic'ler, f-string içinde aynı tırnak).
4. **Pardus'ta pip yok.** Bağımlılıklar yalnızca Debian paketleri: `python3-pyqt5`, `python3-dbus`, `python3-gi`.
   Yeni bağımlılık gerekiyorsa grupla konuş (`.deb` bağımlılığı olacak).
5. **Arayüz metinleri yalnızca `network_healer/gui/texts.py`'de.** Türkçe, teknik terimsiz ana mesaj; teknik ayrıntı ikinci planda.
6. **Yanlış "başarılı" yok.** Onarım sonucu `fixed` ancak son teşhis `overall == "ok"` ise gösterilir.
7. **Günlük biçimi ortak:** `network_healer/common/eventlog.py` (JSON Lines, ms hassasiyetli ISO 8601). Ölçümler buna dayanır.
8. Sistem dosyaları (polkit, systemd, D-Bus politikası) `/etc`–`/usr` altına **kopyalanır**, depodaki dosyaya bağlanmaz.

## Komutlar

```bash
make run-mock SCENARIO=dns     # arayüz + sahte servis (D-Bus gerekmez, Pardus dışında da çalışır)
make mock-service SCENARIO=dns # sahte servis gerçek session bus'ta (Pardus)
make run-session               # arayüzü session bus'taki servise bağla
make test                      # tüm testler; D-Bus testleri bağımlılık yoksa atlanır
```

Geliştirme ortamı ve Pardus'ta çalıştırma: `docs/DEVELOPMENT.md`.

## Çalışma akışı

- `main`'e doğrudan push yok. Dal adları İngilizce: `<type>/<kısa-konu>` (ör. `feat/project-skeleton`, `fix/dns-probe-timeout`).
- PR açmadan önce `make test` geçmeli; CI aynı testleri Debian 12 konteynerinde çalıştırır.
- Küçük, tek konulu PR'lar. Sözleşme değişikliği ayrı PR.
- Commit mesajları İngilizce, Conventional Commits: `<type>: <özet>` (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`); gerekirse gövde.

## Claude Code için notlar

- **Commit ve push yalnızca kullanıcı açıkça isteyince.** Önce değişiklik özetini ve önerilen mesajı göster, onay bekle.
- Commit mesajı ve PR açıklaması kullanıcının istediği metin olur, birebir. **Hiçbir yere AI/Claude imzası,
  `Co-Authored-By`, "Generated with" satırı ya da oturum bağlantısı eklenmez.**
- Kodu değiştirmeden önce ilgili klasörün sahibini ve sözleşmeyi kontrol et.
- Ağ yapılandırmasını değiştiren komutları (nmcli, systemctl, ip) yalnızca kullanıcı açıkça isterse ve VM'de çalıştır.
- Yeni bir test senaryosu gerekiyorsa önce `network_healer/mock/engine.py` içindeki `SCENARIOS`'a ekle; arayüz ve D-Bus sahte servisi otomatik kullanır.
