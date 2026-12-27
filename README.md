<img src="assets/icon.svg" width="64" height="64" alt="">

# Ground Engine Automation Control Board

ESP32-S3 control and monitoring system for a two-stroke boxer-twin engine on a static test stand: ignition, starter cranking, throttle, RPM, cylinder head temperature, supply voltages, wind speed, fuel flow, and automatic session recording/replay — controlled by a wireless remote ESP32-S3 box and a local browser dashboard.

---

## Quick Start (Boards Already Flashed — 3 Steps)

> **Presenting without the engine (Control Box + Edge Board on a table)?** Read the 1-page [**Live Demo Guide (`DEMO_GUIDE.md`)**](DEMO_GUIDE.md) first.

If both ESP32-S3 boards are already flashed and paired, you do **not** need Arduino IDE, Node.js, `npm`, `pip`, external packages, accounts, or an internet connection.

### What you need on your computer
- **Python 3.8 or newer** (standard library only — zero packages to install)
  - **macOS / Linux:** usually preinstalled (`python3 --version`).
  - **Windows:** install from [python.org/downloads](https://www.python.org/downloads/) and check **"Add Python to PATH"**.
- Any modern web browser (Chrome, Edge, Firefox, or Safari).

### Step 1 — Get this folder on your computer
Clone the repository, or click **Code → Download ZIP** on GitHub and extract it anywhere.

```shell
git clone https://github.com/Skyoathzero/Ground-Engine-Automation-Control-Board.git
cd Ground-Engine-Automation-Control-Board
```

### Step 2 — Connect the hardware
1. Make sure the **physical CDI rocker switch is at `O` (OFF)**, the **throttle knob is turned all the way down (0% / idle)**, and any connected moving parts are clear.
2. Plug the **Control Board** (the remote box with the rocker switch, starter button, and throttle knob) into your computer with a **USB-C data cable** (avoid charge-only cables).
3. Power on the **Engine (Edge) Board** (either via a second USB port on the **same computer**, a USB power bank, or bench power). Both boards can stay plugged into the same computer at the same time — the program automatically finds the Control Board and leaves the Edge USB port alone. The two boards talk wirelessly over ESP-NOW with no Wi-Fi router needed.

### Step 3 — Launch the web dashboard
- **Windows:** Double-click **`start-dashboard.bat`**
- **macOS:** Double-click **`Start-Dashboard.command`** (or run `./start-dashboard.sh` in Terminal)
- **Linux:** Run `./start-dashboard.sh`
- **Direct command (any OS):**
  ```shell
  python3 scripts/stand.py dashboard
  ```

Your browser opens **`http://127.0.0.1:8791/`** automatically. The website is served from the prebuilt static bundle in `dashboard/dist/` using Python's built-in HTTP server — **no build step, no Node.js, works 100% offline**. If you accidentally launch it twice, it safely re-opens your already-running dashboard instead of fighting over the USB port.

> **Want to test the website before plugging in any hardware?** Run the same command without any boards plugged in and click **Demo** in the top-left bar to try the built-in simulator.
---

## Complete Operator Guide

### 1. System Overview

```text
[Computer Browser: http://127.0.0.1:8791/]
                 ↕  HTTP (localhost only)
       [scripts/stand.py  (Python 3 stdlib)]
                 ↕  USB Serial (115200 baud)
          [Control ESP32-S3]  ← physical CDI rocker, starter button, throttle knob
                 ↕  ESP-NOW 2.4 GHz wireless link (no router)
       [Engine / Edge ESP32-S3]  → ignition relay, starter relay, throttle servo, sensors
```

- **One bridge:** `scripts/stand.py` is the only program talking to the Control Board over USB. Keep its terminal window open while running the stand.
- **Physical + Web + Keyboard all stay in sync:** Flipping the physical rocker switch, pressing the physical starter button, turning the throttle knob, using the web dashboard, or pressing keys in the terminal panel all operate the same state on the Engine Board, and every change immediately appears on screen.
- **Loss-of-link protection:** If the Control Board is unplugged or loses power, the Engine Board automatically stops on its own.

### 2. Pre-Run Safety Checklist

Before every run:
1. Verify propeller/load clearance and confirm the test stand is mechanically secured.
2. Confirm the **starter hardware arm/disconnect switch** is OFF until ready to crank.
3. Confirm the **physical CDI rocker switch is at `O` (OFF)** and the **throttle knob is at `0%` (idle)**.
4. Start the dashboard (`./start-dashboard.sh` or `start-dashboard.bat`) and verify the top status banner shows **`Standby`** (Control Board connected + Engine Board answering).
5. Verify your **stop paths** work:
   - Red **EMERGENCY STOP** button in the web header (or **`Esc`** key in the browser)
   - **`x`** key (or **`q`** to stop and quit) in the terminal panel
   - Physical **CDI rocker switch → `O`**
   - Physical hardware power/fuel cutoffs (**never** rely on software or USB alone as an electrical disconnect)

### 3. Understanding the Top Status Banner

| Banner Status | Meaning | What to Do |
|---|---|---|
| **Control Board Unplugged** | No Control ESP32-S3 detected on USB | Plug the Control Board into USB with a data cable; auto-connects within 2 seconds |
| **Control Board Silent** | USB port opened, board not replying | Check you plugged in the Control Board (not Edge); unplug/replug USB |
| **Engine Board Not Answering** | Control Board is connected, no wireless packets from Edge | Power on the Engine Board and keep boards within radio range |
| **Standby** | Link healthy, ignition off, ready | Check whether the yellow **Enable Outputs** button is visible |
| **Ignition On** | Engine Board reports ignition relay ON | Ready to crank with **Hold Start**, physical starter button, or `SPACE` |
| **Starter Cranking** | Starter relay active | Release as soon as engine fires |
| **Engine Turning** | Engine spinning with RPM protection OFF | Edge reports RPM for monitoring only; does not auto-cut on RPM |
| **Engine Running** | Engine running with RPM protection ON | Monitor RPM, Temp, Power, and Fuel cards |
| **Temp Warning** | Overheat, open probe, or unstable thermocouple reading | Stop engine and inspect thermocouple probe and wiring |
| **Emergency Stopped** | STOP latched | Verify stand is safe, return throttle to idle, then reset/re-enable ignition |

### 4. Starting, Controlling, and Stopping the Engine

#### Enabling outputs (when required)
If the yellow **Enable Outputs** button appears in the header (or the terminal says `outputs not enabled: press e`), the Engine Board booted with relays and servo safely disabled.
1. Make sure loads are clear and rocker is at `O`.
2. Click **Enable Outputs** (or press **`e`** in the terminal). This sends `relay check`. **No relay should click.**

#### Ignition (CDI rocker switch is the boss)
- **Rocker at `O` (or wire disconnected):** Ignition stays OFF regardless of web or keyboard commands. Starter and throttle knob are blocked.
- **Rocker at `I`:** Ignition is requested ON automatically.
- **Stopping from screen/keyboard while rocker is at `I`:** Clicking **Ignition On**, **EMERGENCY STOP**, pressing `Esc`, or pressing `x` switches ignition OFF and **holds it OFF** until you either click **Ignition** again, press `i`, or flip the physical rocker to `O` and back to `I`.

#### Starter cranking (deadman hold)
- Hold the **Hold Start** tile on the dashboard, hold **`SPACE`** in the terminal, or hold the **physical starter button**.
- **Safety release:** The starter cannot get stuck ON if the browser freezes or closes — the page sends a heartbeat 5×/second, the panel releases 0.7 s after the last heartbeat, and the Control Board releases 0.8 s after the last repeat. Letting go stops only the starter and leaves ignition ON.

#### Throttle (knob + slider + keys)
- **Last-moved-wins:** Turning the physical knob sends its position; dragging the **Throttle** slider (or pressing `+`, `-`, `0`) holds that command until the physical knob moves again.
- **Knob arming:** After power-up or ignition-off, the physical knob must be turned down to **0% (idle)** once before it will open the throttle (`knob not armed: turn it to the bottom once`).
- **Broken-wire protection:** If the knob wire opens near 3.3 V, the firmware automatically commands idle.

#### Stopping the engine
- Click **EMERGENCY STOP** or press **`Esc`** in the browser (works even in Demo mode and immediately sends `stop` to the real stand).
- Or press **`x`** in the terminal panel (`q` sends `stop` and exits cleanly).
- Or flip the physical **CDI rocker switch to `O`**.

### 5. Reading the Dashboard Cards

- **RPM:** Radial tachometer (`0–10,000 RPM`), peak RPM tracker (click reset to clear), and engine phase. When RPM protection (`edge guard`) is OFF, a spinning engine is labeled **`Turning`** instead of `Running`.
- **Fuel:** Shows the pulse fuel flow sensor (**`L/h`**, **`mL/min`**, and cumulative **`used mL`**) when enabled, and optional tank weight/level (**`g`**, **`%`**) if a load-cell scale is fitted. Shows **"Not fitted"** when disabled.
- **Temperature:** Cylinder head temperature (`°C`) from the MAX6675 K-type thermocouple.
  - Uses a **3-second stability check** at startup and after any dropout; a jump of ≥20 °C within 1 second marks the signal unstable and restarts the 3-second wait.
  - **Raw temp** remains visible alongside the filtered reading. A high raw reading still warrants stopping and checking the probe.
  - A zero reading (`0 °C`) is treated as unavailable.
- **Power:** CDI and servo rail voltages (`V`) plus each rail's lowest voltage seen over the last 10 seconds and over-range alerts. Shows **"Not fitted"** when `volts` is disabled.
- **Throttle:** Commanded servo pulse width (`1000–2000 µs`), percentage (`0–100%`), and interactive slider.
- **Wind, Speed, GPS:** Wind shows **`km/h`** and **`m/s`** when enabled; Speed and GPS show **"Not fitted"** on the static stand. No invented numbers are ever shown in Live mode.
- **Sun / Moon button:** Switches between Dark indoor mode and high-contrast **Daylight** outdoor mode.

### 6. Start / Stop Recording, Reset, Replay, and CSV Export

Every live session starts recording **automatically** when a board connects, and you have full 1-click control from the top bar:
- **Start Rec / Stop Rec:** Click **`Stop Rec`** to finish and save the current run cleanly (or **`Start Rec`** to start a fresh recording session). Terminal shortcut: **`c`**.
- **Download CSV:** Click **`CSV`** in the header anytime to download the active or most recent recording as a spreadsheet.
- **Sanity Reset:** Click **`Reset`** in the header (or press **`r`** in the terminal) to send `STOP`, zero the run timer, clear Peak RPM and the trend chart, and start a clean fresh check.
- **Session files:** Saved to `logs/sessions/session-YYYYMMDD-HHMMSS.jsonl` (5 Hz while Engine Board is live, 1 Hz while idle) + `.meta.json` summary, plus event log in `logs/stand-YYYYMMDD.log`.
- **Replay past runs:** Click **`Replay`** in the top-left mode switch:
  - Choose any saved session from the dropdown (newest first, showing duration, Peak RPM, and fuel used).
  - Play/Pause, scrub the timeline, step **`-5 s` / `+5 s`**, change speed (**`0.5×`**, **`1×`**, **`2×`**, **`4×`**), or click **Download CSV** for that session.
  - Replaying older recordings automatically applies the temperature stability filter without overwriting original files.

### 7. Terminal Panel Keys & Command-Line Reference

While `start-dashboard.sh` / `start-dashboard.bat` / `Start-Dashboard.command` / `python3 scripts/stand.py dashboard` is running, the terminal window also accepts instant single-key commands (no Enter needed):

| Key | Action |
|---|---|
| `i` | Toggle ignition ON / OFF (acts only on a fresh report from the Engine Board) |
| hold `SPACE` | Crank starter while held; release stops starter and leaves ignition ON |
| `+` / `-` / `0` | Throttle +5%, −5%, or 0% (idle) |
| `x` | **STOP:** ignition off, starter off, throttle idle |
| `e` | Enable engine outputs now (`relay check`) |
| `s` | Switch on Edge RPM + temperature sensors over radio and save |
| `b` | Toggle physical control-box inputs (rocker, starter button, knob) ON / OFF |
| `c` | Start or stop session recording |
| `r` | Reset to initial state (`STOP`, zero timer, fresh status check) |
| `d` | Open the web dashboard in your browser again |
| `:` | Type any raw board command (e.g. `status`, `edge flow zero`, `edge enable volts`) |
| `?` | Show full key help and relay/flow safety checks |
| `q` | Send **STOP** and quit cleanly |
#### Helpful CLI commands

```shell
# Detect which USB ports have the Control and/or Edge boards connected
python3 scripts/stand.py list

# Print a complete read-only hardware + software debug report (safe to paste to an AI agent; full AI context is in AGENTS.md)
python3 scripts/stand.py diagnose

# Start dashboard without auto-opening a browser tab (great for headless use)
python3 scripts/stand.py dashboard --no-browser

# Use a specific port or web port
python3 scripts/stand.py dashboard --port /dev/ttyACM0 --web-port 9000
python3 scripts/stand.py dashboard --port COM4

# Terminal-only panel (still serves web UI on 127.0.0.1:8791 unless --web-port 0)
python3 scripts/stand.py

# Send a single command to the Control Board
python3 scripts/stand.py send status
python3 scripts/stand.py send stop

# Open a direct interactive USB console to the Engine (Edge) Board (when Edge is on USB)
python3 scripts/stand.py console --board edge
```

### 8. Troubleshooting (No AI Agent Needed)

| Symptom | Likely Cause | Fix |
|---|---|---|
| **"Control Board Unplugged"** even though USB is connected | Charge-only USB cable, wrong board plugged in, or OS port permission | 1. Run `python3 scripts/stand.py list`.<br>2. Swap to a known **USB data cable**.<br>3. On **Linux**, if you see `Permission denied on /dev/ttyACM0`, add your user to the `dialout` group (`usermod -aG dialout $USER` with root privileges), then log out and back in.<br>4. On **Windows**, check Device Manager → **Ports (COM & LPT)** and pass `--port COMx` if needed. |
| **"Only this is on USB: ... (edge)"** | You plugged the Engine (Edge) Board into the computer instead of the Control Board | Unplug the Edge Board from the computer, power it on the stand, and plug the **Control Board** into the computer USB port. |
| **"Engine Board Not Answering"** | Edge Board unpowered, out of range, or boards lost ESP-NOW pairing | 1. Confirm Edge Board power LED is ON and within a few metres.<br>2. If pairing was wiped, plug Edge into USB and run `python3 scripts/stand.py console --board edge`, type `link mac` (note its MAC address). Then plug Control into USB, run `python3 scripts/stand.py console --board control`, type `link mac` (note Control MAC) and `link peer <EDGE_MAC>`. Finally set `link peer <CONTROL_MAC>` and `save` on Edge. |
| **Ignition won't turn on / "Rocker to I first"** | Physical CDI rocker is at `O`, or ignition is held off after a previous STOP | Flip physical rocker to **`I`**. If it was already at `I` when STOP happened, click **Ignition**, press `i`, or flip rocker `O → I`. |
| **"knob not armed: turn it to the bottom once"** | Safety interlock requires knob at idle before opening throttle | Turn the physical throttle knob all the way down to **0%**, then turn it up. |
| **"BROKEN WIRE range, check the three knob wires"** | Knob voltage reading is near 3.3 V (open ground or wiper wire) | Stop and inspect the 3 potentiometer wires and series resistor on Control Board pin 4 (`K1`). |
| **"outputs not enabled: press e"** | Engine Board booted with outputs safely released (`relay ok` not saved) | With stand safe and loads clear, click **Enable Outputs** or press **`e`**. |
| **"starter locked: cut the edge's power to reset"** | Max failed crank attempts reached (only when `edge tries > 0`) | Power-cycle the Engine Board to reset the starter lock. |
| **Port 8791 already in use** | Another copy of `stand.py` is already running | Close the other terminal window, or let `stand.py` auto-pick the next port (`8791–8800`), or pass `--web-port 9000`. Check the printed `Dashboard: http://127.0.0.1:...` line. |
| **Temperature says `Checking`, `Unstable`, or `Open Probe`** | Startup 3 s stability filter, loose K-type thermocouple, or probe touching grounded engine metal | Wait 3 seconds after connect. If it stays open/unstable, inspect MAX6675 wiring (pins 11/12/13) and make sure the thermocouple junction is not shorting to grounded engine metal. |
| **Windows: `start-dashboard.bat` says Python not found** | Python 3 is not installed or not in `PATH` | Install Python 3 from [python.org/downloads](https://www.python.org/downloads/), tick **"Add Python to PATH"**, and double-click `start-dashboard.bat` again. |

---

## Hardware Wiring, Controls & Sensor Calibration Reference

> Printed/HTML wiring manuals and step cards live in `docs/step-cards/`:
> - English complete manual: `docs/step-cards/manual.pdf` / `docs/step-cards/manual.html`
> - Indonesian complete manual: `docs/step-cards/panduan-rakit.pdf` / `docs/step-cards/panduan-rakit.html`
> - Quick build guides: `build-relay.html`, `build-servo.html`, `build-sensor.html`, `build-monitoring.html`, `build-control.html`, `build-temperature.html`

### Buttons and knob on the Control Board

Card `K1` wires a CDI rocker switch, starter button, and throttle knob to the Control Board:
- **GPIO12:** CDI rocker switch (`I` / `O`)
- **GPIO13:** Starter momentary button (use the two pins that close only while pressed, wired to GPIO13 and `G`; leave third pin empty)
- **GPIO4:** 10 kΩ (`B10K`) potentiometer wiper (one end to `3V3` through a 3.3 kΩ–10 kΩ resistor — the stand uses three 1 kΩ in series with `knob full 2600` — other end to `G`)

Starter limits and RPM guard live on the Edge Board and can be adjusted by radio from the Control Board console (or `:` in the panel):

```text
edge crank 30      # longest crank in seconds, 1 to 120
edge rest 0        # rest between cranks in seconds, 0 to 60
edge tries 0       # failed cranks before starter locks (0 = never, up to 50)
edge guard off     # off: RPM is displayed only; on: auto-release starter & overspeed/loss cut
```

If enabling `edge guard on`, set the engine speed limits first on the edge console with `limit caught|soft|hard <rpm>`.

Control Board input setup commands:

```text
enable inputs      # start reading rocker, starter button, and knob
status             # [inputs] line shows buttons, knob_mv, and armed state
knob full 2200     # knob reading for full throttle (1000..2600 mV in steps of 100)
knob idle 1100     # knob width below this counts as idle (1010..1500 us)
save               # keep inputs enabled at every power-up
```

Set `knob full` slightly below `knob_mv` at full knob travel (about 2400 mV with a 3.3 kΩ series resistor, so 2200 fits; below 3.3 kΩ the top of travel can reach the broken-wire threshold). The rules are laws O1–O23, V1–V5, and H1–H3 in `docs/laws.md`.

#### Match potentiometer travel to fuel-lever angle (offline)

The potentiometer senses the controller knob, **not the lever**. The standard curve requests 18% of the servo pulse span halfway through the knob's usable range. If the mechanism does not reliably return to physical idle at 1000 µs, inspect servo supply, orientation, stops, and linkage before using a matched profile.

With the engine isolated from fuel, ignition, and starter power, measure knob voltage (`mV`) and corresponding servo pulse (`µs`) at three matching angle marks: closed, intermediate, and end of travel. On the **Control Board alone**, before the edge connects, with inputs enabled, rocker off, starter released, and knob at idle:

```text
knob match <idle_mV> <mid_mV> <mid_us> <end_mV> <end_us>
```

Constraints: `idle_mV >= 150`, strictly increasing voltages up to `2700 mV`, strictly increasing pulses from `1000 µs` up to `2000 µs` (≤ 2 µs/mV), `mid_us` above idle threshold. Saved separately and active after reboot (`lever=matched` in `status`). Restore the standard curve offline with `knob match clear` + reboot. An unreadable or invalid profile disables the knob.

### Temperature sensor on the Edge Board

K-type thermocouple via MAX6675 wired to Edge Board pins **`GPIO12` (`SCK`)**, **`GPIO11` (`CS`)**, and **`GPIO13` (`SO`)** (monitoring only; off at boot until enabled and saved):

```text
enable temp        # sample MAX6675 every 250 ms (or `edge enable temp` from control)
status             # [temp] enabled=<0|1> state=<none|ok|open|stale> c=<deg> raw=0x<hex> pins=12,11,13
save               # persist across power-up (or `edge save` from control)
```

### Supply voltage, wind, fuel scale, and fuel flow sensors on the Edge Board

All monitoring-only (never alter ignition, starter, or throttle; start disabled until enabled and saved). See cards `V1`, `W1`, `F2`, and optional `F1` in `docs/step-cards/build-monitoring.html` and "Stand sensor laws" in `docs/laws.md`.

| Reading | Edge Pin | Wiring |
|---|---|---|
| CDI supply voltage | `GPIO2` | 0–25 V 5:1 divider: screw `VCC` to positive lead, header `S` → GPIO2, header `-` → `G`, leave header `+` and screw `GND` empty |
| Servo supply voltage | `GPIO3` | Same 0–25 V 5:1 divider: screw `VCC` to positive lead, header `S` → GPIO3, header `-` → `G`, leave header `+` and screw `GND` empty |
| Wind speed | `GPIO14` | Pulse anemometer: `VCC` → `3V3`, `GND` → `G`, signal → GPIO14 |
| Fuel flow | `GPIO15` | Qualified 3.3 V pulse input only (for AICHI OF05ZAT see F2B below, not generic F2) |
| Fuel mass (HX711) | `GPIO16`, `GPIO17` | HX711 amplifier: `VCC` → `3V3`, `GND` → `G`, `DT` → GPIO16, `SCK` → GPIO17 |

Control Board console commands (drop the `edge ` prefix when connected directly to Edge USB):

```text
edge enable volts|wind|fuel|flow
edge disable volts|wind|fuel|flow
edge wind factor <1..65535>         # 0.1 mm of wind per pulse (default 875)
edge flow factor <1..65535>         # pulses per litre (up to 10000000 on edge USB console)
edge flow zero                      # reset cumulative fuel used counter
edge flow measured <1..65535>       # calibrate pulses/L from mL passed since flow zero
edge fuel empty                     # store empty-tank scale count
edge fuel weight <grams>            # calibrate counts/kg with known weight on empty tank
edge fuel full                      # store current mass as 100% tank level
edge save                           # save enabled sensor profile for power-up
```

If the CDI voltage divider is tapped after the ignition relay, CDI voltage reads `0 V` while ignition is off.

### Replacement hardware bench notes (SONGLE SLA-05VDC & AICHI OF05ZAT)

The legacy relay module and generic flow sensor drawings are **not** pinout references for these replacements. [R1B: 5 V relay driver](docs/step-cards/relay-5v.svg) and [F2B: OF05 interfaces](docs/step-cards/flow-of05.svg) show conditional bench circuits, not a verified harness.

**Before powering or rewiring:** isolate starter, CDI, and relay supplies, disarm the starter, disconnect the servo linkage, and keep the remote off. A saved `relay ok` enables outputs at boot, and the previous relay once closed with the ESP unpowered. Never rely on software or USB removal as an electrical disconnect.

- **SONGLE SLA-05VDC-SL-C:** Isolate the old 12 V `JD-VCC` branch at its source. Keep `GPIO7` for starter CH1 and `GPIO10` for ignition CH2. R1B assumes two verified low-trigger inputs with inverting drivers, not a direct GPIO connection. With relay power disconnected, inspect `status` on the edge USB console, run `disable ign` and `disable starter`, then **only for that verified inverting interface** run `relay level high` (which clears prior approval). Verify `active_level`, `check_passed=0`, `check_running=0` before connecting drivers. Test contacts with dummy loads across power sequencing, reset, unplug, STOP, and link loss before running `relay check` and `relay ok`.
- **AICHI OF05ZAT:** Confirm the exact suffix and cable continuity against the [Aichi specification](https://www.aichitokei.net/wp/wp-content/uploads/FZ01-359B1_spec.pdf) and [handling manual §3](https://www.aichitokei.net/wp/wp-content/uploads/of-z_7178-471-4_en_manual.pdf). Select one F2B circuit and scope the conditioned 0–3.3 V signal before connecting `GPIO15`. Keep out of petrol/2T service pending material, atmosphere, and pressure-drop qualification. On the **edge USB console**, use `flow clear` to wipe an old factor, `enable flow` + `flow zero`, collect a measured sample, preview with `flow check <mL>` (OEM nominal 0.46 mL/pulse ≈ 2,174 pulses/L), verify independently, then save with `flow factor <pulses/L>` and `save`.

---

## Optional: Developer & Reflashing Reference

*Skip this entire section if your boards are already flashed and you only need to operate the stand.*

### Repository layout

| Path | What it is |
|---|---|
| `start-dashboard.sh` / `start-dashboard.bat` | One-command / double-click dashboard launchers (macOS, Linux, Windows) |
| `scripts/stand.py` | Main USB panel & web bridge (Python 3 standard library only) |
| `scripts/stand_serial.py` | Cross-platform USB serial & terminal layer (macOS, Linux, Windows — zero pip packages) |
| `scripts/stand_web.py` | Localhost HTTP server serving `dashboard/dist/`, `/state`, `/command`, `/sessions` |
| `scripts/stand_sessions.py` | Automatic JSONL session recorder, replay loader, and CSV exporter |
| `scripts/stand_temperature.py` | 3-second thermocouple stability filter |
| `dashboard/dist/` | Prebuilt static web dashboard (committed so end users never need Node.js) |
| `dashboard/src/` | React + TypeScript + Vite source for the dashboard |
| `firmware/core` | Hardware-independent C++: engine safety sequencer, ESP-NOW protocol, pulse meter, knob curve |
| `firmware/edge` | ESP32-S3 sketch for the Engine (Edge) Board |
| `firmware/control` | ESP32-S3 sketch for the Control (Remote) Board |
| `tla/` | TLA+ formal models of the safety sequencer, link, operator controls, and thermocouple filter |
| `docs/laws.md` | System safety laws, proof labels, open holes, and assumptions |
| `docs/step-cards/` | Wiring diagrams, interactive step cards, and EN/ID printable PDF manuals |
| `scripts/check.sh` | Full local verification script (host C++ mutations, both ESP32 builds, Python compile, dashboard build) |

### Editing and rebuilding the web dashboard (requires Node.js)

If you modify files in `dashboard/src/`:

```shell
# Live hot-reload dev server on http://127.0.0.1:5173 (run stand.py in another terminal)
cd dashboard && npm ci && npm run dev

# Rebuild the committed prebuilt static bundle in dashboard/dist/
python3 scripts/stand.py dashboard --rebuild
```

### Building and flashing firmware (requires `arduino-cli` + ESP32 core)

Both `firmware/edge` and `firmware/control` must always be flashed from the same commit so the 57-byte radio telemetry frame matches.

```shell
# Run all local verification checks
bash scripts/check.sh

# Compile & upload Engine (Edge) Board
arduino-cli compile --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc --library firmware/core firmware/edge
arduino-cli upload -p <port> --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc firmware/edge

# Compile & upload Control (Remote) Board
arduino-cli compile --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc --library firmware/core firmware/control
arduino-cli upload -p <port> --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc firmware/control
```

A blank board that has never run this firmware needs `BOOT` held while tapping `RESET` before the first upload, then one `RESET` tap after upload.
