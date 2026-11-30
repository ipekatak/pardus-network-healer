"""Katman yoklamaları — gerçek ağ olmadan, kaydedilmiş komut çıktılarıyla."""

import json
import socket
import threading

import pytest

from network_healer.diagnosis import engine as e

NMCLI_CONNECTED = (
    "enp0s3:ethernet:connected:Kablolu bağlantı 1\n"
    "lo:loopback:connected (externally):lo\n"
)
NMCLI_DISCONNECTED = "enp0s3:ethernet:disconnected:\nlo:loopback:unmanaged:\n"
NMCLI_CONNECTING = "wlan0:wifi:connecting (getting IP configuration):Ev\\:Wifi\n"

IP_ADDR = json.dumps([
    {"ifname": "lo", "flags": ["LOOPBACK", "UP"], "addr_info": [
        {"family": "inet", "local": "127.0.0.1", "prefixlen": 8, "scope": "host"}]},
    {"ifname": "enp0s3", "flags": ["UP"], "addr_info": [
        {"family": "inet", "local": "10.0.2.15", "prefixlen": 24, "scope": "global",
         "dynamic": True}]},
])
IP_ADDR_NONE = json.dumps([
    {"ifname": "lo", "flags": ["LOOPBACK"], "addr_info": [
        {"family": "inet", "local": "127.0.0.1", "prefixlen": 8, "scope": "host"}]},
    {"ifname": "enp0s3", "flags": ["UP"], "addr_info": []},
])
ROUTE = json.dumps([{"dst": "default", "gateway": "10.0.2.2", "dev": "enp0s3", "metric": 100}])


def fake_run(outputs):
    """outputs: "nmcli" / "ping" / "ip addr" / "ip route" -> (çıkış kodu, stdout)."""
    def run(cmd, timeout):
        key = "ip " + cmd[3] if cmd[0] == "ip" else cmd[0]  # ip -j -4 <addr|route> ...
        return outputs.get(key, (None, ""))
    return run


# --- ayrıştırıcılar ---------------------------------------------------------------
def test_parse_nmcli_unescapes_colons():
    d = e.parse_nmcli_devices(NMCLI_CONNECTING)[0]
    assert d == {"device": "wlan0", "type": "wifi",
                 "state": "connecting (getting IP configuration)", "connection": "Ev:Wifi"}


def test_parse_ipv4_skips_loopback():
    addrs = e.parse_ipv4_addresses(IP_ADDR)
    assert addrs == [{"ifname": "enp0s3", "local": "10.0.2.15", "prefixlen": 24, "dynamic": True}]
    assert e.parse_ipv4_addresses(IP_ADDR_NONE) == []


def test_parse_default_gateway():
    assert e.parse_default_gateway(ROUTE) == ("10.0.2.2", "enp0s3")
    assert e.parse_default_gateway("[]") is None


def test_parse_resolv_conf():
    text = "# comment\nnameserver 10.0.2.3\nsearch lan\nnameserver fe80::1%enp0s3\n"
    assert e.parse_resolv_conf(text) == ["10.0.2.3", "fe80::1"]


def test_dns_packet_roundtrip():
    q = e.build_dns_query("pardus.org.tr", 0x1234)
    assert q[:2] == b"\x12\x34" and b"\x06pardus\x03org\x02tr\x00" in q
    reply = b"\x12\x34" + bytes([0x81, 0x83]) + b"\x00" * 8  # QR=1, RCODE=3
    assert e.parse_dns_response(reply, 0x1234) == 3
    assert e.parse_dns_response(reply, 0x9999) is None   # başka bir sorunun yanıtı
    assert e.parse_dns_response(q, 0x1234) is None       # QR=0: yanıt değil


# --- link ------------------------------------------------------------------------
def test_link(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"nmcli": (0, NMCLI_CONNECTED)}))
    ok, detail = e.probe_link(0.5)
    assert ok is True and "enp0s3" in detail

    monkeypatch.setattr(e, "_run", fake_run({"nmcli": (0, NMCLI_DISCONNECTED)}))
    assert e.probe_link(0.5)[0] is False

    monkeypatch.setattr(e, "_run", fake_run({"nmcli": (0, NMCLI_CONNECTING)}))
    assert e.probe_link(0.5)[0] is None

    monkeypatch.setattr(e, "_run", fake_run({}))  # nmcli yok
    assert e.probe_link(0.5)[0] is None


# --- ip ----------------------------------------------------------------------------
def test_ip(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"ip addr": (0, IP_ADDR)}))
    ok, detail = e.probe_ip(0.5)
    assert ok is True and "10.0.2.15/24" in detail and "DHCP" in detail

    monkeypatch.setattr(e, "_run", fake_run({"ip addr": (0, IP_ADDR_NONE)}))
    assert e.probe_ip(0.5)[0] is False


# --- gateway -----------------------------------------------------------------------
def test_gateway_icmp(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"ip route": (0, ROUTE), "ping": (0, "")}))
    ok, detail = e.probe_gateway(1.0)
    assert ok is True and "ICMP" in detail


def test_gateway_tcp_fallback(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"ip route": (0, ROUTE), "ping": (1, "")}))
    monkeypatch.setattr(e, "_tcp_reachable", lambda h, p, t: p == 80)
    ok, detail = e.probe_gateway(1.0)
    assert ok is True and "TCP/80" in detail


def test_gateway_down(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"ip route": (0, ROUTE), "ping": (1, "")}))
    monkeypatch.setattr(e, "_tcp_reachable", lambda h, p, t: False)
    assert e.probe_gateway(1.0)[0] is False


def test_gateway_no_route(monkeypatch):
    monkeypatch.setattr(e, "_run", fake_run({"ip route": (0, "[]")}))
    ok, detail = e.probe_gateway(1.0)
    assert ok is False and "route" in detail


# --- dns ---------------------------------------------------------------------------
def test_dns(monkeypatch):
    monkeypatch.setattr(e, "_read_file", lambda p: "nameserver 10.0.2.3\nnameserver 8.8.8.8\n")
    monkeypatch.setattr(e, "_dns_query", lambda s, n, t: None if s == "10.0.2.3" else 0)
    ok, detail = e.probe_dns(2.0)
    assert ok is True and "8.8.8.8" in detail

    monkeypatch.setattr(e, "_dns_query", lambda s, n, t: None)
    ok, detail = e.probe_dns(0.2)
    assert ok is False and "yanıt vermedi" in detail

    monkeypatch.setattr(e, "_dns_query", lambda s, n, t: 2)
    assert "SERVFAIL" in e.probe_dns(0.2)[1]

    monkeypatch.setattr(e, "_read_file", lambda p: "")
    assert e.probe_dns(0.2)[0] is False

    monkeypatch.setattr(e, "_read_file", lambda p: None)
    assert e.probe_dns(0.2)[0] is None


def test_dns_query_against_local_server():
    """Gerçek UDP soketiyle: yerel sahte DNS sunucusu NOERROR döner."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]

    def serve():
        data, addr = srv.recvfrom(512)
        srv.sendto(data[:2] + bytes([0x81, 0x80]) + data[4:], addr)

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    orig = socket.socket.sendto

    class Redirect(socket.socket):
        def sendto(self, data, addr):  # 53 yerine test portuna gönder
            return orig(self, data, (addr[0], port))

    old = e.socket.socket
    e.socket.socket = Redirect
    try:
        assert e._dns_query("127.0.0.1", "pardus.org.tr", 1.0) == 0
    finally:
        e.socket.socket = old
        srv.close()


# --- internet ----------------------------------------------------------------------
def test_internet(monkeypatch):
    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def connect(addr, timeout):
        if addr[0] == "1.1.1.1":
            raise socket.timeout()
        return Conn()

    monkeypatch.setattr(e.socket, "create_connection", connect)
    ok, detail = e.probe_internet(2.0)
    assert ok is True and "9.9.9.9" in detail

    def refuse(addr, timeout):
        raise OSError("ağ ulaşılamaz")

    monkeypatch.setattr(e.socket, "create_connection", refuse)
    ok, detail = e.probe_internet(2.0)
    assert ok is False and "1.1.1.1:443" in detail


# --- motor -------------------------------------------------------------------------
def test_crashing_probe_is_unknown_not_crash():
    def boom(t):
        raise RuntimeError("beklenmeyen")

    probes = {layer: (lambda t: (True, "ok")) for layer in e.c.LAYERS}
    probes[e.c.LAYER_IP] = boom
    r = e.run_diagnosis(probes)
    assert r.overall == e.c.OVERALL_UNKNOWN
    assert "beklenmeyen" in r.layer(e.c.LAYER_IP).detail
