# Changelog

## 2.11.0 — 2026-12-29

### Added
- `send_training_info()` passes address and key of the Smart Training app to an app hub.

## 2.10.1 — 2026-12-28

### Fixed
- A color event no longer turns a color LED on; corner LEDs that are off stay off when the ambient light changes.

## 2.10.0 — 2026-12-18

### Added
- `decode_press()` and `Finger.access`: outcome of an ekey press (`granted`, `user_disabled`, `finger_disabled`, `unknown`).
- Module and member queries instead of bus codes: `Module.is_controller`, `is_touch`, `is_ekey`, `is_gsm`, `has_display`, `has_color_leds`, `climate_units`, `climate_dual`, `climate_mode`, `switchable_leds`, `climate_sensor()`, `climate_setvalue()`, `dimmer_of()`, `cover_outputs()`, `shutter_number()`; `is_pulse`, `is_switch`, `is_analog`, `is_dimmable`, `is_analog_output`, `is_configured`, `has_tilt`, `is_counter`, `is_active`, `is_true`, `is_white`, `is_ambient`, `corner`, `is_disabled`, `Health.is_unreachable`.
- `decode_daytime()`, `decode_alarm()`, `decode_group_mode()` with `GROUP_MODES`, and `decode_climate_mode()` with `CLIMATE_MODES`, `CLIMATE_SINGLE`, `CLIMATE_DUAL`.
- `HabitronClient.restart_all_modules()`.

### Fixed
- An ekey finger that is not released for its user no longer shows as a disabled user with a negative finger number.

### Removed
- `DISABLED_SUFFIX` and `USER_ERROR`; the ekey identity is never negative.

## 2.9.0 — 2026-12-18

### Added
- `send_network_info(entry_id=...)` passes the config entry id to the hub, so the hub can have Home Assistant reload the integration; an app hub also gets it without a token.

## 2.8.0 — 2026-12-16

### Changed
- Modules carry their product names (e.g. Smart Controller Compact, Smart Dim, Smart Com E).

## 2.7.4 — 2026-12-06

### Added
- `HabitronClient.get_module_errors()` and `parse_error_status()`: fault mask per faulty module from the router's error list.

## 2.7.3 — 2026-12-05

### Fixed
- The router reports a system fault only on an explicit fault flag; other values no longer count as a fault.

## 2.7.2 — 2026-12-05

### Fixed
- The compact status of exactly 23 or 46 modules is no longer read as old 92-byte blocks: hubs up to 3.6.8 announce 92 bytes for 108-byte blocks, and the build failed with "incomplete module inventory". The block size now follows the length bytes, not the total length; a status whose length bytes fit no block size names no modules.

## 2.7.1 — 2026-12-05

### Fixed
- The status poll no longer overwrites a pulse input's press code with its raw level.
- `SeaClient.messages()` raises `SeaError` on a handshake timeout.

## 2.7.0 — 2026-12-05

### Changed
- `discover_smarthubs` finds Smart Hubs by the app's discovery (`habitron_discovery` on UDP port 7777); each answer has at least `host` and `ip`.
- `test_connection` reads the hub name from the hub info.

### Removed
- The SmartIP discovery on UDP port 30718 and `query_smarthub`.

## 2.6.0 — 2026-12-02

### Added
- Pairing: `HabitronClient(..., secret=...)` signs every command with a per-message HMAC-SHA256 (counter in microseconds, unique per process) in the frame's user and password fields; a hub that does not know the scheme ignores them. `HabitronAuthError` when the hub refuses a command (no or a wrong secret).

### Fixed
- Commands longer than 255 bytes: the frame length is written over two bytes, as the hub reads it.
- The response header size follows the request's fields instead of a fixed 30 bytes; a retry wraps the command anew, so it carries a fresh counter.
- After the clock steps back by more than 30 s the signing counter restarts at the clock; counting on locked the client out of the hub's time window.

## 2.5.0 — 2026-11-15

### Added
- `habitron_client.sea`: client for the Smart Energy Agent add-on API v1 (`SeaClient`, `SeaError`, `SeaCommandError`).
- Dependency on `aiohttp`.

## 2.4.1 — 2026-11-07

### Fixed
**The Smart Nature wind reading settles.** The wind is smoothed as
`0.8 * previous + 0.2 * reading`, and the previous value was the published one,
unrounded. In calm weather it shrank by a fifth on every status and never
reached zero -- down to values like `1e-251` -- so every status counted as a
change, and Home Assistant stored thousands of states a day for a wind of
nothing.

The running average is now kept unrounded on the sensor (`Sensor._avg`) and
only its value rounded to one decimal is published. Calm wind settles at `0.0`
and steady wind at the reading itself; rounding the published value alone
would have stuck at `0.2`.

## 2.4.0 — 2026-09-15

### Added
The last bus semantics a consumer still had to know, this time on the reading
side: `decode_finger` and `decode_user` in the new `ekey` module, with
`FINGER_KEYS` and the markers they can return.

An ekey scanner reports two raw numbers per press, and neither is showable as
it stands. `0` means nothing has been presented and `255` that the reader
itself failed; the identity is counted from one against the module's enrolled
list; and a *negative* identity names an entry that exists but has been
disabled. Four rules, all of them wire semantics, and until now every consumer
carried its own copy -- the integration decided in a lambda of its sensor table
what a `255` meant.

`FINGER_KEYS` are identifiers, not display text: a consumer localises them. The
markers (`USER_ERROR`, `USER_UNKNOWN`, `DISABLED_SUFFIX`) are exported so both
sides agree on the strings they render.

Purely additive; nothing existing changed.

## 2.3.1 — 2026-09-15

### Fixed
Two answers from the hub that were taken at face value.

- **The response CRC is verified, and read the way the hub writes it.** Every
  frame carries one, the hub checks the one we send (`ApiMessage.check_CRC`) and
  writes one over everything before the trailer, high byte first. This end
  never checked it -- and read the two bytes low-first, so `check_crc` could not
  even validate a frame `wrap_command` had just built. TCP covers the hop to the
  hub; the serial hop on to the router and the modules, where the payload comes
  from, has no other protection. The test double had inherited both mistakes,
  which is why nothing caught them.
- **An unreadable module inventory is no longer read as "there are no
  modules".** The hub answers a module list it could not obtain with an empty or
  shortened payload rather than an error, and an empty list parsed cleanly -- so
  a consumer took a failed read for a removal and acted on it, deleting every
  module device it had registered. The compact status is now the second witness:
  it comes from the hub's mirror and names one module per block, so a module the
  status names and the inventory never mentioned means the answer was
  incomplete, and the build fails for the consumer to retry. An installation
  that genuinely has no modules reports neither and still sets up, a type this
  library does not model is named and skipped rather than missing, and a status
  cut short inside a block names nothing rather than something wrong.

`parse_module_inventory` now also returns the addresses it saw; it is internal
and not exported, so nothing outside changes.

## 2.3.0 — 2026-09-14

### Added
The last bus semantics a consumer still had to know. With these, an integration
can address the bus without holding a single wire value of its own.

- **`client.set_daytime_mode(grp_no, daytime)`** and
  **`client.set_alarm_mode(grp_no, alarm)`**. The bus folds two unrelated
  settings -- the alarm state and day/night -- into one argument of
  `SET_GROUP_MODE`, as four values. Those values (`GROUP_MODE_DAY` and friends,
  also exported) are protocol detail and now live next to the command.
- **`Module.led_output(nmbr)`**. A module's indicator LEDs have no command of
  their own; they continue the output numbering, so the first LED is the output
  after the last real one. Where that boundary sits depends on the module, so
  the module answers it rather than every caller counting outputs.
- **`Module.ANALOG_OUT_CHANNEL`**. An analogue output is addressed as a dimmer
  channel. A `ClassVar`, so it stays off the dataclass fields.
- **`client.power_cycle_channel(channel)`**. Down, wait, up. The pause is part
  of the operation: the modules on the channel have to lose power long enough
  to restart, so a caller sending down and up back to back cycles nothing.

Purely additive; nothing existing changed.

## 2.2.0 — 2026-09-14

### Changed
These change what existing names mean. Both known consumers pin an exact
version, so nothing resolves onto them by accident.

- **`Module.addr` is the module's address on the bus.** It used to be that
  address plus the router id (`raddr + 100`), a shape left over from a time
  when several routers were part of the concept. There is only ever one router,
  so the hundreds digit carried no information -- and every single bus access
  had to undo it: the parser built the offset address, then `async_build_system`,
  `apply_event` and `distribute_status` each subtracted it again, as did both
  consumers before every command.
- **`Router.id` is gone.** It only ever held that constant offset. Nothing reads
  a router id off the bus, and with the offset removed there is nothing left for
  it to do.
- `parse_module_inventory()` no longer takes `router_id`.

Consumers addressing modules by `module.addr` no longer need to subtract
anything: the value is what `get_module_definitions`, `get_module_settings`,
`set_output` and every other addressed command already expect.

**Identity is unaffected.** `Module.uid` was always derived from the bus address
(`f"{b_uid}{addr}"`) and is replaced by the hardware version where the module
reports one; `Router.uid` never contained the id. Device and entity ids in a
consumer's registry are unchanged, so no migration is needed.

## 2.1.1 — 2026-09-14

### Changed
- **`SmartHub.uid` is a plain field instead of a read-only property.** It is
  still derived from `lan_mac` at parse time and nothing about that value
  changed -- but a consumer whose hub reports no usable address needs to write
  its own fallback id in and keep *one* identity across the whole model, since
  that id is what its device registry and every entity id are keyed by.
  `Router.uid` and `Module.uid` were already fields; this makes the hub match.

## 2.1.0 — 2026-09-14

### Added
- **The SmartHub itself is now part of the device model.** The library modelled
  everything *behind* the hub (`Router`, `Module`, every `BusMember`) but not
  the hub, so its data left in three unrelated shapes -- the raw `SmhubInfo`
  mapping, the `HostDiagnostics` dataclass and the free `hub_mac_addresses()`
  helper -- and every consumer reassembled them itself. The new `SmartHub`
  dataclass carries what the hub reports about itself (`lan_mac`, `macs`,
  `hostname`, `platform`, `version`, `slug`/`is_addon`) plus its host readings
  as ordinary `BusMember` objects, so a consumer binds entities to them exactly
  as it does for a module.
- **`async_build_hub(client)`** reads the hub info once and returns that model,
  including the host readings the platform exposes. Which platform reports
  which readings is hardware knowledge and now lives next to the parser: a hub
  that reports none (anything but a Raspberry Pi board) yields empty member
  lists rather than placeholders.
- **`async_refresh_hub(client, hub, *, hbtn_version=...)`** polls the host
  readings and updates the model in place, firing the per-member listeners for
  everything that changed -- the same contract `async_refresh_system` gives the
  bus. The first successful poll notifies every member, so a reading that
  happens to equal its dataclass default (an unchanged CPU frequency, a log
  level of 0) is published instead of staying silent until some other value
  moves. `SmartHub.host_valid` says whether a poll has ever succeeded.
- The "not an add-on" sentinel the firmware reports for `software.slug` is
  undone here rather than in each consumer, and a `null` `lan mac` (a hub with
  no LAN interface configured) becomes the empty string.
- **The hub's identity is derived here now, not by each consumer.**
  `normalise_mac()` turns a reported address into the bare lower-case form the
  model keys by, and refuses anything that is not an address -- a redaction, an
  IP, the all-zero placeholder a consumer holds before the hub has answered, or
  the broadcast address. `SmartHub.uid` applies it to `lan_mac` and is the
  `b_uid` to hand to `async_build_system()`; it is empty when the hub reported
  no usable address, which is a real state and leaves the fallback to the
  consumer. `SmartHub.macs` is filtered the same way, so the list can be
  registered as device connections unchanged.

  This closes a split that had already drifted: the rule existed twice outside
  the library, once with validation and once as a bare `.lower()`, so a hub
  reporting `00:00:00:00:00:00` got a working id in one consumer and a shared
  one in the other. The bare lower-case spelling is now a public contract --
  consumers key their device registries by it, so it can only change in a major
  release.

Purely additive: `async_build_system` still returns a `Router` and no existing
signature changed.

## 2.0.19 — 2026-09-09

### Fixed
- **A GSM module's area label is no longer listed as one of its messages.** A
  Smart GSM module keeps its messages in the type-255 descriptor lines, and the
  branch that collects them took every such line it was offered -- including
  the area label (``arg_code`` 136) every module carries. It appeared as a
  phantom entry in ``module.messages``, and ``module.area`` was left unset for
  GSM modules because the area case sat behind that branch and was never
  reached.

## 2.0.18 — 2026-09-09

### Fixed
- **A module's stored messages are no longer listed once per configured
  language.** Labels arrive repeated for every language the module is
  configured for, all carrying the same message id in ``arg_code``. The GSM
  paths already kept the german set only; the general message path did not, so
  ``module.messages`` held one entry per language and a consumer offering that
  list showed each message two or more times. The language filter now applies
  to all label lines of type 254.

## 2.0.17 — 2026-09-07

### Fixed
- **An unavailable description answer is no longer read as "no lists".** The hub
  replies to ``get_global_descriptions()`` with an empty payload when it could
  not read the router's areas, global flags and collective commands. A valid
  answer always carries at least the 4-byte table header — even for a router
  that genuinely holds no lists — so the two are distinguishable.
  ``async_build_system`` now raises ``HabitronProtocolError`` on a short payload
  instead of building a model with empty lists, which would drop every flag,
  collective-command and area entity. The consumer already treats that as
  transient (Home Assistant maps it to ``ConfigEntryNotReady``), so it retries
  and keeps what it has registered.

## 2.0.16 — 2026-08-06

### Added
- **`hub_mac_addresses()`** returns every MAC the hub reports -- ``lan mac``
  first, then ``wlan mac`` and the active-interface ``mac``, blanks and
  duplicates dropped. Home Assistant matches devices by MAC connection, so a
  hub that moves between LAN and WLAN needs all of them registered or it stays
  unrecognised on the interface it was not identified by.
- `SmhubNetwork` now declares ``wlan mac`` and ``mac`` as optional keys, with a
  note on why only ``lan mac`` may serve as the identity: the LAN interface
  exists on every SmartHub and is therefore reported whichever interface
  carries the traffic, while ``mac`` flips with the active one.

## 2.0.15 — 2026-08-06

### Added
- **`BusMember.is_diagnostic`.** Consumers had to compare ``type`` against the
  raw bus role code (``10``) to tell a diagnostic member from a user-facing one,
  duplicating protocol knowledge outside the library. The code itself is now
  private.
- **`HostDiagnostics` and `HabitronClient.get_host_diagnostics()`.** The hub
  reports its host readings as strings carrying their unit (``"1500MHz"``,
  ``"12%"``, ``"55.5°C"``) and its log levels as either ints or numeric strings.
  Undoing that is wire-format knowledge; it now happens here and yields typed
  floats and ints. A value that cannot be read as a number raises
  ``HabitronProtocolError`` instead of reaching the consumer.
  ``get_smhub_update()`` still returns the raw payload, so this is additive.

## 2.0.14 — 2026-08-06

### Changed
- **Declared the project URLs in the package metadata.** PyPI advertised no
  source repository, so Home Assistant's dependency check could not locate the
  code and reported "Repo Public", "Security", "PR Link" and "Async Safe" as
  failed for a single missing field. No code change.

## 2.0.13 — 2026-08-03

### Fixed
- **The cover autostop counter's "switched off" marker is now decoded.** The
  router transmits the delay for switching a cover output off after the end
  position as a single byte in the ``FF 0B`` description record, and uses
  ``255`` to mean "no automatic switch-off". The value was passed through raw,
  so a disabled counter arrived as a 255 second delay. ``Router.cover_autostop_del``
  is therefore ``int | None`` now, with ``None`` for the disabled case; ``0``
  stays a valid delay meaning "stop immediately". The marker is specific to this
  entry -- other description bytes keep using the full range.

## 2.0.12 — 2026-07-21

### Fixed
- **`discover_smarthubs` no longer blocks the event loop.** It resolves the own
  IP via ``get_own_ip`` (which opens a socket) in an executor instead of calling
  it inline before creating the datagram endpoint.

## 2.0.11 — 2026-07-21

### Fixed
- **Module status diagnostics naming.** ``diags[0]`` — where every ``_status_*``
  writes ``MODULE_STAT`` — is now named ``Status`` for every module kind. Smart
  Controller, Mini and IO2 overrode the diagnostics list without a ``Status``
  name, so a consumer binding by name could not find their status member.
  Controllers and dimmers now carry ``PowerTemp`` at ``diags[1]`` (where
  ``TEMP_PWR`` is written) instead of a mislabelled slot. Member numbers are
  unchanged, so downstream ids stay stable.

## 2.0.10 — 2026-07-21

### Changed
- `async_refresh_system` now reads the **router status on every poll** instead of
  only when the module compact-status CRC changes. Router currents, voltages,
  channel timeouts and `sys_ok`/health change independently of the modules, so
  gating their read on the module CRC left those values (and the health repair
  issue) stale on an otherwise idle bus. The compact-status CRC still gates the
  (expensive) per-module status distribution. As a side effect the mirror-down
  (hub reboot) edge is now detected on a quiet bus too.

## 2.0.9 — 2026-07-11

### Changed
- The ekey **FINGER push event now also updates the finger-number member
  (`sensors[1]`)**, normalized exactly like the polled status parser, so poll
  and push feed the same member. Previously the event updated only the
  identifier (`sensors[0]`) and the combined `fingers[0]` reading, leaving the
  standalone finger-number sensor to lag until the next poll.

## 2.0.8 — 2026-06-26

### Added
- Per-module operate-mode fault decoding: `decode_module_faults`, the
  `ModuleFault` / `MODULE_FAULTS` tables and a `Health` member, plus SYS_ERR
  push-event handling that maps a module's fault bitmask onto it.

## 2.0.7 — 2026-06-23

### Added
- `HabitronClient.get_module_definitions_smc()` returns a module's `.smc`
  definition formatted as semicolon-separated text. The formatting (7-byte
  header + variable-length lines, length field at offset 5) now lives in the
  library (`format_smc`) with length validation: a truncated or garbled
  response raises `HabitronProtocolError` instead of an uncaught `IndexError`.
  Moved out of the Home Assistant integration per the thin-wrapper guideline.

## 2.0.6 — 2026-06-22

### Fixed
- **Bus transport now uses a fresh socket per command** (connect → send → read →
  close), exactly like the original synchronous client. The previous persistent
  connection could be left shifted by one frame if a single exchange was written
  but its response never fully read (e.g. cancelled from the outside): every
  later read then returned the *previous* command's response, surfacing as a
  recurring "malformed YAML" / "Unexpected error" on the diagnostics poll until
  the connection was reset. Per-command sockets make that desync structurally
  impossible — any unread bytes die with the closed socket.
- Added response-frame validation: the leading marker byte must be `0xA8` and the
  declared total length (bytes 1/2, little-endian) must match the payload length
  (bytes 28/29); a mismatch raises `HabitronProtocolError` instead of feeding
  garbled bytes to the parsers.

## 2.0.5 — 2026-06-22

### Fixed
- `get_smhub_update` / `get_smhub_info` now wrap malformed YAML (e.g. a hub
  response containing control characters) in `HabitronProtocolError` instead of
  letting `yaml`'s own `YAMLError` propagate. A flaky/garbled diagnostics
  response previously crashed the consumer's update tick with an unexpected
  error; it is now a regular protocol error the consumer can treat as transient
  (retry / skip).

## 2.0.4 — 2026-06-21

### Fixed
- **Short-acknowledgement regression:** a sub-`HEADER_SIZE` response is a
  payload-less acknowledgement and is now reported as the `b"OK"` sentinel
  again, exactly as the original synchronous client did. The v2 transport had
  returned the raw partial bytes instead, so callers that parse the payload
  treated acknowledgement bytes as data. The visible symptom was the router
  firmware-file query (which short-acks when no update file is staged) surfacing
  a garbled "installed/latest version" string. Test
  `test_short_acknowledgement_returns_sentinel_not_payload` now uses a
  distinctive short payload so the sentinel and the raw bytes are
  distinguishable (the previous test used `b"OK"` as the payload and masked the
  bug).

## 2.0.3 — 2026-06-21

### Fixed
- **Setup regression (2.0.2):** `async_refresh_system` only restarts the router
  mirror on a genuine up→down edge (a hub reboot detected between two polls),
  not whenever the mirror is reported "not started". Right after setup the hub
  legitimately reports its mirror as still coming up for a few seconds;
  restarting it there broke the hub's start-up sequence and made the consumer's
  first refresh fail (config-entry setup error, retry loop). The restart is now
  also non-fatal — a failure is logged and retried on the next poll instead of
  propagating. Regression tests added (`test_setup_refresh.py`).

## 2.0.2 — 2026-06-21

### Fixed
- Hub-reboot recovery: `async_refresh_system` now restarts the router mirror
  when it finds it stopped (the lightweight, self-healing behaviour of the
  pre-library integration), so events resume after a SmartHub reboot without a
  config-entry reload.
- Flaky/rebooting hub at setup: `async_build_system` wraps the build and
  `parse_settings` guards its length, raising `HabitronProtocolError` on
  truncated blocks instead of `IndexError`, so the consumer can retry.
- Smart Controller analog-output backing slot is hidden (`type = -10`) so it is
  no longer exposed as an extra switchable output alongside its number entity.

### Added
- `Router.rebooted` and reboot diagnostics: `apply_router_status` logs a warning
  when the router mirror stops (hub reboot) and the mirror (re)start, reads the
  hub's reboot flag, and the transport logs connection open/established. This
  makes a hub-reboot recovery observable (enable with
  `logger: habitron_client: debug`).
- Real-hardware-derived tests covering the full event set (button, switch,
  output, cover, blind, dimmer, flag, mode) and a startup/autodetect replay that
  pins the parsed module line-up and feature detection against real bus data.

## 2.0.1 — 2026-06-21

### Fixed
- Smart Controller Mini colour LEDs now read their on/off state **and** colour
  from the status RGB mask (`RGB_MASK`), the same path the Smart Touch already
  used — instead of the module's output-status bits. The colour-LED status
  handling is now unified across all modules (no per-module special-casing), so
  the mirror/poll keeps colour LEDs in sync independently of the output events.

### Added
- Debug logging across the orchestration / parsing / event layers (enable with
  `logger: habitron_client: debug`): system build summary and per-refresh
  outcome (`_setup`), module inventory incl. skipped/unknown types and unrouted
  status blocks (`_parse_router`), one line per applied push event plus a log
  for unhandled event types (`_events`), and colour-LED state changes from the
  status (`_parse`). All at DEBUG, change-/event-driven (no per-poll spam).

## 2.0.0 — 2026-06-20

### Added
- Typed device model (`model.py`): `BusMember` base + per-member dataclasses
  (`Input`, `Output`, `Dimmer`, `Cover`, `Sensor`, `Led`, `ColorLed`, `Logic`,
  `Flag`, `SetValue`, `Finger`, `HbtnCommand`, `Diagnostic`) and
  `Module`/`SmartController`/`Router`/`Area`, with per-member change listeners
  (`add_listener`/`remove_listener`/`notify`). No Home Assistant dependency.
- Full protocol parsing moved out of the integration into the library: module
  member build + compact-status parsing, definitions/label parsing, settings
  parsing (versions, input typing, cover detection) and the router layer (SMR,
  module inventory + factory, global descriptions, router status, compact-status
  distribution).
- High-level API: `async_build_system(client, *, b_uid)`,
  `async_refresh_system(client, router, *, last_crc)` and
  `apply_event(router, mod_id, evnt, *args)`.

### Changed
- The library now owns the device model and parsing; consumers read typed
  members and subscribe to per-member notifications instead of parsing raw
  bytes. The transport API is unchanged.

## 1.0.4 — 2026-06-12

### Added
- `send_message_text(mod_addr, text)`: show a free-text message on a module's
  display (command 30/17, action 1); an empty text clears it (action 0).
  Text is ISO 8859-1 encoded, at most 32 characters, sent fire-and-forget.
  Requires module firmware with free-text message support (in development).

## 1.0.3 — 2026-06-11

### Tests
- Cover the remaining discovery error paths (`discover_smarthubs` socket
  failure, deadline break and response collection; `query_smarthub`
  unresolvable host, invalid descriptor and reverse-DNS failure;
  `test_connection` success and not-OK paths).
- Cover `_require_paths` validation branches (non-mapping intermediate,
  missing leaf key) and the `BusConnection` async-context-manager path.
- Test suite now reaches **100 % line coverage** across all modules
  (was 95 %).

## 1.0.2 — 2026-06-09

### Changed
- Minimum Python version raised to 3.14 (aligned with Home Assistant ≥ 2026.3).
- CI matrix reduced to Python 3.14 only.

## 1.0.1 — 2026-06-09

### Changed
- Release workflow: tests must pass on all supported Python versions before
  PyPI upload (OIDC Trusted Publishing via GitHub Actions).

### Fixed
- CHANGELOG: confirmed short-acknowledgement behaviour — was previously noted
  as "inferred", now verified against real SmartHub hardware.

## 1.0.0 — 2026-06-08

Review fixes on top of the async migration.

### Changed
- **`async with` is now enforced and connects eagerly.** Issuing a command on a
  client that was never entered as a context manager (nor `connect()`-ed) raises
  `HabitronConnectionError` instead of silently opening a connection that leaks.
  `__aenter__` opens the connection eagerly, so an unreachable hub raises on
  enter rather than on the first request; `__aexit__` always closes.
- **Retries are now at-most-once by default** (`max_attempts=1`). The previous
  hard-coded 2-attempt retry could execute a non-idempotent command (e.g.
  `inc_dec_counter`) twice when only the response was lost. `max_attempts` is
  now a validated constructor parameter (`>= 1`, else `ValueError`); retries
  are opt-in and only safe for idempotent reads.
- `socket.gaierror` (DNS) and UDP discovery-socket `OSError`s are wrapped in
  `HabitronConnectionError`, so `except HabitronError` catches them.

### Removed
- `HabitronChecksumError` — it was never raised (the library does not validate
  CRC internally). Can return if in-library CRC validation is added.

### Verified
- Tested end-to-end against real SmartHub hardware (test instance with router
  + multiple modules) covering: connection lifecycle, read path (smhub_info,
  topology, module status — 59 consecutive round-trips on a persistent
  connection), write path (LED toggle on a module with visual + bus-state
  read-back verification), and external bus events (manual button press
  correctly reflected in module state).
- Verified on Python 3.11, 3.12, 3.13, 3.14 (local 3.14 run + CI matrix).

## 1.0.0-rc1

First fully asynchronous, strictly typed release. **Breaking**: the synchronous
API was removed without replacement (path A); consumers must migrate to the
async client.

### Changed
- `HabitronClient` is now async-only and used as `async with HabitronClient(...)`.
  All bus methods are coroutines backed by `asyncio` `StreamReader`/`StreamWriter`
  (true non-blocking I/O, no executor threads).
- A single persistent connection per client, serialised by a lock, with a
  central reconnect-once strategy on connection loss.
- Command templates are typed `Command` values; arguments are `int | bytes`.
- YAML responses are parsed with `yaml.safe_load` and validated against
  `TypedDict` models.
- `send_network_info` separates the pure `_scramble_token` logic from I/O.
- Network discovery and DNS resolution are now async.

### Added
- Typed exception hierarchy: `HabitronError` → `HabitronConnectionError`,
  `HabitronTimeoutError`, `HabitronProtocolError` (→ `HabitronBusError`).
- `py.typed` marker — the package is now PEP 561 compliant.
- Async bus-simulator test suite (96% coverage) and a CI workflow running
  `ruff`, `ruff format --check`, `mypy --strict` and `pytest --cov`.

### Removed
- The synchronous `*_sync` methods, the `b""`/`b"OK"` sentinel returns and the
  `SMHUB_COMMANDS` string table.

### Notes
- The short-acknowledgement handling (a sub-header response is treated as the
  hub closing the connection) has been confirmed against a real SmartHub:
  `b'OK'` arrives in ~4 ms via the `IncompleteReadError.partial` path.
