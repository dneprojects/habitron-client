"""Tests for network discovery and connectivity helpers."""

from __future__ import annotations

import asyncio

import pytest

from habitron_client import discovery
from habitron_client.exceptions import HabitronConnectionError, HabitronError
from sim import Reply, build_response, running


def test_get_own_ip_returns_ipv4() -> None:
    ip = discovery.get_own_ip()
    assert ip.count(".") == 3


def test_get_host_ip_resolves_localhost() -> None:
    assert asyncio.run(discovery.get_host_ip("localhost")) in {"127.0.0.1"}


def test_get_host_ip_unknown_host_raises() -> None:
    with pytest.raises(HabitronConnectionError):
        asyncio.run(discovery.get_host_ip("nonexistent.invalid."))


def test_test_connection_invalid_host_raises_connection_error() -> None:
    with pytest.raises(HabitronConnectionError):
        asyncio.run(discovery.test_connection("nonexistent.invalid."))


def test_test_connection_no_server_returns_false() -> None:
    # Nothing listening on the default SmartHub port -> (False, "").
    ok, name = asyncio.run(discovery.test_connection("localhost"))
    assert ok is False
    assert name == ""


class _FakeTransport:
    """Minimal datagram-transport stand-in for discover_smarthubs tests."""

    def sendto(self, *args: object, **kwargs: object) -> None:
        pass

    def close(self) -> None:
        pass


def test_discover_smarthubs_socket_error_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()

        async def boom(*args: object, **kwargs: object) -> object:
            raise OSError("cannot open socket")

        monkeypatch.setattr(loop, "create_datagram_endpoint", boom)
        with pytest.raises(HabitronConnectionError):
            await discovery.discover_smarthubs(timeout=0.1)

    asyncio.run(scenario())


def test_test_connection_success(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> tuple[bool, str]:
        async with running(Reply(data=build_response(b"OK"), close=False)) as sim:
            real_client = discovery.HabitronClient
            monkeypatch.setattr(
                discovery,
                "HabitronClient",
                lambda host: real_client(host, sim.port),
            )

            async def fake_info(self: object) -> dict[str, object]:
                return {"hardware": {"network": {"host": "smarthub-x"}}}

            monkeypatch.setattr(real_client, "get_smhub_info", fake_info)
            return await discovery.test_connection("localhost")

    ok, name = asyncio.run(scenario())
    assert ok is True
    assert name == "smarthub-x"


def test_test_connection_without_hub_info_keeps_the_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> tuple[bool, str]:
        async with running(Reply(data=build_response(b"OK"), close=False)) as sim:
            real_client = discovery.HabitronClient
            monkeypatch.setattr(
                discovery,
                "HabitronClient",
                lambda host: real_client(host, sim.port),
            )

            async def no_info(self: object) -> dict[str, object]:
                raise HabitronError("no info")

            monkeypatch.setattr(real_client, "get_smhub_info", no_info)
            return await discovery.test_connection("localhost")

    assert asyncio.run(scenario()) == (True, "")


def test_test_connection_status_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> tuple[bool, str]:
        async with running(Reply(data=build_response(b"NO"), close=False)) as sim:
            real_client = discovery.HabitronClient
            monkeypatch.setattr(
                discovery,
                "HabitronClient",
                lambda host: real_client(host, sim.port),
            )
            return await discovery.test_connection("localhost")

    ok, name = asyncio.run(scenario())
    assert ok is False
    assert name == ""


class _FakeTransport:
    """Records what discover_smarthubs sends."""

    def __init__(self) -> None:
        self.sent: list[tuple[bytes, tuple[str, int]]] = []

    def sendto(self, data: bytes, addr: tuple[str, int]) -> None:
        self.sent.append((data, addr))

    def close(self) -> None:
        pass


def _discover_with(
    monkeypatch: pytest.MonkeyPatch, answers: list[bytes], timeout: float = 0.2
) -> tuple[list[dict[str, str]], _FakeTransport]:
    transport = _FakeTransport()

    async def scenario() -> list[dict[str, str]]:
        loop = asyncio.get_running_loop()

        async def fake_endpoint(
            protocol_factory: object, **kwargs: object
        ) -> tuple[_FakeTransport, discovery._DiscoveryProtocol]:
            proto = protocol_factory()  # type: ignore[operator]
            for answer in answers:
                proto.queue.put_nowait((answer, ("10.0.0.7", 40000)))
            return transport, proto

        monkeypatch.setattr(loop, "create_datagram_endpoint", fake_endpoint)
        return await discovery.discover_smarthubs(timeout=timeout)

    return asyncio.run(scenario()), transport


def test_discover_smarthubs_broadcasts_the_discovery_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, transport = _discover_with(monkeypatch, [], timeout=0.0)
    assert transport.sent == [(b"habitron_discovery", ("255.255.255.255", 7777))]


def test_discover_smarthubs_collects_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    hub = b'{"host": "smarthub", "ip": "10.0.0.7", "serial": 42}'
    found, _ = _discover_with(
        monkeypatch,
        [
            hub,
            hub,
            b'{"host": "other", "ip": "10.0.0.8"}',
            b"junk",
            b"[1, 2]",
            b'{"host": "no-ip"}',
            b"\xff\xfe",
        ],
    )
    assert found == [
        {"host": "smarthub", "ip": "10.0.0.7", "serial": "42"},
        {"host": "other", "ip": "10.0.0.8"},
    ]


@pytest.mark.parametrize("timeout", [0.0, 0.1], ids=["deadline-passed", "no-answer"])
def test_discover_smarthubs_without_answers_is_empty(
    monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    found, _ = _discover_with(monkeypatch, [], timeout=timeout)
    assert found == []


def test_discovery_protocol_queues_datagrams() -> None:
    async def scenario() -> tuple[bytes, tuple[str, int]]:
        proto = discovery._DiscoveryProtocol()
        proto.datagram_received(b"answer", ("10.0.0.7", 40000))
        return await proto.queue.get()

    assert asyncio.run(scenario()) == (b"answer", ("10.0.0.7", 40000))
