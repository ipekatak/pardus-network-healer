# Sık kullanılan komutlar. Geliştirme ortamında venv'in Python'ı, Pardus'ta sistem python3'ü kullanılır.
PYTHON ?= python3
SCENARIO ?= dns

.PHONY: help run run-mock run-session mock-service test screenshots clean

help:
	@echo "make run-mock [SCENARIO=dns]   Arayüzü sahte servisle aç (her platformda)"
	@echo "make mock-service [SCENARIO=]  Sahte D-Bus servisini başlat (Pardus, session bus)"
	@echo "make run-session               Arayüzü session bus'taki servise bağla"
	@echo "make run                       Arayüzü gerçek servise (system bus) bağla"
	@echo "make test                      Testleri çalıştır"
	@echo "make screenshots               docs/screenshots altına ekran görüntüleri üret"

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
