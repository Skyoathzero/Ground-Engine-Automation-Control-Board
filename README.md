<img src="assets/icon.svg" width="64" height="64" alt="">

# MilitaryDroneAdapt

ESP32 control for a two-stroke boxer-twin engine on a static test stand: start, stop, throttle and RPM, with a second ESP32 as the remote.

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
python3 scripts/stand.py send ign on             # one command
python3 scripts/stand.py list                    # which boards are plugged in
python3 scripts/stand.py console --board edge    # plain console on the edge board, when it is on USB
```

It finds the board by itself and needs nothing installed beyond Python 3.

The panel shows what the edge reports (ignition, starter, throttle, RPM, pulse count, temperature) and the control board's knob and buttons, and takes single keys:

| Key | What it does |
|---|---|
| `i` | ignition on, or off if the edge reports it on |
| hold SPACE | crank while held; letting go stops the starter and leaves ignition on |
| `+` `-` `0` | throttle 5 percent up, 5 percent down, idle |
| `x` | STOP: ignition off, starter off, throttle idle |
| `e` | enable the edge's outputs (`relay check`) |
| `s` | switch the edge's RPM and temperature reading on by radio, and save them |
| `b` | knob, CDI switch and starter button on or off |
| `:` | type any board command |
| `?` | the key list and the relay wiring checks |
| `q` | STOP, then quit |

Nothing in the panel waits. With the edge silent it says so on the top line and keeps running; with the control board unplugged it looks for it every two seconds and carries on when it is back. A key that cannot work says why in one line. `i` acts only on a fresh report from the edge, so it cannot get out of step with the relay. The `i`, SPACE and throttle keys are refused while the switch, button and knob are on, so the keyboard and the physical controls never both drive the engine. A relay that does not move while the panel shows it on is a wiring fault, not a radio or program fault; `?` prints what to measure.

## Buttons and knob on the control board

Card K1 wires a CDI rocker switch, a starter button and a throttle knob to the control board: pin `12` CDI switch, pin `13` starter button, pin `4` knob. They are off at power-up unless saved as on. On the stand's two-button module both buttons come out on its `D3` pin, so the module is the one starter button.

While these inputs are on, the physical controls own the engine. The CDI switch at `I` means ignition on: the control board sends `ign on` whenever the edge reports ignition off, including right after power-up. At `O`, or with its wire off, it sends `stop` for as long as the edge reports ignition on, and the starter button and the knob do nothing. The starter button is hold-to-crank: a press sends `start`, and with the button up a reported crank is ended with `start off`.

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

The knob opens the throttle only after it has been at idle with the CDI switch at `I`, and sends idle when its reading is in the broken-wire range. The rules are laws O1 to O18 and V1 to V5 in `docs/laws.md`.

## Temperature sensor on the edge board

A K-type thermocouple through a MAX6675 module wires to the edge board on pin `12` (`SCK`), pin `11` (`CS`) and pin `13` (`SO`). The `temp` feature is off at power-up with all three pins left as inputs, and is for monitoring only.

```
enable temp        # start reading the MAX6675 every 250 ms
status             # prints [temp] enabled=<0|1> state=<none|ok|open|stale> c=<deg> raw=0x<hex> pins=12,11,13
save               # keep temp on at every power-up
```

On the control board, the `[edge]` telemetry line ends with `temp=<state>` (or `temp=ok:<deg>`, for example `temp=ok:153.25`, `temp=open`). The telemetry frame size changed to carry the temperature fields, so both the edge and control boards must be flashed together.

## Using the edge console

Every feature starts disabled and every engine output pin starts released. Enable one feature at a time with `enable <name>`; `status` prints one line per feature and `help` lists the commands. `save` keeps the input features and the link for the next power-up; ignition, starter and servo never start enabled.

Created in [T3 Code](https://t3.codes).
