"""Shared constants and small helpers for the host <-> viewer protocol.

Wire format (WebSocket):
  * text messages  = JSON objects with a "type" field (auth, auth_ok, auth_fail,
    ack, settings, mouse_*, scroll, key_*)
  * binary messages = one JPEG frame each (host -> viewer only)
"""

from __future__ import annotations

import json
import re
import secrets
from urllib.parse import urlsplit

DEFAULT_PORT = 8765
MAX_IN_FLIGHT = 2
TARGET_FPS = 20

# name -> (max width in pixels, JPEG quality)
QUALITY = {
    "low": (960, 45),
    "medium": (1280, 60),
    "high": (1920, 75),
}
DEFAULT_QUALITY = "medium"

_SCHEMES = {"http": "ws", "https": "wss", "ws": "ws", "wss": "wss"}


def new_password() -> str:
    """Return a fresh random 6-digit password."""
    return f"{secrets.randbelow(1_000_000):06d}"


def normalize_target(text: str) -> str:
    """Turn whatever the user pasted (link, host, IP, IP:port) into a ws/wss URL."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("empty target")

    if "://" in raw:
        parts = urlsplit(raw)
        scheme = _SCHEMES.get(parts.scheme.lower())
        if scheme is None or not parts.hostname:
            raise ValueError(f"unsupported target: {raw}")
        host, port = parts.hostname, parts.port
        if port is None and scheme == "ws":
            port = DEFAULT_PORT
    else:
        hostport = raw.split("/", 1)[0]
        host, _, port_text = hostport.partition(":")
        if not host:
            raise ValueError(f"unsupported target: {raw}")
        if port_text:
            if not port_text.isdigit():
                raise ValueError(f"bad port in target: {raw}")
            scheme, port = "ws", int(port_text)
        elif "." in host and re.search(r"[a-zA-Z]", host):
            # A real domain name (e.g. the Cloudflare link without https://)
            scheme, port = "wss", None
        else:
            scheme, port = "ws", DEFAULT_PORT

    netloc = host if port is None else f"{host}:{port}"
    return f"{scheme}://{netloc}/"


def encode(msg: dict) -> str:
    return json.dumps(msg, separators=(",", ":"))


def decode(text: str) -> dict:
    try:
        msg = json.loads(text)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON message") from exc
    if not isinstance(msg, dict):
        raise ValueError("message must be a JSON object")
    return msg


_URL_IN_TEXT = re.compile(r"(?:https?|wss?)://[^\s<>\"']+", re.IGNORECASE)
_IP_IN_TEXT = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d{1,5})?\b")
_TUNNEL_HOST = re.compile(r"\b[a-z0-9-]+\.trycloudflare\.com\b", re.IGNORECASE)
_PASSWORD_IN_TEXT = re.compile(r"(?<![\d.:])\d{6}(?![\d.])")


def format_invite(link: str, password: str) -> str:
    """Text the sharer pastes into a chat; the viewer can paste it back whole."""
    return f"UltraView\nLink: {link}\nMật khẩu: {password}"


def parse_invite(text: str) -> tuple[str, str | None]:
    """Pull (target, password) out of a pasted link, IP or whole invite message."""
    raw = (text or "").strip()
    target = None
    for pattern in (_URL_IN_TEXT, _TUNNEL_HOST, _IP_IN_TEXT):
        match = pattern.search(raw)
        if match:
            target = match.group(0).rstrip(".,;)")
            break
    if target is None:
        return raw, None
    rest = raw.replace(target, " ")
    pw = _PASSWORD_IN_TEXT.search(rest)
    return target, (pw.group(0) if pw else None)
