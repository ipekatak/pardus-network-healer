# Geliştirme Ortamı

Hedef platform Pardus 23.4 (Debian 12, Python 3.11). Arayüz sahte servisle her platformda denenebilir;
gerçek D-Bus, NetworkManager, polkit, hata enjeksiyonu ve ölçüm yalnızca Pardus'ta (tercihen VM'de) çalışır.

## 1. Pardus dışında hızlı deneme (venv)

```bash
git clone https://github.com/ipekatak/pardus-network-healer.git
cd pardus-network-healer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

make run-mock                  # arayüz, sahte servisle (varsayılan senaryo: dns)
make run-mock SCENARIO=gateway # onay penceresi çıkan senaryo
make test                      # D-Bus yoksa D-Bus testleri otomatik atlanır
```

Burada yalnızca **sahte servis** çalışır. Qt görünümü platforma göre değişir; son görsel kontrolü her zaman
Pardus'ta yapın.

## 2. Pardus: bağımlılıklar ve çalıştırma

Pardus'ta **pip kullanmayın**, venv kurmayın. `.deb` paketi de apt paketlerine bağımlı olacak; test
ortamı gerçek kurulumla aynı kalsın.

```bash
sudo apt install python3-pyqt5 python3-dbus python3-gi python3-pytest make
cd pardus-network-healer

make run-mock                     # 1) sahte servis, arayüzün içinde
make mock-service SCENARIO=dns    # 2) sahte servis, GERÇEK D-Bus üzerinde (terminal 1)
make run-session                  #    arayüz o servise bağlanır          (terminal 2)
make test                         # D-Bus uçtan uca testleri dahil
```

Sahte D-Bus servisinde senaryoyu çalışırken değiştirmek (hata enjeksiyonu provası):
```bash
gdbus call --session -d tr.edu.etu.NetworkHealer1 -o /tr/edu/etu/NetworkHealer1 \
  -m tr.edu.etu.NetworkHealer1.Debug.SetScenario gateway
```

Gerçek servis hazır olunca: `make run` (system bus).

## 3. Dikkat edilecekler

- **VM ve snapshot:** Hata enjeksiyonu ağı bilerek bozar; gerçek makine yerine VM kullanın. Enjeksiyondan
  önce temiz bir anlık görüntü alın (ad: `temiz-kurulum`). Bir şey bozulursa geri dönün. Demo için ayrıca
  `demo-hazir` snapshot'ı.
- **Sistem dosyaları kopyalanır:** polkit kuralı, systemd birimi ve D-Bus politika dosyası `/etc` ya da
  `/usr` altına **kopyalanır** (ileride `.deb` bunu yapacak); depodaki dosyaya bağ/symlink verilmez. Root'un
  okuduğu bir yapılandırmayı kullanıcının yazabildiği bir dizine bağlamak güvenlik açığıdır.
- **Günlükler:** Arayüz `~/.local/state/network-healer/gui.jsonl` dosyasına yazar.
  Biçim: `docs/CONTRACT.md §4`.

## 4. Git akışı (3 kişi)

- `main` her zaman çalışır durumda kalır; doğrudan `main`'e push yok.
- Herkes kendi dalında çalışır → Pull Request → bir kişi bakar → birleştirme.
- Dal adları ve commit mesajları İngilizce, Conventional Commits düzeninde:
  dal `<type>/<kısa-konu>` (ör. `feat/project-skeleton`, `fix/dns-probe-timeout`),
  commit `feat: …`, `fix: …`, `docs: …`, `test: …`, `chore: …`.
- **Sözleşme değişikliği** (`docs/CONTRACT.md` + `network_healer/common/contract.py`) üç kişinin de
  onayıyla birleşir; çünkü üç bileşeni birden etkiler.
- Güne başlarken: `git pull --rebase origin main`.
