"""Onarım öncesi bağlantı ve DNS ayarlarını yedekleme / geri yükleme."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class NetworkSnapshot:
    connection_uuid: Optional[str]
    connection_name: Optional[str]
    device: Optional[str]
    ipv4_method: str
    ipv4_dns: str
    ipv4_ignore_auto_dns: str
    resolv_conf_backup: Optional[str]


class BackupManager:
    def __init__(self, backup_dir: Optional[Path] = None) -> None:
        self.backup_dir = backup_dir or Path("/var/lib/network-healer/backup")
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.backup_dir = Path("/tmp/network-healer-backup")
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._snapshot: Optional[NetworkSnapshot] = None

    def _run(self, args: List[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, capture_output=True, text=True, check=False)

    def get_active_connection(self) -> Dict[str, Optional[str]]:
        res = self._run(
            ["nmcli", "-t", "-f", "NAME,UUID,DEVICE,TYPE", "connection", "show", "--active"]
        )
        for line in res.stdout.splitlines():
            parts = line.split(":")
            if len(parts) >= 4 and parts[3] in ("802-3-ethernet", "802-11-wireless"):
                return {
                    "name": parts[0] or None,
                    "uuid": parts[1] or None,
                    "device": parts[2] or None,
                }
        return {"name": None, "uuid": None, "device": None}

    def _get_conn_field(self, uuid: str, field: str) -> str:
        res = self._run(["nmcli", "-g", field, "connection", "show", uuid])
        return res.stdout.strip() if res.returncode == 0 else ""

    def capture(self) -> NetworkSnapshot:
        active = self.get_active_connection()
        uuid = active["uuid"]
        resolv_src = Path("/etc/resolv.conf")
        resolv_dst = self.backup_dir / "resolv.conf.bak"
        resolv_backup_path: Optional[str] = None

        if resolv_src.exists() and not resolv_src.is_symlink():
            try:
                shutil.copy2(resolv_src, resolv_dst)
                resolv_backup_path = str(resolv_dst)
            except OSError:
                resolv_backup_path = None

        snap = NetworkSnapshot(
            connection_uuid=uuid,
            connection_name=active["name"],
            device=active["device"],
            ipv4_method=self._get_conn_field(uuid, "ipv4.method") if uuid else "",
            ipv4_dns=self._get_conn_field(uuid, "ipv4.dns") if uuid else "",
            ipv4_ignore_auto_dns=self._get_conn_field(uuid, "ipv4.ignore-auto-dns") if uuid else "",
            resolv_conf_backup=resolv_backup_path,
        )
        self._snapshot = snap
        try:
            (self.backup_dir / "snapshot.json").write_text(
                json.dumps(asdict(snap), ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass
        return snap

    def restore(self) -> tuple[bool, str]:
        snap = self._snapshot
        if snap is None:
            return False, "Geri yüklenecek yedek bulunamadı"

        errors: List[str] = []
        if snap.resolv_conf_backup and Path(snap.resolv_conf_backup).exists():
            try:
                shutil.copy2(snap.resolv_conf_backup, "/etc/resolv.conf")
            except OSError as exc:
                errors.append(f"resolv.conf geri yüklenemedi: {exc}")

        if snap.connection_uuid:
            if snap.ipv4_method:
                res = self._run(
                    ["nmcli", "connection", "modify", snap.connection_uuid, "ipv4.method", snap.ipv4_method]
                )
                if res.returncode != 0:
                    errors.append(res.stderr.strip())
            dns_val = snap.ipv4_dns if snap.ipv4_dns else ""
            res_dns = self._run(
                ["nmcli", "connection", "modify", snap.connection_uuid, "ipv4.dns", dns_val]
            )
            if res_dns.returncode != 0:
                errors.append(res_dns.stderr.strip())
            if snap.ipv4_ignore_auto_dns:
                self._run(
                    [
                        "nmcli",
                        "connection",
                        "modify",
                        snap.connection_uuid,
                        "ipv4.ignore-auto-dns",
                        snap.ipv4_ignore_auto_dns,
                    ]
                )
            self._run(["nmcli", "connection", "up", snap.connection_uuid])

        if errors:
            return False, "; ".join(e for e in errors if e)
        return True, "Önceki bağlantı ve DNS ayarı geri yüklendi"