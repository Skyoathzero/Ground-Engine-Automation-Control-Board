import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import compose

ROOT = os.path.dirname(HERE)
HEAD_SOURCE = os.path.join(ROOT, "page-1.html")

EXTRA_CSS = """  .tp h2 { font-size: 15px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; margin: 22px 0 8px; color: var(--info, #3b9eff); }
  .who { display: inline-block; font-size: 12px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; margin: 6px 0 6px; padding: 2px 9px; border-radius: 999px; border: 1.5px solid var(--border, #555); }
  .who.build { border-color: var(--warning, #d9a400); color: var(--warning, #d9a400); }
  .who.test { border-color: var(--success, #3fb950); color: var(--success, #3fb950); }
"""


def code(text):
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", text).replace("[blank]", '<span class="blank"></span>')


def checklist(items):
    rows = "".join('<li><label><input type="checkbox"><span>%s</span></label></li>' % code(item) for item in items)
    return "<ol>%s</ol>" % rows


def picture(card_id, instance):
    layout = json.load(open(os.path.join(ROOT, "layouts", card_id + ".json")))
    layout["id"] = instance
    svg, warnings = compose.compose(layout)
    for warning in warnings:
        print("%s WARNING %s" % (instance, warning))
    return svg


def retrofit(name):
    with open(os.path.join(ROOT, name + ".svg")) as drawing:
        return '<div class="figure">%s</div>' % drawing.read()


def card(number, title, tag, layout_id, build, test, passes, stop):
    if number in ("R1", "R2", "R3"):
        tag = "Legacy 12 V module only · NOT SLA-05VDC"
    elif number == "F2":
        tag = "Legacy sensor only · NOT OF05ZAT"
    return """  <article class="card">
    <header><span class="num">%s</span><h4>%s</h4><span class="tag">%s</span></header>
    <div class="body">
      %s
      <div class="steps">
        <span class="who build">Mechanic builds</span>
        %s
        <span class="who test">You test</span>
        %s
        <p class="pass"><b>Pass</b> %s</p>
        <p class="stop"><b>Stop if</b> %s</p>
      </div>
    </div>
  </article>
""" % (number, title, tag, picture(layout_id, "G" + number), checklist(build), checklist(test), code(passes), code(stop))


SECTIONS = [
    ("Relay", [
        ("R1", "Relay module to the edge ESP32", "edge on USB power · screws empty", "R1",
         ["Pull the small jumper cap off the relay's 3-pin header (`JD-VCC`, `VCC`, `GND`) and keep it. Do this before anything else: with the cap on, the battery's 12 V reaches the ESP32.",
          "With only its USB power connected, measure the edge ESP32's `5V` pin to a `G` pin. Reading: [blank] V. It must be about 5 V. A board with two USB sockets marked `USB` and `COM` reads far less until the two small pads marked `IN-OUT` on its underside are joined with a drop of solder.",
          "Place every wire by the white lettering on the relay board, not by its position in the picture: the pin order reads the other way round when the module is turned.",
          "ESP32 `5V` to relay `VCC`.",
          "ESP32 `GPIO7` to relay `IN1` (starter relay).",
          "ESP32 `GPIO10` to relay `IN2` (ignition relay).",
          "Battery + through a 5 A fuse to relay `JD-VCC`.",
          "Battery − to relay `GND` on the 3-pin header.",
          "Leave all six screw terminals empty.",
          "Connect the battery while the ESP32's USB cable is unplugged: no click. Then plug in its USB power: still no click."],
         ["Control board on the computer. Run `python3 scripts/stand.py`: the panel's top line says `EDGE answering`.",
          "Press `e`: the panel shows `outputs enabled`, and no relay clicks.",
          "Press `i`: relay 2 clicks on, its LED lights and the panel shows `ignition ON`. Press `i` again: it lets go.",
          "Press `i` so relay 2 is on, then hold SPACE: relay 1 clicks on. Let go: it lets go. With the rocker and button wired and switched on, use them instead: the panel then refuses `i` and SPACE.",
          "With relay 2 on, unplug the control board from the computer: relay 2 lets go within about a second. Plug it back in; the panel finds it again by itself.",
          "If the panel shows `ignition ON` and the relay does not move, press `?` and follow what it prints.",
          "Only after an isolated contact test passes, `relay ok` saves approval for the next power-up. A change of polarity requires a new `relay check`.",
          "Unplug the edge board's USB power and plug it back in: no click while it starts."],
         "the relays move only on a command, and let go when the control board disappears.",
         "a relay clicks by itself, moves the opposite way to what the panel shows, or stays on after the control board is unplugged."),
        ("R2", "Ignition relay into the CDI power lead", "on the engine · this is the stop", "C4",
         ["With the beeper, find each relay's screws: the two that beep together with no power are `COM` and `NC`; the third is `NO`. Mark `NO`. With the relay switched on, `NO` beeps with `COM`. Mark `COM`.",
          "Take the CDI's red wire off whatever feeds it now.",
          "Supply + through a 3 A fuse to relay 2 `COM`.",
          "Relay 2 `NO` to the CDI red wire. The CDI black wire stays where it is."],
         ["Edge on its USB power at the engine, control board on the computer, panel running. With the panel showing `ignition off`, measure CDI red to black: 0 V.",
          "Press `i` and measure again. Reading: [blank] V. It must not be above 12 V.",
          "Fuel off, both plugs out and lying on engine metal. Ignition on, turn the hub by hand: a spark each turn.",
          "Press `x`, turn the hub five times: no spark.",
          "Press `i`, unplug the control board, turn the hub five times: no spark. Plug it back in."],
         "the CDI has power and sparks only while ignition is commanded on and the control board is answering.",
         "there is a spark after `x` or with the control board unplugged, or the CDI reads above 12 V."),
        ("R3", "Starter relay and arm switch", "on the engine · arm switch off", "C6",
         ["Find the starter's thin control wire, the one a start button would feed. It is not the thick motor cable.",
          "Battery disconnected: measure from that wire to battery −. Reading: [blank] Ω. It must be above 2 Ω.",
          "Battery + through a 10 A fuse to the arm switch, arm switch to relay 1 `COM`.",
          "Relay 1 `NO` to the starter control wire.",
          "Leave the arm switch off."],
         ["Fuel off, plugs out and lying on engine metal, hands and tools clear of the ring gear.",
          "Card N2 must be done first, so the edge reads RPM. Edge on its USB power at the engine, control board on the computer, panel running. Rocker to `I`.",
          "Arm switch off, hold the starter button: relay 1 clicks but the engine does not move. Let go.",
          "Arm switch on, hold the starter button for two seconds: it cranks while held and stops when you let go.",
          "Read the cranking speed on the panel's `rpm`. Reading: [blank] RPM. Lowest battery voltage while cranking: [blank] V."],
         "it cranks only with the arm switch on and only while the button is held, and the ESP32 does not restart.",
         "the starter keeps turning after the button is let go. Rocker to `O` and arm switch off at once."),
    ]),
    ("Control", [
        ("K1", "CDI switch, starter button and throttle knob to the control ESP32", "at the computer · edge outputs not needed", "K1",
         ["Starter button module, three pins: with the beeper, find the two pins that beep only while the button is pressed. Pins: [blank] and [blank].",
          "One of those two pins to ESP32 `GPIO13`, the other to ESP32 `G`.",
          "The third pin stays empty, even if it is marked `VCC`. Nothing on this module goes to `3V3` or `5V`.",
          "CDI rocker switch: with the beeper, find the two terminals that beep only at `I`. The third terminal is for its lamp and stays empty.",
          "One of those two terminals to ESP32 `GPIO12`, the other to ESP32 `G`.",
          "Meter on ohms across the knob board's screws, two at a time, while turning the knob. The pair that stays near 10 kΩ are the two ends. The third screw is the wiper: screw [blank].",
          "One end screw through a 3.3 kΩ resistor to ESP32 `3V3`, never to 5 V.",
          "Wiper screw to ESP32 `GPIO4`.",
          "The other end screw to ESP32 `G`."],
         ["Run `python3 scripts/stand.py` and press `b`: the `KNOB` line shows the knob, the CDI switch and the starter button.",
          "Flip the rocker: `CDI switch` changes between `O` and `I`.",
          "Rocker at `O`. The button untouched: `starter button` shows `up`. If it shows `DOWN`, the wrong two pins are wired: stop and redo the beeper test.",
          "Press the button: `starter button` changes to `DOWN`, and back to `up` when you let go.",
          "With the edge answering: rocker to `I`: the panel shows `ignition ON`. Rocker to `O`: `ignition off`.",
          "Rocker at `I`, pull the wire off `GPIO12`: `ignition off`. Put it back: ignition comes back on.",
          "Rocker at `I`, hold the button: relay 1 stays on while it is held and lets go when you let go.",
          "Rocker at `O`: the starter button and the knob do nothing.",
          "Rocker still at `O`, press `i` in the panel: it is refused and ignition stays off. At `O` nothing can switch ignition on.",
          "Rocker to `I`, press `x`: `ignition off`, and it stays off with the rocker at `I`. Press `i`: `ignition ON` again.",
          "Turn the knob end to end. Lowest reading: [blank] mV, it must be under 150. Highest: [blank] mV, it must be between 2000 and 2700.",
          "If the reading falls when you turn the knob up, swap the two end wires.",
          "Press `:` and type `knob full` with the hundred just below the highest reading. Highest 2480: `knob full 2400`.",
          "Pull the wiper wire off the ESP32: the panel shows `BROKEN WIRE`. Put it back. Do the same with the ground wire.",
          "With the edge answering and the knob at its lowest: the panel shows `armed yes`.",
          "Press `:` and type `save` to keep the inputs on and the full setting at every power-up."],
         "the rocker switches ignition on and off, the starter runs only while the button is held and only with ignition on, and each pulled knob wire shows `BROKEN WIRE`.",
         "ignition is on with the rocker at `O`, the starter keeps running after the button is let go, or the knob shows `open` with a wire pulled off."),
    ]),
    ("Stop", [
        ("X1", "Stop button at the engine", "on the engine · sends the throttle to idle", "A7",
         ["Mount a push button where it is easy to reach from beside the engine, away from the propeller.",
          "One leg of the button to ESP32 `GPIO9`.",
          "The other leg to ESP32 `GND`."],
         ["With the beeper from `GPIO9` to `GND`: it beeps only while the button is pressed.",
          "Edge on its own power, control board on the computer, panel running. Press `:` and type `edge enable button`.",
          "Press `+` twice: the panel shows throttle 10%.",
          "Press the stop button: the panel shows throttle 0% and `THROTTLE LATCHED`. Let go, then press `0`: the latch clears.",
          "Press `:` and type `edge save`, so the button is read after every power-up."],
         "every press sends the throttle to idle and holds it there until `0` is pressed.",
         "the panel shows `THROTTLE LATCHED` while nobody touches the button."),
    ]),
    ("Temperature", [
        ("T1", "Temperature sensor (thermocouple) to the edge ESP32", "on the engine · module away from heat", "T1",
         ["With the beeper, from the probe's metal tip to each of its two wires. Beeps: yes / no [blank]. If it beeps, tell me first: the tip then has to be insulated from engine metal.",
          "The two probe wires into the module's screw terminal, `+` and `−`. The wire a magnet attracts is `−`.",
          "Module `VCC` to ESP32 `3V3`, never to 5 V. Module `GND` to ESP32 `GND`.",
          "Module `SCK` to ESP32 `GPIO12`. Module `CS` to ESP32 `GPIO11`. Module `SO` to ESP32 `GPIO13`.",
          "Mount the module away from the engine and exhaust: it tolerates 85 °C at most.",
          "Keep the probe lead away from the spark leads and the CDI.",
          "Fix the probe tip on the cylinder head. Position: [blank]"],
         ["Measure module `VCC` to `GND`: [blank] V. It must be about 3.3 V.",
          "Edge on its own power, control board on the computer, panel running. Press `s`: the panel's `temp` shows `ok` and about room temperature. Reading: [blank] °C.",
          "`temp open` means a probe wire is loose. `temp none` means the module is not answering: check its five wires.",
          "Hold the probe tip in your hand: the reading rises. If it falls, swap the two probe wires.",
          "`s` also saved it, so the sensor is read after every power-up."],
         "the reading is near room temperature with a cold engine and rises when the tip is warmed.",
         "the reading falls when the tip is warmed, stays at 0, or jumps about with the engine running."),
    ]),
    ("Servo", [
        ("S1", "Throttle servo and its 5 V supply", "edge on the computer · cable unhooked first", "A6",
         ["Unhook the red cable clevis from the servo arm.",
          "Battery + through a 5 A fuse to step-down `IN+`. Battery − to step-down `IN−`.",
          "Before connecting the servo, turn the step-down's screw until its output reads 5.0 V. Reading: [blank] V",
          "Step-down `OUT+` to the servo's red wire. Step-down `OUT−` to the servo's brown wire.",
          "Servo brown wire also to ESP32 `GND`.",
          "ESP32 `GPIO18` to the servo's orange wire.",
          "470 µF capacitor across `OUT+` and `OUT−`, stripe side to `OUT−`."],
         ["Edge board on the computer for this card. Run `python3 scripts/stand.py console --board edge` and type `enable servo`: the servo holds still without buzzing.",
          "Type `throttle 1500`, `throttle 1200`, `throttle idle`: the arm follows each one. Note which way pulls the cable: [blank]",
          "At `throttle 1500`, pull the orange wire off: the arm holds, moves or goes limp: [blank]. Put it back.",
          "Hook the clevis back on. Step with `throttle` in steps of 50 to find the carb's idle stop and full open. Idle: [blank] µs. Full: [blank] µs.",
          "Type `limit idle` and `limit max` with those two numbers. They are remembered."],
         "the arm follows every command and stops at both limits without straining.",
         "the servo buzzes hard, gets hot, or the ESP32 restarts when it moves."),
    ]),
    ("Sensor", [
        ("N1", "Fallback: CDI RPM plug to the ESP32", "only if card N2 disturbs the spark", "C2",
         ["CDI powered, engine still. On the CDI's loose 3-pin plug put the black probe on brown. Red probe on red: [blank] V. Red probe on yellow: [blank] V.",
          "Send me those two numbers. They decide the resistor on the yellow wire.",
          "Yellow wire through that resistor to ESP32 `GPIO4`.",
          "Brown wire to ESP32 `GND`. The red wire stays empty."],
         ["Measure `GPIO4` to `GND`: under 3.3 V, with the ESP32 powered and with its USB unplugged.",
          "Edge on its own power, control board on the computer, panel running. Fuel off, plugs out and lying on engine metal. Press `:` and type `edge rpm plug`, then `edge enable rpm`.",
          "Turn the hub by hand five full turns: the panel's `pulses` goes up by 5.",
          "Press `:` and type `edge save`, so RPM reading comes back by itself after every power-up."],
         "one pulse is counted for each full turn.",
         "`GPIO4` reads above 3.3 V, or the count does not match the turns. Tell me what you saw."),
        ("N2", "RPM through the optocoupler board", "on the engine · channel 1 of the board", "N2",
         ["Engine off, CDI off. Tap the hall sensor cable at its black inline plug; do not cut the cable.",
          "Sensor signal wire to the screw marked `IN1` on the optocoupler board, sensor ground wire to the `G` next to it. Go by the printed labels. The sensor's supply wire is not tapped.",
          "The screw marked `V1`, opposite `IN1`, to ESP32 `GPIO5`. The `G` next to it to ESP32 `GND`.",
          "No resistor, and no 5 V or 3.3 V, on this board."],
         ["CDI powered, turn the hub by hand: the small light of channel 1 blinks once per turn.",
          "Edge on its own power, control board on the computer, panel running. Press `s`, then turn the hub five turns: the panel's `pulses` goes up by 5. If it stays where it was, swap the two wires on the `IN1` side.",
          "Plugs out and lying on engine metal: the spark is as strong with the board connected as with its two `IN1` side wires removed.",
          "`s` also saved it, so RPM reading comes back by itself after every power-up."],
         "one pulse is counted for each full turn and the spark is unchanged.",
         "the spark gets weaker or irregular with the board connected. Remove the two wires on the `IN1` side and tell me."),
    ]),
    ("Monitoring", [
        ("V1", "CDI and servo voltage to the edge ESP32", "on the engine · two small modules", "V1",
         ["Before connecting anything, measure both leads with the meter. CDI red to black with ignition on: [blank] V. Servo red to brown: [blank] V. If either is above 16 V, do not connect its module.",
          "Module 1: the screw marked `VCC` to the CDI's red wire, at the relay 2 `NO` screw.",
          "Module 1: header pin `S` to ESP32 `GPIO2`. Header pin `-` to ESP32 `G`.",
          "Module 2: the screw marked `VCC` to the servo's red wire, at step-down `OUT+`.",
          "Module 2: header pin `S` to ESP32 `GPIO3`. Header pin `-` to ESP32 `G`.",
          "On both modules the header pin `+` and the screw marked `GND` stay empty."],
         ["Edge on its own power, control board on the computer, panel running. Press `:` and type `edge enable volts`.",
          "The panel's `servo V` shows about what the meter read. Panel: [blank] V.",
          "Ignition off: `cdi V` shows about 0. Rocker to `I`: it shows about what the meter read. Panel: [blank] V.",
          "Fuel off, plugs out and lying on engine metal. Hold the starter button for two seconds and watch `cdi V`. Lowest value: [blank] V.",
          "Press `:` and type `edge save`, so the voltages are read after every power-up."],
         "both readings are within half a volt of the meter.",
         "a reading shows `OVER RANGE`. Take that module's `VCC` wire off and measure the lead with the meter."),
        ("W1", "Wind speed sensor to the edge ESP32", "at the stand · sensor on 3V3 only", "W1",
         ["Mount the sensor upright and bolted down, where it cannot reach the propeller if it comes loose. Position: [blank]",
          "The wire colours differ between sellers: go by the sheet that came with the sensor. `VCC`: [blank]. `GND`: [blank]. Signal: [blank].",
          "Sensor `VCC` to ESP32 `3V3`, never to 5 V or 12 V.",
          "Sensor `GND` to ESP32 `G`.",
          "Sensor signal wire to ESP32 `GPIO14`.",
          "Write down the seller's formula, or the pulses per turn: [blank]"],
         ["Edge on its own power, control board on the computer, panel running. Press `:` and type `edge enable wind`: the panel's `wind` shows 0.0 with the cups still.",
          "Spin the cups by hand: the number rises, and falls back to 0.0 when they stop.",
          "Send me the seller's formula. I answer with the number for `edge wind factor`.",
          "Press `:` and type `edge save`, so the wind is read after every power-up."],
         "the reading is 0.0 with the cups still and rises when they spin.",
         "the reading is above 0.0 with the cups held still, or jumps when the engine runs while the cups are held."),
        ("F2", "Fuel flow sensor in the fuel hose", "on the engine · fuel off, engine cold", "F2",
         ["Fuel tap closed, engine cold, a tray and a rag under the hose. No flame or spark nearby.",
          "Cut the fuel hose between the fuel filter and the carburettor. The arrow on the sensor points to the carburettor.",
          "Push the hose fully onto both barbs and put a clamp on each.",
          "Fix the sensor lying flat where you can see it, away from the exhaust and the cylinders.",
          "Sensor red wire to ESP32 `3V3`, never to 5 V or 12 V.",
          "Sensor black wire to ESP32 `G`.",
          "Sensor signal wire, usually yellow, to ESP32 `GPIO15`.",
          "Open the fuel tap and watch both barbs for one minute: completely dry."],
         ["Edge on its own power, control board on the computer, panel running. Press `:` and type `edge enable flow`: the panel's `flow` shows `not calibrated`.",
          "If the seller's sheet gives the pulses per litre, type `edge flow factor` with that number and skip the next two steps.",
          "Type `edge flow zero`. Take the hose off the carburettor and let exactly 200 mL run through the sensor into a measuring cup. Put the hose back and clamp it.",
          "Type `edge flow measured 200`: the panel shows `used 200 mL`. If it is refused, the sensor gave no pulses: tell me, it may need more than 3.3 V.",
          "Type `edge save`, so the flow is read after every power-up.",
          "Engine at half throttle for one minute: `flow` shows a steady number. At idle it may show 0, because the small sensor does not turn below about 40 mL per minute.",
          "The engine idles and picks up exactly as it did before the sensor was fitted."],
         "the cup volume reads within 10 mL on the panel, and the engine runs as it did without the sensor.",
         "fuel seeps anywhere, the sensor body turns soft, cloudy or cracked, or the engine hesitates. Take the sensor out and join the hose again."),
        ("F1", "Optional: fuel scale under the tank", "beside the engine · not on the engine frame", "F1",
         ["Bolt the end of the load cell that the cable comes out of to a firm base that does not stand on the engine frame. The arrow printed on the end of the cell points down.",
          "Bolt a flat plate on the other end. The tank stands on that plate. Nothing may touch the tank or the plate except the fuel hose, and the hose hangs loose.",
          "Load cell red to HX711 `E+`, black to `E-`, white to `A-`, green to `A+`.",
          "HX711 `VCC` to ESP32 `3V3`, never to 5 V. HX711 `GND` to ESP32 `G`.",
          "HX711 `DT` to ESP32 `GPIO16`. HX711 `SCK` to ESP32 `GPIO17`.",
          "Keep the four thin load cell wires away from the spark leads and the CDI."],
         ["Edge on its own power, control board on the computer, panel running. Press `:` and type `edge enable fuel`: the panel's `fuel` shows `not calibrated`. `no reading` means the HX711 is not answering: check its four wires to the ESP32 and the four load cell wires.",
          "Empty tank on the plate, hose connected. Type `edge fuel empty`.",
          "Put a known weight on the tank, for example a sealed 1 kg pack. Type `edge fuel weight 1000`, the weight in grams. The panel shows about 1000 g.",
          "Take the weight off: about 0 g. Put it back: about 1000 g again.",
          "Fill the tank. Type `edge fuel full`: the panel shows 100%.",
          "Type `edge save`, so the scale is read after every power-up.",
          "Engine idling for one minute: the grams fall slowly and the panel shows a flow."],
         "the known weight reads within 20 g, and the reading comes back to the same value after the tank is lifted and put back.",
         "the reading drifts by more than 20 g with nothing touched, or jumps when the engine runs. The tank or hose is touching something, or the base shakes."),
    ]),
]


def main():
    head = open(HEAD_SOURCE).read()
    head = head[:head.index("<body>")]
    head = re.sub(r"<title>.*?</title>", "<title>Build guide</title>", head)
    head = head.replace("</style>", EXTRA_CSS + "</style>")
    lede = "The mechanic wires one card, you test it while the next one is being wired. Order across the components: R1, K1, X1, S1, N2, T1, R2, R3, then the monitoring cards V1, W1, F2 in any order. Card F1 is optional. Card N1 is a fallback. The relay cards are tested with the edge on its own USB power at the engine and the control board on the computer. The servo and sensor cards are tested with the edge on the computer."
    credit = '  <p class="credit">Part drawings: servo, step-down, meter, resistor, button, potentiometer, LED, transistor, capacitor, switch and fuse from the Fritzing parts library, CC BY-SA 3.0. The rest drawn for this project.</p>\n'
    replacements = {
        "Relay": ("relay-5v", "SLA-05VDC: do not reuse the 12 V feed or the original input wiring."),
        "Monitoring": ("flow-of05", "OF05ZAT: do not use the original F2 pinout or fuel procedure."),
    }
    for section, cards in SECTIONS:
        parts = [head, "<body>\n", '<div class="tp">\n',
                 "  <h3>Build guide · %s</h3>\n" % section, '  <p class="lede">%s</p>\n' % lede]
        if section in replacements:
            name, warning = replacements[section]
            parts.append('<div class="gate"><b>%s</b> Bench proposal only.</div>' % warning)
            parts.append(retrofit(name))
        for spec in cards:
            parts.append(card(*spec))
        parts.append(credit)
        parts.append("</div>\n</body>\n</html>\n")
        target = os.path.join(ROOT, "build-%s.html" % section.lower())
        open(target, "w").write("".join(parts))
        print("wrote %s (%d bytes)" % (target, os.path.getsize(target)))


if __name__ == "__main__":
    main()
