# ELM372 Mock Server

Offline ELM327 / Renault KWP2000 emulator for DDT Mobile. No vehicle connection is required. The repository name is retained for compatibility.

## Windows Bluetooth SPP

1. Install Python 3.10+ and run `py -3 -m pip install pyserial`.
2. Pair the Android device with the PC and create an incoming Bluetooth COM port.
3. Put the original local `Clim_J81_Serie_(vers07).json` in the repository directory (not distributed here).
4. Run `START_BLUETOOTH.bat` and enter the COM port, or run:

```bat
py -3 elm_mock.py --serial COM9
```

Select the PC in DDT Mobile, scan ECUs, and start ABS, CLIMAT or Multi ECU Recorder. Export the application log after testing.

## Combined scenario

The Renault scenario, `climate_ddt_0456`, combines recorded ABS and Engine frames with dynamic CLIMAT and synthetic periodic faults. The name is retained for compatibility. `--list-scenarios` lists installed scenarios. Seven ECU addresses are supported: 01, 0D, 12, 26, 29, 2C, 7A.

The 240-second climate timeline includes cold start (0–30 s), warm-up (30–120 s), A/C (120–180 s), synthetic condenser and evaporator faults (180–240 s), and NO DATA on 21C1 (210–220 s). Synthetic values and fault thresholds are not vehicle measurements. The original DDT definition is required for dynamic encoding. VIN registers are withheld.

## TCP and recovery testing

```bat
py -3 elm_mock.py --host 127.0.0.1 --port 35000 --speed 0
py -3 elm_mock.py --host 127.0.0.1 --port 35000 --disconnect-after 12
```

The optional disconnect flag closes one TCP client connection after the specified number of diagnostic requests, once per server process. A new client can reconnect without repeating the injected disconnect. The simulated vehicle clock persists across TCP reconnections. This tests TCP recovery only; to test actual Android Bluetooth recovery, interrupt the Windows SPP connection manually. The Android APK needs TCP support for direct TCP testing. Do not expose this unauthenticated server to the internet.

Unknown registers return NO DATA; unsupported and write commands return ?. Speed 0 disables recorded delays; speed 1 replays recorded delays.

## Tests

```bat
py -3 -m unittest discover -s tests -v
```

Tests include protocol initialization, combined Multi ECU registers, privacy restrictions, synthetic climate encoding and one-shot TCP fault injection logic. Physical Bluetooth integration requires a Windows PC and Android device.

## Local recorded timeline (optional)

```bat
py -3 import_capture.py DDT_night___Mobile_log.txt --out vehicle.local.json
py -3 elm_mock.py --serial COM9 --data vehicle.local.json
```

This mode overlays verified ABS, Climate and Engine frames on the bundled identification corpus. All imported registers use one elapsed-time clock; before the first recorded sample a register returns NO DATA. The timeline loops at its recorded duration. Synthetic climate encoding and synthetic ABS fault suppression are disabled in this mode, so no original DDT definition is needed. The last known recorded live frame is held for at most 60 seconds; older frames return NO DATA. DTC snapshots are exempt from the live-frame age limit; this is replay, not a physical vehicle model. Keep the source log and generated vehicle.local.json private; do not commit them.

## Third-party scanner traffic logging

Traffic recording is enabled by default for both serial and TCP. Each server start creates a new local logs/traffic_*.jsonl file. Requests are recorded before processing, including unsupported commands and commands denied by the read-only emulator. Responses include exact emitted bytes, elapsed time, session ID and ECU address before/after processing. Serial session IDs identify server stream lifetimes, not necessarily individual Bluetooth connections. LF separators are ignored by the protocol parser. No new diagnostic services are enabled.

```bat
py -3 elm_mock.py --serial COM9 --traffic-log logs/renault_app_test.jsonl
```

Use a new filename on every run. Use --no-traffic-log to opt out. Keep traces local: they can contain identifiers or other sensitive values. Do not commit raw traces; sanitize before sharing. Only test against the offline emulator. Unknown protocol commands may prevent a third-party scanner from completing discovery; inspect the trace before extending protocol support.

## OBD-II scanner discovery profile: obd-emu

Run START_OBD_EMU.bat or `py -3 elm_mock.py --scenario obd-emu --serial COM9`. This profile needs no DDT definition. It simulates generic CAN 11/29-bit discovery, a 120-second synthetic RPM/speed cycle, coolant temperature, throttle and empty DTC lists. Unknown diagnostic requests return NO DATA; no writes are performed. It is not a full Renault CAN emulator. Traffic logging remains enabled; share sanitized logs for further protocol analysis.

## HVAC blower missing-load regression

Use the existing Bluetooth SPP connection. Both profiles are synthetic, based on the observed channel swap, not exact recorded frames. Original local CLIMAT definition is required.

```bat
py -3 elm_mock.py --scenario hvac_blower_1_no_load --serial COM9
py -3 elm_mock.py --scenario hvac_blower_2_no_load --serial COM9
```

The selected channel has zero speed feedback and present/stored feedback flags; the opposite channel has synthetic 50% feedback. PWM command is 50%. Flags are encoded through the original definition (21C0), measurements through 21C1. No actuator commands are enabled. These isolated scenarios intentionally do not use timed replay. The 50% values are test inputs, not measured vehicle values.
