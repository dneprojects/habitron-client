"""Tests for resolving the raw readings of an ekey fingerprint reader."""

from __future__ import annotations

import pytest

from habitron_client import (
    ACCESS_FINGER_DISABLED,
    ACCESS_GRANTED,
    ACCESS_KEYS,
    ACCESS_UNKNOWN,
    ACCESS_USER_DISABLED,
    FINGER_KEYS,
    USER_UNKNOWN,
    EkeyPress,
    HbtnCommand,
    decode_finger,
    decode_press,
    decode_user,
)


def _enrolled() -> list[HbtnCommand]:
    return [HbtnCommand(name="Anna", nmbr=1), HbtnCommand(name="Bert", nmbr=2)]


@pytest.mark.parametrize(
    ("user_raw", "finger_raw", "expected"),
    [
        pytest.param(0, 0, EkeyPress(0, 0, None), id="nothing presented"),
        pytest.param(3, 0, EkeyPress(3, 0, None), id="reset after a press"),
        pytest.param(1, 7, EkeyPress(1, 7, ACCESS_GRANTED), id="granted"),
        pytest.param(1, 0x87, EkeyPress(1, 7, ACCESS_USER_DISABLED), id="user off"),
        pytest.param(1, 0x42, EkeyPress(1, 2, ACCESS_FINGER_DISABLED), id="finger off"),
        pytest.param(1, 0xC2, EkeyPress(1, 2, ACCESS_USER_DISABLED), id="both off"),
        pytest.param(255, 255, EkeyPress(255, 255, ACCESS_UNKNOWN), id="unknown"),
        pytest.param(255, 4, EkeyPress(255, 4, ACCESS_UNKNOWN), id="unknown user"),
    ],
)
def test_decode_press(user_raw: int, finger_raw: int, expected: EkeyPress) -> None:
    """Bit 7 disables the identity, bit 6 the finger; the rest is the number."""
    assert decode_press(user_raw, finger_raw) == expected


def test_access_keys_cover_every_outcome() -> None:
    """Consumers build their option list from the keys."""
    assert ACCESS_KEYS == (
        ACCESS_GRANTED,
        ACCESS_USER_DISABLED,
        ACCESS_FINGER_DISABLED,
        ACCESS_UNKNOWN,
    )


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        pytest.param(1, "left_pinky", id="first"),
        pytest.param(10, "right_pinky", id="last"),
        pytest.param(0, None, id="nothing presented"),
        pytest.param(255, None, id="unknown finger"),
        pytest.param(11, None, id="out of range"),
    ],
)
def test_decode_finger(number: int, expected: str | None) -> None:
    """Only the ten fingers resolve; everything else is nothing to show."""
    assert decode_finger(number) == expected


def test_finger_keys_are_ordered_by_the_number() -> None:
    """The reader counts from one, so key n-1 belongs to finger n."""
    assert len(FINGER_KEYS) == 10
    assert all(decode_finger(raw + 1) == key for raw, key in enumerate(FINGER_KEYS))


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        pytest.param(0, None, id="nothing presented"),
        pytest.param(1, "Anna", id="first enrolled"),
        pytest.param(2, "Bert", id="second enrolled"),
        pytest.param(3, USER_UNKNOWN, id="not enrolled"),
        pytest.param(255, USER_UNKNOWN, id="unknown finger"),
    ],
)
def test_decode_user(user: int, expected: str | None) -> None:
    """The enrolled list is counted from one."""
    assert decode_user(user, _enrolled()) == expected


def test_decode_user_without_anyone_enrolled() -> None:
    """A module with an empty list can only report the sentinels."""
    assert decode_user(0, []) is None
    assert decode_user(1, []) == USER_UNKNOWN
