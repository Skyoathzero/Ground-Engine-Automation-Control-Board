# Laying out a wiring picture for a step card

Each step card of an engine test plan gets one wiring picture, built from ready-made part drawings joined by coloured wires. You do not draw anything: you write one small JSON layout per card and a script composes the picture. The wording of the cards is fixed elsewhere and is not your concern.

Folder (absolute): `/private/tmp/claude-501/-Users-aozoraterminal--t3-projects-militarydroneadapt/0a0bc8aa-094e-4510-9a4d-df4ad304f5e4/scratchpad/wiring`

## Hard rules

1. Write only `layouts/<CARD>.json` for the cards your task names, plus the generated `out/<CARD>.svg` and `out/<CARD>.html`. Touch nothing else. No git commands, no commits, no edits to any repository, no other agents, no installs, no downloads. Do not edit `compose.py`, the part files or any spec.
2. Draw every connection your spec lists for the card and no others. Use only the pins and values the spec gives.
3. Never invent a fact about the real hardware. Where the spec says something is unknown or carries a `?`, show it with a tag whose `tone` is `"warn"` and keep the `?` in its text.
4. Start from `layouts/A1.json`, a finished example, and look at `out/A1.html` rendered.

## Compose and check

```
python3 -I compose.py layouts/<CARD>.json out/<CARD>.svg out/<CARD>.html
```

The script prints `WARNING` lines for wires that cross, tags that overlap, parts that overlap and anything outside the canvas, then an `OK` line. Finish with zero warnings. The one exception: a single wire crossing is allowed if no route avoids it, and you must name it in your report.

Then look at the result: render `out/<CARD>.html` with your `html_preview` tool at 728 px wide and fix what you see (a wire running over a part, a tag hiding a pin label that is in use, cramped spacing). Repeat until it is clean. If you cannot render, say so in your report.

## Layout JSON

```json
{
  "id": "A1",
  "width": 680,
  "height": 330,
  "describe": "One or two sentences that state every connection, for screen readers.",
  "parts": [ {"ref": "esp", "part": "esp32s3", "x": 20, "y": 34, "scale": 1.5, "rot": 0} ],
  "wires": [ {"from": "esp.5V", "to": "r1.A", "color": "red", "via": [[402.5, 226], [230, 226]], "existing": false} ],
  "junctions": [ [370, 250.6] ],
  "tags": [ {"at": "esp.5V", "text": "5V", "dx": -18, "dy": 22, "tone": "plain"} ],
  "labels": [ {"x": 20, "y": 22, "text": "free text", "size": 12, "muted": true, "anchor": "start"} ]
}
```

- `width` is always 680. `height` is what the card needs, between 240 and 480. Keep 14 units clear at every edge.
- `parts`: `part` is a file name in `../svgparts` without extension. `x`, `y` is the top-left corner after rotation. `scale` multiplies the part's own size. `rot` is 0, 90, 180 or 270 clockwise.
- `wires`: `from` and `to` are `"ref.PIN"`, or an absolute `[x, y]` point. `via` lists the corner points in between; use horizontal and vertical runs. `color` is one of red, black, yellow, orange, brown, blue, green, white, grey, purple. `"existing": true` draws the wire dashed, for a connection that is already on the engine.
- `junctions`: a dot where wires meet. A wire that ends on another wire must end exactly on it and have a junction there.
- `tags`: a white pill of text with a thin leader to its anchor. `at` is `"ref.PIN"`, `"ref"` (the part's centre) or `[x, y]`. `dx`, `dy` move the pill away from the anchor. `tone` is `plain`, `warn` (yellow, for unknowns) or `muted`.
- `labels`: plain text placed at `x`, `y`.

To see a part's size and pin names, read `../svgparts/<part>.json`. Pin coordinates there are in the part's own units; the script places them for you.

## Which part stands for what

| In the spec | Part | Pins to use |
|---|---|---|
| ESP32-S3 | `esp32s3`, scale about 1.5 | `5V`, `3V3`, `GND`, `GPIO1`, `GPIO4`, `GPIO5`, `GPIO6`, `GPIO7`, `GPIO8`, `GPIO9`, `GPIO10`, `GPIO18`. `GND_2`, `GND_3`, `GND_4` are more ground pins on the top edge. |
| Servo plug (ORG, RED, BRN) | `servo` | `SIG` is the orange wire, `VCC` the red, `GND` the brown. Draw those wires orange, red and brown, whatever colours the picture's own stubs have. |
| CDI, RPM plug (YEL, RED, BRN) | `cdi` | `RPM_YEL`, `RPM_RED`, `RPM_BRN`; spark leads `HT1`, `HT2`; sensor cable end `SENSOR`; power pair `PWR_RED`, `PWR_BLK`. |
| Relay module, relay 1, relay 2 | `relay2` | Header: `VCC`, `IN1`, `IN2`, `GND`, and the 3-pin header `JD-VCC`, `VCC_J`, `GND_J`. Relay 1 contacts: `COM` is `K1_B`, `NO` is `K1_A`. Relay 2 contacts: `COM` is `K2_B`, `NO` is `K2_A`. |
| Battery, supply | `battery12` | `POS`, `NEG` |
| Step-down | `stepdown` | `IN+`, `IN-`, `OUT+`, `OUT-` |
| Meter | `meter` | `V` (red probe wire), `COM` (black probe wire) |
| Resistor | `resistor` | `A`, `B`. Always tag it with its value. |
| Fuse | `fuse` | `A`, `B`. Tag it `fuse` plus its rating when the spec gives one. |
| Lamp | `lamp` | `A`, `B` |
| Arm switch | `toggle` | `COM`, `ON`. Tag it `arm switch`. |
| Push button | `button` | `A`, `B` |
| Potentiometer | `pot` | `END1`, `WIPER`, `END2` |
| LED | `led` | `ANODE` is the long leg, `CATHODE` the short leg |
| NPN transistor | `npn` | `E`, `B`, `C`. Add a warn tag: `check your transistor's leg order ?` |
| Capacitor | `cap` | `POS`, `NEG` |
| Engine, spark plugs, hall sensor | `engine` | `PLUG_L`, `PLUG_R`, `SENSOR` |
| Anything with no part (for example the starter) | none | End the wire at a free point and put a tag there naming it. |

## Style

- Positive supply wires red, ground wires black, signal wires blue. Wires that are a real coloured wire on the engine take that colour: servo orange/red/brown, RPM plug yellow/red/brown.
- Every pin that a wire touches gets a tag with the pin's name, placed where it does not cover another pin that is in use.
- Whenever a relay's screw terminals are used, tag the screws `COM` and `NO` and add this muted label: `Screw order: follow your tape marks from B1 and B2.`
- Whenever the ESP32-S3 is in the picture, add this muted label at the top: `ESP32-S3-DevKitC-1 layout shown. Check the labels printed on your board.`
- Leave generous space. Keep wires off the parts. Do not let a wire run along another wire for long stretches at less than 10 units apart.
- Put the ESP32-S3 where most of its used pins face the other parts; rotate small parts so their legs face the wires.

## Final report

Reply with: the cards done, for each one the script's `OK` line, whether you rendered it, any crossing you kept and why, and anything in the spec you could not show. Nothing else.
