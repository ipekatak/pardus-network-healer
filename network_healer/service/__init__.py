"""Onarım servisi (systemd + D-Bus + polkit) — sorumlu: Tenay Giray.

D-Bus arayüzü docs/CONTRACT.md §1'de. Başlangıç noktası olarak
tools/mock_dbus_service.py aynı arayüzü python3-dbus ile uygular; gerçek
servis aynı metot/sinyal imzalarını korumalı.
"""
