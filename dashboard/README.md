# drone-engine-gcs

Single-screen, high-legibility Ground Control Station UI for a twin-cylinder gasoline drone engine test stand.

## Telemetry Coverage
- **RPM**: Radial tachometer (`0–10,000 RPM`), redline arc, Peak RPM.
- **Speed**: Ground/Air speed (`km/h` and `knots`) with 16-segment illuminated meter.
- **Temperature**: Cylinder Head Temperature (`°C`) with Green → Amber → Red thermal spectrum bar and fault detection.
- **Power**: CDI and servo supply voltages (`V`) with each rail's lowest reading over the last 10 seconds and over-range alerts.
- **Throttle**: Percentage (`%`), tick-ruler control slider, non-blocking `HW_KNOB` / `SW_OVERRIDE` switching.
- **Fuel**: Combines the optional pulse fuel flow sensor (`L/h`, `mL/min`, and millilitres used) and the optional tank scale (`g`, `%` with sight glass and low/critical markers at `≤25%` / `≤12%`). When the flow sensor is active its flow rate is shown as the headline (always taking precedence over flow derived from the scale), with scale level shown alongside only when the scale is also enabled; when both are off the card shows "Not fitted".
- **Wind Speed**: Ambient wind speed (`km/h` and `m/s`) with Calm/Breeze/Strong/High status; direction dial is shown when a direction sensor is present and hidden otherwise.
- **GPS**: Lock state, satellite signal bars, Latitude, Longitude, Altitude (`m`), and live heading compass.

## Run on the stand (no Node.js required)

A prebuilt copy of this page is committed in `dashboard/dist/`. From the repository root, run:

```shell
./start-dashboard.sh          # macOS / Linux
start-dashboard.bat           # Windows
python3 scripts/stand.py dashboard
```

That starts the stand's panel program and opens `http://127.0.0.1:8791/` using only Python 3 (no Node.js, no `npm install`, no internet connection required). The panel program is the only thing that talks to the control board over USB. The page reads `/state` and `/sessions` from it and posts commands to `/command`.

The page starts in **Live** when the panel program answers, and in **Demo** (the built-in simulator) when it does not. EMERGENCY STOP and Esc send a real stop in both.

In Live every number is what the engine board reports. Speed and GPS always show "Not fitted" because the stand has no such sensors. Power, wind and fuel show "Not fitted" whenever their features (`volts`, `wind`, `fuel`, `flow`) are switched off on the edge board, and never display invented numbers. The buttons do the same thing at the engine board as the rocker switch, the starter button and the knob, and those show up on the page when they are used.

## Work on the page (optional, requires Node.js)

Only needed if you edit files in `dashboard/src/`:

```shell
npm ci
npm run dev
```

`npm run dev` serves the page with hot reload on port 5173 and proxies `/state`, `/command`, and `/sessions` to a panel program running on port 8791. After editing, rebuild the committed static bundle from the repository root with:

```shell
python3 scripts/stand.py dashboard --rebuild
```
## Where the stand connects

- `src/telemetry/standTransport.ts`: reads the stand's state, turns it into a `TelemetrySnapshot`, and sends the page's commands. Fields the stand cannot measure are `null`.
- `src/telemetry/simulatedTransport.ts`: the Demo simulator.
- `src/telemetry/telemetryBus.ts`: the bus both feed. `window.espTelemetryBus` is still there for experiments.
- `scripts/stand.py` and `scripts/stand_web.py` in the repository root: the panel program and its small web server.
