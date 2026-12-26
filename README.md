<img src="assets/icon.svg" width="64" height="64" alt="">

# MilitaryDroneAdapt

ESP32 control for a two-stroke boxer-twin engine on a static test stand: start, stop, throttle and RPM, with a second ESP32 as the remote.

## Replacement hardware

The original relay module and generic flow sensor are **not** pinout references for these replacements. [R1B: 5 V relay driver](docs/step-cards/relay-5v.svg) and [F2B: OF05 interfaces](docs/step-cards/flow-of05.svg) show conditional bench circuits, not a verified harness. Other sensors, control board, servo wiring and radio format stay unchanged.

**Before powering or flashing:** isolate starter, CDI and relay supplies, disarm the starter, disconnect the servo linkage and keep the remote off. A saved `relay ok` can enable outputs at boot, and the previous relay once closed with the ESP unpowered. Never rely on software or USB removal as the disconnect.

### SONGLE SLA-05VDC-SL-C

Isolate the old 12 V `JD-VCC` branch at its source. Verify module supply polarity, converter capacity with both relays on, separate branch protection, signal COM, input current, OFF bias and S1/S2 settings. Identify COM/NO contacts by function, not screw position. Retain the existing protected loads and arm switch. The 30 A marking does not rate the assembly for starter motor current.

Keep GPIO7 for starter CH1 and GPIO10 for ignition CH2. R1B assumes two verified low-trigger inputs with inverting drivers, not a direct GPIO connection. With relay power disconnected, run `python3 scripts/stand.py console --board edge`, record `status`, then `disable ign` and `disable starter`. **Only for that verified interface**, `relay level high` sets the ESP side and invalidates prior approval even if unchanged. Check `active_level`, `check_passed=0` and `check_running=0` before connecting the driver. If a write fails, keep everything isolated.

With dummy loads only, verify neither contact closes on power sequencing, reset, unplug or disconnected signal wires. `relay check` immediately enables both channels and servo. Check measured contacts, mapping, release, STOP and link loss, not just LEDs. `relay ok` persists approval; only after successful checks, repeat the isolated power tests.

### AICHI OF05ZAT

The visible label lacks the output suffix. Do not plug the yellow lead into GPIO15 by colour. Confirm the exact model and cable continuity using the [specification](https://www.aichitokei.net/wp/wp-content/uploads/FZ01-359B1_spec.pdf) and [handling manual §3](https://www.aichitokei.net/wp/wp-content/uploads/of-z_7178-471-4_en_manual.pdf). Select **one** F2B circuit and scope the conditioned 0–3.3 V signal before connecting GPIO15. Verify one falling edge per pulse and no counts with relay switching alone.

No petrol/2T approval is established for this meter, tubing, fittings or seals. It is not explosion-proof. Keep it out of fuel service pending material, atmosphere and pressure-drop qualification. For a compatible nonflammable bench fluid, keep the nameplate vertical, arrow downstream, no trapped air. Accuracy depends on viscosity.

In the **edge USB console**, not the control panel:

1. Record `status` including the previous `per_litre`. `flow clear` explicitly removes the stored factor without clearing the counter. Do not use the old factor on a different meter.
2. `enable flow`, then `flow zero` immediately before collecting a measured sample. `status` shows total pulses and the last completed five-second window, even before calibration. Zero pulses cannot distinguish a broken wire from no flow.
3. Stop flow and use `flow check 500` only for an actual 500 mL sample (otherwise substitute mL). This previews the candidate without writing. The OEM nominal 0.46 mL/pulse predicts about 1,087 pulses and 2,174 pulses/L, not a default or proof of identity.
4. Repeat from zero independently. Use `flow factor <verified pulses/L>` to store the selected factor. Verify another measured volume against `used_ml`. `flow zero` clears cumulative volume only; wait a full new window for a settled rate. `save` writes the entire enabled sensor profile, not just flow.

The existing control panel, dashboard and CSV use the same flow fields. No change to the controller or pairing is required for a prototype already on the 57-byte format.

## Layout

| Path | What it is |
|---|---|
| `firmware/core` | Hardware-independent C++: engine safety sequencer, link protocol, pulse meter |
| `firmware/edge` | Sketch for the board on the engine |
| `firmware/control` | Sketch for the remote board |
| `tla` | TLA+ models of the safety sequencer and the link, with planted-bug files |
| `docs/laws.md` | Every law, its proof label, the open holes and the assumptions |
| `scripts/check.sh` | The local checks: host compile, both firmware builds, both models and their mutations |

## Build and flash

```shell
bash scripts/check.sh
arduino-cli compile --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc --library firmware/core firmware/edge
arduino-cli upload -p <port> --fqbn esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc firmware/edge
arduino-cli monitor -p <port> -c baudrate=115200
```

Use `firmware/control` in place of `firmware/edge` for the remote board. A board that has never run this firmware needs BOOT held while RESET is tapped before the first upload, and one RESET tap after it.

## Testing by hand

```shell
python3 scripts/stand.py                         # the panel: the whole stand on one screen
python3 scripts/stand.py dashboard               # the panel, and the dashboard built and opened in the browser
python3 scripts/stand.py send ign on             # one command
python3 scripts/stand.py list                    # which boards are plugged in
python3 scripts/stand.py console --board edge    # plain console on the edge board, when it is on USB
```

It finds the board by itself and needs nothing installed beyond Python 3. The dashboard also needs Node.js, once, to be built.

The panel shows what the edge reports (ignition, starter, throttle, RPM, pulse count, temperature) and the control board's knob and buttons, and takes single keys:

| Key | What it does |
|---|---|
| `i` | ignition on, or off if the edge reports it on |
| hold SPACE | crank while held; letting go stops the starter and leaves ignition on |
| `+` `-` `0` | throttle 5 percent up, 5 percent down, idle |
| `x` | STOP: ignition off, starter off, throttle idle |
| `e` | enable the edge's outputs (`relay check`) |
| `s` | switch the edge's RPM and temperature reading on by radio, and save them |
| `b` | knob, CDI switch and starter button on or off (leave them on; off is for bench tests) |
| `d` | open the dashboard in the browser; its address is always on the panel's third line |
| `:` | type any board command |
| `?` | the key list and the relay wiring checks |
| `q` | STOP, then quit |

The panel looks for an unplugged control board every two seconds. `i` acts only on a fresh report from the edge. The keys, dashboard and physical controls work at the same time. Reported output states are not contact feedback; press `?` for wiring precautions.

## Dashboard in the browser

`dashboard/` is the screen from `cloudydog67/drone-test` (copied at its commit `62ed64f`), connected to the stand. `python3 scripts/stand.py dashboard` builds it when its sources changed, starts the panel and opens `http://127.0.0.1:8791/`. The plain panel serves the same page whenever it runs.

The panel program is the only thing that talks to the control board. The page reads `/state` from it a few times a second and posts commands to `/command`; both answer only to this computer. The page starts in Live when the panel program answers and in Demo (its built-in simulator) when it does not. EMERGENCY STOP and the Esc key send a real `stop` in both.

| On the screen | Is | Same as |
|---|---|---|
| EMERGENCY STOP, Esc | `stop`: ignition off, starter off, throttle idle. It holds until the next ignition on. | `x` |
| Ignition tile | ignition off, and on again, while the CDI switch is at `I` | `i` |
| Hold Start tile | cranks while it is held | SPACE, the starter button |
| Throttle slider | sets the throttle | `+` `-`, the knob |
| Enable Outputs (shown only when needed) | `relay check` | `e` |

Everything on the screen shows what the edge reports, so a flip of the rocker, a press of the starter button or a turn of the knob shows up there as well. Speed and GPS say "Not fitted": the stand has no such sensors. Power, fuel and wind also say "Not fitted" while their features are switched off on the edge board, and the page shows no invented numbers in Live. With the RPM protection off the page says so and calls a moving engine "Turning", because the edge does not judge the engine as running then.

The starter cannot be left cranking by a stuck page or a dead program: the page repeats "held" five times a second, the panel program lets go 0.7 s after the last one, and the control board lets go 0.8 s after the panel program's last repeat.

The packages the dashboard came with stay: React, Vite and TypeScript to build the page, recharts for the graph, lucide-react for the icons. Rewriting the page without them would be a rewrite of the dashboard. `clsx` was replaced by four lines of our own.

## Buttons and knob on the control board

Card K1 wires a CDI rocker switch, a starter button and a throttle knob to the control board: pin `12` CDI switch, pin `13` starter button, pin `4` knob. They are off at power-up unless saved as on. The starter button is a three-pin button module: the two pins that a beeper joins only while the button is pressed go to pin `13` and `G`, and the third pin stays empty.

While these inputs are on, the control board merges them with what the keys and the dashboard ask for, and sends the edge one stream of commands.

The CDI switch is the boss of ignition. At `O`, or with its wire off, ignition is not wanted whatever a key or the screen asks: the control board sends `stop` for as long as the edge reports ignition on, the starter and the knob do nothing, and `ign on` is refused. At `I` ignition is wanted, also right after power-up: the control board sends `ign on` whenever the edge reports ignition off. With the switch at `I`, `ign off` or `stop` from a key or the screen ends that and holds, until `ign on` from a key or the screen, or the switch flipped to `O` and back to `I`.

The starter cranks while the button or a `start` from a key or the screen holds it. A `start` holds for 0.8 s and has to be repeated; the panel program does that while SPACE or the screen tile is held. With nothing holding it, a reported crank is ended with `start off`.

The throttle follows whichever moved last: the knob sends its position when it moves, and a throttle command from a key or the screen stays until the knob moves again.

The starter limits and the RPM protection live in the edge and are set by radio:

```
edge crank 30      # longest crank in seconds, 1 to 120
edge rest 0        # rest between cranks in seconds, 0 to 60
edge tries 0       # failed cranks before the starter locks, 0 is never, up to 50
edge guard off     # off: RPM is shown but the edge does not act on it
```

Those are the values the stand runs with. `edge guard on` makes the edge let the starter go when the engine runs and cut ignition on overspeed or a lost pulse signal; set the three engine speeds with `limit caught|soft|hard` on the edge console first.

The knob is a 10 kΩ potentiometer (`B10K`) on a small board with three screws. One end goes to `3V3` through a resistor of 3.3 kΩ to 10 kΩ (the stand uses three 1 kΩ in series, and `knob full 2600`), the wiper goes to pin `4`, the other end goes to `G`. The resistor keeps the knob's highest reading well under 3.3 V, so a reading near 3.3 V can only mean a broken wire, and the firmware then sends idle.

```
enable inputs      # start reading them
status             # the [inputs] line shows each button, the knob reading (knob_mv) and whether the knob is armed
knob full 2200     # the reading that means full throttle, 1000 to 2600 in steps of 100
knob idle 1100     # a knob width below this counts as idle, 1010 to 1500
save               # keep the inputs on at every power-up
```

Set `knob full` a little below what `knob_mv` shows with the knob turned all the way up. With a 3.3 kΩ resistor that is about 2400 mV, so the default of 2200 fits. A resistor from 3.3 kΩ to 10 kΩ works: read `knob_mv` and set it. Below 3.3 kΩ the top of the knob can reach the broken-wire level.

The knob opens the throttle only after it has been at idle with ignition wanted, and sends idle when its reading is in the broken-wire range. The rules are laws O1 to O23, V1 to V5 and H1 to H3 in `docs/laws.md`.

### Match potentiometer travel to fuel-lever angle

The potentiometer senses the controller knob, **not the lever**. The standard curve requests 18% of the servo pulse span halfway through the knob's usable range. RPM and fuel consumption cannot determine the lever angle. If the mechanism does not reliably return to physical idle at 1000 µs, do not use this profile. Inspect the servo supply, orientation, stops and linkage first.

With the engine isolated from fuel, ignition and starter power, measure the knob voltage and corresponding servo pulse at three matching angle marks: closed, an intermediate angle and the intended end of travel. Use a separate, current-limited bench setup for lever measurements. Check the return to closed and ensure the linkage never binds. Do not infer these marks from a running engine.

On the **control board alone**, before the edge has connected, with inputs enabled, rocker off, starter released and knob at idle, use `knob match <idle_mV> <mid_mV> <mid_us> <end_mV> <end_us>`. The idle mark is the end of the idle deadband, at least 150 mV. Voltages must increase up to at most 2700 mV. Pulses must increase from 1000 µs up to at most 2000 µs, by no more than 2 µs per mV. The middle pulse must clear the idle threshold. The profile interpolates between those marks and clamps at the end. It changes only the physical knob, not screen commands or the edge's own limits.

The profile is saved separately and takes effect after a control-board reboot. Check `lever=matched` in `status` and verify the entire travel in both directions with loads isolated. `knob match clear` under the same offline conditions restores the standard curve on reboot. An unreadable or invalid stored profile disables the knob.

## Temperature sensor on the edge board

A K-type thermocouple through a MAX6675 module wires to the edge board on pin `12` (`SCK`), pin `11` (`CS`) and pin `13` (`SO`). The `temp` feature is off at power-up with all three pins left as inputs, and is for monitoring only.

```
enable temp        # start reading the MAX6675 every 250 ms
status             # prints [temp] enabled=<0|1> state=<none|ok|open|stale> c=<deg> raw=0x<hex> pins=12,11,13
save               # keep temp on at every power-up
```

On the control board, the `[edge]` telemetry line ends with `temp=<state>` (or `temp=ok:<deg>`, for example `temp=ok:153.25`, `temp=open`). The telemetry frame size changed to carry the temperature fields, so both the edge and control boards must be flashed together.

The temperature card and **Temp** graph use only fresh, stable measurements. The panel waits for three seconds of readings at startup and after a dropout. A change of 20°C or more within one second marks the signal unstable and restarts that wait. These are signal checks, not engine limits or a calibration. The stand treats a zero code as unavailable, so it cannot measure an ice bath. A high raw reading still warrants stopping and checking the probe, even if the signal is unstable.

**Raw temp** and `temp_raw_celsius` retain the reported values. A blank `temp_celsius` is a gap, not zero. Replay checks older recordings without rewriting them. `max_temp_c` covers only stable samples, which may all be from before the engine started; `max_raw_temp_c` includes suspect readings. If the card says **Raw only**, the running panel predates these checks. Restart it only once the stand is safely shut down.

## Supply voltage, wind, fuel scale and fuel flow sensors on the edge board

Five additional monitoring-only readings wire to six pins on the edge board. Cards V1, W1, F2 and the optional F1 in `docs/step-cards/build-monitoring.html` show the wiring and the test for voltage, wind and the fuel scale; the laws all five obey are in `docs/laws.md` under "Stand sensor laws".

| Reading | Edge pin | Wiring |
|---|---|---|
| CDI supply voltage | GPIO2 | 0–25 V 5:1 divider module: screw `VCC` to the positive lead being measured, header `S` to GPIO2, header `-` to an ESP32 `G`, header `+` and screw `GND` left empty |
| Servo supply voltage | GPIO3 | Same 0–25 V 5:1 divider module: screw `VCC` to the positive lead being measured, header `S` to GPIO3, header `-` to an ESP32 `G`, header `+` and screw `GND` left empty |
| Wind speed | GPIO14 | Pulse anemometer: `VCC` to `3V3`, `GND` to `G`, signal to GPIO14 |
| Fuel flow | GPIO15 | Qualified 3.3 V pulse input only. For OF05ZAT see F2B above, not the generic F2 connector. |
| Fuel mass (HX711) | GPIO16, GPIO17 | HX711 amplifier: `VCC` to `3V3`, `GND` to `G`, `DT` to GPIO16, `SCK` to GPIO17 |

These readings are for monitoring only: nothing acts on them and they never change ignition, starter or throttle behaviour. All four features (`volts`, `wind`, `fuel`, `flow`) start disabled at power-up with their pins left as plain inputs until enabled and saved. The tank scale (`fuel`) is optional and the flow sensor (`flow`) does not need it. Because the telemetry frame grew to carry these readings, both the edge and control boards must be flashed from the same commit. If the CDI voltage divider is tapped after the ignition relay, CDI voltage reads `0 V` while ignition is off.

Commands from the control board console (or on the edge console without the `edge` prefix):

```
edge enable volts                   # enable both CDI and servo voltage channels
edge enable wind                    # enable the pulse anemometer on GPIO14
edge enable fuel                    # enable the HX711 load cell on GPIO16/17
edge enable flow                    # enable the pulse fuel flow sensor on GPIO15
edge disable volts|wind|fuel|flow   # disable a feature and release its pins
edge wind factor <1..65535>         # tenth of a millimetre of wind per pulse (default 875)
edge fuel empty                     # store the empty-tank scale count
edge fuel weight <grams>            # calibrate counts per kilogram with a known weight on the empty tank
edge fuel full                      # store the current mass as 100% tank level
edge flow factor <1..65535>         # pulses per litre from the seller's sheet (up to 10000000 on the edge console)
edge flow zero                      # reset the used-fuel pulse counter to zero
edge flow measured <1..65535>       # calibrate pulses per litre from the millilitres run through since flow zero
edge save                           # keep the enabled monitoring features for every power-up
```

Calibrate the fuel flow sensor by measuring a known volume:

1. `edge enable flow`
2. `edge flow zero`
3. Run a known volume such as 200 mL through the sensor into a measuring cup
4. `edge flow measured 200`
5. `edge save`

Or set the factor directly from the seller's sheet with `edge flow factor <pulses per litre>` and `edge save`.

Calibrate the optional fuel scale in this order:

1. `edge enable fuel`
2. Place the empty tank on the scale and run `edge fuel empty`
3. Add a known weight such as a 1 kg pack and run `edge fuel weight 1000`
4. Remove the known weight
5. Fill the tank and run `edge fuel full`
6. `edge save`

## Using the edge console

On a blank board outputs are released. `save` keeps the selected inputs and link. A separate saved `relay ok` enables ignition, starter and servo at power-up. Use `status` to inspect the actual configuration.

Created in [T3 Code](https://t3.codes).
