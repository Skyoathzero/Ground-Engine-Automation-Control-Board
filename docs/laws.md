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

TLC result: 3 of 3 sizes pass (155,045 states), 6 of 6 reachability checks pass, 16 of 16 planted bugs detected.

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

## Open holes

- No law is `reproduced`. The C++ is checked against the model by reading only.
- The models use small sizes: crank limit up to 3 ticks, rest up to 4, three attempts, time up to 3 ticks, at most 5 distinct frames, two commands. Larger sizes are not explored.
- The handoff from the radio callback to the main loop uses a FreeRTOS queue and is not modelled. A full queue drops frames, which the link model treats as loss.
- The pulse interrupt and the main loop share a snapshot behind a spinlock. That is not modelled.
- Manual starter test has no rest period of its own, so it can be repeated back to back.
- Liveness is not stated: no law says a command is eventually acknowledged.
- Feature switches, the console parser, settings storage and pin handling are in the sketches and are not covered by any law.

## Assumptions outside the laws

- Frames are not authenticated. The edge accepts frames from one configured address, and an address can be forged. The freshness and session rules stop replays, not a forger who builds new frames.
- Boot identifiers come from the hardware random source and are assumed never to repeat.
- Both boards' clocks run at the same rate to within the guard time the control board waits before reporting no answer.
- The engine speeds are placeholders: caught at 1000 RPM, soft overspeed 7000, hard overspeed 8500. They must be set from measurements on the real engine.
- One pulse per revolution is assumed.
- The relay module is assumed to switch on when its input is low. Every output pin stays an input until its feature is enabled, so a wrong assumption cannot switch anything at boot.
- The arm switch in series with the starter relay is physical and outside the firmware.
- Once the relay check has been confirmed with `relay ok`, the edge enables ignition, starter and servo at every power-up. There is no local arming input, by the owner's decision on 2026-11-21, so nothing at the engine stops it short of cutting its power, the starter line's arm switch, or the CDI supply.

## Recheck

```shell
bash scripts/check.sh
```
