import pytest

from ultraview.tunnel import download_url, find_tunnel_url

BASE = "https://github.com/cloudflare/cloudflared/releases/latest/download/"


@pytest.mark.parametrize(
    "system,machine,name",
    [
        ("Windows", "AMD64", "cloudflared-windows-amd64.exe"),
        ("Windows", "x86", "cloudflared-windows-386.exe"),
        ("Linux", "x86_64", "cloudflared-linux-amd64"),
        ("Linux", "aarch64", "cloudflared-linux-arm64"),
        ("Linux", "armv7l", "cloudflared-linux-arm"),
    ],
)
def test_download_url(system, machine, name):
    assert download_url(system, machine) == BASE + name


def test_download_url_unsupported_os():
    with pytest.raises(RuntimeError):
        download_url("Darwin", "arm64")


def test_find_tunnel_url_in_banner_line():
    line = "2026-12-27T10:00:00Z INF |  https://foo-bar-1.trycloudflare.com                         |"
    assert find_tunnel_url(line) == "https://foo-bar-1.trycloudflare.com"


def test_find_tunnel_url_ignores_other_lines():
    assert find_tunnel_url("INF Requesting new quick Tunnel on trycloudflare.com...") is None
    assert find_tunnel_url("INF https://api.trycloudflare.com/tunnel") is None


def test_dns_grace_gives_new_hostname_time_to_resolve():
    from ultraview.tunnel import DNS_GRACE_SECONDS

    assert DNS_GRACE_SECONDS >= 6
