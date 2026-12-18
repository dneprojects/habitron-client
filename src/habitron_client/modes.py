"""Decode the mode byte of a group and the climate mode of a module.

A group's mode byte folds three settings into one value: day or night in bits
0..1, the alarm in bit 2 and the group mode (present, absent, ...) in bits
4..7. A ``0`` byte means the hub has not reported the group yet. Consumers get
stable keys here and pass them back through :data:`GROUP_MODES` and
:data:`CLIMATE_MODES`; the wire values stay inside this package.
"""

from __future__ import annotations

from typing import Final

_DAYTIME_MASK: Final = 0x03
_ALARM_MASK: Final = 0x04
_GROUP_MODE_MASK: Final = 0xF0

_DAYTIMES: Final[dict[int, str]] = {1: "day", 2: "night"}

#: Group modes by key, as :meth:`HabitronClient.set_group_mode` takes them.
#: ``user1`` and ``user2`` are the router's two modes with their own names.
GROUP_MODES: Final[dict[str, int]] = {
    "absent": 16,
    "present": 32,
    "sleeping": 48,
    "config": 64,
    "user1": 80,
    "user2": 96,
    "vacation": 112,
}
_GROUP_MODE_KEYS: Final = {value: key for key, value in GROUP_MODES.items()}

#: Climate modes by key, as :meth:`HabitronClient.set_climate_mode` takes them.
CLIMATE_MODES: Final[dict[str, int]] = {
    "heat": 1,
    "cool": 2,
    "heat_cool": 3,
    "off": 4,
}
_CLIMATE_MODE_KEYS: Final = {value: key for key, value in CLIMATE_MODES.items()}

#: Climate controller choice for :meth:`HabitronClient.set_climate_mode`.
CLIMATE_SINGLE: Final = 1
CLIMATE_DUAL: Final = 2


def decode_daytime(mode: int) -> str | None:
    """Return ``"day"`` or ``"night"``, or ``None`` before the first report."""
    return _DAYTIMES.get(mode & _DAYTIME_MASK)


def decode_alarm(mode: int) -> bool | None:
    """Return whether the alarm is on, or ``None`` before the first report."""
    if mode == 0:
        return None
    return bool(mode & _ALARM_MASK)


def decode_group_mode(mode: int) -> str | None:
    """Return the key of the group mode, or ``None`` if it is none of them."""
    return _GROUP_MODE_KEYS.get(mode & _GROUP_MODE_MASK)


def decode_climate_mode(settings: int) -> str | None:
    """Return the key of a module's climate mode, or ``None`` if unknown."""
    return _CLIMATE_MODE_KEYS.get(settings)
