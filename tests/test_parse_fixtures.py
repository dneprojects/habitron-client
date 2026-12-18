"""Byte-vector fidelity tests for the parsing layer.

These resurrect the real status / definition byte vectors that used to live in
the integration's ``test_module.py`` / ``test_router.py`` and run them through
the *library* parser (:mod:`habitron_client._parse` /
:mod:`habitron_client._parse_router`). They assert the parser turns the exact
same bytes into the exact same model values as the pre-library code did, so the
move into the library is byte-for-byte faithful without needing hardware.
"""

import pytest

from habitron_client._indices import (
    FALSE_VAL,
    MODULE_CODES,
    TRUE_VAL,
    MSetIdx,
    MStatIdx,
    RoutIdx,
)
from habitron_client._models import (
    hub_mac_addresses,
    parse_host_diagnostics,
    validate_smhub_update,
)
from habitron_client._parse import (
    apply_status,
    build_module,
    parse_definitions,
    parse_settings,
)
from habitron_client._parse_router import (
    apply_router_status,
    build_router,
    distribute_status,
    parse_global_descriptions,
    parse_module_inventory,
    parse_router_definitions,
)
from habitron_client.exceptions import HabitronProtocolError
from habitron_client.model import Cover, Flag, Module, Sensor


def _zero_status() -> bytearray:
    """An all-zero compact-status block of the canonical length."""
    return bytearray(MStatIdx.END)


def _module(typ: bytes, name: str = "M") -> Module:
    """Build an empty module of ``typ`` via the library factory."""
    return build_module(uid="b1", addr=5, typ=typ, name=name, group=0)


# --------------------------------------------------------------------------- #
# Diagnostics naming — status / power-temperature members                      #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "typ",
    [
        b"\x01\x03",  # controller
        b"\x32\x01",  # mini
        b"\x0a\x1e",  # io2
        b"\x0a\x14",  # dimm
        b"\x0a\x01",  # out
        b"\x0b\x01",  # in
    ],
)
def test_status_member_named_and_receives_module_status(typ: bytes) -> None:
    """``diags[0]`` is the "Status" member and receives ``MODULE_STAT``.

    Every ``_status_*`` writes ``MODULE_STAT`` to ``diags[0]``, so its name must
    be "Status" for every kind -- controllers/minis/io2 used to override the
    base list without it, leaving the integration unable to bind a status
    sensor.
    """
    module = _module(typ)
    assert module.diags[0].name == "Status"

    status = _zero_status()
    status[MStatIdx.MODULE_STAT] = 7
    apply_status(module, bytes(status))
    assert module.diags[0].value == 7


@pytest.mark.parametrize("typ", [b"\x01\x03", b"\x0a\x14"])  # controller, dimm
def test_power_temperature_member_is_diags_one(typ: bytes) -> None:
    """Modules with a power temperature carry "PowerTemp" at ``diags[1]``.

    ``_status_*`` writes ``TEMP_PWR`` to ``diags[1]`` for these kinds, so the
    name has to sit there, not on the status slot.
    """
    module = _module(typ)
    assert module.diags[1].name == "PowerTemp"


# --------------------------------------------------------------------------- #
# Status parsing — covers (position + tilt)                                    #
# --------------------------------------------------------------------------- #


def test_controller_status_writes_cover_position_and_tilt() -> None:
    """SC cover at nmbr=0 pulls position/tilt from the +5 remapped slot."""
    sc = _module(b"\x01\x03", "SC IO II")
    sc.covers[0] = Cover(name="Sh 0", nmbr=0, type=1)
    status = _zero_status()
    status[MStatIdx.ROLL_POS + 3] = 50  # cm_idx 0 - 2 + 5 = 3
    status[MStatIdx.BLAD_POS + 3] = 25
    apply_status(sc, bytes(status))
    assert sc.covers[0].position == 50
    assert sc.covers[0].tilt == 25


def test_out_status_writes_cover_position_and_tilt() -> None:
    """Smart Out cover at nmbr=0 reads ROLL_POS/BLAD_POS directly."""
    out = _module(b"\x0a\x01", "Out R")
    out.covers[0] = Cover(name="Sh 0", nmbr=0, type=1)
    status = _zero_status()
    status[MStatIdx.ROLL_POS + 0] = 80
    status[MStatIdx.BLAD_POS + 0] = 20
    apply_status(out, bytes(status))
    assert out.covers[0].position == 80
    assert out.covers[0].tilt == 20


def test_io2_status_writes_cover_position_and_tilt() -> None:
    """Smart IO Mini cover reads the ROLL_POS-1/BLAD_POS-1 slot."""
    io = _module(b"\x0a\x1e", "IO Mini")
    io.covers[0] = Cover(name="Sh 0", nmbr=0, type=1)
    status = _zero_status()
    status[MStatIdx.ROLL_POS - 1] = 60
    status[MStatIdx.BLAD_POS - 1] = 10
    apply_status(io, bytes(status))
    assert io.covers[0].position == 60
    assert io.covers[0].tilt == 10


# --------------------------------------------------------------------------- #
# Status parsing — flags                                                       #
# --------------------------------------------------------------------------- #


def test_controller_status_sets_flag_value_from_bit() -> None:
    """A flag whose bit (nmbr-1) is set in FLAG_LOC ends up value 1."""
    sc = _module(b"\x01\x03", "SC IO II")
    sc.flags = [Flag(name="flg", nmbr=1, idx=0, type=1, value=0)]
    status = _zero_status()
    status[MStatIdx.FLAG_LOC] = 0x01  # bit 0
    apply_status(sc, bytes(status))
    assert sc.flags[0].value == 1


def test_mini_status_sets_flag_value_from_bit() -> None:
    """SC Mini also decodes the FLAG_LOC bit into the flag value."""
    mini = _module(b"\x32\x01", "Mini")
    mini.flags = [Flag(name="flg", nmbr=1, idx=0, type=1, value=0)]
    status = _zero_status()
    status[MStatIdx.FLAG_LOC] = 0x01
    apply_status(mini, bytes(status))
    assert mini.flags[0].value == 1


@pytest.mark.parametrize("typ", [b"\x01\x03", b"\x32\x01", b"\x0a\x1e", b"\x0b\x01"])
@pytest.mark.parametrize("sign", [1, -1])
def test_status_keeps_pulse_input_codes_and_sets_switch_levels(
    typ: bytes, sign: int
) -> None:
    """The poll sets a switch input's level but never a pulse input's press code."""
    module = _module(typ)
    pulse, switch = module.inputs[0], module.inputs[1]
    pulse.type, switch.type = sign * 1, sign * 2
    notified: list[str] = []
    pulse.add_listener(lambda: notified.append("pulse"))
    switch.add_listener(lambda: notified.append("switch"))
    status = _zero_status()
    status[MStatIdx.INP_1_8] = 0x03

    apply_status(module, bytes(status))

    assert pulse.value == 0
    assert switch.value == 1
    assert notified == ["switch"]


# --------------------------------------------------------------------------- #
# Status parsing — colour LEDs (unified: Touch + Mini both read RGB_MASK)      #
# --------------------------------------------------------------------------- #


def test_mini_status_color_leds_from_rgb_mask() -> None:
    """Mini colour LEDs read on/off + colour from RGB_MASK, not the output bits."""
    mini = _module(b"\x32\x01", "Mini")
    status = _zero_status()
    status[MStatIdx.RGB_MASK] = 0x02  # bit 1 -> color_leds[1] on
    base = MStatIdx.RGB_MASK + 3 * 1
    status[base + 1], status[base + 2], status[base + 3] = 10, 20, 30
    apply_status(mini, bytes(status))
    assert mini.color_leds[1].is_on is True
    assert mini.color_leds[1].rgb == [10, 20, 30, 0]
    assert mini.color_leds[0].is_on is False


def test_touch_status_color_leds_from_rgb_mask() -> None:
    """Smart Touch colour LEDs use the very same RGB_MASK path (no module case)."""
    sc = _module(b"\x01\x04", "Touch")
    status = _zero_status()
    status[MStatIdx.RGB_MASK] = 0x01  # bit 0 -> color_leds[0] on
    base = MStatIdx.RGB_MASK
    status[base + 1], status[base + 2], status[base + 3] = 1, 2, 3
    apply_status(sc, bytes(status))
    assert sc.color_leds[0].is_on is True
    assert sc.color_leds[0].rgb == [1, 2, 3, 0]


# --------------------------------------------------------------------------- #
# Status parsing — analogue inputs                                             #
# --------------------------------------------------------------------------- #


def test_input_status_walks_six_analog_inputs() -> None:
    """A Smart In 24-1 maps AD_1/AD_2/GEN_1..4 to its six analog inputs."""
    inp = _module(b"\x0b\x1f", "In 16/24V")
    assert len(inp.analogins) == 6
    status = _zero_status()
    status[MStatIdx.AD_1] = 11
    status[MStatIdx.AD_2] = 22
    status[MStatIdx.GEN_1] = 33
    status[MStatIdx.GEN_2] = 44
    status[MStatIdx.GEN_3] = 55
    status[MStatIdx.GEN_4] = 66
    apply_status(inp, bytes(status))
    assert inp.analogins[0].value == 11
    assert inp.analogins[5].value == 66


# --------------------------------------------------------------------------- #
# Status parsing — negative temperatures (sign-magnitude decode)              #
# --------------------------------------------------------------------------- #


def test_nature_status_decodes_negative_temperature() -> None:
    """0x8064 → bit15 set → -100 / 10 = -10.0 C."""
    nat = _module(b"\x14\x01", "Nature")
    status = _zero_status()
    status[MStatIdx.TEMP_ROOM] = 0x64
    status[MStatIdx.TEMP_ROOM + 1] = 0x80
    apply_status(nat, bytes(status))
    assert nat.sensors[0].value == -10.0


def test_nature_wind_settles_at_zero_when_calm() -> None:
    """The smoothed wind reaches 0.0 and stops changing instead of decaying forever."""
    nat = _module(b"\x14\x01", "Nature")
    status = _zero_status()
    status[MStatIdx.WIND] = 20
    apply_status(nat, bytes(status))
    assert nat.sensors[3].value == 4.0

    calls: list[None] = []
    nat.sensors[3].add_listener(lambda: calls.append(None))
    status[MStatIdx.WIND] = 0
    for _ in range(100):
        apply_status(nat, bytes(status))
    assert nat.sensors[3].value == 0.0
    changes = len(calls)
    for _ in range(100):
        apply_status(nat, bytes(status))
    assert len(calls) == changes


def test_nature_wind_reaches_a_steady_reading() -> None:
    """Steady wind is published as the reading itself, not stuck below it."""
    nat = _module(b"\x14\x01", "Nature")
    status = _zero_status()
    status[MStatIdx.WIND] = 1
    for _ in range(100):
        apply_status(nat, bytes(status))
    assert nat.sensors[3].value == 1.0


def test_sensor_status_decodes_negative_temperature() -> None:
    """0x80C8 → bit15 set → -200 / 10 = -20.0 C."""
    s = _module(b"\x32\x28", "Sensor")
    status = _zero_status()
    status[MStatIdx.TEMP_ROOM] = 0xC8
    status[MStatIdx.TEMP_ROOM + 1] = 0x80
    apply_status(s, bytes(status))
    assert s.sensors[0].value == -20.0


# --------------------------------------------------------------------------- #
# Status parsing — ekey disabled-user encoding                                 #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("finger_raw", "finger", "access"),
    [
        pytest.param(0x04, 4, "granted", id="granted"),
        pytest.param(0x84, 4, "user_disabled", id="user disabled"),
        pytest.param(0x42, 2, "finger_disabled", id="finger not released"),
    ],
)
def test_ekey_status_splits_the_disabled_bits(
    finger_raw: int, finger: int, access: str
) -> None:
    """The poll fills the same members as the push event, without a press."""
    ek = _module(b"\x1e\x01", "ekey")
    pressed: list[bool] = []
    ek.fingers[0].add_listener(lambda: pressed.append(True))
    status = _zero_status()
    status[MStatIdx.KEY_ID] = 5
    status[MStatIdx.KEY_ID + 1] = finger_raw
    apply_status(ek, bytes(status))
    assert (ek.sensors[0].value, ek.sensors[1].value) == (5, finger)
    assert (ek.fingers[0].user, ek.fingers[0].access) == (5, access)
    assert pressed == []


def test_ekey_status_reports_a_changed_outcome_of_the_same_press() -> None:
    """Identity and finger unchanged, outcome changed: the identity sensor fires."""
    ek = _module(b"\x1e\x01", "ekey")
    status = _zero_status()
    status[MStatIdx.KEY_ID] = 5
    status[MStatIdx.KEY_ID + 1] = 0x02
    apply_status(ek, bytes(status))
    fired: list[bool] = []
    ek.sensors[0].add_listener(lambda: fired.append(True))
    status[MStatIdx.KEY_ID + 1] = 0x42
    apply_status(ek, bytes(status))
    assert fired == [True]
    assert ek.fingers[0].access == "finger_disabled"


# --------------------------------------------------------------------------- #
# Status parsing — counter discovery                                           #
# --------------------------------------------------------------------------- #


def test_status_discovers_counters_from_type_marker() -> None:
    """COUNTER slots carrying a type-5 marker seed logic counters."""
    mod = _module(b"\x0b\x1e", "In")
    status = _zero_status()
    status[MStatIdx.COUNTER + 0] = 5
    status[MStatIdx.COUNTER + 3] = 5
    apply_status(mod, bytes(status))
    assert sum(lgc.type == 5 for lgc in mod.logic) == 2


def test_status_seeds_notavailable_counter_when_none_present() -> None:
    """With no counter marker the parser seeds a single NotAvailable stub."""
    mod = _module(b"\x0b\x1e", "In")
    apply_status(mod, bytes(_zero_status()))
    assert any(lgc.name == "NotAvailable" for lgc in mod.logic)


# --------------------------------------------------------------------------- #
# Settings parsing — versions / climate / shutter detection                    #
# --------------------------------------------------------------------------- #


def test_settings_parses_versions_and_climate_fields() -> None:
    """A space-padded settings block yields hw/sw version + climate fields."""
    sc = _module(b"\x01\x03", "SC IO II")
    resp = bytearray(b" " * 256)
    hw = b"HW-1.2.3"
    sw = b"SW-2.3.4"
    resp[MSetIdx.HW_VERS : MSetIdx.HW_VERS + len(hw)] = hw
    resp[MSetIdx.SW_VERS : MSetIdx.SW_VERS + len(sw)] = sw
    resp[MSetIdx.CLIM_MODE] = 1
    resp[MSetIdx.CLIM_CTL12] = 2
    assert parse_settings(sc, bytes(resp)) is True
    assert sc.hw_version == "HW-1.2.3"
    assert sc.sw_version == "SW-2.3.4"
    assert sc.climate_settings == 1
    assert sc.climate_ctl12 == 2


def test_settings_marks_shutter_outputs_when_flag_set() -> None:
    """A SHUTTER_STAT bit promotes the matching cover and disables its outputs."""
    sc = _module(b"\x01\x03", "SC IO II")
    resp = bytearray(b"\x00" * 256)
    resp[MSetIdx.SHUTTER_STAT] = 0x01  # cm_idx 0 → c_idx 2 in the SC remap
    assert parse_settings(sc, bytes(resp)) is True
    assert sc.covers[2].nmbr == 2
    assert sc.outputs[4].type == -10
    assert sc.outputs[5].type == -10


# --------------------------------------------------------------------------- #
# Definitions / label parsing                                                  #
# --------------------------------------------------------------------------- #


def _name_line(
    sub_code: int, area: int, arg_code: int, text: bytes, lang: int = 1
) -> bytes:
    """Build one Beschriftung (event 235) label line."""
    payload = text + b"\x00"
    line_len = 8 + len(payload)
    return bytes([sub_code, area, 235, arg_code, lang, line_len - 5, 0, 0]) + payload


def test_gsm_area_label_is_not_a_message() -> None:
    """A GSM module's area label stays an area and does not become a message.

    The GSM branch takes every descriptor line it is offered, so a label that
    means something else -- the area every module carries -- would otherwise
    show up as a phantom entry in the module's message list.
    """
    gsm = Module(
        uid="MOD-GSM", addr=5, typ=b"\x1e\x03", name="GSM", mod_type="Smart Com G"
    )
    lines = [
        _name_line(255, 4, 136, b"Hallway"),  # module area, not a message
        _name_line(255, 0, 3, b"Alarm"),  # an actual message
    ]
    assert parse_definitions(gsm, _names_response(lines)) is True
    assert gsm.area == 4
    assert [(m.nmbr, m.name) for m in gsm.messages] == [(3, "Alarm")]


def test_labels_follow_the_type_code_not_the_name() -> None:
    """Label routing reads the type code, so a renamed type changes nothing."""
    gsm = Module(uid="MOD-GSM", addr=5, typ=b"\x1e\x03", name="GSM", mod_type="X")
    lines = [_name_line(254, 0, 2, b"+49 170 1234567")]
    assert parse_definitions(gsm, _names_response(lines)) is True
    assert [(n.nmbr, n.name) for n in gsm.gsm_numbers] == [(2, "+49 170 1234567")]
    assert gsm.messages == []


def test_module_types_carry_product_names() -> None:
    """Every known type code maps to its product name."""
    assert MODULE_CODES == {
        b"\x01\x01": "Smart Controller XL-1",
        b"\x01\x02": "Smart Controller XL-2",
        b"\x01\x03": "Smart Controller XL-2 (IO II)",
        b"\x01\x04": "Smart Controller Touch",
        b"\x0a\x01": "Smart Out R",
        b"\x0a\x02": "Smart Out T",
        b"\x0a\x14": "Smart Dim",
        b"\x0a\x15": "Smart Dim-1",
        b"\x0a\x16": "Smart Dim-2",
        b"\x0a\x1e": "Smart IO Mini",
        b"\x0a\x32": "Smart Out R-1",
        b"\x0a\x33": "Smart Out R-2",
        b"\x0b\x1e": "Smart In 24",
        b"\x0b\x1f": "Smart In 24-1",
        b"\x0b\x01": "Smart In 230",
        b"\x14\x01": "Smart Nature",
        b"\x1e\x01": "Smart Com E",
        b"\x1e\x03": "Smart Com G",
        b"\x1e\x04": "Smart Com M",
        b"\x32\x01": "Smart Controller Compact",
        b"\x32\x28": "Smart Sensor",
        b"\x50\x64": "Smart Detect 180",
        b"\x50\x65": "Smart Detect 360",
        b"\x50\x66": "Smart Detect 180-2",
    }


def _names_response(lines: list[bytes]) -> bytes:
    """Wrap label lines in the (non-SC) definitions header."""
    header = bytes([0, 0, 0, len(lines) & 0xFF, (len(lines) >> 8) & 0xFF, 0, 0])
    return header + b"".join(lines)


def test_definitions_route_labels_to_members() -> None:
    """A crafted definitions block lands each label in the right bucket."""
    sc = _module(b"\x01\x03", "SC IO II")
    lines = [
        _name_line(255, 3, 40, b"In 9"),  # input label → inputs[40-32]=inputs[8]
        _name_line(255, 0, 120, b"Flag 1"),  # flag → flags[].nmbr = 120-119 = 1
        _name_line(255, 5, 136, b"area"),  # module area = line[1] = 5
        _name_line(253, 0, 7, b"DirCmd"),  # direct command
        _name_line(254, 0, 3, b"Msg 1"),  # message
        _name_line(254, 0, 3, b"Msg 1 (en)", lang=2),  # same id, other language
        _name_line(252, 0, 1, b"Alice"),  # finger id
    ]
    assert parse_definitions(sc, _names_response(lines)) is True
    assert sc.inputs[8].name == "In 9"
    flag = next(f for f in sc.flags if f.name == "Flag 1")
    assert flag.nmbr == 1
    assert sc.area == 5
    assert any(c.name == "DirCmd" for c in sc.dir_commands)
    # One entry per message id: the non-german repeat of the same arg_code is
    # not a second message and must not show up as one.
    assert [(m.nmbr, m.name) for m in sc.messages] == [(3, "Msg 1")]
    assert any(i.name == "Alice" for i in sc.ids)
    # The SC analogue output (old outputs[15]) is promoted to a typed member,
    # and the vestigial binary slot is hidden (-10) so the switch platform's
    # abs(type)==1 filter does not expose it as an extra on/off entity.
    assert sc.analog_outputs[0].type == 8
    assert sc.outputs[15].type == -10


# --------------------------------------------------------------------------- #
# Router parsing — global descriptions                                         #
# --------------------------------------------------------------------------- #


def _desc_line(content_code: int, entry_no: int, entry_name: bytes) -> bytes:
    """Build a global description line (FF xx record)."""
    header = bytearray(9)
    header[1] = content_code & 0xFF
    header[2] = (content_code >> 8) & 0xFF
    header[3] = entry_no
    header[8] = len(entry_name)
    return bytes(header) + entry_name


def _wrap_descriptions(lines: list[bytes]) -> bytes:
    """Wrap description lines in the get_descriptions framing."""
    header = bytes([len(lines) & 0xFF, (len(lines) >> 8) & 0xFF, 0, 0])
    return header + b"".join(lines)


def test_router_descriptions_parses_flags_commands_and_areas() -> None:
    """Each FF-record branch lands flags / collective cmds / areas / autostop."""
    rt = build_router(b_uid="ROUTER-1")
    lines = [
        _desc_line(767, 1, b"flag-1"),  # FF 02 → global flag
        _desc_line(1023, 4, b"All off"),  # FF 03 → collective command
        _desc_line(2815, 2, b"Kitchen"),  # FF 0A → area
        _desc_line(3071, 7, b"unused"),  # FF 0B → cover autostop delay
    ]
    parse_global_descriptions(rt, _wrap_descriptions(lines))
    assert any(f.name == "flag-1" for f in rt.flags)
    assert any(c.name == "All off" for c in rt.coll_commands)
    kitchen = next(a for a in rt.areas if a.nmbr == 2)
    assert kitchen.name == "Kitchen"
    assert rt.cover_autostop_del == 7


@pytest.mark.parametrize(
    ("entry_no", "expected"),
    [
        (255, None),  # the counter's "switched off" marker
        (0, 0),  # a valid delay: stop immediately
        (7, 7),
    ],
)
def test_router_descriptions_cover_autostop_off_marker(
    entry_no: int, expected: int | None
) -> None:
    """255 disables the automatic switch-off; every other byte is a delay."""
    rt = build_router(b_uid="ROUTER-1")
    parse_global_descriptions(
        rt, _wrap_descriptions([_desc_line(3071, entry_no, b"unused")])
    )
    assert rt.cover_autostop_del == expected


# --------------------------------------------------------------------------- #
# Router parsing — SMR definitions block                                       #
# --------------------------------------------------------------------------- #


def test_router_definitions_parse_smr_layout() -> None:
    """A SMR with channel/group/name layout fills the router fields."""
    rt = build_router(b_uid="ROUTER-1")
    smr = bytearray(b"\x00" * 256)
    # Channel 0: count=2, addrs [5, 6] → max_mod_no = 6
    smr[1] = 2
    smr[2] = 5
    smr[3] = 6
    # grp_cnt + groups
    smr[8] = 2
    smr[9] = 3
    smr[10] = 4
    smr[11] = 1
    smr[12] = 2
    smr[13] = 1
    # Router name @ ptr 14
    smr[14] = 4
    smr[15:19] = b"R-Hb"
    smr[19] = 3
    smr[20:23] = b"Bob"
    smr[23] = 3
    smr[24:27] = b"Sue"
    smr[27] = 5
    smr[28:33] = b"S/N-1"
    smr[-22:] = b"v1.0                  "
    parse_router_definitions(rt, bytes(smr))
    assert len(rt.module_grp) == 6
    assert rt.max_group == 4
    assert rt.name == "R-Hb"
    assert rt.user1_name == "Bob"
    assert rt.user2_name == "Sue"
    assert rt.serial == "S/N-1"
    assert rt.version == "v1.0"


# --------------------------------------------------------------------------- #
# Router parsing — status block                                                #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("err_system", "sys_ok"),
    [
        pytest.param(FALSE_VAL, True, id="explicit-ok"),
        pytest.param(TRUE_VAL, False, id="explicit-fault"),
        pytest.param(0x00, True, id="unset"),
        pytest.param(0x01, True, id="other-value"),
    ],
)
def test_router_system_fault_only_on_an_explicit_flag(
    err_system: int, sys_ok: bool
) -> None:
    """Only TRUE_VAL marks a system fault."""
    rt = build_router(b_uid="ROUTER-1")
    status = bytearray(b"\x00" * 60)
    status[RoutIdx.ERR_SYSTEM] = err_system
    apply_router_status(rt, bytes(status))
    assert rt.sys_ok is sys_ok
    assert rt.states[0].value == int(sys_ok)


def test_router_status_writes_flag_and_state_values() -> None:
    """FLAG_GLOB drives flag values; system/mirror bytes drive the states."""
    rt = build_router(b_uid="ROUTER-1")
    rt.flags = [Flag(name="flg", nmbr=1, idx=0, type=1, value=0)]
    status = bytearray(b"\x00" * 60)
    status[RoutIdx.FLAG_GLOB] = 0x01
    status[RoutIdx.ERR_SYSTEM] = FALSE_VAL
    status[RoutIdx.MIRROR_STARTED] = TRUE_VAL
    apply_router_status(rt, bytes(status))
    assert rt.flags[0].value == 1
    assert rt.sys_ok is True
    assert rt.mirror_started is True
    assert rt.states[0].value == 1
    assert rt.states[1].value == 1


# --------------------------------------------------------------------------- #
# Router parsing — module inventory + status distribution (end to end)         #
# --------------------------------------------------------------------------- #


def test_module_inventory_builds_known_modules_only() -> None:
    """The inventory factory builds known module types and skips the rest."""
    # raddr=5, type Smart Out R, name "Out"
    resp = bytes([5]) + b"\x0a\x01" + bytes([3]) + b"Out"
    mods, seen = parse_module_inventory(resp, b_uid="b1", module_grp=[0, 0, 0, 0, 7])
    assert len(mods) == 1
    # Every address the answer named, including the types this library does not
    # model -- that set is what tells an incomplete answer from a skipped type.
    assert 5 in seen
    assert mods[0].addr == 5
    assert mods[0].group == 7
    assert mods[0].mod_type == "Smart Out R"


def test_distribute_status_applies_block_to_addressed_module() -> None:
    """distribute_status routes each status block to its module by address."""
    rt = build_router(b_uid="ROUTER-1")
    out = build_module(uid="b1", addr=5, typ=b"\x0a\x01", name="Out", group=0)
    rt.modules = [out]
    block = _zero_status()
    block[MStatIdx.BYTE_COUNT] = MStatIdx.END  # full-length block, pass-through
    block[MStatIdx.ADDR] = 5  # the module's bus address
    block[MStatIdx.OUT_1_8] = 0x01  # output 0 on
    distribute_status(rt, bytes(block))
    assert out.outputs[0].is_on is True


# --------------------------------------------------------------------------- #
# Host diagnostics                                                             #
# --------------------------------------------------------------------------- #


def _hub_update(**overrides: object) -> dict[str, object]:
    """A hub update payload in the wire format the SmartHub sends."""
    payload: dict[str, object] = {
        "hardware": {
            "cpu": {
                "frequency current": "1500MHz",
                "load": "12%",
                "temperature": "55.5°C",
            },
            "memory": {"percent": "60%"},
            "disk": {"percent": "30%"},
        },
        "software": {"loglevel": {"console": "2", "file": 3}},
    }
    payload.update(overrides)
    return payload


def test_host_diagnostics_strips_the_units() -> None:
    """The readings arrive with their unit attached; consumers get numbers."""
    diagnostics = parse_host_diagnostics(
        validate_smhub_update(_hub_update())  # type: ignore[arg-type]
    )
    assert diagnostics.cpu_frequency == 1500.0
    assert diagnostics.cpu_load == 12.0
    assert diagnostics.cpu_temperature == 55.5
    assert diagnostics.memory_usage == 60.0
    assert diagnostics.disk_usage == 30.0
    # Log levels come as a string from one firmware and as an int from another.
    assert diagnostics.log_level_console == 2
    assert diagnostics.log_level_file == 3


def test_host_diagnostics_rejects_a_non_numeric_reading() -> None:
    """An unusable value is a protocol error, not a silent zero."""
    payload = _hub_update()
    payload["hardware"]["cpu"]["load"] = "n/a"  # type: ignore[index]
    with pytest.raises(HabitronProtocolError):
        parse_host_diagnostics(validate_smhub_update(payload))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("type_code", "expected"), [(10, True), (-10, True), (2, False)]
)
def test_bus_member_diagnostic_flag(type_code: int, expected: bool) -> None:
    """A member reports its own role instead of exposing the wire code."""
    assert Sensor(name="x", nmbr=0, type=type_code).is_diagnostic is expected


@pytest.mark.parametrize(
    ("network", "expected"),
    [
        # Active interface duplicates one of the two: reported once.
        (
            {"lan mac": "AA:BB", "wlan mac": "CC:DD", "mac": "CC:DD"},
            ["AA:BB", "CC:DD"],
        ),
        # Only the contractual field.
        ({"lan mac": "AA:BB"}, ["AA:BB"]),
        # Blanks are not addresses.
        ({"lan mac": "AA:BB", "wlan mac": "", "mac": None}, ["AA:BB"]),
        # The identity always comes first.
        ({"mac": "CC:DD", "lan mac": "AA:BB"}, ["AA:BB", "CC:DD"]),
    ],
)
def test_hub_mac_addresses(network: dict, expected: list[str]) -> None:
    """Every interface the hub can be reached on, identity first.

    Home Assistant matches devices by MAC connection, so a hub moving between
    LAN and WLAN must carry both -- while ``lan mac`` stays the sole identity.
    """
    info = {"hardware": {"network": {"ip": "", "host": "", **network}}}
    assert hub_mac_addresses(info) == expected  # type: ignore[arg-type]
