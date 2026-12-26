# Laws

Every safety and link requirement is written as a law, proven on a model, and shown to reject a planted bug before the firmware that implements it was written. A law covers only what it states.

## Labels

- `reproduced`: a deterministic run of the real firmware code fails when the bug is planted.
- `reachable at shipped settings`: the shipped constants allow the counter-example, not yet reproduced on the real code.
- `model-only`: proven on a hand-written TLA+ model that the C++ follows line by line. Nothing checks the C++ against the model mechanically.

Every law below is `model-only`, except the knob voltage laws V1 to V5, the screen hold laws H1 to H3 and the stand sensor laws U1 to U5, W1 to W6, F1 to F10, P1, P2 and Q1 to Q10, which are `reproduced`. Moving the others to `reproduced` needs the seeded simulator, which has not been approved yet.

## Engine safety laws

Model: `tla/EdgeSafety.tla`. Code: `firmware/core/src/engine_safety.cpp`, function `step`.

| Law | Guarantee | Model name |
|---|---|---|
| S1 | The starter is never on for longer than the crank limit in one go, whether cranking or under manual test. | `StarterTimeCap` |
| S2 | The starter is off in any step where the engine is seen running. | `NoStarterWhileRunning` |
| S3 | A crank only continues while ignition is on. | `CrankNeedsIgnition` |
| S4 | A crank begins only after the starter has been off for the whole rest period. | `RestRespected` |
| S5 | After the allowed number of failed cranks in a row, no crank begins until reboot. | `AttemptCap` |
| S6 | Ignition that the remote side switched on is off once no valid frame has arrived for the link timeout. | `RemoteIgnitionNeedsLink` |
| S7 | Throttle that the remote side opened is at idle once the link has timed out. | `RemoteThrottleNeedsLink` |
| S8 | In the step that receives `stop`: ignition off, starter off, throttle idle. | `StopWins` |
| S9 | At or above the hard overspeed speed: ignition off and throttle idle in the same step. | `HardOverspeedKills` |
| S10 | At or above the soft overspeed speed: throttle idle and latched. | `SoftOverspeedIdles` |
| S11 | The manual starter test only ever begins from the local console. | `JogIsLocal` |
| S12 | While the throttle latch is set, the throttle is at idle. | `LatchHoldsIdle` |
| S13 | While the stop button is pressed, the throttle is at idle and latched. | `ButtonIdles` |
| S14 | If the engine was running and the pulse signal disappears, ignition goes off and the throttle goes to idle. | `SignalLossKills` |
| S15 | Ignition is on exactly when it has an owner. | `IgnitionHasOwner` |
| S16 | In the step that receives `start off`, the starter is not cranking. Ignition is left as it was. A crank ended this way counts as a failed try and starts the rest period, like any other. | `ReleaseEndsCrank` |

TLC result: 3 of 3 sizes pass (179,477 states), 7 of 7 reachability checks pass, 17 of 17 planted bugs detected.

Law S16 was added on 2026-11-21 for a hold-to-crank starter. Laws S1 to S15 were rechecked with the new command in the model and still hold. S16 says nothing about ignition staying on; that follows from the code leaving it untouched and is not proven.

## Link laws

Model: `tla/Link.tla`. Code: `firmware/core/src/link_edge.cpp`, `firmware/core/src/link_control.cpp`.

The model lets any frame ever sent be delivered again at any later time, which covers loss, duplication, reordering and replay, and lets either board reboot.

| Law | Guarantee | Model name |
|---|---|---|
| L1 | The edge carries out each issued command at most once. | `AtMostOnce` |
| L2 | Commands from one control session are carried out in the order they were issued. | `InOrder` |
| L3 | The edge only carries out commands the control board issued. | `OnlyIssued` |
| L4 | A command is carried out only within the freshness window of being sent. | `FreshApply` |
| L5 | When the control board reports a command as acknowledged, the edge did carry out that command. | `AckTruth` |
| L6 | After the control board reports no answer, the edge never carries that command out. | `NoLateApply` |
| L7 | The edge counts the link as alive only on the strength of a frame sent within the freshness window plus the link timeout. | `AliveIsFresh` |

TLC result: 4 of 4 scenarios pass (879,820 states), 5 of 5 reachability checks pass, 9 of 9 planted bugs detected.

Found by the model before any hardware ran it: a command still waiting for its acknowledgement was resent after the edge rebooted and so ran twice. A pending command is now bound to the edge session it was issued to.

## Operator input laws

Model: `tla/Operator.tla`. Code: `firmware/core/src/operator_input.cpp`, function `step`, called from `firmware/control/control.ino`.

The model lets every input change to any value between two steps of the control board, lets any waiting command be acknowledged, refused or lost, and lets a command that was replaced before its answer either reach the edge or not. A key or the browser screen can ask for ignition on or off in any step.

"Ignition wanted" is what the control board remembers of the last ask: a flip of the CDI switch, or `ign on`, `ign off` or `stop` from a key or the screen. "The starter button" in these laws is the physical button or a `start` from a key or the screen that is still being repeated (laws H1 to H3 below).

| Law | Guarantee | Model name |
|---|---|---|
| O1 | The starter button sends `start` only for a press that began while the inputs were on. Holding it sends nothing more, and a button already held when the inputs are switched on sends nothing. | `OnePressOneCommand` |
| O2 | A starter press made while the edge is answering and ignition is wanted sends `start` in that step, unless that step sends `ign on`. Neither the knob nor a waiting command delays it. | `PressIsNeverLost` |
| O3 | While the inputs are on, the edge is answering, ignition is not wanted and the edge reports ignition on, a `stop` is waiting for its answer after every step: it was sent in that step or was already waiting. | `WantedOffStops` |
| O4 | Nothing is sent while the inputs are off or the edge is not answering. A press made then is not kept for later. | `SilentWhenOff` |
| O5 | The knob never replaces a switch or button command that is still waiting for its answer. | `KnobNeverPreempts` |
| O6 | The knob sends an opening only when no command is waiting. | `OpenWaitsItsTurn` |
| O7 | An opening is sent only while the knob signal is present, in range and above idle. | `OpenNeedsRealOpenSignal` |
| O8 | An opening is sent only if the knob has been seen at idle since the inputs were switched on, the edge last stopped answering, the knob signal was last missing, and ignition was last not wanted. | `OpenOnlyAfterIdle` |
| O9 | When the knob leaves the open range or its signal disappears while the edge was last told to open, idle is sent in that step unless a switch or button command is waiting or is sent in that step. | `LostKnobClosesThrottle` |
| O10 | The control board never rests with the edge's throttle open while the knob is not open: either a command is on its way, or the edge is at idle. This holds when a knob command is lost, refused, or replaced by a button command. | `EdgeNeverLeftOpen` |
| O11 | The control board's own `stop` is sent only while ignition is not wanted and the edge reports ignition on. | `StopOnlyWhenNotWanted` |
| O12 | That `stop` is not sent again while the previous one is still waiting for its answer. | `StopWaitsItsAnswer` |
| O13 | While ignition is not wanted, nothing is sent except `stop`, `start off` and throttle idle: no `ign on`, no `start`, no opening. | `QuietWhileOff` |
| O14 | While ignition is not wanted, the control board never rests with the edge's throttle open: a command is on its way, or the edge is at idle, whatever the knob reads. | `OffNeverLeftOpen` |
| O15 | While the inputs are on, the edge is answering, ignition is wanted and the edge reports ignition off, a switch or button command is waiting for its answer after every step: an `ign on` was sent in that step, or it waits behind the answer to an earlier command. | `WantedOnTurnsOn` |
| O16 | An `ign on` is sent only while ignition is wanted and the edge reports ignition off, and never in place of a switch or button command that is still waiting. | `OnOnlyWhenWanted`, `OnWaitsItsAnswer` |
| O17 | While the inputs are on, the edge is answering, the starter button is up and the edge reports it is cranking, a switch or button command is waiting for its answer after every step: a `start off` was sent in that step, or it waits behind the answer to an earlier command. | `ReleasedButtonEndsCrank` |
| O18 | A `start off` is sent only while the starter button is up and the edge reports cranking, and never in place of a switch or button command that is still waiting. | `ReleaseOnlyWhenUp`, `ReleaseWaitsItsAnswer` |
| O19 | With the inputs on, the CDI switch found at `I` when the inputs come on, or flipped to `I`, makes ignition wanted in that step, unless the screen asks for off in the same step. Nothing has to be flipped first after power-up. | `RockerOnTurnsWantedOn` |
| O20 | With the CDI switch at `O` ignition is never wanted, whatever a key or the screen asks. So while the inputs are on, the edge is answering, the switch is at `O` and the edge reports ignition on, a `stop` is waiting for its answer after every step. | `RockerOffMeansOff`, `OffSwitchStops` |
| O21 | `ign off` or `stop` from a key or the screen ends ignition wanted in that step, even if the switch is flipped to `I` in the same step. | `ScreenOffWins` |
| O22 | Ignition becomes wanted only with the switch at `I`, and only in a step where the switch came to `I`, or a key or the screen asked for on while the edge was answering. It never comes back by itself: not from the switch resting at `I` after a `stop`, and not from an "on" asked while the edge was silent. | `OnNeedsAnAsk` |
| O23 | Ignition stops being wanted only in a step where the switch was flipped to `O`, a key or the screen asked for off, or the inputs were switched off. | `OffNeedsAnAsk` |

TLC result: 2 of 2 scenarios pass (925,212 states), 15 of 15 reachability checks pass, 40 of 40 planted bugs detected. All twenty-three laws are `model-only`.

The operator laws changed twice on 2026-11-24, each time on the owner's instruction and each time in the model before the firmware.

First the CDI push button became a rocker switch that stays in position, and the stand's button module became the starter button. A press that toggles cannot describe a switch: after the edge cut ignition by itself, flipping such a switch to `O` would have sent `ign on`. Law O3 was restated to tie `stop` to the position `O`, and O11 to O14 were added.

Then the owner asked for the switch to be plain on and off, and for the starter to follow the button and nothing else. The first switch version sent `ign on` only for a flip to `I` after the switch had been seen at `O`; on the stand that meant flipping it off and on again after every power-up and after every time the edge cut ignition. That requirement was removed: O15 and O16 make `I` mean on, whenever the edge reports ignition off. The price is stated under the open holes: the control board now switches ignition back on after the edge has cut it. O17 and O18 make the button hold-to-crank. Two details came from counter-examples the model checker found while these were being written: a `start off` and an `ign on` due in the same step cannot both be sent, so `ign on` goes first and the `start off` follows its answer; and the knob waits behind a `start off` the same way it waits behind a button command.

On 2026-11-26 the owner asked for the browser dashboard to be joined to the stand with nothing blocking, the physical controls and the screen both live, and a click on the screen meaning the same at the edge as the hardware. Under the laws of 2026-11-24 that could not work: a crank started from the screen was ended at once because the physical button was up (O17), and a `stop` from the screen lasted only a moment with the switch at `I` (O15). The switch position was replaced by "ignition wanted" in O2, O3, O8 and O11 to O16, and O19 to O23 say how it changes.

The first version of O19 to O23, written and model-checked that day, let whoever asked last win, so the screen could switch ignition on with the switch at `O`. That gave up the guarantee that the switch at `O` means off. It was put to the owner before any board was flashed, and the owner chose "rocker is boss": law O20 now states that guarantee outright, and the screen can only switch ignition off, and on again, while the switch is at `I`. The last-one-wins version never ran on a board.

Law O10 was added after the first nine, when writing the firmware showed a gap none of them covered: a knob command that got no answer, or that a button command replaced, would have been taken as delivered, and with the knob back at idle the edge could have stayed open. The first version of the model had no lost commands in it, so it could not have shown this. The model was extended with lost, refused and replaced commands, law O10 was added with two planted bugs it rejects, and the firmware was written to that model: the control board forgets what it told the edge whenever a knob command is not confirmed, and sends it again.

## Knob voltage laws

Code: `firmware/core/src/operator_input.h`, function `knob_reading`, which turns the potentiometer's reading in millivolts into "no signal" or a servo pulse width, and `classify_knob`, which turns that into `none`, `idle` or `open` for the operator laws above. Proof: `firmware/core/src/operator_input.cpp`, namespace `knob_voltage_laws`.

There is no separate model. The compiler runs the shipped function for every reading from 0 to 4095 mV, at each of the 17 allowed `knob full` settings (1000 to 2600 mV in steps of 100) and, where the idle setting matters, at the lowest, shipped and highest `knob idle` settings. The build fails if any case breaks a law. The idle level (150 mV) and the broken-wire level (2800 mV) are fixed.

| Law | Guarantee | Name in the code |
|---|---|---|
| V1 | A reading at or above the broken-wire level is never a knob signal: it is reported as `none`, which laws O7 to O9 turn into idle. | `BrokenWireIsNoSignal` |
| V2 | A reading below the idle level gives exactly the idle width, and that width counts as `idle` at the lowest, shipped and highest allowed `knob idle` settings. | `LowReadingIsIdle` |
| V3 | A reading that is a signal gives a width from 1000 to 2000 us, never outside, and is never reported as `none`. | `WidthStaysInServoRange` |
| V4 | A higher reading never gives a narrower width, and one more millivolt never changes the width by more than 2 us. | `MoreVoltageNeverLessThrottle` |
| V5 | The idle level itself still gives the idle width, every reading from the full level up to the broken-wire level gives exactly 2000 us, and the full level is always below the broken-wire level. | `FullLevelGivesFullWidth` |

Result: all five hold at every setting checked, on the host compiler and in the board build. 9 of 9 planted bugs are rejected by the law each names (`firmware/core/operator_input.mutations`, run by `scripts/plant_bugs.py`). All five laws are `reproduced`: the check runs the real function, not a model of it.

## Screen hold laws

Code: `firmware/core/src/operator_input.h`, function `screen_hold_active`. Proof: `firmware/core/src/operator_input.cpp`, namespace `screen_hold_laws`, checked by the compiler on the shipped function. The control sketch calls it in every loop with the time since the last `start` from a key or the screen, and counts the result as the starter button being held.

| Law | Guarantee | Name in the code |
|---|---|---|
| H1 | A `start` that was just received, or repeated less than 800 ms ago, holds the starter. | `FreshHoldCranks` |
| H2 | A `start` that has not been repeated for 800 ms no longer holds the starter, however long ago it was, and that limit is never above one second. | `UnrefreshedHoldLetsGo` |
| H3 | Without a `start` nothing holds the starter. | `NoHoldWithoutAsking` |

Result: 4 of 4 planted bugs are rejected by the law each names (same mutations file). All three laws are `reproduced`.

## Temperature sensor laws

Model: `tla/Thermo.tla`. Code: `firmware/core/src/thermocouple.cpp`, functions `read_due` and `interpret`, called from `firmware/edge/edge.ino`.

The model checks every possible 16-bit word (`0x0000` to `0xFFFF`) for a single read and a 48-word bit-combination sample across multiple timed reads.

| Law | Guarantee | Model name |
|---|---|---|
| T1 | A valid reading has bits 15, 2 and 1 clear and a nonzero temperature code in bits 14..3. Floating bit 0 cannot make a zero code valid. | `ReadingNeedsGoodWord` |
| T2 | A word with bit 15 and bit 1 zero and bit 2 set is reported as `open`, never as a temperature. | `OpenIsReported` |
| T3 | A valid temperature equals bits 14..3 of the last word read, in quarter degrees Celsius. | `DecodeIsExact` |
| T4 | A temperature is reported as valid only if its word was read no longer ago than the staleness limit; an older good word is reported as `stale`. | `ReadingIsFresh` |
| T5 | Before any word has been read, the report is `none`. | `NothingBeforeFirstRead` |
| T6 | Two reads of the chip are never closer together than the read interval. | `ReadSpacing` |

The `Thermo` matrix checks the six laws with two timing profiles and a sweep of every 16-bit word. The mutation checks include treating a floating low bit as a real temperature. These laws describe the model, not the probe's physical accuracy.

## Stand sensor laws

Added on 2026-11-27 for five readings on the edge board that are shown and logged and never acted on: the CDI supply voltage and the servo supply voltage through 0-25 V divider modules (5:1), wind speed from a pulse sensor, fuel flow from a pulse sensor in the fuel hose, and fuel mass from a load cell on an HX711. The owner asked for fuel flow from a sensor; the tank scale was my earlier substitute and stays as an option.

Code: `firmware/core/src/stand_sensors.h`. Proof: `firmware/core/src/stand_sensors.cpp`, the `laws` namespaces, checked by the compiler on the shipped functions. There is no separate model. The laws and their planted bugs were committed before any code called these functions.

Supply voltage, function `supply_voltage::interpret`, run for every pin reading from 0 to 4095 mV:

| Law | Guarantee | Name in the code |
|---|---|---|
| U1 | A voltage reading that is switched off is reported as `off` with no number, whatever the pin reads. | `SwitchedOffRailIsNotAReading` |
| U2 | Below 3000 mV at the pin, the reported voltage is exactly five times the pin's reading: 2400 mV at the pin is 12.000 V, 1000 mV is 5.000 V. | `RailIsFiveTimesThePin` |
| U3 | From 3000 mV at the pin upward the reading is reported as `over`, never as a voltage. | `TopOfRangeIsNotAReading` |
| U4 | A lead at 0 V is reported as a valid 0 V, not as a fault. The CDI lead is at 0 V whenever ignition is off. | `DeadRailReadsZero` |
| U5 | The highest voltage that is still shown, 15.0 V, is above a charging 12 V battery (14.8 V) and below what the pin tolerates through the divider (16.5 V). | `ChargingBatteryFits` |

Wind speed, function `wind_speed::interpret`:

| Law | Guarantee | Name in the code |
|---|---|---|
| W1 | Wind that is switched off is reported as `off`, never as still air. | `SwitchedOffWindIsNotAReading` |
| W2 | No pulses in the counting time is 0, at the shipped and at the largest setting. | `StillAirIsZero` |
| W3 | At the shipped setting (87.5 mm of wind per pulse), 20 pulses in one second, or 40 in two, is 1.75 m/s. | `TwentyPulsesASecondIsTheCupSensorsSpeed` |
| W4 | More pulses in the same time never give a lower speed, checked pulse by pulse up to 5000 at the shipped and the largest setting. | `MorePulsesNeverSlower` |
| W5 | A speed too large for the radio frame is reported as the largest value, 655.35 m/s, and never wraps round to a small one. | `SpeedNeverWraps` |
| W6 | A counting time of zero gives 0 and no division by zero. | `NoTimeNoSpeed` |

Fuel scale, functions `signed_count`, `grams_on_scale`, `counts_per_kilogram`, `interpret` and `percent_of_full` in `fuel_scale`:

| Law | Guarantee | Name in the code |
|---|---|---|
| F1 | The chip's 24-bit word is read as a signed number: `0x7FFFFF` is the largest, `0x800000` the most negative, `0xFFFFFF` is -1. | `SignBitMeansBelowZero` |
| F2 | The reading taken with the empty tank on the scale shows 0 g. | `EmptyTankReadsZero` |
| F3 | After calibration a known weight shows its own mass (1000 g, 500 g, 3000 g), also when the load cell is wired the other way round. | `KnownWeightReadsItself` |
| F4 | Anything lighter than the empty tank shows 0 g, never a huge number. | `LighterThanEmptyIsZero` |
| F5 | A heavier load never shows fewer grams, and a mass too large for the frame shows the largest value, 65535 g. | `MassNeverWraps` |
| F6 | A scale that is switched off is reported as `off`. | `SwitchedOffScaleIsNotAReading` |
| F7 | No sample yet, a sample older than one second, or a chip stuck at either end of its range is reported as `silent`, never as a weight. A sample exactly one second old still counts. | `SilentChipIsNotAWeight` |
| F8 | Without calibration the scale is reported as `uncalibrated` with no weight. | `NoCalibrationNoWeight` |
| F9 | Setting the scale with a known weight gives the counts per kilogram that make law F3 hold, for both wiring directions, and a weight of 0 g sets nothing. | `KnownWeightSetsTheScale` |
| F10 | The tank percentage is never above 100, is 0 for an empty tank, 50 for half the full mark, and is "none" when no full mark has been set. | `PercentStaysWithinTheTank` |

State packing, namespace `sensor_states`:

| Law | Guarantee | Name in the code |
|---|---|---|
| P1 | The four states travel in one byte of the radio frame and every one of the 72 combinations comes out as it went in. | `StatesSurviveThePacking` |
| P2 | A byte of zeros reads as all four readings `off`, and so do the two bit patterns that no state uses. | `UnknownBitsReadAsOff` |

Fuel flow sensor, functions `ml_per_minute`, `millilitres_used`, `pulses_per_litre_from`, `interpret` and `state_of` in `fuel_flow`:

| Law | Guarantee | Name in the code |
|---|---|---|
| Q1 | A flow reading that is switched off is reported as `off`, never as zero flow. | `SwitchedOffFlowIsNotAReading` |
| Q2 | No pulses is a flow of 0 and 0 mL used. | `NoPulsesIsNoFlow` |
| Q3 | A sensor of 1000 pulses per litre giving 50 pulses in a minute reads 50 mL/min, 5 pulses in five seconds reads 60 mL/min, and a 5880-pulse sensor giving 98 pulses in a second reads 1000 mL/min. | `KnownSensorReadsItsFlow` |
| Q4 | More pulses in the same time never give a lower flow, checked pulse by pulse up to 7000 for both sensors, past the largest value the frame holds. | `MorePulsesNeverLessFlow` |
| Q5 | A flow too large for the radio frame is reported as the largest value, 65535 mL/min, and never wraps round. | `FlowNeverWraps` |
| Q6 | With no pulses-per-litre figure set, the reading is `uncalibrated` with no flow and no volume. | `NoFactorNoFlow` |
| Q7 | A counting time of zero gives a flow of 0 and no division by zero. | `NoTimeNoFlow` |
| Q8 | The volume used is the pulse count divided by the sensor's figure (5880 pulses of a 5880-pulse sensor is 1000 mL), never goes down as pulses are added, and stops at 65535 mL instead of wrapping. | `UsedFuelCountsEveryPulse` |
| Q9 | Setting the figure from a measured volume gives the figure that makes that volume read back: 1176 pulses for 200 mL gives 5880 per litre and reads 200 mL. No pulses, no volume or an impossible figure sets nothing. | `MeasuredVolumeSetsTheFactor` |
| Q10 | The flow state comes out of its byte of the radio frame as it went in, and any other byte value reads as `off`. | `FlowStateSurvivesTheFrame` |

Result: 43 of 43 planted bugs are rejected by the law each names (`firmware/core/stand_sensors.mutations`), and all 33 laws have at least one. All 33 are `reproduced`: the compiler runs the shipped functions. Law Q4 first ran to 5000 pulses, which did not reach the frame's largest value, and missed its planted bug; it was lengthened to 7000 before any code used it.

## Open holes

- No law is `reproduced`. The C++ is checked against the model by reading only.
- The models use small sizes: crank limit up to 3 ticks, rest up to 4, three attempts, time up to 3 ticks, at most 5 distinct frames, two commands. Larger sizes are not explored.
- The handoff from the radio callback to the main loop uses a FreeRTOS queue and is not modelled. A full queue drops frames, which the link model treats as loss.
- The pulse interrupt and the main loop share a snapshot behind a spinlock. That is not modelled.
- Manual starter test has no rest period of its own, so it can be repeated back to back.
- Liveness is not stated: no law says a command is eventually acknowledged.
- Feature switches, the console parser, settings storage and pin handling are in the sketches and are not covered by any law.
- The control board can switch the edge's rpm, button, led and temp features on and off by radio and save them. The edge refuses that for ignition, starter and servo, which still need `relay check`. That refusal is plain code in the edge sketch, not a law.
- The operator model treats button debouncing, the knob's voltage sampling and the 100 ms spacing of knob commands as given. Law O1's "already held when the inputs are switched on" depends on the sketch reading each button's level at that moment, before the first step. They are in the control sketch and are not covered by a law.
- Law O10 says a command is on its way, not that it arrives. How long the throttle can stay open after the knob closes is bounded by the link's give-up time, about one second, and after that by the edge's own link timeout. No law states that bound.
- Laws V1 to V5 cover the arithmetic from millivolts to a width. Taking the reading is in the control sketch and is not covered by a law: eight ADC reads averaged every 5 ms, the mean of the last twenty of those (100 ms, a whole number of mains periods at 50 and 60 Hz), and a 10 us band that keeps a still knob from sending new commands; idle and full always get through the band. A reading counts as a signal only if both the newest 5 ms average and the 100 ms mean are below the broken-wire level, so a wire that comes off is seen within 5 ms and the knob is trusted again about 100 ms after it is back. Measured on the board on 2026-11-26 with the knob resting near a fifth of its travel: the earlier filter let the reading swing over 58 mV and the command over 22 us; with this one the reading stayed within 3 mV and the command did not change in 20 s.
- Which knob wire faults are caught depends on the wiring, not on a law. With the 3.3 kΩ resistor in the `3V3` wire and the pull-up on pin 4: a lost ground wire and a lost wiper wire both read near 3.3 V and are caught by V1. A lost `3V3` wire is not caught: the reading falls to at most about 0.6 V, so the throttle goes to a lower opening than the knob asks for, or to idle, never higher.
- Without the resistor in the `3V3` wire, the top of the knob's travel reads above the broken-wire level, so turning the knob fully up sends idle. A lost ground wire is still caught.
- A contact that is failing slowly can pass through readings that look like a higher throttle before it reaches the broken-wire level. The first such reading can be sent; the next step sends idle.
- Disabling the inputs with the throttle open leaves the edge where it is. Laws O9 and O10 apply only while the inputs are on.
- While ignition is wanted, the control board sends `ign on` again whenever the edge reports ignition off. So an ignition cut made by the edge itself, for overspeed, a lost pulse signal or a lost link, lasts only until the next `ign on` is accepted. The edge still refuses `ign on` while it sees hard overspeed. Only a flip to `O`, `ign off` or `stop` keeps ignition off.
- With the CDI switch at `I` when both boards power up, ignition comes on by itself as soon as the link is up. Nothing has to be flipped first.
- A key or the screen cannot switch ignition on with the CDI switch at `O`: the control board refuses it. Running the stand from the screen alone therefore needs the switch at `I`.
- After a `stop` or `ign off` from a key or the screen with the switch at `I`, the switch says `I` and ignition is off until the switch is flipped off and on, or ignition is switched on from a key or the screen. Unplugging the control board's USB forgets the `stop`: at the next power-up the switch at `I` means on again (O19).
- The `stop` and `ign on` that a key or the screen asks for reach the laws only through the control sketch, which hands them to the next step. Two asks typed within one loop of the control board count as the last one only.
- A `stop` typed on the console is sent to the edge at once by the sketch, whether or not the edge reports ignition on, so it also idles the throttle and ends a starter test with ignition off. That send is outside law O11, which covers the stops the control board decides by itself.
- The switch laws read the position the board sees, not the position of the rocker. A wire to pin 12 that falls off reads as `O` and stops the engine. A wire that shorts to ground reads as `I` and switches ignition on.
- Laws O3 and O15 to O18 cover commands only while the inputs are on and the edge is answering. With the inputs off the switch and button do nothing, and with the edge not answering it is the edge's own link timeout that cuts ignition, which also ends a crank.
- A throttle command from a key or the screen while the inputs are on is sent straight to the edge. The knob does not undo it until the knob moves, the link drops, or a knob command of its own was lost or replaced, in which case the knob sends its own position again. No law covers that mix.
- The panel program and the dashboard are not covered by any law. They were run against a stand-in for the control board on 2026-11-26, not against the boards: a screen crank whose page went silent got `start off` 0.75 s after the last "held", a command stamped before a STOP was dropped, and requests without the marker header or with a foreign host name were refused. The control firmware of that day had not been flashed or run on the board when this was written.
- The dashboard's page talks to the panel program over plain HTTP on this computer only. Any program running on this computer can send the same commands; there is no password.
- A `start off` is sent after the edge reports cranking, so a very short tap cranks for as long as one report takes to arrive, about a tenth of a second, plus the command's own travel.
- The starter limits are settings the edge accepts over the radio (`edge crank`, `edge rest`, `edge tries`) and keeps. As shipped for the stand they are 30 s, no rest and no lock after failed tries; the lock is removed by clearing the try count before each step, outside the function the safety laws cover. Laws S1 and the rest and lock laws still hold for whatever values are set, and say nothing about which values are sensible for this starter motor. The link is not authenticated, so anyone who can forge frames can change them within their bounds: 1 to 120 s, 0 to 60 s, 0 to 50 tries.
- The edge's RPM protection is switched off as shipped for the stand (`edge guard off`): the safety step is then given 0 RPM whatever the sensor reads, so the laws that depend on RPM (starter off when the engine runs, no start while turning, overspeed cuts, the lost-signal cut) never act. It was switched off because the three engine speeds are still placeholders and the stand's cranks were being cut short. `edge guard on` restores them once the speeds are set from measurements.
- With the original relay the starter turned on 2026-11-24 when the unpowered ESP32 sank input current. Firmware cannot protect the unpowered interval. The replacement SLA-05VDC uses a different interface: never transfer the original 12 V coil feed. See [R1B](step-cards/relay-5v.svg). Physical fail-off, signal COM and selector positions remain unverified. Writing a relay level clears boot approval before changing polarity; a fresh relay check is required to approve it again.
- Nothing checks `thermocouple.cpp` against `Thermo.tla` mechanically; the C++ is checked against the model by reading only.
- The MAX6675 bit-bang pin switching, microsecond delays and GPIO mode changes are in `firmware/edge/edge.ino` and are not covered by any law.
- `Thermo` explores every 16-bit word across a single read and a 48-word bit-combination sample across multiple timed reads up to 6 ticks; longer spans and `millis()` wrap-around are not explored by TLC.
- The stand sensor laws cover the arithmetic only. Reading the two ADC pins, counting wind pulses in an interrupt, clocking the 24 bits out of the HX711 and averaging its samples are in `firmware/edge/edge.ino` and are not covered by any law. None of it had run on a board with a sensor attached when this was written.
- No law covers the new fields of the radio frame being written and read back in the same order. A mistake there would show wrong numbers on the screen, not move the engine.
- A wind sensor whose wire has fallen off gives no pulses and is reported as still air. Nothing tells the two apart.
- An HX711 whose data line is held low reads as the number 0, which law F7 does not catch. After calibration that shows as a fixed weight.
- A voltage module whose signal wire has fallen off leaves the pin floating, and a floating pin can show any voltage.
- A pulse meter below its starting flow can report zero. The old estimate of 40 mL/min does not apply to the OF05ZAT; the manufacturer's guaranteed range depends on viscosity.
- Air bubbles in the hose turn the flow sensor like fuel does and are counted as fuel. Nothing tells the two apart.
- A flow sensor whose wire has fallen off gives no pulses and reads as no flow.
- With the tank scale fitted, its fuel flow is worked out by the panel program from the change of mass over 30 seconds. No law covers it, and a tank that is touched or refilled shows a false flow for the next 30 seconds.

## Assumptions outside the laws

- Frames are not authenticated. The edge accepts frames from one configured address, and an address can be forged. The freshness and session rules stop replays, not a forger who builds new frames.
- Boot identifiers come from the hardware random source and are assumed never to repeat.
- Both boards' clocks run at the same rate to within the guard time the control board waits before reporting no answer.
- The engine speeds are placeholders: caught at 1000 RPM, soft overspeed 7000, hard overspeed 8500. They must be set from measurements on the real engine.
- One pulse per revolution is assumed.
- The relay module is assumed to switch on when its input is low. Every output pin stays an input until its feature is enabled, so a wrong assumption cannot switch anything at boot.
- The arm switch in series with the starter relay is physical and outside the firmware.
- Hold-to-crank from the panel rests on the keyboard repeating a held key, and from the dashboard on the page repeating "held" five times a second. The panel program sends `start off` about 0.7 s after the last repeat, so a tap cranks for about that long. With the inputs on, a panel program that dies while holding leaves the crank to law H2, 0.8 s. With the inputs off there is no H2: the crank then lasts until the edge's own crank limit.
- The thermocouple chip ties the probe's negative wire to ground. A probe tip bonded to engine metal that shares the supply negative is reported to read 0 or jump. The stand rejects a zero code and the panel flags abrupt jumps. Neither detects a stable but incorrect reading or establishes whether the probe is grounded.
- The operator model assumes the control board's loop runs at least once between any two changes of its inputs, so no press or link drop is shorter than one loop.
- The physical starter button and a `start` from a key or the screen are joined by a plain "or" in the control sketch before the operator step sees them. The laws treat the result as one button.
- The width computed from the knob is sent to the edge unchanged, as a servo pulse width. The edge clamps it to its own idle and maximum limits.
- The knob laws assume the control board's ADC reads at least 2800 mV when pin 4 is at 3.3 V, and that the internal pull-up on pin 4 stays on while the pin is read as an analog input. Both are measured on the board, not proven. On 2026-11-24, with the knob wired through three 1 kΩ resistors in series, the knob swept from 0 mV to 2667 mV, and with the wiper wire pulled off pin 4 the board read 3101 to 3147 mV, reported `none` and stayed there until the wire was back. That shows the pull-up acts on the analog pin and that 3.3 V reads above the broken-wire level. The ground wire was not pulled, so a lost ground is still untested on the board.
- The ADC's reading is assumed to rise with the voltage on the pin. Its error of a few tens of millivolts moves the knob positions for idle and full slightly and nothing else.
- Once the relay check has been confirmed with `relay ok`, the edge enables ignition, starter and servo at every power-up. There is no local arming input, by the owner's decision on 2026-11-21, so nothing at the engine stops it short of cutting its power, the starter line's arm switch, or the CDI supply.
- The temperature reading is for monitoring only and is never passed to `engine::Input` or used in any engine safety decision.
- The MAX6675 is wired with its `T-` input grounded so its open-thermocouple detector operates, and the shipped 250 ms read interval exceeds the chip's 220 ms maximum conversion time.
- The four stand sensor readings are for monitoring only. They are never passed to `engine::Input` and nothing acts on them: a low voltage, an empty tank or a gale changes nothing the engine does.
- The voltage modules are assumed to be the common 30 kΩ over 7.5 kΩ divider, exactly 5:1, with no clamp. The ESP32's ADC is assumed to read true millivolts; its error of a few percent goes straight into the voltage shown. A lead above 16.5 V puts more than 3.3 V on the pin, which no firmware can prevent.
- The CDI voltage is taken after the ignition relay, so it reads 0 V with ignition off. That is why law U4 treats 0 V as a reading.
- `GPIO3`, used for the servo voltage, is a strapping pin of the ESP32-S3. The chip looks at it at reset only if a fuse for selecting the JTAG source has been burnt, which is not the case on a new board (Espressif's ESP32-S3 datasheet, table "JTAG Signal Source Control": with the three JTAG fuses at their default the pin is ignored).
- The wind setting of 87.5 mm per pulse is that of the common 20-pulse cup sensor. The sensor bought for the stand may differ; its seller's figure has to be set with `edge wind factor`.
- Fuel mass is turned into litres with 740 g per litre. Petrol mixed with two-stroke oil varies by a few percent around that.
- The flow sensor's pulses per litre are assumed to be the same at every flow. Small turbine sensors read low near the bottom of their range.
- The original generic sensor's colour and supply assumptions do not apply to the replacement [OF05ZAT](step-cards/flow-of05.svg). Its AR/MR output variant, cable, petrol/2T compatibility and pressure drop are not established. The manufacturer's 0.46 mL/pulse is a comparison point only. No firmware detects all fuel starvation or signal faults.
- `flow check` calculates a candidate from a single counter snapshot without saving; `flow clear` removes the stored factor. Repeating `edge enable flow` no longer resets the pulse counter. These sketch and persistence paths are outside Q1–Q10.
- The load cell reads the tank together with anything that pushes or pulls on it. A stiff fuel hose or a base that shakes with the engine changes the reading.

## Recheck

```shell
bash scripts/check.sh
```
