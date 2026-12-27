# AI Agent Debugging & Engineering Context

This repository controls a two-board ESP32-S3 ground engine test stand (Control Board + Engine/Edge Board) with a local zero-dependency Python + React dashboard.

**No external Wi-Fi, router, or internet is required at runtime.** The two ESP32-S3 boards talk directly over ESP-NOW (channel 1), and the dashboard serves locally on `http://127.0.0.1:8791/`.

---

## 1. Hard Safety Rules (Read Before Touching Hardware or Commands)

- **Never energize outputs without explicit operator confirmation on a cleared stand:** never send `ign on`, `start`, `starter on`, `relay check`, `relay ok`, or non-idle `throttle <us>` while probing or debugging.
- **Read-only debugging is always safe:** `status`, `help`, `link mac`, `python3 scripts/stand.py diagnose`, `python3 scripts/stand.py list`, and `GET /state`.
- **Always flash BOTH boards (`firmware/edge` and `firmware/control`) from the same commit.** Radio frame sizes (`kControlFrameSize = 25`, `kTelemetryFrameSize = 57` in `firmware/core/src/link_frame.h`) and protocol fields are tightly coupled.
- **Never commit secrets or fake telemetry.** Live mode must never invent sensor values; unconnected sensors report `Not fitted`.
- **Keep `dashboard/dist/` committed and stamped.** Users on laptops without Node.js run directly from `dashboard/dist/`. After any edit under `dashboard/src/`, run `(cd dashboard && npm run build) && python3 scripts/stand_web.py --stamp` and commit the updated `dashboard/dist/`.
- **Single-instance port reuse gotcha:** `stand.py dashboard` reuses an already-running server on `127.0.0.1:8791` instead of starting a second copy. After `git pull` or code changes, **close the existing `stand.py` terminal (`q`) before relaunching**, otherwise the browser keeps talking to the old Python process in memory.

---

## 2. First Diagnostic Command (Run This First)

```shell
python3 scripts/stand.py diagnose
# Machine-readable JSON output:
python3 scripts/stand.py diagnose --json
```

`diagnose` is 100% read-only and cross-platform (Windows, macOS, Linux). In one command it reports:
1. OS, Python version, git `HEAD` SHA, and dirty working tree files.
2. Prebuilt `dashboard/dist/` status (`current` vs `stale` hash) and whether `npm` is installed.
3. Any running dashboard HTTP server on `127.0.0.1:8791..8800` and its live `/state` payload.
4. All discovered USB serial ports, OS permission warnings, board role (`control` / `edge` / `unknown`), and raw `status` lines (`[link]`, `[edge]`, `[inputs]`) for any board not currently held open by a running dashboard.
5. Saved session summaries in `logs/sessions/` and the last 20 lines of the newest `logs/stand-*.log`.

---

## 3. Architecture & Data Flow

```text
Physical Control Box                USB-C CDC (115200 baud)                 Local Browser
[CDI Rocker GPIO12]   ┌──────────┐  ────────────────────►  ┌─────────────┐  http://127.0.0.1:8791
[Starter Btn GPIO13]─►│ Control  │                         │ scripts/    │◄───────────────────────► React SPA
[Knob Pot GPIO4]      │ ESP32-S3 │  ◄────────────────────  │ stand.py    │   GET /state (150 ms)   (dashboard/dist/)
                      └────┬─────┘  ASCII lines (status,   │ stand_web.py│   POST /command
                           │        ign, start, stop, ...) │             │   GET /sessions[/*.csv]
                    ESP-NOW Ch.1                           └─────────────┘
                    25 B ctrl / 57 B telem (no Wi-Fi router needed)
                           │
                      ┌────▼─────┐
                      │  Edge    │──► GPIO7 Starter Relay, GPIO10 Ignition Relay, GPIO18 Servo
                      │ ESP32-S3 │◄── Optional sensors: MAX6675 temp, RPM, V1, wind, flow, HX711
                      └──────────┘
```

- **Control-only bench mode works without Edge:** With only the Control Board on USB, `stand.py` still parses `[inputs]` and serves live `rocker`, `starter_button`, `knob`, `knob_us`, `knob_mv`, `knob_armed`, and `inputs_on`. The UI shows amber `Control Ready · Waiting for Edge` and seamlessly upgrades to green `Standby` the moment Edge powers on.

---

## 4. Repository Map

| Path | Responsibility |
|---|---|
| `start-dashboard.bat` / `start-dashboard.sh` / `Start-Dashboard.command` | One-click launchers (Windows, Linux/macOS CLI, macOS Finder) |
| `scripts/stand.py` | Serial supervisor, CLI (`panel`, `dashboard`, `list`, `diagnose`, `send`, `console`), command queue, state builder |
| `scripts/stand_serial.py` | Zero-dependency cross-platform USB CDC serial driver (POSIX `termios` + Windows Win32 `ctypes`, port discovery) |
| `scripts/stand_web.py` | Local HTTP server (`127.0.0.1:8791..8800`), static `dashboard/dist/` serving (`Cache-Control: no-store`), build hash check |
| `scripts/stand_sessions.py` | Automatic JSONL session recorder (`logs/sessions/`), start/stop toggle, `.meta.json` summaries, CSV export |
| `scripts/stand_temperature.py` | 3-second K-type thermocouple stability & open-probe filter |
| `scripts/stand_view.py` | Terminal TUI renderer and single-key help text |
| `scripts/check.sh` | Full local verification (host C++ compile, mutation tests, both ESP32 builds, wiring SVG check, Python compile, dashboard build) |
| `dashboard/src/telemetry/standTransport.ts` | Polls `/state`, posts `/command`, converts `StandView` → `TelemetrySnapshot` |
| `dashboard/src/telemetry/useTelemetry.ts` | Manages `SIM` (Demo) / `ESP32` (Live) / `REPLAY` mode switching, recording toggle, CSV download, reset |
| `dashboard/src/components/CommandHeader.tsx` | Top bar: mode switch, status pill, `Enable Outputs`, `Start/Stop Rec`, `CSV`, `Reset`, `EMERGENCY STOP` |
| `dashboard/src/components/EngineControlDeck.tsx` | Control Box Inputs checker (rocker/button/knob/mV), ignition, starter crank, throttle slider |
| `firmware/control/control.ino` | Control ESP32-S3 firmware: USB console, debounced inputs, knob sampler, ESP-NOW master |
| `firmware/edge/edge.ino` | Engine/Edge ESP32-S3 firmware: relays, servo PWM, sensor polling, safety watchdog, ESP-NOW peer |
| `firmware/core/src/*` | Shared pure-C++ safety laws (`engine_safety`, `operator_input`, `lever_map`, `link_frame`, `stand_sensors`, `thermocouple`) |
| `tla/` | TLA+ formal models (`EdgeSafety`, `Operator`, `Thermo`) + mutation suites |
| `docs/step-cards/` | Wiring manuals (`manual.html`, `panduan-rakit.html`) and circuit layouts (`R1B`, `F2B`, `K1`, etc.) |
| `DEMO_GUIDE.md` | Operator bench check guide and full pinout reference |

---

## 5. Exact Hardware Pinout (Source of Truth: `control.ino` & `edge.ino`)

### Control Board (`firmware/control/control.ino`)
| Function | GPIO | Notes |
|---|---|---|
| BOOT / Command Button | `GPIO0` | Built-in board button |
| Throttle Knob Wiper | `GPIO4` | `3V3` → `3.3 kΩ` → pot end 1, wiper → `GPIO4`, end 3 → `GND`. Near-3.3 V = broken-wire fault |
| CDI Rocker Switch | `GPIO12` | Switch between `GPIO12` and `GND` (`INPUT_PULLUP`) |
| Starter Button | `GPIO13` | Momentary NO button between `GPIO13` and `GND` (`INPUT_PULLUP`) |

### Engine / Edge Board (`firmware/edge/edge.ino`)
| Function | GPIO | Notes |
|---|---|---|
| Local Edge Knob (optional) | `GPIO1` | Usually disabled (`knob` off) |
| CDI Voltage Divider (5:1) | `GPIO2` | Optional `volts` feature |
| Servo Voltage Divider (5:1) | `GPIO3` | Optional `volts` feature |
| RPM CDI Tach Plug | `GPIO4` | Optional `rpm` feature (`rpm source plug`) |
| RPM Hall Optocoupler Tap | `GPIO5` | Optional `rpm` feature (`rpm source sensor`) |
| Internal Test Pulse Out | `GPIO6` | Bench self-test (`pulse <hz>`) |
| Starter Relay (CH1) | `GPIO7` | Required output (via R1B MOSFET driver for 5 V relay board) |
| Pulse LED (optional) | `GPIO8` | Optional `led` feature |
| Local Stop Button (optional) | `GPIO9` | Optional `button` feature |
| Ignition / CDI Relay (CH2) | `GPIO10` | Required output |
| MAX6675 Thermocouple CS / SCK / SO | `GPIO11` / `GPIO12` / `GPIO13` | Optional `temp` feature (`3V3`, `GND`) |
| Wind Anemometer Pulse | `GPIO14` | Optional `wind` feature |
| Fuel Flow Pulse | `GPIO15` | Optional `flow` feature (conditioned 0–3.3 V) |
| HX711 Scale DT / SCK | `GPIO16` / `GPIO17` | Optional `fuel` feature |
| Throttle Servo PWM (50 Hz) | `GPIO18` | Required output (`1000–2000 µs` default) |

---

## 6. Serial Protocol & HTTP API

### Serial Console (`115200` baud, newline-terminated ASCII)
- Identify board role by sending `status`:
  - Control board replies with `[link] alive=... pending=...`, `[edge] ...` (or `[edge] nothing heard yet`), `[inputs] enabled=... cdi_switch=... starter_button=... knob=... knob_us=... knob_mv=... armed=...`.
  - Edge board replies with `[link]`, `[safety]`, `[relays]`, etc. (no `pending=`).
- Safe read-only commands: `status`, `help`, `link mac`.
- Pairing check/repair (if ESP-NOW MACs were wiped):
  1. Connect Edge on USB: `python3 scripts/stand.py console --board edge` → `link mac` (note `<EDGE_MAC>`).
  2. Connect Control on USB: `python3 scripts/stand.py console --board control` → `link mac` (note `<CTRL_MAC>`), then `link peer <EDGE_MAC>` and `save`.
  3. On Edge console: `link peer <CTRL_MAC>` and `save`.
- Enable physical control box inputs: `python3 scripts/stand.py send enable inputs` (and `save` to persist).

### Local HTTP API (`scripts/stand_web.py`, `127.0.0.1:8791`)
- `GET /state` — Current `StandView` JSON (`board`, `control_fresh`, `edge_alive`, `edge_heard`, `inputs_on`, `rocker`, `starter_button`, `knob`, `knob_us`, `knob_mv`, `knob_armed`, `outputs_enabled`, `session`, `notice`, etc.).
- `GET /sessions` — List of saved sessions in `logs/sessions/`.
- `GET /sessions/<id>` — Full JSON frames for Replay mode.
- `GET /sessions/<id>.csv` — CSV export.
- `POST /command` (requires header `X-Stand: 1`, JSON body):
  - Safe commands: `{"type":"stop"}`, `{"type":"reset"}`, `{"type":"recording","on":true|false}`, `{"type":"enable_inputs"}`.
  - Energizing commands (include `"at": <epoch_ms>`): `{"type":"ignition","on":bool,"at":...}`, `{"type":"crank","held":bool,"at":...}`, `{"type":"throttle","us":int,"at":...}`, `{"type":"relay_check","at":...}`.

---

## 7. Fast Triage Matrix

| Symptom | Check First | Root Cause & Fix |
|---|---|---|
| Missing new UI buttons (`Reset`, `Start/Stop Rec`) or clicks ignored | `diagnose` → check `git.head`, `dashboard.current`, and `running_dashboards` | Either repo wasn't pulled (`git fetch origin && git reset --hard origin/main`), an **old `stand.py` process is still running on port 8791** (close old terminal with `q` and relaunch), or browser cached old tab (`Ctrl/Cmd+Shift+R`). |
| `Control Board Unplugged` with USB plugged in | `diagnose` → `serial.ports` and `serial.warnings` | Charge-only cable; Linux user missing `dialout`/`uucp` group; wrong board (Edge plugged in alone); or another serial monitor (Arduino IDE / PlatformIO) holding the COM/`ttyACM` port open. |
| `Control Ready · Waiting for Edge` stays amber when Edge is powered | Check `link.peer` vs Edge's `link mac`, and check firmware versions | Edge unpowered, MAC peer mismatch (`link peer`), or Control and Edge flashed from different commits (25B/57B packet mismatch → flash both from the same commit). |
| Control Box Inputs don't react when flipping switch/knob | `GET /state` → check `inputs_on`, `knob`, `knob_mv` | If `inputs_on: false`, click `Enable Inputs` or send `enable inputs` + `save`. If `knob_mv` near 3300 mV, inspect 3-wire pot + 3.3 kΩ resistor on `GPIO4`. |
| `outputs not enabled` / relays don't respond | `GET /state` → `outputs_enabled` | Edge boots with outputs disarmed until `relay check` (temporary) or `relay ok` (persisted). Confirm stand is clear before enabling. |
| `knob not armed` | `GET /state` → `knob`, `knob_armed` | Safety interlock requires turning physical knob to `0%` (idle) once before opening throttle. |
| `Temp Warning` / `Open Probe` / `Unstable` | `GET /state` → `temp_state`, `temp_raw_celsius` | 3-second startup filter, disconnected K-type thermocouple, MAX6675 wiring on `GPIO11/12/13`, or thermocouple junction touching grounded engine metal. |
| `No module named ...` or Node missing error | `diagnose` → `dashboard` section | Python uses stdlib only (no `pip install` needed). If `dashboard/dist/index.html` is missing or stale without Node.js, restore `dashboard/dist/` from git (`git checkout -- dashboard/dist`). |

---

## 8. Build, Verify & Flash Commands

```shell
# Fast Python + Dashboard verification (after script or UI changes)
python3 -m py_compile scripts/stand.py scripts/stand_serial.py scripts/stand_web.py scripts/stand_view.py scripts/stand_sessions.py scripts/stand_temperature.py scripts/plant_bugs.py
(cd dashboard && npm run build)
python3 scripts/stand_web.py --stamp

# Full repository verification (host C++, mutation tests, both ESP32 builds, SVG compose, Python, dashboard)
bash scripts/check.sh

# Compile & flash BOTH ESP32-S3 boards (must be from the same commit!)
arduino-cli compile --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc --library firmware/core firmware/edge
arduino-cli upload -p <EDGE_PORT> --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc firmware/edge

arduino-cli compile --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc --library firmware/core firmware/control
arduino-cli upload -p <CTRL_PORT> --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc firmware/control
```
