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
python3 scripts/stand.py                 # interactive console on the control board
python3 scripts/stand.py relay-test      # Enter switches relay 2 on and off, 1 switches relay 1
python3 scripts/stand.py check           # is the edge answering, and what it reports for each relay
python3 scripts/stand.py inputs          # live view of the control board's buttons and knob
python3 scripts/stand.py drive           # one panel: i ignition, hold SPACE to crank, + - throttle, x stop
python3 scripts/stand.py sensors         # switch the edge's RPM and temperature reading on by radio, and watch them
python3 scripts/stand.py throttle        # set the throttle from the keyboard, in percent
python3 scripts/stand.py throttle-test   # switch the knob on and watch the edge's throttle follow it
python3 scripts/stand.py send ign on     # one command
python3 scripts/stand.py list            # which boards are plugged in
python3 scripts/stand.py --board edge    # console on the edge board instead
```

It finds the board by itself and needs nothing installed beyond Python 3.

Every test checks that the edge is answering before and after each command and stops with a clear message when it is silent. The relay test decides on or off from the state the edge reports, sends one command, and waits until the edge confirms the new state, so it cannot get out of step with the relay. A relay that does not move while the tool says `ON (confirmed by the edge)` is a wiring fault, not a radio or program fault; `?` in the test prints what to measure.

## Buttons and knob on the control board

Card K1 wires a two-button module and a throttle knob to the control board: pin `13` CDI button, pin `14` starter button, pin `4` knob. They are off at power-up.

The knob is a 10 kΩ potentiometer (`B10K`) on a small board with three screws. One end goes to `3V3` through a resistor of 3.3 kΩ to 10 kΩ (the stand uses two 2 kΩ in series), the wiper goes to pin `4`, the other end goes to `G`. The resistor keeps the knob's highest reading well under 3.3 V, so a reading near 3.3 V can only mean a broken wire, and the firmware then sends idle.

```
enable inputs      # start reading them
status             # the [inputs] line shows each button, the knob reading (knob_mv) and whether the knob is armed
knob full 2200     # the reading that means full throttle, 1000 to 2600 in steps of 100
knob idle 1100     # a knob width below this counts as idle, 1010 to 1500
save               # keep the inputs on at every power-up
```

Set `knob full` a little below what `knob_mv` shows with the knob turned all the way up. With a 3.3 kΩ resistor that is about 2400 mV, so the default of 2200 fits. A resistor from 3.3 kΩ to 10 kΩ works: read `knob_mv` and set it. Below 3.3 kΩ the top of the knob can reach the broken-wire level.

The CDI button sends `ign on`, or `stop` when ignition is on. The starter button sends `start`. The knob opens the throttle only after it has been at idle, and sends idle when its reading is in the broken-wire range. The rules are laws O1 to O10 and V1 to V5 in `docs/laws.md`.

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
