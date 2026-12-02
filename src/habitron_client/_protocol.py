"""Low-level wire protocol: CRC16, command wrapping and frame geometry.

This module is deliberately a faithful port of the original synchronous
implementation. The byte-level behaviour (CRC algorithm, prefix/postfix,
length field position) must not change during the async migration.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time

from .const import Command
from .exceptions import HabitronProtocolError

# --- Frame geometry -------------------------------------------------------

#: Size of the response header to a command without authentication; see
#: :func:`response_header_size` for the general case.
HEADER_SIZE: int = 30
#: Number of trailing bytes after the payload: CRC high, CRC low, postfix.
TRAILER_SIZE: int = 3
#: Index of the payload-length low byte within the response header.
LEN_LO_INDEX: int = 28
#: Index of the payload-length high byte within the response header.
LEN_HI_INDEX: int = 29

#: User and password field of a command without authentication.
_LEGACY_USER: bytes = b"SmartConfig"
_LEGACY_PASSW: bytes = b"michl"
#: The two bytes between the password field and the command.
_CMD_SEP: bytes = b"S\x05"
_CMD_POSTFIX: int = 0x3F

# --- Authentication -------------------------------------------------------
#
# A paired client carries a per-message HMAC in the user and password
# fields: user = AUTH_TAG + key id (4), password = counter (8, big endian,
# microseconds) + MAC (16). The MAC is HMAC-SHA256 over AUTH_TAG, key id,
# counter and everything after the password field up to the CRC. A hub
# that does not know the scheme ignores both fields.

#: Marker in the user field of an authenticated command.
AUTH_TAG: bytes = b"HBA1"
#: Answer of a hub refusing a command without valid authentication.
AUTH_REFUSED: bytes = b"Error: not authorized"
AUTH_MAC_LEN: int = 16
AUTH_MIN_SECRET: int = 16

_counter_lock = threading.Lock()
_last_counter = 0


def key_id(secret: bytes) -> bytes:
    """Return the 4-byte id of a pairing secret."""
    return hashlib.sha256(secret).digest()[:4]


def auth_mac(secret: bytes, kid: bytes, counter: int, rest: bytes) -> bytes:
    """Return the MAC of one command."""
    msg = AUTH_TAG + kid + counter.to_bytes(8, "big") + rest
    return hmac.new(secret, msg, hashlib.sha256).digest()[:AUTH_MAC_LEN]


#: A clock step back by more than this restarts the counter at the clock;
#: counting on from the old value would stay ahead of the hub's time window.
COUNTER_RESYNC_US: int = 30_000_000


def _next_counter() -> int:
    """Microsecond timestamp, unique within this process."""
    global _last_counter
    with _counter_lock:
        now = time.time_ns() // 1000
        if now < _last_counter - COUNTER_RESYNC_US:
            _last_counter = now
        else:
            _last_counter = max(now, _last_counter + 1)
        return _last_counter


class Authenticator:
    """Signs commands with the secret paired with one SmartHub."""

    def __init__(self, secret: bytes) -> None:
        if len(secret) < AUTH_MIN_SECRET:
            raise ValueError(f"secret must have at least {AUTH_MIN_SECRET} bytes")
        self._secret = secret
        self.key_id = key_id(secret)

    def fields(self, rest: bytes) -> tuple[bytes, bytes]:
        """Return user and password field for a command."""
        counter = _next_counter()
        mac = auth_mac(self._secret, self.key_id, counter, rest)
        return AUTH_TAG + self.key_id, counter.to_bytes(8, "big") + mac


def _init_crc16_tbl() -> list[int]:
    """Pre-compute the CRC16 lookup table."""
    table: list[int] = []
    for value in range(256):
        crc = 0x0000
        byte = value
        for _ in range(8):
            if (byte ^ crc) & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
            byte >>= 1
        table.append(crc)
    return table


_CRC16_TBL: list[int] = _init_crc16_tbl()


def calc_crc(data: bytes) -> int:
    """Calculate the CRC16 of *data* using the SmartHub polynomial."""
    crc = 0xFFFF
    for byte in data:
        idx = _CRC16_TBL[(crc ^ byte) & 0xFF]
        crc = ((crc >> 8) & 0xFF) ^ idx
    return ((crc << 8) & 0xFF00) | ((crc >> 8) & 0x00FF)


def check_crc(frame: bytes) -> bool:
    """Return ``True`` if the trailing CRC of *frame* matches its body.

    Big endian: both sides write the CRC high byte first -- ``wrap_command``
    below for a command, ``ApiMessage.resp_prepare_base`` in the hub for a
    response -- and the hub reads an incoming one the same way.
    """
    frame_crc = int.from_bytes(frame[-3:-1], "big")
    return calc_crc(frame[:-3]) == frame_crc


def build_frame(cmd: Command, args: tuple[int | bytes, ...]) -> bytes:
    """Substitute *args* into a command template, before wrapping.

    Integer arguments are encoded as a single byte; bytes arguments are
    inserted verbatim (used for multi-byte length fields and text payloads
    such as version strings or tokens).
    """
    if len(args) != len(cmd.placeholders):
        raise ValueError(
            f"command expects {len(cmd.placeholders)} argument(s) "
            f"{cmd.placeholders}, got {len(args)}"
        )
    frame = cmd.template
    for name, value in zip(cmd.placeholders, args, strict=True):
        token = b"<" + name.encode("ascii") + b">"
        payload = bytes((value,)) if isinstance(value, int) else value
        frame = frame.replace(token, payload)
    return frame


def wrap_command(payload: bytes, auth: Authenticator | None = None) -> bytes:
    """Add prefix, length, CRC and postfix to a raw command payload.

    With ``auth`` the user and password fields carry the authentication.
    The frame length is little endian over two bytes, as the hub reads it.
    """
    rest = _CMD_SEP + payload
    if auth is None:
        user, passw = _LEGACY_USER, _LEGACY_PASSW
    else:
        user, passw = auth.fields(rest)
    body = bytes((len(user),)) + user + bytes((len(passw),)) + passw + rest
    frame_len = 3 + len(body) + TRAILER_SIZE
    body = b"\xa8" + frame_len.to_bytes(2, "little") + body
    crc = calc_crc(body)
    return body + bytes(((crc >> 8) & 0xFF, crc & 0xFF, _CMD_POSTFIX))


def response_header_size(frame: bytes) -> int:
    """Size of the header of the hub's answer to a request frame.

    The hub echoes the request up to the command's data length and appends
    the answer's data length (2 bytes): 30 bytes for the legacy fields,
    more with authentication.
    """
    ulen = frame[3]
    plen = frame[4 + ulen]
    return 7 + ulen + plen + 5 + 2


def format_block_output(byte_str: bytes) -> str:
    """Format a byte string as offset-prefixed lines of hex (10 bytes/line)."""
    length = len(byte_str)
    result = ""
    ptr = 0
    while ptr < length:
        end = min(ptr + 10, length)
        line = "".join(f"{byte_str[i]:02X} " for i in range(ptr, end))
        result += f"{ptr:03d}  {line}{chr(13)}"
        ptr += 10
    return result


def format_smc(data: bytes) -> str:
    """Format raw module-definition (``.smc``) bytes as semicolon-separated text.

    Layout: a 7-byte header followed by variable-length lines, where each line
    spans ``data[5] + 5`` bytes (the length field sits at offset 5 of the line).
    Every byte is emitted as ``<value>;`` and lines are separated by CR.

    A line length that runs past the remaining buffer signals a truncated or
    garbled response; this raises :class:`HabitronProtocolError` instead of an
    uncaught ``IndexError``.
    """
    if len(data) < 7:
        raise HabitronProtocolError(
            f"module definition too short: {len(data)} bytes (need >= 7)"
        )
    parts: list[str] = [f"{byte};" for byte in data[:7]]
    parts.append(chr(13))
    rest = data[7:]
    while len(rest) > 6:
        line_len = rest[5] + 5
        if line_len > len(rest):
            raise HabitronProtocolError(
                f"malformed .smc line length {line_len}, only {len(rest)} bytes left"
            )
        parts.extend(f"{byte};" for byte in rest[:line_len])
        parts.append(chr(13))
        rest = rest[line_len:]
    return "".join(parts)
