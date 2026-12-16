"""Laptop LAN addresses, so a phone on the same Wi-Fi can reach the backend (game settings screen, dashboard)."""
from __future__ import annotations

import os
import socket


def _usable(ip: str) -> bool:
    return bool(ip) and not ip.startswith(("127.", "169.254.", "0."))


def lan_ips() -> list[str]:
    """IPv4 addresses of this machine, the default-route one first. Never raises; [] when offline."""
    found: list[str] = []
    try:  # default route (no packet is sent by a UDP connect)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    out: list[str] = []
    for ip in found:
        if _usable(ip) and ip not in out:
            out.append(ip)
    return out


def server_port() -> int:
    """Port uvicorn listens on: REMEDINA_PORT (set by scripts/start_backend.ps1), else 8000."""
    try:
        return int(os.environ.get("REMEDINA_PORT") or 8000)
    except ValueError:
        return 8000


def server_info(port: int | None = None) -> dict:
    port = port or server_port()
    ips = lan_ips()
    host = ips[0] if ips else "localhost"
    base = f"http://{host}:{port}"
    return {
        "lan_ips": ips,
        "port": port,
        "dashboard_url": f"{base}/dashboard/",
        "api_base": f"{base}/api/v1",
        "ws_url": f"ws://{host}:{port}/ws/neighbourhood/bab-souika",
        "collector_url": f"{base}/collector",
        "dashboard_urls": [f"http://{ip}:{port}/dashboard/" for ip in ips],
        "api_bases": [f"http://{ip}:{port}/api/v1" for ip in ips],
    }
