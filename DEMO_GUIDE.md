# Live Demo & Bench Check Guide (With or Without Engine Board)

Plain-English checklist for checking your **Control Box inputs right now without the Engine Board**, running a **tabletop demo with Control + Edge (no engine)**, and resetting cleanly between runs.

---

## Before You Walk Into the Room (2 Minutes)

1. **Get the folder:** Download and unzip the repository from GitHub (or `git clone` it).
2. **Check Python 3:**
   - **Mac / Linux:** already installed.
   - **Windows:** install from https://www.python.org/downloads/ and check **"Add Python to PATH"**.
   - Nothing else needs to be installed (no Node.js, no `npm`, no `pip`, no internet).
3. **Launch the dashboard:**
   - **Windows:** double-click **`start-dashboard.bat`**
   - **Mac:** double-click **`Start-Dashboard.command`** (first time: right-click → **Open**, or run `./start-dashboard.sh` in Terminal)
   - **Linux:** run `./start-dashboard.sh`
4. Your browser opens **`http://127.0.0.1:8791/`**. Leave the small terminal window open while using it.

---

## Part 1 — Checking Your Control Box Right Now (NO Engine / Edge Board Needed)

You can test **every switch, button, and knob on your Control Box** right now with ONLY the Control ESP32-S3 plugged into your laptop:

1. Plug the **Control Board** into your computer with a **USB-C data cable** (not a charge-only cable).
2. Launch the dashboard. The top status bar will turn amber: **`Control Ready · Waiting for Edge`**.
3. Look at the **Control Box Inputs** box at the bottom-right of the screen (inside **Engine Controls**):
   - If it says **`Enable Inputs`**, click it once (or press `b` in the terminal).
   - **Flip the CDI rocker switch (`O` ↔ `I`):** the **`Rocker`** chip switches live between `O (OFF)` and amber `I (ON)`.
   - **Press and hold the Starter button:** the **`Start Btn`** chip lights up blue **`HELD`** while pressed and returns to `Up` on release.
   - **Turn the Throttle knob from 0% to 100%:** the blue bar, **`%`**, and live **`mV`** move smoothly. If it turns red **`Check knob wire`**, inspect the 3 knob wires and the 3.3 kΩ series resistor.
4. **When you later power on / plug in the Edge Board:** you do **not** need to restart, switch modes, or run any special check — the top bar automatically flips straight from `Control Ready · Waiting for Edge` to green **`Standby`** within 1–2 seconds.

---

## Part 2 — Tabletop Demo With Both Boards (No Engine)

1. Put the **CDI rocker at `O` (OFF)** and turn the **throttle knob down to `0%`**.
2. Plug in **Control Board USB** → laptop, and power **Edge Board** → second laptop USB port, power bank, or 5 V supply. *(Both USB cables can stay plugged into the same laptop in any order — the script automatically picks the Control Board and leaves the Edge USB port alone.)*
3. Wait 1–2 seconds for green **`Standby`**. If a yellow **`Enable Outputs`** button shows in the top bar, click it once (or press `e`).
4. **Demo sequence:**
   - **Ignition:** Flip physical CDI rocker `O → I` (or click **Ignition**). Show that flipping physical `O` always overrides the screen.
   - **Throttle:** With rocker at `I`, turn knob to **`0%` once** to arm it, then move the physical knob and drag the screen **Throttle** slider to show both stay in sync.
   - **Starter:** Hold the physical starter button or **Hold Start** on screen (drops automatically on release).
   - **Emergency Stop:** Click red **EMERGENCY STOP** or press **`Esc`**.
   - **Reset for next sanity check:** Click **`Reset`** in the top bar (or press **`r`** in the terminal) — sends `STOP`, zeroes the run timer, clears Peak RPM and trend graph, and re-syncs fresh status.
   - **Recording & CSV:** Recording starts automatically on connect. Click **`Stop Rec`** to finish and save a run cleanly, **`Start Rec`** to start a fresh recording, **`CSV`** to download the spreadsheet immediately, or **`Replay`** to play back saved sessions. *(Terminal shortcut: `c` toggles recording on/off.)*

---

## Part 3 — All Required Connections

### Control Board (ESP32-S3 — Remote Box, Card `K1`)
Only **3 inputs + USB cable** are needed:

| Part | Control ESP32-S3 Pin | Wiring |
|---|---|---|
| Computer link & power | USB-C port | USB-C **data** cable to laptop |
| **CDI Rocker Switch** | `GPIO12` + `GND` | One switch terminal → `GPIO12`, other terminal → `GND` |
| **Starter Button** (momentary) | `GPIO13` + `GND` | The two pins that close only while pressed → `GPIO13` and `GND` (leave 3rd pin empty on 3-pin modules) |
| **Throttle Knob** (`B10K` 10 kΩ pot) | `3V3`, `GPIO4`, `GND` | `3V3` → **3.3 kΩ resistor** (or 3× 1 kΩ in series) → pot end pin 1; pot middle wiper → `GPIO4`; pot end pin 3 → `GND` |

### Engine / Edge Board (ESP32-S3 — On the Stand)

**Minimum to test wireless link + outputs (no engine):**

| Part | Edge ESP32-S3 Pin | Wiring |
|---|---|---|
| Board power | USB-C port *or* `5V` + `GND` | Laptop USB, power bank, or 5 V step-down output |
| **Starter Relay (CH1)** | `GPIO7` + common `GND` | To starter relay channel IN1 (via R1B MOSFET driver for 5 V SONGLE module, or legacy R1 header) |
| **Ignition / CDI Relay (CH2)** | `GPIO10` + common `GND` | To ignition relay channel IN2 (same driver note as CH1) |
| **Throttle Servo** | `GPIO18` + common `GND` | Servo signal (orange) → `GPIO18`; servo power (red/brown) from dedicated 5 V step-down with shared `GND` |

**Optional stand sensors (not needed for a no-engine tabletop demo — dashboard cleanly shows `Not fitted` when off):**

| Sensor | Edge ESP32-S3 Pin | Wiring |
|---|---|---|
| **Temperature (MAX6675 + K-type probe)** | `GPIO12` (SCK), `GPIO11` (CS), `GPIO13` (SO) | `VCC` → `3V3`, `GND` → `GND`, K-type `+`/`-` → `T+`/`T-` |
| **RPM (CDI tach plug)** | `GPIO4` + `GND` | CDI yellow RPM wire through series resistor → `GPIO4`, brown → `GND` |
| **RPM (Hall sensor opto tap, optional)** | `GPIO5` + `GND` | Optocoupler `V1` → `GPIO5`, `G` → `GND` |
| **CDI & Servo Voltage dividers (0–25 V 5:1)** | `GPIO2` (CDI), `GPIO3` (Servo) | Screw `VCC` → rail being measured, header `S` → GPIO2/3, header `-` → `GND` (leave header `+` and screw `GND` empty) |
| **Wind Speed Anemometer** | `GPIO14` | `VCC` → `3V3`, `GND` → `GND`, signal → `GPIO14` |
| **Fuel Flow Sensor** | `GPIO15` | Conditioned 0–3.3 V pulse signal → `GPIO15`, `GND` → `GND` (see `docs/step-cards/flow-of05.svg` for OF05ZAT) |
| **Fuel Tank Scale (HX711)** | `GPIO16` (DT), `GPIO17` (SCK) | `VCC` → `3V3`, `GND` → `GND` |
| **Local Stop Button (optional)** | `GPIO9` + `GND` | Momentary button to `GND` |
| **Pulse LED (optional)** | `GPIO8` + `GND` | LED + resistor to `GND` |

---

## Normal Behavior Without an Engine & 5-Second Fixes

- **RPM is `0` and unplugged sensors say `Not fitted`:** normal — Live mode never invents fake numbers.
- **`Temp Warning` when Ignition is ON without a thermocouple connected:** intentional safety alert so you never run a real engine without a temperature sensor. Connect the K-type probe and after 3 seconds it reads room temperature (~25 °C) and clears.
- **Physical knob doesn't open throttle yet:** flip CDI rocker to `I` and turn knob to `0%` once to arm it.
- **Cable bumped / unplugged:** plug it back in — auto-reconnects within 2 seconds.
- **Want a clean restart between checks:** click **`Reset`** in the top bar (or press `r`).
- **Need an offline backup visual with no hardware:** click **`Demo`** in the top-left bar.

---

## AI Agent Debug Failsafe

If anything unexpected happens, run this single read-only command and paste the output into any AI coding agent (or open an AI agent directly in this folder — full debugging context is in **`AGENTS.md`** / **`CLAUDE.md`**):

```shell
python3 scripts/stand.py diagnose
```
