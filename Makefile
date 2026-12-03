# Sık kullanılan komutlar. Geliştirme ortamında venv'in Python'ı, Pardus'ta sistem python3'ü kullanılır.
PYTHON ?= python3
SCENARIO ?= dns

# Kurulum yolları. LIBDIR systemd biriminde de yazılıdır; değiştirirseniz ikisini birlikte değiştirin.
# DESTDIR yalnızca paketleme (.deb) için: dosyaları geçici bir köke kurar, sisteme dokunmaz.
DESTDIR ?=
LIBDIR      = /usr/lib/pardus-network-healer
BINDIR      = /usr/bin
UNITDIR     = /lib/systemd/system
DBUSDIR     = /usr/share/dbus-1/system.d
POLKITACT   = /usr/share/polkit-1/actions
POLKITRULES = /usr/share/polkit-1/rules.d
APPDIR      = /usr/share/applications
ICONDIR     = /usr/share/icons/hicolor/scalable/apps
UNIT        = pardus-network-healer.service
# .deb derleme dizini: paylaşılan klasörün (vboxsf) dışında olmalı, oradaki dosya izinleri güvenilmez.
DEBBUILD   ?= /tmp/pnh-deb

.PHONY: help run run-mock run-session mock-service test screenshots clean install uninstall check-root deb

help:
	@echo "make run-mock [SCENARIO=dns]   Arayüzü sahte servisle aç (her platformda)"
	@echo "make mock-service [SCENARIO=]  Sahte D-Bus servisini başlat (Pardus, session bus)"
	@echo "make run-session               Arayüzü session bus'taki servise bağla"
	@echo "make run                       Arayüzü gerçek servise (system bus) bağla"
	@echo "make test                      Testleri çalıştır"
	@echo "make screenshots               docs/screenshots altına ekran görüntüleri üret"
	@echo "sudo make install              Servisi, arayüzü ve sistem dosyalarını kur (Pardus VM)"
	@echo "sudo make uninstall            Kurulanları kaldır (günlükler ve yedekler kalır)"
	@echo "make deb                       .deb paketini dist/ altına üret (Pardus VM, debhelper gerekir)"

run:
	$(PYTHON) -m network_healer.gui

run-mock:
	$(PYTHON) -m network_healer.gui --mock --scenario $(SCENARIO)

run-session:
	$(PYTHON) -m network_healer.gui --session

mock-service:
	$(PYTHON) tools/mock_dbus_service.py --scenario $(SCENARIO)

test:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest -q -p no:cacheprovider

screenshots:
	$(PYTHON) tools/screenshots.py docs/screenshots

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache

# DESTDIR boşsa gerçek sisteme kurulur: root gerekir.
check-root:
	@if [ -z "$(DESTDIR)" ] && [ "$$(id -u)" != 0 ]; then \
		echo "root gerekir: sudo make $(MAKECMDGOALS)"; exit 1; fi

# Sistem dosyaları depoya bağlanmaz, kopyalanır (CLAUDE.md kural 8).
install: check-root
	rm -rf $(DESTDIR)$(LIBDIR)/network_healer
	install -d -m 755 $(DESTDIR)$(LIBDIR)
	cp -r network_healer $(DESTDIR)$(LIBDIR)/
	find $(DESTDIR)$(LIBDIR) -name __pycache__ -type d -prune -exec rm -rf {} +
	# vboxsf her dosyayı çalıştırılabilir gösterir; izinleri açıkça koy.
	find $(DESTDIR)$(LIBDIR) -type d -exec chmod 755 {} +
	find $(DESTDIR)$(LIBDIR) -type f -exec chmod 644 {} +
	install -d -m 755 $(DESTDIR)$(BINDIR)
	printf '#!/bin/sh\nexport PYTHONPATH=$(LIBDIR)\nexec python3 -m network_healer.gui "$$@"\n' \
		> $(DESTDIR)$(BINDIR)/network-healer
	chmod 755 $(DESTDIR)$(BINDIR)/network-healer
	install -D -m 644 data/systemd/$(UNIT) $(DESTDIR)$(UNITDIR)/$(UNIT)
	install -D -m 644 data/dbus/tr.edu.etu.NetworkHealer1.conf $(DESTDIR)$(DBUSDIR)/tr.edu.etu.NetworkHealer1.conf
	install -D -m 644 data/polkit/tr.edu.etu.networkhealer.policy $(DESTDIR)$(POLKITACT)/tr.edu.etu.networkhealer.policy
	install -D -m 644 data/polkit/50-tr.edu.etu.networkhealer.rules $(DESTDIR)$(POLKITRULES)/50-tr.edu.etu.networkhealer.rules
	install -D -m 644 data/tr.edu.etu.NetworkHealer.desktop $(DESTDIR)$(APPDIR)/tr.edu.etu.NetworkHealer.desktop
	install -D -m 644 data/icons/network-healer.svg $(DESTDIR)$(ICONDIR)/network-healer.svg
	@if [ -z "$(DESTDIR)" ]; then \
		systemctl daemon-reload; \
		systemctl reload dbus || true; \
		echo "Kuruldu. Servisi başlatmak için: sudo systemctl enable --now $(UNIT)"; \
	fi

uninstall: check-root
	@if [ -z "$(DESTDIR)" ]; then systemctl disable --now $(UNIT) || true; fi
	rm -rf $(DESTDIR)$(LIBDIR)
	rm -f $(DESTDIR)$(BINDIR)/network-healer
	rm -f $(DESTDIR)$(UNITDIR)/$(UNIT)
	rm -f $(DESTDIR)$(DBUSDIR)/tr.edu.etu.NetworkHealer1.conf
	rm -f $(DESTDIR)$(POLKITACT)/tr.edu.etu.networkhealer.policy
	rm -f $(DESTDIR)$(POLKITRULES)/50-tr.edu.etu.networkhealer.rules
	rm -f $(DESTDIR)$(APPDIR)/tr.edu.etu.NetworkHealer.desktop
	rm -f $(DESTDIR)$(ICONDIR)/network-healer.svg
	@if [ -z "$(DESTDIR)" ]; then \
		systemctl daemon-reload; \
		systemctl reload dbus || true; \
		echo "Kaldırıldı. Günlükler (/var/log/network-healer) ve yedekler (/var/lib/network-healer) silinmedi."; \
	fi

# Kaynak geçici dizine kopyalanıp orada derlenir; paylaşılan klasöre yalnızca dist/*.deb yazılır.
deb:
	rm -rf $(DEBBUILD) && mkdir -p $(DEBBUILD)/src
	tar --exclude=./.git --exclude=./.venv --exclude=./dist -cf - . | tar -xf - -C $(DEBBUILD)/src
	cd $(DEBBUILD)/src && dpkg-buildpackage -us -uc -b
	mkdir -p dist && cp $(DEBBUILD)/*.deb dist/
	@ls -1 dist/*.deb
