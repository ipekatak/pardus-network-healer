"""Onarım servisi (systemd + D-Bus + polkit) — sorumlu: Tenay Giray.

Başlangıç noktası: tools/mock_dbus_service.py aynı D-Bus arayüzünü (docs/CONTRACT.md §1)
python3-dbus + GLib ile uygular. Gerçek servis:
  * metot/sinyal imzalarını aynen korur,
  * teşhis için network_healer.diagnosis.run_diagnosis() çağırır,
  * StartRepair / Confirm içinde polkit yetkisini denetler
    (contract.POLKIT_ACTION_REPAIR / POLKIT_ACTION_RESTART_NM),
  * adımları contract.REPAIR_STEPS sırasıyla, her adımdan sonra yeniden teşhisle uygular,
  * onarımdan önce bağlantı/DNS ayarını kaydeder; iptal ya da kötüleşmede geri yükler.

Yapılandırma dosyaları: data/dbus/, data/polkit/, data/systemd/ — paketleme: debian/
"""
