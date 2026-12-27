# Live Demo Guide (Control Box + Edge Board, No Engine)

This is the 1-page checklist for demonstrating the system on a table **without the engine** — just a laptop, the Control Box, and the Edge ESP32 board. No technical background or AI helper is needed.

---

## Before You Walk Into the Room (2 Minutes)

Do this once on the presentation laptop beforehand:

1. **Get the folder:** Download and unzip the repository from GitHub (or `git clone` it).
2. **Check Python 3:**
   - **Mac / Linux:** already installed.
   - **Windows:** install Python 3 from https://www.python.org/downloads/ and check **"Add Python to PATH"**.
   - Nothing else needs to be installed (no Node.js, no `npm`, no `pip`, no internet).
3. **Test-launch it once:**
   - **Windows:** double-click **`start-dashboard.bat`**
   - **Mac:** double-click **`Start-Dashboard.command`** (if Mac asks for permission the first time, right-click → **Open**, or run `./start-dashboard.sh` in Terminal)
   - **Linux:** run `./start-dashboard.sh`
4. Confirm your browser opens **`http://127.0.0.1:8791/`**.

---

## Setting Up on the Table (30 Seconds)

1. Put the **CDI rocker switch at `O` (OFF)** and turn the **throttle knob all the way down (0%)**.
2. Plug **both USB cables** in:
   - **Control Board (remote box)** → laptop USB port (must be a **data cable**, not a charge-only cable).
   - **Edge Board (engine board)** → another laptop USB port **or** a USB power bank / bench power supply.
   - *Order doesn't matter, and both boards can stay plugged into the same laptop at the same time — the program automatically finds the Control Board and ignores the Edge USB port.*
3. Launch **`start-dashboard.bat`** (Windows) or **`Start-Dashboard.command`** / **`./start-dashboard.sh`** (Mac/Linux).
   - Leave the small terminal window open in the background — it links the USB cable to the browser.
   - If you accidentally double-click the launcher twice, it simply re-opens your already-running dashboard safely.
4. Wait 1–2 seconds for the top status bar to turn green: **`Standby`**.

---

## Smooth Demo Flow for the Meeting

1. **Show Live Wireless Link (`Standby`)**
   - Point out that the laptop only talks to the Control Box over USB, and the Control Box talks to the Engine (Edge) Board over direct wireless radio (ESP-NOW — no Wi-Fi router, no internet).
   - If the yellow **`Enable Outputs`** button is showing in the top bar, click it once (or press `e` in the terminal) to enable the relays and throttle servo.

2. **Show Physical + Screen Sync (Ignition & Safety Authority)**
   - Flip the physical **CDI rocker switch from `O` to `I`**: the dashboard immediately switches to **Ignition On** (and the ignition relay/LED activates on the Edge Board).
   - Click **Ignition On** on the screen to turn ignition OFF while the switch is still at `I`: show that the software can safely hold ignition OFF until you either click Ignition again or cycle the physical switch `O → I`.
   - Flip the physical **CDI rocker back to `O`**: show that physical `O` always overrides the screen and blocks ignition on.

3. **Show Throttle Control (Physical Knob + Screen Slider)**
   - With the physical CDI rocker at **`I`**:
     - Turn the physical **throttle knob to `0%` once** to arm it (built-in safety so the engine can't jump open on startup).
     - Turn the physical knob up and down — watch the **Throttle** gauge, `%`, `µs`, and servo move live on screen.
     - Drag the **Throttle slider** on the screen — both knob and screen work seamlessly (whichever moved last takes control).

4. **Show Deadman Starter Control**
   - With Ignition ON, press and hold the **physical starter button** or **Hold Start** on screen — starter activates only while held and drops immediately on release (with automatic 0.7 s / 0.8 s failsafe drop if the screen ever freezes).

5. **Show Emergency Stop & Link-Loss Failsafe**
   - Click the red **EMERGENCY STOP** button (or press **`Esc`** on the keyboard): ignition cuts, starter cuts, throttle snaps to idle (`1000 µs`).
   - *(Optional impressive proof)* Unplug the Control Board USB or power off the Control Box: the Edge Board automatically drops everything to safe idle/off on its own, and plugging the Control USB back in automatically reconnects the dashboard in ~2 seconds with zero restart.

6. **Show Auto-Recording, Replay & Daylight Mode**
   - Toggle the **Sun / Moon** icon in the top bar to show bright outdoor Daylight mode.
   - Click **`Replay`** in the top-left bar to show that every run is automatically recorded and can be scrubbed back or exported to **CSV** (click **Auto-REC** in Live mode for instant CSV download).

---

## 3 Things That Are Completely Normal Without an Engine

- **RPM stays `0`**, and **Speed / GPS / unconnected sensors show `Not fitted`**: the dashboard never fakes numbers in Live mode.
- **`Temp Warning` when turning Ignition ON without a thermocouple attached:** this is intentional safety behavior — if the K-type temperature probe isn't connected, the system warns you before running an engine blind (while still letting you test ignition, starter, and throttle). If you connect the K-type probe to the Edge Board, it reads room temperature (~25 °C) after 3 seconds and clears the warning.
- **Physical knob won't move throttle until rocker is at `I` and knob touched `0%`:** safety interlock working as designed.

---

## 5-Second Recovery If Anything Glitches Live

| If you see this... | Do this (5 seconds) |
|---|---|
| **`Control Board Unplugged`** | Unplug and firmly replug the Control Board USB cable (make sure it's a data cable). It reconnects automatically within 2 seconds — no need to restart anything. |
| **`Engine Board Not Answering`** | Check that the Edge Board USB power LED is lit. Replug Edge USB power; link recovers automatically within 1–2 seconds. |
| **Terminal window accidentally closed** | Double-click `start-dashboard.bat` / `Start-Dashboard.command` again and refresh the browser tab. |
| **Physical knob not responding** | Flip CDI rocker to **`I`**, turn knob all the way to **`0%`** once, then turn it up. |
| **Hardware power unavailable / need backup visual** | Click **`Demo`** in the top-left corner of the dashboard to run the built-in full engine simulator. |
