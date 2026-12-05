"""Network discovery and connectivity helpers for the Smart Hub.

Discovery broadcasts ``habitron_discovery`` to UDP port 7777, which the Smart
Hub app answers with JSON. DNS lookups go through the running loop so no call
blocks the event loop.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket

from .client import HabitronClient
from .exceptions import HabitronConnectionError, HabitronError

_LOGGER = logging.getLogger(__name__)

_DISCOVERY_PORT: int = 7777
_DISCOVERY_TIMEOUT: float = 3.0
_DISCOVERY_MESSAGE: bytes = b"habitron_discovery"


class _DiscoveryProtocol(asyncio.DatagramProtocol):
    """Collects incoming discovery answers into a queue."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[bytes, tuple[str, int]]] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.queue.put_nowait((data, addr))


def get_own_ip() -> str:
    """Return this host's primary outbound IPv4 address."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return str(sock.getsockname()[0])
    finally:
        sock.close()


async def get_host_ip(host_name: str) -> str:
    """Resolve *host_name* to an IPv4 address (async DNS).

    Raises:
        HabitronConnectionError: if the name cannot be resolved.
    """
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(
            host_name, None, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    except socket.gaierror as exc:
        raise HabitronConnectionError(f"cannot resolve host {host_name!r}") from exc
    return str(infos[0][4][0])


def _parse_answer(data: bytes) -> dict[str, str] | None:
    """Parse a discovery answer, or return ``None`` if it is not one."""
    try:
        answer = json.loads(data)
    except ValueError:
        return None
    if not isinstance(answer, dict) or "host" not in answer or "ip" not in answer:
        return None
    return {str(key): str(value) for key, value in answer.items()}


async def discover_smarthubs(
    timeout: float = _DISCOVERY_TIMEOUT,
) -> list[dict[str, str]]:
    """Discover Smart Hubs on the local network; each answer has ``host`` and ``ip``."""
    loop = asyncio.get_running_loop()
    try:
        transport, protocol = await loop.create_datagram_endpoint(
            _DiscoveryProtocol,
            local_addr=("0.0.0.0", 0),
            family=socket.AF_INET,
            allow_broadcast=True,
        )
    except OSError as exc:
        raise HabitronConnectionError("cannot open discovery socket") from exc
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    try:
        transport.sendto(_DISCOVERY_MESSAGE, ("255.255.255.255", _DISCOVERY_PORT))
        deadline = loop.time() + timeout
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                data, _addr = await asyncio.wait_for(protocol.queue.get(), remaining)
            except TimeoutError:
                break
            answer = _parse_answer(data)
            if answer is not None and answer["ip"] not in seen:
                seen.add(answer["ip"])
                _LOGGER.info("SmartHub found at %s", answer["ip"])
                found.append(answer)
    finally:
        transport.close()
    return found


async def test_connection(host_name: str) -> tuple[bool, str]:
    """Test connectivity to a SmartHub; return ``(ok, name)``."""
    host = await get_host_ip(host_name)
    client = HabitronClient(host)
    try:
        await client.connect()
        resp = await client.check_comm_status()
        if not resp.decode("iso8859-1").startswith("OK"):
            return False, ""
        try:
            info = await client.get_smhub_info()
        except HabitronError:
            return True, ""
        return True, str(info["hardware"]["network"]["host"])
    except HabitronError:
        return False, ""
    finally:
        await client.close()
