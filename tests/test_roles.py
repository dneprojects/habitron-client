"""Tests for the role and layout queries that keep bus codes in the library."""

from __future__ import annotations

import pytest

from habitron_client import (
    CLIMATE_DUAL,
    CLIMATE_MODES,
    CLIMATE_SINGLE,
    GROUP_MODES,
    ColorLed,
    Cover,
    Dimmer,
    Health,
    Input,
    Led,
    Logic,
    Module,
    Output,
    Sensor,
    decode_alarm,
    decode_climate_mode,
    decode_daytime,
    decode_group_mode,
)
from habitron_client._parse import build_module

XL2 = b"\x01\x02"
TOUCH = b"\x01\x04"
COMPACT = b"\x32\x01"
SENSOR = b"\x32\x28"
COM_E = b"\x1e\x01"
COM_G = b"\x1e\x03"
OUT_R = b"\x0a\x01"


def _module(typ: bytes) -> Module:
    return build_module(uid="u", addr=5, typ=typ, name="M", group=0)


@pytest.mark.parametrize(
    ("typ", "flags"),
    [
        pytest.param(XL2, (True, False, False, False, True, False, 2), id="xl2"),
        pytest.param(TOUCH, (True, True, False, False, True, True, 2), id="touch"),
        pytest.param(COMPACT, (True, False, False, False, True, True, 1), id="compact"),
        pytest.param(
            SENSOR, (False, False, False, False, False, False, 1), id="sensor"
        ),
        pytest.param(COM_E, (False, False, True, False, False, False, 0), id="com e"),
        pytest.param(COM_G, (False, False, False, True, False, False, 0), id="com g"),
        pytest.param(OUT_R, (False, False, False, False, False, False, 0), id="out r"),
    ],
)
def test_module_kind(typ: bytes, flags: tuple[bool | int, ...]) -> None:
    """Consumers ask the module what it is instead of comparing type codes."""
    module = _module(typ)
    assert (
        module.is_controller,
        module.is_touch,
        module.is_ekey,
        module.is_gsm,
        module.has_display,
        module.has_color_leds,
        module.climate_units,
    ) == flags


def test_module_without_type_code() -> None:
    """A module the router reported without a type code is nothing special."""
    module = Module(uid="u", addr=5, typ=b"", name="M")
    assert (module.is_controller, module.climate_units) == (False, 0)


@pytest.mark.parametrize(
    ("typ", "dimmer"), [pytest.param(TOUCH, 1, id="controller"), (b"\x0a\x14", 1)]
)
def test_dimmer_of_an_output(typ: bytes, dimmer: int) -> None:
    """A Smart Controller's dimmers sit on outputs 11 and 12."""
    module = _module(typ)
    module.dimmers = [Dimmer(name=f"D{n}", nmbr=n) for n in range(4)]
    number = 11 if module.is_controller else 1
    assert module.dimmer_of(Output(name="o", nmbr=number)) is module.dimmers[dimmer]


@pytest.mark.parametrize(
    ("typ", "cover_type", "outputs", "number"),
    [
        pytest.param(OUT_R, 1, (2, 3), 2, id="plain"),
        pytest.param(OUT_R, -1, (3, 2), 2, id="reversed"),
        pytest.param(TOUCH, 1, (2, 3), 5, id="controller second"),
    ],
)
def test_cover_wiring(
    typ: bytes, cover_type: int, outputs: tuple[int, int], number: int
) -> None:
    """Up/down outputs follow the wiring direction, numbers the module layout."""
    module = _module(typ)
    cover = Cover(name="c", nmbr=1, type=cover_type)
    assert (module.cover_outputs(cover), module.shutter_number(cover)) == (
        outputs,
        number,
    )


def test_controller_shutter_numbers() -> None:
    """On a controller covers 3..5 are 1..3 and covers 1..2 are 4..5."""
    module = _module(TOUCH)
    numbers = [module.shutter_number(Cover(name="c", nmbr=n)) for n in range(5)]
    assert numbers == [4, 5, 1, 2, 3]


def test_climate_readings_by_unit() -> None:
    """A controller has one reading per unit; a single-unit module shares one."""
    touch = _module(TOUCH)
    sensor = _module(SENSOR)
    assert touch.climate_sensor(1) is touch.sensors[2]
    assert touch.climate_setvalue(1) is touch.setvalues[1]
    assert sensor.climate_sensor(0) is sensor.sensors[0]
    assert sensor.climate_setvalue(0) is sensor.setvalues[0]


@pytest.mark.parametrize(
    ("ctl12", "settings", "dual", "mode"),
    [
        pytest.param(CLIMATE_SINGLE, 1, False, "heat", id="single heat"),
        pytest.param(CLIMATE_DUAL, 4, True, "off", id="dual off"),
        pytest.param(CLIMATE_SINGLE, 0, False, None, id="no report"),
    ],
)
def test_climate_state(ctl12: int, settings: int, dual: bool, mode: str | None) -> None:
    """The module reports its climate mode as a key."""
    module = _module(TOUCH)
    module.climate_ctl12 = ctl12
    module.climate_settings = settings
    assert (module.climate_dual, module.climate_mode) == (dual, mode)


def test_climate_modes_round_trip() -> None:
    """Every key decodes back from the value it is sent as."""
    assert all(decode_climate_mode(v) == k for k, v in CLIMATE_MODES.items())


def test_switchable_leds() -> None:
    """Only plain LEDs switch; the Touch's LED 0 is its ambient light."""
    touch = _module(TOUCH)
    touch.leds = [Led(name="l", nmbr=n) for n in range(3)]
    touch.leds[2].type = 1
    out = _module(OUT_R)
    out.leds = [Led(name="l", nmbr=0)]
    assert [led.nmbr for led in touch.switchable_leds] == [1]
    assert out.switchable_leds == out.leds


@pytest.mark.parametrize(
    ("member", "role", "expected"),
    [
        pytest.param(Input(name="i", nmbr=0, type=1), "is_pulse", True, id="pulse"),
        pytest.param(Input(name="i", nmbr=0, type=-2), "is_switch", True, id="switch"),
        pytest.param(Input(name="i", nmbr=0, type=3), "is_analog", True, id="analog"),
        pytest.param(Input(name="i", nmbr=0, type=-3), "is_analog", False, id="off"),
        pytest.param(Output(name="o", nmbr=0, type=1), "is_switch", True, id="relay"),
        pytest.param(Output(name="o", nmbr=0, type=2), "is_dimmable", True, id="dim"),
        pytest.param(Dimmer(name="a", nmbr=0, type=8), "is_analog_output", True),
        pytest.param(Cover(name="c", nmbr=0, type=-2), "has_tilt", True, id="tilt"),
        pytest.param(Cover(name="c", nmbr=0, type=1), "is_configured", True),
        pytest.param(Cover(name="c", nmbr=-1, type=1), "is_configured", False),
        pytest.param(Cover(name="c", nmbr=0, type=0), "is_configured", False),
        pytest.param(Logic(name="l", nmbr=0, type=5), "is_counter", True),
        pytest.param(Logic(name="l", nmbr=0, type=-5), "is_active", False),
        pytest.param(Sensor(name="Rain", nmbr=4, value=0x4A), "is_true", True),
        pytest.param(Sensor(name="Rain", nmbr=4, value=0x4E), "is_true", False),
        pytest.param(Led(name="l", nmbr=0), "is_white", True, id="white"),
        pytest.param(Health(name="h", nmbr=0, value=0x03), "is_unreachable", True),
        pytest.param(Health(name="h", nmbr=0, value=0x02), "is_unreachable", False),
        pytest.param(Output(name="o", nmbr=0, type=-1), "is_disabled", True),
    ],
)
def test_member_roles(member: object, role: str, expected: bool) -> None:
    """Each role is answered from the bus code without exposing it."""
    assert getattr(member, role) is expected


@pytest.mark.parametrize(
    ("nmbr", "ambient", "corner"),
    [(0, True, None), (1, False, 1), (4, False, 4), (5, False, None)],
)
def test_color_led_position(nmbr: int, ambient: bool, corner: int | None) -> None:
    """LED 0 is the ambient light, 1..4 are the corners."""
    led = ColorLed(name="c", nmbr=nmbr)
    assert (led.is_ambient, led.corner) == (ambient, corner)


@pytest.mark.parametrize(
    ("mode", "daytime", "alarm", "group"),
    [
        pytest.param(0, None, None, None, id="not reported"),
        pytest.param(0x21, "day", False, "present", id="present by day"),
        pytest.param(0x16, "night", True, "absent", id="absent at night, alarm"),
        pytest.param(0x51, "day", False, "user1", id="user mode"),
    ],
)
def test_group_mode_byte(
    mode: int, daytime: str | None, alarm: bool | None, group: str | None
) -> None:
    """One byte carries day/night, the alarm and the group mode."""
    assert (decode_daytime(mode), decode_alarm(mode), decode_group_mode(mode)) == (
        daytime,
        alarm,
        group,
    )


def test_group_modes_round_trip() -> None:
    """Every group mode key decodes back from the value it is sent as."""
    assert all(decode_group_mode(v) == k for k, v in GROUP_MODES.items())
