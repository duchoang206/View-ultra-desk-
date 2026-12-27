from ultraview.netinfo import local_ips
from ultraview.protocol import format_invite, parse_invite


def test_format_invite_contains_link_and_password():
    text = format_invite("https://a-b-c.trycloudflare.com", "123456")
    assert "https://a-b-c.trycloudflare.com" in text and "123456" in text


def test_parse_invite_roundtrip():
    text = format_invite("https://a-b-c.trycloudflare.com", "042917")
    assert parse_invite(text) == ("https://a-b-c.trycloudflare.com", "042917")


def test_parse_invite_plain_link_has_no_password():
    assert parse_invite("  https://a-b-c.trycloudflare.com ") == ("https://a-b-c.trycloudflare.com", None)


def test_parse_invite_ip_and_password_from_chat():
    assert parse_invite("ip 192.168.1.20:8765 mk 555111") == ("192.168.1.20:8765", "555111")


def test_parse_invite_plain_ip():
    assert parse_invite("192.168.1.20") == ("192.168.1.20", None)


def test_local_ips_are_ipv4_and_not_loopback():
    ips = local_ips()
    assert isinstance(ips, list)
    for ip in ips:
        parts = ip.split(".")
        assert len(parts) == 4 and all(p.isdigit() for p in parts)
        assert not ip.startswith("127.")
