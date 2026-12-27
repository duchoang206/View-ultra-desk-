"""Local IPv4 addresses to show for direct (same network / Tailscale) connections."""

from __future__ import annotations

import socket
import sys


def _linux_interface_ips() -> set[str]:
    import fcntl
    import struct

    ips = set()
    for _, name in socket.if_nameindex():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                packed = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))  # SIOCGIFADDR
            except OSError:
                continue
            ips.add(socket.inet_ntoa(packed[20:24]))
    return ips


def local_ips() -> list[str]:
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # no packet is sent; just picks the outgoing interface
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    if sys.platform.startswith("linux"):
        try:
            ips |= _linux_interface_ips()
        except Exception:  # noqa: BLE001
            pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))
