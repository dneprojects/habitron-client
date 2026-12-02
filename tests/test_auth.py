"""Tests for the per-message authentication of paired clients."""

from __future__ import annotations

import asyncio
import hashlib
import hmac

import pytest

from habitron_client import HabitronAuthError, HabitronClient, _protocol
from habitron_client._protocol import (
    AUTH_REFUSED,
    AUTH_TAG,
    HEADER_SIZE,
    Authenticator,
    auth_mac,
    calc_crc,
    check_crc,
    key_id,
    response_header_size,
    wrap_command,
)
from sim import Reply, build_response, running

SECRET = bytes(range(32))
PAYLOAD = b"\x0a\x00\x02\x01\x00\x00\x00"


def split(frame: bytes) -> tuple[bytes, bytes, bytes]:
    """Return user field, password field and the rest up to the CRC."""
    ulen = frame[3]
    user = frame[4 : 4 + ulen]
    plen = frame[4 + ulen]
    passw = frame[5 + ulen : 5 + ulen + plen]
    return user, passw, frame[5 + ulen + plen : -3]


def test_vector_shared_with_the_hub() -> None:
    """Fixed values; the SmartHub's tests check the same ones."""
    assert key_id(SECRET).hex() == "630dcd29"
    rest = b"S\x05" + PAYLOAD
    mac = auth_mac(SECRET, key_id(SECRET), 1_800_000_000_000_000, rest)
    assert mac.hex() == "b364dc4eebdf745edf219aa760997df0"


#: Whole signed frame for counter 1_800_000_000_000_000; the SmartHub's
#: tests feed the same bytes through its parser and check.
FRAME_VECTOR = (
    "a831000848424131630dcd29180006651728988000b364dc4eebdf745edf219aa760997d"
    "f053050a0002010000007baa3f"
)


def test_frame_vector_shared_with_the_hub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_protocol, "_next_counter", lambda: 1_800_000_000_000_000)
    frame = wrap_command(PAYLOAD, Authenticator(SECRET))
    assert frame.hex() == FRAME_VECTOR


def test_counter_restarts_after_a_clock_step_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Counting on from before the step would stay ahead of the hub's window."""
    now = [1_800_000_000_000_000_000]  # ns
    monkeypatch.setattr(_protocol.time, "time_ns", lambda: now[0])
    monkeypatch.setattr(_protocol, "_last_counter", 0)
    first = _protocol._next_counter()
    now[0] -= 10_000_000_000  # 10 s back: still counting on
    assert _protocol._next_counter() == first + 1
    now[0] -= 60_000_000_000  # 70 s back in all: restart at the clock
    assert _protocol._next_counter() == now[0] // 1000
    assert _protocol._next_counter() == now[0] // 1000 + 1


def test_authenticated_frame_layout() -> None:
    auth = Authenticator(SECRET)
    frame = wrap_command(PAYLOAD, auth)
    assert check_crc(frame)
    assert frame[1] | (frame[2] << 8) == len(frame)
    user, passw, rest = split(frame)
    assert user == AUTH_TAG + key_id(SECRET)
    assert len(passw) == 24
    counter = int.from_bytes(passw[:8], "big")
    expected = hmac.new(
        SECRET,
        AUTH_TAG + key_id(SECRET) + passw[:8] + rest,
        hashlib.sha256,
    ).digest()[:16]
    assert passw[8:] == expected
    assert rest == b"S\x05" + PAYLOAD
    assert counter > 0


def test_counters_are_unique_and_rising() -> None:
    a, b = Authenticator(SECRET), Authenticator(SECRET)
    counters = [
        int.from_bytes(split(wrap_command(PAYLOAD, x))[1][:8], "big")
        for x in (a, b, a, b, a)
    ]
    assert counters == sorted(set(counters))


def test_secret_too_short_is_refused() -> None:
    with pytest.raises(ValueError):
        Authenticator(b"short")


def test_response_header_size() -> None:
    assert response_header_size(wrap_command(PAYLOAD)) == HEADER_SIZE
    frame = wrap_command(PAYLOAD, Authenticator(SECRET))
    assert response_header_size(frame) == HEADER_SIZE + 16


def test_long_frame_carries_a_two_byte_length() -> None:
    """A token in the network info pushed frames past 255 bytes."""
    frame = wrap_command(b"\x3c\x00\x04\x01\x00" + bytes(300), Authenticator(SECRET))
    assert len(frame) > 255
    assert frame[1] | (frame[2] << 8) == len(frame)
    assert check_crc(frame)


def test_paired_client_reads_the_longer_response_header() -> None:
    async def scenario() -> tuple[bytes, list[bytes]]:
        size = HEADER_SIZE + 16
        reply = Reply(data=build_response(b"PAYLOAD", header_size=size))
        async with running(reply) as sim:
            async with HabitronClient("127.0.0.1", sim.port, secret=SECRET) as c:
                return await c.get_global_descriptions(), sim.requests

    payload, requests = asyncio.run(scenario())
    assert payload == b"PAYLOAD"
    assert split(requests[0])[0] == AUTH_TAG + key_id(SECRET)


@pytest.mark.parametrize("secret", [SECRET, None])
def test_refusal_raises_auth_error(secret: bytes | None) -> None:
    async def scenario() -> None:
        size = HEADER_SIZE + (16 if secret else 0)
        reply = Reply(data=build_response(AUTH_REFUSED, header_size=size))
        async with running(reply) as sim:
            async with HabitronClient("127.0.0.1", sim.port, secret=secret) as c:
                await c.get_global_descriptions()

    with pytest.raises(HabitronAuthError) as err:
        asyncio.run(scenario())
    assert ("wrong pairing secret" if secret else "pairing required") in str(err.value)


def test_retry_sends_a_fresh_counter() -> None:
    """The hub refuses a counter it has seen: a retry must not resend it."""

    async def scenario() -> list[bytes]:
        size = HEADER_SIZE + 16
        replies = [
            Reply(data=None),
            Reply(data=build_response(b"OK2", header_size=size)),
        ]
        async with running(replies=replies) as sim:
            client = HabitronClient(
                "127.0.0.1", sim.port, secret=SECRET, max_attempts=2
            )
            async with client as c:
                assert await c.get_global_descriptions() == b"OK2"
            return sim.requests

    requests = asyncio.run(scenario())
    assert len(requests) == 2
    assert split(requests[0])[1][:8] != split(requests[1])[1][:8]
    assert calc_crc(requests[1][:-3]) == int.from_bytes(requests[1][-3:-1], "big")
