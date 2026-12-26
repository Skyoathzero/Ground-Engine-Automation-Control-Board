import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_guide
import compose

ROOT = os.path.dirname(HERE)

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
ORDER = ["R1", "K1", "X1", "S1", "N2", "T1", "R2", "R3", "V1", "W1", "F2", "F1", "N1"]

CSS = """
  @page { size: A4; margin: 14mm 13mm 15mm 13mm; }
  :root { --foreground: #16181d; --muted-foreground: #5b616b; --card: #ffffff; --border: #c9cdd4;
          --background: #ffffff; --info: #1c63c9; --warning: #9a6200; --success: #1a7a37;
          --destructive: #c0262d; --radius: 8px; }
  html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { margin: 0; font-family: Helvetica, Arial, sans-serif; color: var(--foreground); font-size: 10.5pt; line-height: 1.45; }
  h1 { font-size: 26pt; margin: 0 0 6pt; line-height: 1.15; }
  h2 { font-size: 16pt; margin: 0 0 8pt; padding-bottom: 4pt; border-bottom: 2px solid var(--info); break-after: avoid; }
  h3 { font-size: 12pt; margin: 14pt 0 5pt; break-after: avoid; }
  p { margin: 0 0 7pt; }
  ul, ol { margin: 0 0 8pt; padding-left: 16pt; }
  li { margin: 0 0 3pt; }
  code { font-family: Menlo, Consolas, monospace; font-size: 9.5pt; font-weight: 600; background: #eef1f5; padding: 0 3pt; border-radius: 3px; }
  table { width: 100%; border-collapse: collapse; margin: 0 0 10pt; font-size: 9.8pt; break-inside: avoid; }
  th, td { text-align: left; padding: 4pt 7pt 4pt 0; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--muted-foreground); font-weight: 600; font-size: 9pt; }
  .chapter { break-before: page; }
  .cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; }
  .cover .kicker { color: var(--info); font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; font-size: 10pt; margin-bottom: 10pt; }
  .cover .sub { font-size: 13pt; color: var(--muted-foreground); margin-bottom: 22pt; }
  .cover .meta { font-size: 9.5pt; color: var(--muted-foreground); }
  .box { border: 1.5px solid var(--border); border-radius: 8px; padding: 9pt 11pt; margin: 0 0 10pt; break-inside: avoid; }
  .box.warn { border-color: var(--warning); }
  .box.warn b.lead { color: var(--warning); }
  .box.stop { border-color: var(--destructive); }
  .box.stop b.lead { color: var(--destructive); }
  .figure { margin: 0 0 10pt; break-inside: avoid; }
  .figure svg, svg.dia { display: block; width: 100%; height: auto; border-radius: 8px; }
  .figure.tall svg { max-height: 205mm; width: auto; max-width: 100%; margin: 0 auto; }
  .caption { color: var(--muted-foreground); font-size: 9pt; margin: 3pt 0 0; }
  .card { border: 1px solid var(--border); border-radius: 8px; padding: 9pt 12pt; margin: 0 0 12pt; break-before: page; }
  .card.first { break-before: auto; }
  .card > header { display: flex; align-items: baseline; gap: 8pt; margin-bottom: 8pt; flex-wrap: wrap; }
  .num { font-family: Menlo, Consolas, monospace; font-weight: 700; font-size: 10pt; padding: 1pt 8pt; border-radius: 999px; border: 1.5px solid var(--info); color: var(--info); }
  .card h4 { margin: 0; font-size: 13pt; }
  .tag { margin-left: auto; color: var(--muted-foreground); font-size: 9pt; }
  .body { display: block; }
  .card svg.dia { margin: 0 auto 7pt; break-inside: avoid; max-height: 98mm; width: auto; max-width: 100%; }
  .steps ol { margin: 0 0 6pt; padding: 0; list-style: none; counter-reset: s; columns: 2; column-gap: 16pt; font-size: 9.6pt; }
  .steps li { counter-increment: s; margin: 0 0 4pt; break-inside: avoid; }
  .steps label { display: grid; grid-template-columns: 13pt 1fr; gap: 6pt; }
  .steps input { margin: 2pt 0 0; width: 10pt; height: 10pt; }
  .steps label > span::before { content: counter(s) ". "; font-weight: 700; }
  .who { display: inline-block; font-size: 8.5pt; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; margin: 4pt 0 5pt; padding: 1pt 8pt; border-radius: 999px; border: 1.5px solid var(--border); break-after: avoid; }
  .who.build { border-color: var(--warning); color: var(--warning); }
  .who.test { border-color: var(--success); color: var(--success); }
  .pass b, .stop b { display: inline-block; min-width: 48pt; font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.06em; }
  .pass b { color: var(--success); }
  .stop b { color: var(--destructive); }
  .steps p { margin: 0 0 5pt; break-inside: avoid; }
  .blank { display: inline-block; width: 46pt; border-bottom: 1.2px solid var(--foreground); margin: 0 3pt; }
  .credit { color: var(--muted-foreground); font-size: 8.5pt; }
"""


def figure(card_id, instance, caption):
    path = os.path.join(ROOT, "layouts", card_id + ".json")
    if not os.path.exists(path):
        return '<div class="box warn"><b class="lead">Picture not ready:</b> %s</div>' % caption
    layout = json.load(open(path))
    layout["id"] = instance
    svg, warnings = compose.compose(layout)
    for warning in warnings:
        print("%s WARNING %s" % (instance, warning))
    shape = "figure tall" if float(layout["height"]) > float(layout["width"]) else "figure"
    return '<div class="%s">%s<p class="caption">%s</p></div>' % (shape, svg, caption)


def cards_in_order():
    by_id = {}
    for _, cards in build_guide.SECTIONS:
        for spec in cards:
            by_id[spec[0]] = spec
    html = "".join(build_guide.card(*by_id[card_id]) for card_id in ORDER)
    return html.replace('<article class="card">', '<article class="card first">', 1)


def git_revision():
    repo = ROOT
    try:
        return subprocess.check_output(["git", "-C", repo, "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def body():
    return """
<section class="cover">
  <div class="kicker">Build and test manual</div>
  <h1>Engine test stand<br>ESP32 remote start, stop and throttle</h1>
  <div class="sub">For the mechanic who wires it and the person who tests it.</div>
  <div class="box stop"><b class="lead">New hardware: use R1B and F2B first.</b> The old 12 V relay diagrams and F2 connector do not apply to the SONGLE SLA-05VDC and AICHI OF05ZAT.</div>
  <div class="box">
    <b>Original prototype.</b> Check one card at a time. Stop at any failed test. N2 is the primary RPM circuit; N1 is the fallback.
  </div>
  <div class="box stop">
    <b class="lead">Not covered: running the engine.</b> This manual ends with the first crank with the spark plugs out. Starting the engine stays locked until the load on the propeller hub and the way the engine is stopped by hand are settled.
  </div>
  <div class="meta">Prototype baseline %(rev)s · Retrofit drawings are conditional, not a wiring sign-off.</div>
</section>
<section class="chapter">
  <h2>R1B · Replacement relay interface</h2>
  %(relay)s
  <p>Before powering even the ESP32, isolate the starter, ignition and relay supply, release the servo linkage and switch the remote off. A saved approval survives firmware uploads. A GPIO setting cannot guarantee a safe state while unpowered.</p>
  <p>On the isolated edge console record <code>status</code>. Disable ignition and starter outputs. Only for the verified inverting driver shown, <code>relay level high</code> sets the ESP side and clears boot approval. Check both selectors, input reference and release margin separately. Require a new dummy-load check before approval.</p>
</section>
<section class="chapter">
  <h2>F2B · Replacement meter</h2>
  %(flow)s
  <p>Plate vertical, arrow downstream. Keep the sensor out of petrol service pending written compatibility for the entire wetted path and a restriction check. A stopped or disconnected sensor can also show zero.</p>
  <p>Use the isolated edge USB console. Record the prior factor. <code>flow clear</code> removes it; <code>flow zero</code> resets volume only. After a measured bench sample, <code>flow check &lt;mL&gt;</code> previews without saving. Compare a second sample before saving a verified <code>flow factor</code>. The reference value is not a default.</p>
</section>

<section class="chapter">
  <h2>1 · Original prototype · not the 5 V replacement</h2>
  <p>Two small computer boards talk to each other by radio.</p>
  <ul>
    <li><b>Edge board</b> (ESP32-S3) sits at the engine. It switches two relays, moves the throttle servo and counts engine revolutions.</li>
    <li><b>Control board</b> (ESP32-S3) sits at the computer. Commands are typed there and sent to the edge board.</li>
  </ul>
  <p>What the edge board does by itself, whatever it is told:</p>
  <ul>
    <li>The starter relay is never on for longer than the crank limit in one go. On the stand that limit is 30 seconds, with no rest time and no lock after failed tries; <code>edge crank</code>, <code>edge rest</code> and <code>edge tries</code> change them.</li>
    <li>With <code>edge guard on</code>, the starter relay lets go as soon as the engine is seen running, and ignition is cut on overspeed or a lost pulse signal. On the stand the guard is off until the engine speeds are set, so RPM is shown and nothing acts on it.</li>
    <li>If power reaches the relay board before the ESP32, a relay can pull in for a moment. Arm the starter line last.</li>
    <li>If the control board stops answering, ignition goes off and the throttle goes to idle within about one second.</li>
    <li><code>stop</code> switches ignition and starter off and sends the throttle to idle at once.</li>
  </ul>
  %(full)s
  <h3>Edge board pins</h3>
  <table>
    <tr><th>Pin</th><th>Goes to</th><th>Used on card</th></tr>
    <tr><td><code>5V</code></td><td>Relay module <code>VCC</code></td><td>R1</td></tr>
    <tr><td><code>GPIO7</code></td><td>Relay module <code>IN1</code>, the starter relay</td><td>R1, R3</td></tr>
    <tr><td><code>GPIO10</code></td><td>Relay module <code>IN2</code>, the ignition relay</td><td>R1, R2</td></tr>
    <tr><td><code>GPIO18</code></td><td>Throttle servo, orange wire</td><td>S1</td></tr>
    <tr><td><code>GPIO4</code></td><td>CDI loose 3-pin plug, yellow wire, through a resistor</td><td>N1</td></tr>
    <tr><td><code>GPIO5</code></td><td>Hall sensor signal splice, through 100 kΩ</td><td>N2</td></tr>
    <tr><td><code>GND</code></td><td>Servo brown wire, CDI plug brown wire, step-down <code>OUT−</code></td><td>S1, N1</td></tr>
  </table>
  <p class="caption">The pictures show the ESP32-S3-DevKitC-1 pin layout. Check the labels printed on your own board before connecting a wire.</p>
</section>

<section class="chapter">
  <h2>2 · Original 12 V relay only · not SLA-05VDC</h2>
  <p>The relay module needs two supplies, each on its own pin, and they must never touch:</p>
  <table>
    <tr><th>Supply</th><th>Pin</th><th>Job</th></tr>
    <tr><td>12 V from the battery</td><td><code>JD-VCC</code>, and battery − to <code>GND</code></td><td>Makes the relay pull in</td></tr>
    <tr><td>5 V from the ESP32</td><td><code>VCC</code></td><td>Lets the relay read the ESP32's command</td></tr>
  </table>
  <div class="box stop">
    <b class="lead">Remove the jumper cap first.</b> The small cap on the relay module's 3-pin header joins <code>JD-VCC</code> to <code>VCC</code>. Left on, it sends the battery's 12 V into the ESP32 and destroys it. Take it off before any wire is connected and keep it off.
  </div>
  <h3>Option A: ESP32 powered through its USB socket</h3>
  <p>This is the setup in use: a step-down converter with a USB port, fed from the 12 V battery through a fuse, with a USB cable to the ESP32. Card R1 draws the USB source as a power bank; the step-down's USB port takes its place. A power bank also works, but some switch off under a small load.</p>
  <ul>
    <li>The relay module's <code>VCC</code> still comes from the ESP32's <code>5V</code> pin, and <code>JD-VCC</code> still comes from the battery.</li>
    <li>Check that the ESP32's <code>5V</code> pin really gives about 5 V. A board with two USB sockets marked <code>USB</code> and <code>COM</code> gives nothing there until the two pads marked <code>IN-OUT</code> on its underside are joined with a drop of solder.</li>
    <li>Stopgap for card R1 only, with the six screws empty: feed relay <code>VCC</code> from a second step-down set to 5.0 V, and join that step-down's <code>OUT−</code> to an ESP32 <code>G</code> pin. Fed this way, a relay can pull in by itself whenever the ESP32 has no power, so do not use it once the starter or the CDI is on the screws.</li>
    <li>Before plugging the computer into the board's other USB socket, unplug the step-down's USB cable, so two supplies never feed the board at once.</li>
  </ul>
  <h3>Option B: ESP32 powered through its 5V pin</h3>
  <p>For a step-down converter without a USB port.</p>
  %(p1)s
  <table>
    <tr><th>From</th><th>To</th></tr>
    <tr><td>Battery +</td><td>5 A fuse</td></tr>
    <tr><td>Fuse</td><td>Relay <code>JD-VCC</code> and step-down <code>IN+</code></td></tr>
    <tr><td>Battery −</td><td>Relay <code>GND</code> (3-pin header) and step-down <code>IN−</code></td></tr>
    <tr><td>Step-down <code>OUT+</code>, set to 5.0 V</td><td>ESP32 <code>5V</code> pin</td></tr>
    <tr><td>Step-down <code>OUT−</code></td><td>ESP32 <code>GND</code></td></tr>
    <tr><td>ESP32 <code>5V</code> pin</td><td>Relay <code>VCC</code></td></tr>
  </table>
  <div class="box warn">
    <b class="lead">Three rules for option B only.</b>
    <ol>
      <li>Set the step-down to 5.0 V with a meter before the ESP32 is connected.</li>
      <li>Feed the ESP32's <code>5V</code> pin, never <code>3V3</code>.</li>
      <li>Before plugging the computer's USB cable into a board that is powered this way, disconnect step-down <code>OUT+</code> from the <code>5V</code> pin. This matters most on a board whose <code>IN-OUT</code> pads have been joined: USB power then reaches the <code>5V</code> pin directly.</li>
    </ol>
  </div>
</section>

<section class="chapter">
  <h2>3 · Rules at the stand</h2>
  <ul>
    <li>Only the original JD-VCC module has the supply jumper shown. Never transfer its supply to the replacement.</li>
    <li>A fuse in every wire that leaves battery +, as close to the battery as possible.</li>
    <li>The six relay screw terminals stay empty until cards R2 and R3.</li>
    <li>Fuel tap shut for every card in this manual.</li>
    <li>For any card that turns the engine: both spark plugs out of the heads, pushed into their caps and lying on bare engine metal, away from the plug holes.</li>
    <li>Hands, sleeves and tools clear of the ring gear and the propeller hub whenever the starter is connected.</li>
    <li>Isolate starter and CDI power independently. Cutting ESP32 power alone can trigger a relay.</li>
    <li>If a relay clicks without a command, stop and isolate all supplies.</li>
  </ul>
  <h3>The test tool</h3>
  <p>Everything is run from the computer the control board is plugged into, in the project folder:</p>
  <table>
    <tr><th>Type</th><th>What it does</th></tr>
    <tr><td><code>python3 scripts/stand.py</code></td><td>The panel: one screen for the whole stand. It shows what the edge reports and takes single keys. It never waits: with the edge silent or the control board unplugged it says so and carries on.</td></tr>
    <tr><td><code>python3 scripts/stand.py console --board edge</code></td><td>A plain console on the edge board, when it is the one plugged into the computer</td></tr>
    <tr><td><code>python3 scripts/stand.py list</code></td><td>Which boards are plugged in</td></tr>
  </table>
  <h3>Keys in the panel</h3>
  <table>
    <tr><th>Key</th><th>What it does</th></tr>
    <tr><td><code>i</code></td><td>Ignition on, or off if the edge reports it on (relay 2)</td></tr>
    <tr><td>hold SPACE</td><td>Cranks while held; let go and the starter stops, ignition stays on (relay 1)</td></tr>
    <tr><td><code>+</code> <code>-</code> <code>0</code></td><td>Throttle 5 percent up, 5 percent down, idle</td></tr>
    <tr><td><code>x</code></td><td>STOP: ignition off, starter off, throttle idle</td></tr>
    <tr><td><code>e</code></td><td>Enables the edge's outputs (relay check); no relay should click</td></tr>
    <tr><td><code>s</code></td><td>Switches the edge's RPM and temperature reading on by radio and saves them</td></tr>
    <tr><td><code>b</code></td><td>Knob, CDI switch and starter button on, or off if they are on</td></tr>
    <tr><td><code>:</code></td><td>Type any command from chapter 5, Enter sends it, Esc cancels</td></tr>
    <tr><td><code>?</code></td><td>The key list and the relay wiring checks</td></tr>
    <tr><td><code>q</code></td><td>STOP, then quit</td></tr>
  </table>
  <h3>Original 12 V module only · not SLA-05VDC</h3>
  <table>
    <tr><th>What you see</th><th>What it means</th><th>What to do</th></tr>
    <tr><td>The tool says the edge is not answering</td><td>The edge board has no power or is out of range</td><td>Check its red power light, bring the boards within a few metres, power it off and on</td></tr>
    <tr><td>The tool says ON, the relay's LED lights, no click</td><td>The coil has no 12 V</td><td>Measure <code>JD-VCC</code> to <code>GND</code> on the 3-pin header: about 12 V. Check the fuse and both battery wires</td></tr>
    <tr><td>The tool says ON, no LED, no click</td><td>A wire between the ESP32 and the relay module is wrong</td><td>Check each wire by the white lettering: <code>5V</code> to <code>VCC</code>, <code>7</code> to <code>IN1</code>, <code>10</code> to <code>IN2</code>. Measure relay <code>VCC</code> to an ESP32 <code>G</code> pin: about 5 V</td></tr>
    <tr><td>Relay <code>VCC</code> reads well under 5 V</td><td>The ESP32's <code>5V</code> pin gives nothing out. Boards with two USB sockets marked <code>USB</code> and <code>COM</code> are made this way</td><td>Measure the ESP32's <code>5V</code> pin to <code>G</code>. If it is low, join the two pads marked <code>IN-OUT</code> on the underside of the board with a drop of solder</td></tr>
    <tr><td>Unexpected contact state</td><td>Polarity or interface not confirmed</td><td>Isolate loads. Check the input reference, trigger level and measured contacts. Never short a trigger to ground.</td></tr>
  </table>
</section>

%(cards)s

<section class="chapter">
  <h2>5 · Commands</h2>
  <h3>On the control board (sent to the edge by radio)</h3>
  <table>
    <tr><th>Command</th><th>What it does</th></tr>
    <tr><td><code>status</code></td><td>Shows the link and the edge board's last report</td></tr>
    <tr><td><code>relay check</code></td><td>Enables the edge's ignition, starter and servo outputs until the edge loses power</td></tr>
    <tr><td><code>relay ok</code></td><td>Keeps those outputs enabled at every power-up from now on</td></tr>
    <tr><td><code>ign on</code>, <code>ign off</code></td><td>Ignition relay on or off</td></tr>
    <tr><td><code>start</code></td><td>Cranks until <code>start off</code>, <code>stop</code> or the crank limit; needs ignition on</td></tr>
    <tr><td><code>stop</code></td><td>Ignition off, starter off, throttle to idle</td></tr>
    <tr><td><code>throttle 1500</code>, <code>throttle idle</code></td><td>Servo pulse width in microseconds, or back to idle</td></tr>
    <tr><td><code>watch on</code></td><td>Prints the edge board's report every second</td></tr>
    <tr><td>BOOT button on the board</td><td>Sends <code>ign on</code>, or <code>ign off</code> if ignition is already on</td></tr>
    <tr><td><code>enable inputs</code>, <code>disable inputs</code></td><td>Switches the CDI switch, starter button and throttle knob of card K1 on or off</td></tr>
    <tr><td><code>knob full 2200</code></td><td>The knob reading in millivolts that means full throttle, 1000 to 2600 in steps of 100</td></tr>
    <tr><td><code>knob idle 1100</code></td><td>A knob width below this counts as idle, 1010 to 1500</td></tr>
    <tr><td><code>save</code></td><td>Keeps the inputs on at every power-up</td></tr>
    <tr><td>CDI switch (pin 12)</td><td>At <code>I</code>: ignition on. The control board sends <code>ign on</code> whenever the edge reports ignition off, also right after power-up. At <code>O</code>: sends <code>stop</code> whenever the edge reports ignition on, and the starter button and the knob do nothing.</td></tr>
    <tr><td>Starter button (pin 13)</td><td>Hold to crank: a press sends <code>start</code>, letting go sends <code>start off</code>. Works only with the CDI switch at <code>I</code>. On the stand's button module both buttons are this one button.</td></tr>
    <tr><td><code>edge crank 30</code>, <code>edge rest 0</code>, <code>edge tries 0</code></td><td>Starter limits kept by the edge: longest crank in seconds, rest between cranks, failed cranks before a lock (0 is never)</td></tr>
    <tr><td><code>edge guard on</code>, <code>edge guard off</code></td><td>Whether the edge acts on RPM: lets the starter go when the engine runs, cuts ignition on overspeed or a lost signal. Off on the stand until the engine speeds are set.</td></tr>
    <tr><td>Throttle knob</td><td>Opens the throttle only after it has been at idle; sends idle when its reading is in the broken-wire range</td></tr>
  </table>
  <h3>On the edge board's own console</h3>
  <table>
    <tr><th>Command</th><th>What it does</th></tr>
    <tr><td><code>status</code></td><td>One line per feature</td></tr>
    <tr><td><code>enable servo</code>, <code>enable rpm</code>, and so on</td><td>Switches one feature on by hand; <code>disable</code> switches it off</td></tr>
    <tr><td><code>limit idle 1100</code>, <code>limit max 1850</code></td><td>Throttle end points, remembered</td></tr>
    <tr><td><code>limit caught 1000</code></td><td>Speed above which the engine counts as running</td></tr>
    <tr><td><code>starter on</code>, <code>starter off</code></td><td>Starter relay test, up to the crank limit, from this console only</td></tr>
    <tr><td><code>save</code></td><td>Remembers which of rpm, button, knob, led and link are enabled</td></tr>
    <tr><td><code>relay level low|high</code></td><td>Both relay outputs must be disabled. Match the verified ESP-side driver polarity. Clears approval.</td></tr>
  </table>
  <h3>What the answers mean</h3>
  <table>
    <tr><th>Answer</th><th>Meaning</th></tr>
    <tr><td>refused: feature is disabled on the edge</td><td>Send <code>relay check</code> first</td></tr>
    <tr><td>refused: ignition is off</td><td>Send <code>ign on</code> before <code>start</code></td></tr>
    <tr><td>refused: starter resting</td><td>Wait until <code>rest_s</code> shows 0.0</td></tr>
    <tr><td>refused: locked after failed tries</td><td>Three cranks failed; cut the edge board's power to reset</td></tr>
    <tr><td>refused: engine is turning</td><td>The edge sees engine speed; the starter stays off</td></tr>
    <tr><td>refused: the edge is not answering</td><td>The edge board has no power or is out of range</td></tr>
    <tr><td>no answer from the edge</td><td>The command was not carried out; send it again</td></tr>
  </table>
</section>

<section class="chapter">
  <h2>6 · Still open</h2>
  <table>
    <tr><th>Item</th><th>Needed for</th></tr>
    <tr><td>Two meter readings on the CDI's loose 3-pin plug</td><td>Choosing the resistor on card N1</td></tr>
    <tr><td>Whether the starter has a thin control wire, and its resistance</td><td>Card R3; the relay module cannot switch the motor current itself</td></tr>
    <tr><td>The voltage the CDI receives</td><td>Card R2; the CDI label says 12 V at most, and a charged battery is above that</td></tr>
    <tr><td>Cranking speed with the plugs in</td><td>Setting <code>limit caught</code> correctly</td></tr>
    <tr><td>The load on the propeller hub, and how the engine is stopped by hand</td><td>Unlocking the first engine start</td></tr>
  </table>
  <h3>Limits of this build</h3>
  <ul>
    <li>The radio link is not protected by a key. The edge accepts commands from one board address, and an address can be copied.</li>
    <li>The safety rules were proven on a model of the firmware and exercised on the two boards with nothing wired. They have not been run on the engine.</li>
    <li>Holding a set engine speed automatically is not written yet.</li>
  </ul>
  <p class="credit">Part drawings: servo, step-down, meter, resistor, button, potentiometer, LED, transistor, capacitor, switch and fuse from the Fritzing parts library, CC BY-SA 3.0. The other drawings were made for this project. The pictures in this manual are shared under CC BY-SA 3.0.</p>
</section>
""" % {
        "rev": git_revision(),
        "relay": build_guide.retrofit("relay-5v"),
        "flow": build_guide.retrofit("flow-of05"),
        "full": figure("FULL", "MFULL", "The relay, servo, RPM and stop button circuit. Dashed wires are already on the engine. The temperature, voltage, wind and fuel sensors are on cards T1, V1, W1, F2 and F1."),
        "p1": figure("P1", "MP1", "Option B: the battery feeds the relay module directly and the ESP32 through the step-down."),
        "cards": '<section class="chapter"><h2>4 · Build and test cards</h2><p>One card per page. Order: R1, K1, X1, S1, N2, T1, R2, R3, then V1, W1, F2. Card F1 is optional and card N1 is a fallback for N2.</p></section>' + cards_in_order(),
    }


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    html = '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Engine test stand manual</title>\n<style>%s</style>\n</head>\n<body>%s</body>\n</html>\n' % (CSS, body())
    html_path = os.path.join(out_dir, "manual.html")
    pdf_path = os.path.join(out_dir, "manual.pdf")
    open(html_path, "w").write(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--print-to-pdf=" + pdf_path, "file://" + html_path],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    print("wrote %s (%d bytes) and %s (%d bytes)" % (
        html_path, os.path.getsize(html_path), pdf_path, os.path.getsize(pdf_path)))


if __name__ == "__main__":
    main()
