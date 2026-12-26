# Step cards

**Replacement hardware:** Start with [R1B · SONGLE 5 V](relay-5v.svg), [F2B · OF05ZAT](flow-of05.svg) and the [isolated bench checks](../../README.md#replacement-hardware). Legacy diagrams below are for the original prototype only. Do not transfer the old 12 V relay feed or assume the new flow connector pinout.

## Build guide: start here

The short path, one component at a time. The mechanic wires a card, the tester runs its test while the next card is being wired. Order: R1, S1, N1, R2, R3.

| File | Cards | Component |
|---|---|---|
| `build-relay.html` | R1, R2, R3 | Relay module, ignition relay into the CDI lead, starter relay |
| `build-servo.html` | S1 | Throttle servo and its 5 V supply |
| `build-sensor.html` | N1, N2 | CDI RPM plug, optional sensor splice |
| `build-monitoring.html` | V1, W1, F2, F1 | CDI and servo voltage, wind speed, fuel flow sensor in the hose, optional fuel scale under the tank |

The build guide leaves out the bench-only cards of the full plan below: the voltage divider, fake sensor, pulse LED, knob and both lamp tests.

## Full plan

Six pages of test steps with wiring pictures, to be worked in page order. Open the `page-N.html` files in a browser.

| Page | Cards | Where |
|---|---|---|
| `page-1.html` | M1, A1 to A4 | Meter readings, then the bench |
| `page-2.html` | A5 to A8 | Throttle, cable unhooked |
| `page-3.html` | B1 to B4 | Relay module on the bench |
| `page-4.html` | C1 to C3 | On the engine, not running |
| `page-5.html` | C4 to C7 | Relays on the engine, stop before starter |
| `page-6.html` | D1 to D5 | Engine running, locked |

## What to type for each card

The cards were written before the firmware and speak of separate test programs. There is one firmware, and every feature starts disabled, so each card needs these console lines on the edge board first. `status` shows the result of any of them.

| Card | Type first | Then read |
|---|---|---|
| M1, A1 | nothing | the meter |
| A2 | `enable rpm`, `pulse 100` | `status`, line `[rpm] plug`: 6000 with the jumper, 0 without |
| A3 | `enable rpm`, `rpm source sensor`, `pulse 100` | `status`, line `[rpm] sensor`: 6000 |
| A4 | `enable rpm`, `enable led`, `pulse 2` | the LED, and `pulses=` in `status` |
| A5 | `enable knob`, `log knob on` | lines `[knob] width_us=` as you turn it |
| A6 | `enable servo` (knob still enabled) | the servo arm |
| A7 | `enable button` | `[safety] throttle to idle: stop button` |
| A8 | nothing new | the servo arm |
| B1 | nothing | the module |
| B2 | `enable starter`, `enable ign`, then `starter on`, `starter off`, `ign on`, `ign off` | the relays and their LEDs |
| B3 | as B2 | the lamp |
| B4 | `enable starter`, `enable ign`, `enable rpm`, `pulse 100`, then `ign on`, `start`, `stop` | the lamp and the `[safety]` lines |
| C1 | `enable servo`, `enable knob`, then `limit idle <width>`, `limit max <width>` | the carb arm |
| C2 | nothing | the meter |
| C3 | `enable rpm`, `enable led` | sparks, LED, `pulses=` in `status` |
| C4, C5 | `enable ign`, then `ign on`, `ign off`, `stop` | the meter, the sparks |
| C6 | nothing | the meter |
| C7 | `enable ign`, `enable starter`, `enable rpm`, `enable led`, then `ign on`, `start` | `[rpm]` in `status`, the battery voltage |

## Where a card and the firmware differ

- **B2, one more check:** typing `enable starter` and `enable ign` is the first moment those pins are driven. Neither relay may click when you type them. If one does, the relay polarity is the other way round: type `disable starter`, `disable ign`, `relay level high`, and start B2 again.
- **B2 and B3, `starter on`:** the relay drops by itself after 4 s, so the lamp goes out without `starter off`.
- **B4, waiting:** step 2 already uses one try and starts the 15 s rest, so wait until `status` shows `rest_left_ms=0` before step 4. Three failed tries lock the starter until the board is reset; after a reset the features have to be enabled again.
- **B4 and any card with `enable rpm`:** with nothing connected to `GPIO4` the input floats and can report a false speed, which makes `start` answer "engine is turning". Fit the jumper or the resistors before enabling it.
- **C1:** the knob only moves between the current limits, 1000 and 2000 by default. Widen them first if the carb needs more travel.
- **C7:** with the plugs out the engine spins faster than it will when cranking for real. If the cranking speed shown is near 1000 RPM the firmware takes it for a running engine and releases the starter early. Set `limit caught` above the cranking speed you read.
- **D3:** there is no Wi-Fi page. Lose the link by unplugging the control board instead.
- **D5:** the speed loop is not written yet.
- **`save`:** keeps sensor and link settings. A separate `relay ok` persists output approval and can enable ignition, starter and servo at boot.

## Redrawing a picture

Each picture is composed from a layout in `layouts/` and the part drawings in `svgparts/`:

```shell
python3 docs/step-cards/tools/compose.py docs/step-cards/layouts/A1.json /tmp/A1.svg /tmp/A1.html
```

The script warns about crossing wires, overlapping tags and anything outside the canvas.

## Credits

The servo, step-down, meter, resistor, button, potentiometer, LED, transistor, capacitor, switch and fuse drawings come from the [Fritzing parts library](https://github.com/fritzing/fritzing-parts), licensed CC BY-SA 3.0, and were rescaled for this project. The pictures that use them are shared under the same licence. The ESP32-S3 board, relay module, CDI, engine, battery, lamp, voltage sensor module, HX711 board, load cell, wind sensor and fuel flow sensor were drawn for this project; the board's pin order follows Espressif's ESP32-S3-DevKitC-1 v1.1 user guide.
