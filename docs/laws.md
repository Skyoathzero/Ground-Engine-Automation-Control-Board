# Laws

Every safety and link requirement is written as a law, proven on a model, and shown to reject a planted bug before the firmware that implements it was written. A law covers only what it states.

## Labels

- `reproduced`: a deterministic run of the real firmware code fails when the bug is planted.
- `reachable at shipped settings`: the shipped constants allow the counter-example, not yet reproduced on the real code.
- `model-only`: proven on a hand-written TLA+ model that the C++ follows line by line. Nothing checks the C++ against the model mechanically.

Every law below is `model-only`. Moving them to `reproduced` needs the seeded simulator, which has not been approved yet.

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

The model lets every input change to any value between two steps of the control board, lets any waiting command be acknowledged, refused or lost, and lets a command that was replaced before its answer either reach the edge or not.

| Law | Guarantee | Model name |
|---|---|---|
| O1 | A button sends a command only for a press that began while the inputs were on. Holding it sends nothing more, and a button already held when the inputs are switched on sends nothing. | `OnePressOneCommand` |
| O2 | A press made while the edge is answering sends its command in that step. Neither the knob nor a waiting command delays it. If both buttons are pressed at once, the CDI button wins. | `PressIsNeverLost` |
| O3 | The CDI button sends `stop` when the edge reports ignition on, and `ign on` otherwise. | `GreenButtonMeaning` |
| O4 | Nothing is sent while the inputs are off or the edge is not answering. A press made then is not kept for later. | `SilentWhenOff` |
| O5 | The knob never replaces a button command that is still waiting for its answer. | `KnobNeverPreempts` |
| O6 | The knob sends an opening only when no command is waiting. | `OpenWaitsItsTurn` |
| O7 | An opening is sent only while the knob signal is present, in range and above idle. | `OpenNeedsRealOpenSignal` |
| O8 | An opening is sent only if the knob has been seen at idle since the inputs were switched on, the edge last stopped answering, the knob signal was last missing, and the last `stop` from the CDI button. | `OpenOnlyAfterIdle` |
| O9 | When the knob leaves the open range or its signal disappears while the edge was last told to open, idle is sent in that step unless a button command is waiting or a button is pressed. | `LostKnobClosesThrottle` |
| O10 | The control board never rests with the edge's throttle open while the knob is not open: either a command is on its way, or the edge is at idle. This holds when a knob command is lost, refused, or replaced by a button command. | `EdgeNeverLeftOpen` |

TLC result: 2 of 2 scenarios pass (77,400 states), 7 of 7 reachability checks pass, 16 of 16 planted bugs detected. All ten laws are `model-only`.

Law O10 was added after the first nine, when writing the firmware showed a gap none of them covered: a knob command that got no answer, or that a button command replaced, would have been taken as delivered, and with the knob back at idle the edge could have stayed open. The first version of the model had no lost commands in it, so it could not have shown this. The model was extended with lost, refused and replaced commands, law O10 was added with two planted bugs it rejects, and the firmware was written to that model: the control board forgets what it told the edge whenever a knob command is not confirmed, and sends it again.

## Temperature sensor laws

Model: `tla/Thermo.tla`. Code: `firmware/core/src/thermocouple.cpp`, functions `read_due` and `interpret`, called from `firmware/edge/edge.ino`.

The model checks every possible 16-bit word (`0x0000` to `0xFFFF`) for a single read and a 48-word bit-combination sample across multiple timed reads.

| Law | Guarantee | Model name |
|---|---|---|
| T1 | A temperature is reported as valid only if the last word read has bit 15, bit 2 and bit 1 all zero and is not `0x0000`. | `ReadingNeedsGoodWord` |
| T2 | A word with bit 15 and bit 1 zero and bit 2 set is reported as `open`, never as a temperature. | `OpenIsReported` |
| T3 | A valid temperature equals bits 14..3 of the last word read, in quarter degrees Celsius. | `DecodeIsExact` |
| T4 | A temperature is reported as valid only if its word was read no longer ago than the staleness limit; an older good word is reported as `stale`. | `ReadingIsFresh` |
| T5 | Before any word has been read, the report is `none`. | `NothingBeforeFirstRead` |
| T6 | Two reads of the chip are never closer together than the read interval. | `ReadSpacing` |

TLC result: 3 of 3 runs pass (397,731 states), 5 of 5 reachability checks pass, 12 of 12 planted bugs detected. All six laws are `model-only`.

## Open holes

- No law is `reproduced`. The C++ is checked against the model by reading only.
- The models use small sizes: crank limit up to 3 ticks, rest up to 4, three attempts, time up to 3 ticks, at most 5 distinct frames, two commands. Larger sizes are not explored.
- The handoff from the radio callback to the main loop uses a FreeRTOS queue and is not modelled. A full queue drops frames, which the link model treats as loss.
- The pulse interrupt and the main loop share a snapshot behind a spinlock. That is not modelled.
- Manual starter test has no rest period of its own, so it can be repeated back to back.
- Liveness is not stated: no law says a command is eventually acknowledged.
- Feature switches, the console parser, settings storage and pin handling are in the sketches and are not covered by any law.
- The control board can switch the edge's rpm, button, led and temp features on and off by radio and save them. The edge refuses that for ignition, starter and servo, which still need `relay check`. That refusal is plain code in the edge sketch, not a law.
- The operator model treats button debouncing, the knob's pulse measurement and the 100 ms spacing of knob commands as given. Law O1's "already held when the inputs are switched on" depends on the sketch reading each button's level at that moment, before the first step. They are in the control sketch and are not covered by a law.
- Law O10 says a command is on its way, not that it arrives. How long the throttle can stay open after the knob closes is bounded by the link's give-up time, about one second, and after that by the edge's own link timeout. No law states that bound.
- The throttle knob module has a `Select` button that switches it to a fixed mid position or a continuous sweep. The firmware cannot tell either from a hand on the knob. Law O8 does not help once the knob has been at idle.
- Disabling the inputs with the throttle open leaves the edge where it is. Laws O9 and O10 apply only while the inputs are on.
- Nothing checks `thermocouple.cpp` against `Thermo.tla` mechanically; the C++ is checked against the model by reading only.
- The MAX6675 bit-bang pin switching, microsecond delays and GPIO mode changes are in `firmware/edge/edge.ino` and are not covered by any law.
- `Thermo` explores every 16-bit word across a single read and a 48-word bit-combination sample across multiple timed reads up to 6 ticks; longer spans and `millis()` wrap-around are not explored by TLC.

## Assumptions outside the laws

- Frames are not authenticated. The edge accepts frames from one configured address, and an address can be forged. The freshness and session rules stop replays, not a forger who builds new frames.
- Boot identifiers come from the hardware random source and are assumed never to repeat.
- Both boards' clocks run at the same rate to within the guard time the control board waits before reporting no answer.
- The engine speeds are placeholders: caught at 1000 RPM, soft overspeed 7000, hard overspeed 8500. They must be set from measurements on the real engine.
- One pulse per revolution is assumed.
- The relay module is assumed to switch on when its input is low. Every output pin stays an input until its feature is enabled, so a wrong assumption cannot switch anything at boot.
- The arm switch in series with the starter relay is physical and outside the firmware.
- Hold-to-crank in the test tool rests on the keyboard repeating a held key. The tool sends `start off` about 0.7 s after the last repeat, so a tap cranks for about that long, and a tool that dies while the key is held leaves the crank to the 4 s cap of law S1.
- The thermocouple chip ties the probe's negative wire to ground. A probe tip bonded to engine metal that shares the supply negative is reported to read 0 or jump; no law detects that, and a wrong but plausible reading is passed on as valid.
- The operator model assumes the control board's loop runs at least once between any two changes of its inputs, so no press or link drop is shorter than one loop.
- Throttle commands typed on the control console while the inputs are on are outside the operator laws.
- The knob's pulse width is sent to the edge unchanged, as a servo pulse width. The edge clamps it to its own idle and maximum limits.
- Once the relay check has been confirmed with `relay ok`, the edge enables ignition, starter and servo at every power-up. There is no local arming input, by the owner's decision on 2026-11-21, so nothing at the engine stops it short of cutting its power, the starter line's arm switch, or the CDI supply.
- The temperature reading is for monitoring only and is never passed to `engine::Input` or used in any engine safety decision.
- The MAX6675 is wired with its `T-` input grounded so its open-thermocouple detector operates, and the shipped 250 ms read interval exceeds the chip's 220 ms maximum conversion time.

## Recheck

```shell
bash scripts/check.sh
```
