"""Block size detection of the compact status (cmd 10 5 2)."""

from __future__ import annotations

import pytest

from habitron_client._indices import MStatIdx
from habitron_client._parse_router import pad_sys_status, status_addresses

# Field 05.12.2026: 25 addresses minus 6 (unused) and 19 (did not answer).
ADDRS_23 = [a for a in range(1, 26) if a not in (6, 19)]


def _dump(addrs: list[int], size: int, header: int) -> bytes:
    """One block per module: length byte, address, then busy filler bytes."""
    blocks = []
    for addr in addrs:
        body = bytes((addr * 7 + i) & 0xFF for i in range(size - 2))
        blocks.append(bytes([header, addr]) + body)
    return b"".join(blocks)


@pytest.mark.parametrize("addrs", [ADDRS_23, [*ADDRS_23, 19], ADDRS_23 * 2])
@pytest.mark.parametrize("header", [92, MStatIdx.END])
def test_extended_blocks_are_sliced_at_108(addrs: list[int], header: int) -> None:
    """Hubs up to 3.6.8 announce 92 for 108-byte blocks. 23 or 46 of them
    divide by 92 as well; that was read as legacy blocks and gave junk
    addresses (field: [0, 74, 128, 205, 255], "incomplete module inventory")."""
    dump = _dump(addrs, MStatIdx.END, header)
    assert status_addresses(dump) == set(addrs)
    assert pad_sys_status(dump) == dump


@pytest.mark.parametrize("addrs", [ADDRS_23, [*ADDRS_23, 19], list(range(1, 28))])
def test_legacy_blocks_are_padded(addrs: list[int]) -> None:
    """A hub before the RGB block really sends 92-byte blocks."""
    dump = _dump(addrs, 92, 92)
    padded = pad_sys_status(dump)
    assert len(padded) == len(addrs) * MStatIdx.END
    assert status_addresses(dump) == set(addrs)


def test_a_status_without_consistent_length_bytes_names_nothing() -> None:
    """Neither stride lines up: no witness rather than invented modules."""
    dump = bytearray(_dump(ADDRS_23, MStatIdx.END, 92))
    dump[5 * MStatIdx.END] = 50  # one block's length byte broken
    assert status_addresses(bytes(dump)) == set()
