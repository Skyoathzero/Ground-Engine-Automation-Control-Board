import re

ESCAPE_CODE = re.compile(r"\x1b\[[0-9;]*m")
RESET = "\x1b[0m"
STYLES = {"bold": "1", "dim": "2", "underline": "4", "red": "31", "green": "32", "yellow": "33", "cyan": "36"}
SECTION_WIDTH = 10
LABEL_WIDTH = 9
VALUE_WIDTH = 11
BAR_CELLS = 24
BAR_FULL = "█"
BAR_EMPTY = "░"
RULE = "─"
DOT = "●"
TYPING_LINE = "Enter sends   Esc cancels   Ctrl-C is STOP and quit"
KEY_ROWS = (
    (("i", "ignition"), ("SPACE", "crank while held"), ("+ -", "throttle"), ("0", "idle"), ("x", "STOP")),
    (("e", "outputs"), ("s", "sensors"), ("b", "inputs"), ("c", "rec on/off"), ("r", "reset"),
     ("d", "dashboard"), (":", "command"), ("?", "help"), ("q", "quit")),
)


class Painter:
    def __init__(self, coloured):
        self.coloured = coloured

    def __call__(self, text, *styles):
        if not self.coloured or not styles:
            return text
        return "\x1b[%sm%s%s" % (";".join(STYLES[style] for style in styles), text, RESET)


def visible_length(text):
    return len(ESCAPE_CODE.sub("", text))


def pad(text, width):
    return text + " " * max(0, width - visible_length(text))


def clip(text, width):
    if visible_length(text) <= width:
        return text
    kept = []
    shown = 0
    position = 0
    while position < len(text) and shown < width:
        code = ESCAPE_CODE.match(text, position)
        if code:
            kept.append(code.group())
            position = code.end()
            continue
        kept.append(text[position])
        shown += 1
        position += 1
    return "".join(kept) + (RESET if ESCAPE_CODE.search(text) else "")


def bar(percent, paint, style):
    filled = max(0, min(BAR_CELLS, round(percent * BAR_CELLS / 100)))
    return paint(BAR_FULL * filled, style) + paint(BAR_EMPTY * (BAR_CELLS - filled), "dim")


def field(paint, label, value, value_width=VALUE_WIDTH):
    return paint(pad(label, LABEL_WIDTH), "dim") + pad(value, value_width)


def row(paint, section, *fields):
    return " " + paint(pad(section, SECTION_WIDTH), "bold") + "".join(fields)


def link_line(view, paint):
    if view["board"] == "missing":
        return paint(DOT + " CONTROL BOARD is not on USB. Plug it in; it is looked for every few seconds.", "red")
    if view["board"] == "silent":
        return paint(DOT + " CONTROL BOARD on %s is not replying." % view["board_path"], "red")
    if not view["edge_alive"]:
        return paint(DOT + " EDGE NOT ANSWERING for %d s. Is it powered, and within a few metres?"
                     % view["edge_silent_seconds"], "red")
    return paint(DOT + " edge answering", "green") + paint("   control board on %s" % view["board_path"], "dim")


def format_volts(state, volts, paint, stale):
    if state == "over":
        return paint("OVER RANGE", "red", *stale)
    if state == "ok" and volts is not None:
        return paint("%.2f V" % volts, *stale)
    return paint("off", "dim")


def format_wind(state, speed_m_s, paint, stale):
    if state == "ok" and speed_m_s is not None:
        return paint("%.1f m/s" % speed_m_s, *stale)
    return paint("off", "dim")


def format_flow(view, paint, stale):
    state = view["flow_state"]
    if state == "uncalibrated":
        return paint("not calibrated", "yellow", *stale)
    if (state == "ok" and view["flow_ml_min"] is not None and view["flow_l_h"] is not None
            and view["flow_used_ml"] is not None):
        return paint("%d mL/min  %.2f L/h   used %d mL" % (
            view["flow_ml_min"], view["flow_l_h"], view["flow_used_ml"]), *stale)
    return paint("off", "dim")


def format_fuel(view, paint, stale):
    state = view["fuel_state"]
    if state == "off":
        return paint("off", "dim")
    if state == "silent":
        return paint("no reading", "yellow", *stale)
    if state == "uncalibrated":
        return paint("not calibrated", "yellow", *stale)
    grams = view["fuel_grams"]
    percent = view["fuel_percent"]
    mass = "%d g (%d%%)" % (grams, percent) if percent is not None else "%d g" % grams
    flow_g_min = view["fuel_flow_g_min"]
    flow_l_h = view["fuel_flow_l_h"]
    flow = "   flow %.1f g/min  %.2f L/h" % (flow_g_min, flow_l_h) \
        if flow_g_min is not None and flow_l_h is not None else "   flow --"
    return paint(mass + flow, *stale)


def engine_rows(view, paint):
    if not view["edge_heard"]:
        return [row(paint, "ENGINE", paint("no report from the edge yet", "dim"))]
    stale = () if view["edge_alive"] else ("dim",)
    title = "ENGINE" if view["edge_alive"] else "LAST SEEN"
    ignition = paint("ON", "yellow", "bold", *stale) if view["ignition"] else paint("off", *stale)
    starter = paint("CRANKING", "yellow", "bold", *stale) if view["starter"] == "crank" \
        else paint(view["starter"], *stale)
    outputs = paint("enabled", *stale) if view["outputs_enabled"] else paint("NOT ENABLED", "red", "bold")
    if view["temp_celsius"] is not None:
        temperature = "%.2f C" % view["temp_celsius"]
    elif view["temp_raw_celsius"] is not None:
        temperature = "raw %.2f C (%s)" % (view["temp_raw_celsius"], view["temp_state"])
    else:
        temperature = "no reading (%s)" % view["temp_state"]
    return [
        row(paint, title, field(paint, "ignition", ignition), field(paint, "starter", starter),
            field(paint, "outputs", outputs)),
        row(paint, "", paint(pad("throttle", LABEL_WIDTH), "dim"),
            bar(view["throttle_percent"], paint, "dim" if stale else "green"),
            paint(" %3d%%   %d us" % (view["throttle_percent"], view["throttle_us"]), *stale)),
        row(paint, "", field(paint, "rpm", paint(str(view["rpm"]), *stale)),
            field(paint, "engine", paint(view["engine"] if view["rpm_guard"] else "not judged", *stale)),
            field(paint, "pulses", paint(str(view["pulses"]), *stale))),
        row(paint, "", field(paint, "temp", paint(temperature, *stale), VALUE_WIDTH * 2 + LABEL_WIDTH),
            field(paint, "tries", paint(str(view["tries"]), *stale))),
        row(paint, "",
            field(paint, "cdi V", format_volts(view["cdi_volts_state"], view["cdi_volts"], paint, stale)),
            field(paint, "servo V", format_volts(view["servo_volts_state"], view["servo_volts"], paint, stale)),
            field(paint, "wind", format_wind(view["wind_state"], view["wind_m_s"], paint, stale))),
        row(paint, "", paint(pad("flow", LABEL_WIDTH), "dim"), format_flow(view, paint, stale)),
        row(paint, "", paint(pad("scale", LABEL_WIDTH), "dim"), format_fuel(view, paint, stale)),
    ]


def control_rows(view, paint):
    if view["board"] != "connected":
        return [row(paint, "CONTROLS", paint("no reading", "dim"))]
    if not view["inputs_on"]:
        return [row(paint, "CONTROLS", paint("rocker, button and knob are off: press b", "yellow"))]
    rocker = paint("I", "bold") if view["rocker"] else "O"
    held = "screen/key" if view["screen_hold"] else "up"
    button = paint("DOWN", "yellow", "bold") if view["starter_button"] else held
    wanted = paint("ON", "yellow", "bold") if view["ignition_wanted"] else "off"
    first = row(paint, "CONTROLS", field(paint, "rocker", rocker), field(paint, "button", button),
                field(paint, "ignition wanted ", wanted))
    if view["knob"] == "none":
        knob = paint("%d mV: BROKEN WIRE range, check the three knob wires" % view["knob_mv"], "red", "bold")
        return [first, row(paint, "", paint(pad("knob", LABEL_WIDTH), "dim"), knob)]
    span = max(1, view["max_us"] - view["idle_us"])
    percent = max(0, min(100, (view["knob_us"] - view["idle_us"]) * 100 // span))
    armed = "armed" if view["knob_armed"] else ("at idle" if view["knob"] == "idle" else "not armed")
    return [first, row(paint, "", paint(pad("knob", LABEL_WIDTH), "dim"), bar(percent, paint, "cyan"),
                       " %3d%%   %d mV   %s" % (percent, view["knob_mv"], armed))]


def notes(view, paint):
    found = []
    if view["firmware_old"]:
        found.append(paint("CONTROL BOARD FIRMWARE IS OLD: flash firmware/control", "red", "bold"))
    if view["edge_heard"] and view["edge_alive"]:
        if not view["outputs_enabled"]:
            found.append(paint("outputs not enabled: press e", "yellow"))
        if view["throttle_latched"]:
            found.append(paint("throttle latched: press 0", "yellow"))
        if view["starter_locked"]:
            found.append(paint("starter locked: cut the edge's power to reset", "red"))
        if view["rest_seconds"] > 0:
            found.append("starter resting %.1f s" % view["rest_seconds"])
        if view["inputs_on"] and view["rocker"] and not view["ignition_wanted"] and not view["firmware_old"]:
            found.append(paint("stopped with the rocker at I: press i, or flip the rocker off and on", "yellow"))
        if view["inputs_on"] and view["ignition_wanted"] and view["knob"] == "open" and not view["knob_armed"]:
            found.append(paint("knob not armed: turn it to the bottom once", "yellow"))
        if not view["rpm_guard"]:
            found.append(paint("RPM protection off", "dim"))
    return found or [paint("none", "dim")]


def key_rows(paint):
    return [" " + "   ".join(paint(key, "cyan", "bold") + " " + paint(what, "dim") for key, what in keys)
            for keys in KEY_ROWS]


def render(view, address, typing, paint, width):
    title = " " + paint("ENGINE STAND", "bold") + " "
    lines = [title + paint(RULE * max(0, width - visible_length(title)), "dim")]
    lines.append(" " + link_line(view, paint))
    link = paint(address, "cyan", "underline") + paint("   press d to open it", "dim") if address \
        else paint("not running", "dim")
    lines.append(" " + paint(pad("dashboard", SECTION_WIDTH), "bold") + link)
    lines.append("")
    lines.extend(engine_rows(view, paint))
    lines.extend(control_rows(view, paint))
    found = notes(view, paint)
    lines.append(row(paint, "NOTES", found[0]))
    lines.extend(row(paint, "", note) for note in found[1:])
    lines.append(paint(RULE * width, "dim"))
    if typing is not None:
        lines.extend([" > " + typing + "_", " " + paint(TYPING_LINE, "dim")])
    else:
        lines.extend(key_rows(paint))
    return [clip(line.rstrip(), width) for line in lines]
