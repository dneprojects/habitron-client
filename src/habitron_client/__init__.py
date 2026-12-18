"""Asynchronous, typed API client for the Habitron SmartHub."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from ._events import apply_event
from ._models import SmhubInfo, SmhubUpdate, hub_mac_addresses
from ._protocol import calc_crc, check_crc, format_block_output
from ._setup import (
    async_build_hub,
    async_build_system,
    async_refresh_hub,
    async_refresh_system,
)
from .client import HabitronClient
from .const import (
    GROUP_MODE_ALARM_OFF,
    GROUP_MODE_ALARM_ON,
    GROUP_MODE_DAY,
    GROUP_MODE_NIGHT,
    Command,
)
from .discovery import (
    discover_smarthubs,
    get_host_ip,
    get_own_ip,
    test_connection,
)
from .ekey import (
    ACCESS_FINGER_DISABLED,
    ACCESS_GRANTED,
    ACCESS_KEYS,
    ACCESS_UNKNOWN,
    ACCESS_USER_DISABLED,
    FINGER_KEYS,
    USER_UNKNOWN,
    EkeyPress,
    decode_finger,
    decode_press,
    decode_user,
)
from .exceptions import (
    HabitronAuthError,
    HabitronBusError,
    HabitronConnectionError,
    HabitronError,
    HabitronProtocolError,
    HabitronTimeoutError,
)
from .faults import (
    MODULE_FAULTS,
    ModuleFault,
    decode_module_faults,
    parse_error_status,
)
from .model import (
    Area,
    BusMember,
    ColorLed,
    Cover,
    Diagnostic,
    Dimmer,
    Finger,
    Flag,
    HbtnCommand,
    Health,
    HostDiagnostics,
    Input,
    Led,
    Logic,
    Module,
    Output,
    Router,
    Sensor,
    SetValue,
    SmartController,
    SmartHub,
    normalise_mac,
)
from .modes import (
    CLIMATE_DUAL,
    CLIMATE_MODES,
    CLIMATE_SINGLE,
    GROUP_MODES,
    decode_alarm,
    decode_climate_mode,
    decode_daytime,
    decode_group_mode,
)

try:
    __version__ = version("habitron-client")
except PackageNotFoundError:  # pragma: no cover - only during local source runs
    __version__ = "0.0.0"

__all__ = [
    "ACCESS_FINGER_DISABLED",
    "ACCESS_GRANTED",
    "ACCESS_KEYS",
    "ACCESS_UNKNOWN",
    "ACCESS_USER_DISABLED",
    "CLIMATE_DUAL",
    "CLIMATE_MODES",
    "CLIMATE_SINGLE",
    "FINGER_KEYS",
    "GROUP_MODES",
    "GROUP_MODE_ALARM_OFF",
    "GROUP_MODE_ALARM_ON",
    "GROUP_MODE_DAY",
    "GROUP_MODE_NIGHT",
    "MODULE_FAULTS",
    "USER_UNKNOWN",
    "Area",
    "BusMember",
    "ColorLed",
    "Command",
    "Cover",
    "Diagnostic",
    "Dimmer",
    "EkeyPress",
    "Finger",
    "Flag",
    "HabitronAuthError",
    "HabitronBusError",
    "HabitronClient",
    "HabitronConnectionError",
    "HabitronError",
    "HabitronProtocolError",
    "HabitronTimeoutError",
    "HbtnCommand",
    "Health",
    "HostDiagnostics",
    "Input",
    "Led",
    "Logic",
    "Module",
    "ModuleFault",
    "Output",
    "Router",
    "Sensor",
    "SetValue",
    "SmartController",
    "SmartHub",
    "SmhubInfo",
    "SmhubUpdate",
    "__version__",
    "apply_event",
    "async_build_hub",
    "async_build_system",
    "async_refresh_hub",
    "async_refresh_system",
    "calc_crc",
    "check_crc",
    "decode_alarm",
    "decode_climate_mode",
    "decode_daytime",
    "decode_finger",
    "decode_group_mode",
    "decode_module_faults",
    "decode_press",
    "decode_user",
    "discover_smarthubs",
    "format_block_output",
    "get_host_ip",
    "get_own_ip",
    "hub_mac_addresses",
    "normalise_mac",
    "parse_error_status",
    "test_connection",
]
