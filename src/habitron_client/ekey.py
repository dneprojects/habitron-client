"""Resolve the raw readings of an ekey fingerprint reader.

A scanner reports two raw bytes per press: which enrolled identity it
recognised, and a finger byte. The finger byte carries the finger number
(1..10) in its low six bits, bit 7 when the identity is disabled and bit 6 when
this finger is not released for it. ``0`` means nothing presented; a finger the
reader does not know arrives as identity and finger ``255``.

Those rules are wire semantics, so they live here rather than in each consumer.
What comes back is a number, a stable key or a name to render, or ``None`` for
"nothing to show".
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from .model import HbtnCommand

#: Stable keys for the ten fingers, ordered by the finger number (1..10). They
#: are identifiers, not display text: a consumer localises them.
FINGER_KEYS: Final[tuple[str, ...]] = (
    "left_pinky",
    "left_ring",
    "left_middle",
    "left_index",
    "left_thumb",
    "right_thumb",
    "right_index",
    "right_middle",
    "right_ring",
    "right_pinky",
)

#: Outcome of a press, as stable keys a consumer localises.
ACCESS_GRANTED: Final = "granted"
ACCESS_USER_DISABLED: Final = "user_disabled"
ACCESS_FINGER_DISABLED: Final = "finger_disabled"
ACCESS_UNKNOWN: Final = "unknown"
ACCESS_KEYS: Final[tuple[str, ...]] = (
    ACCESS_GRANTED,
    ACCESS_USER_DISABLED,
    ACCESS_FINGER_DISABLED,
    ACCESS_UNKNOWN,
)

#: Reported for an identity the module does not have in its enrolled list.
USER_UNKNOWN: Final = "Unknown"

#: Identity and finger number of a finger the reader does not know.
UNKNOWN_ID: Final = 255

_NOTHING_PRESENTED: Final = 0
_USER_DISABLED_BIT: Final = 0x80
_FINGER_DISABLED_BIT: Final = 0x40
_FINGER_NUMBER_MASK: Final = 0x3F


@dataclass(frozen=True)
class EkeyPress:
    """One decoded press: identity, finger number and outcome.

    ``access`` is one of :data:`ACCESS_KEYS`, or ``None`` while nothing is
    presented.
    """

    user: int
    finger: int
    access: str | None


def decode_press(user_raw: int, finger_raw: int) -> EkeyPress:
    """Split the raw identity and finger byte of a press."""
    if finger_raw == _NOTHING_PRESENTED:
        return EkeyPress(user=user_raw, finger=0, access=None)
    if UNKNOWN_ID in (user_raw, finger_raw):
        return EkeyPress(user=user_raw, finger=finger_raw, access=ACCESS_UNKNOWN)
    if finger_raw & _USER_DISABLED_BIT:
        access = ACCESS_USER_DISABLED
    elif finger_raw & _FINGER_DISABLED_BIT:
        access = ACCESS_FINGER_DISABLED
    else:
        access = ACCESS_GRANTED
    return EkeyPress(
        user=user_raw, finger=finger_raw & _FINGER_NUMBER_MASK, access=access
    )


def decode_finger(number: int) -> str | None:
    """Return the stable key of finger ``number``, or ``None``.

    ``None`` covers everything that is not one of the ten fingers: nothing
    presented, an unknown finger, and any value outside the range.
    """
    if number in range(1, len(FINGER_KEYS) + 1):
        return FINGER_KEYS[number - 1]
    return None


def decode_user(user: int, ids: Sequence[HbtnCommand]) -> str | None:
    """Return the name of identity ``user``, or ``None`` before any press.

    ``ids`` is the module's enrolled list, counted from one; an identity outside
    it is :data:`USER_UNKNOWN`.
    """
    if user == _NOTHING_PRESENTED:
        return None
    if (user - 1) in range(len(ids)):
        return str(ids[user - 1].name)
    return USER_UNKNOWN
