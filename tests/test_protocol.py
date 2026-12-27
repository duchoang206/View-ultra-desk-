import pytest

from ultraview.protocol import decode, encode, new_password, normalize_target


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://abc-def.trycloudflare.com", "wss://abc-def.trycloudflare.com/"),
        ("  https://abc-def.trycloudflare.com/  ", "wss://abc-def.trycloudflare.com/"),
        ("abc-def.trycloudflare.com", "wss://abc-def.trycloudflare.com/"),
        ("http://192.168.1.5:9000", "ws://192.168.1.5:9000/"),
        ("192.168.1.5", "ws://192.168.1.5:8765/"),
        ("100.64.0.7:8765", "ws://100.64.0.7:8765/"),
        ("wss://x.trycloudflare.com/", "wss://x.trycloudflare.com/"),
        ("localhost", "ws://localhost:8765/"),
    ],
)
def test_normalize_target(raw, expected):
    assert normalize_target(raw) == expected


def test_normalize_target_empty_raises():
    with pytest.raises(ValueError):
        normalize_target("   ")


def test_new_password_is_6_digits():
    p = new_password()
    assert len(p) == 6 and p.isdigit()


def test_encode_decode_roundtrip():
    msg = {"type": "auth", "password": "123456"}
    assert decode(encode(msg)) == msg


def test_decode_rejects_non_object():
    with pytest.raises(ValueError):
        decode("[1]")


def test_decode_rejects_garbage():
    with pytest.raises(ValueError):
        decode("not json")
