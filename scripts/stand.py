#!/usr/bin/env python3
import argparse
import glob
import os
import select
import sys
import termios
import time
import tty

PORT_PATTERN = "/dev/cu.usbmodem*"
BAUD = termios.B115200
IDENTIFY_SECONDS = 1.2
REPLY_SECONDS = 1.5
STATUS_SECONDS = 0.6
STATUS_QUIET_SECONDS = 0.1
KNOB_VIEW_STEP_US = 10
KNOB_VIEW_STEP_MV = 50
THROTTLE_STEP_PERCENT = 5
THROTTLE_ANSWER_SECONDS = 2.5
THROTTLE_ANSWER_WORDS = ("accepted", "refused", "no answer")

CRANK_RELEASE_SECONDS = 0.7
SENSOR_SETUP = ("edge rpm sensor", "edge enable rpm", "edge enable temp", "edge save")
DRIVE_TICK_SECONDS = 0.05

DRIVE_HELP = """Engine panel. Keys act at once, without Enter:
  i            ignition on
  hold SPACE   crank while held; let go and the starter stops, ignition stays on
  + or -       throttle %d percent up or down
  0            throttle to idle
  x            STOP: ignition off, starter off, throttle idle
  q            STOP, then quit"""

THROTTLE_HELP = """Throttle from the keyboard. Type one of these and press Enter:
  0 to 100   throttle in percent (0 is idle)
  +  or  -   %d percent more or less
  Enter      idle
  q          idle, and quit"""
CONFIRM_SECONDS = 2.5
EDGE_WAIT_SECONDS = 20
ALERT_WORDS = ("not answering", "no answer", "stopped answering", "refused", "not been heard")
RELAY_1 = "Relay 1 (starter)"
RELAY_2 = "Relay 2 (ignition)"

EDGE_SILENT_HELP = """The edge board is NOT answering. Nothing was sent to the relays.
  1. Is the edge board powered? Its red power light must be on.
  2. Is it within a few metres of the control board?
  3. Unplug its USB power, plug it back in, and try again."""

WIRING_HELP = """When this tool says a relay is ON (confirmed by the edge) and the relay does not move,
the radio and the program are working and the fault is in the wiring.

The relay's LED lights but it does not click: the coil has no 12 V.
  Measure between JD-VCC and GND on the relay's 3-pin header. It must read about 12 V.
  If it reads 0 V, check the fuse and the two battery wires.

No LED and no click: check the three wires between the ESP32 and the relay module.
  1. Read the white lettering on the relay board, not the position: VCC, IN1, IN2.
     ESP32 pin 5V goes to VCC, pin 7 to IN1, pin 10 to IN2.
  2. Measure between relay VCC and an ESP32 G pin. It must read about 5 V.
     If it reads far less, measure the ESP32's own 5V pin. A board with two USB sockets
     marked USB and COM gives no 5 V out until the two IN-OUT pads on its underside are
     joined with a drop of solder.
  3. Without the computer: pull the wire off ESP32 pin 10 and touch it to an ESP32 G pin.
     Relay 2 must click. If it does, that wire was on the wrong ESP32 pin.

The relay moves the opposite way to what this tool says: the relay polarity setting is wrong.
  Quit with q and report it. It is corrected with 'relay level high' on the edge console."""

TOGGLE_HELP = """Relay toggle. All six screws on the relay module should be empty.
  Enter   switch relay 2 (ignition) on, or off if it is on
  1       switch relay 1 (starter) on%s
  ?       what to check when a relay does not move
  q       both relays off, and quit"""

STARTER_NOTE = {
    "control": "; it lets go by itself after 4 s and needs relay 2 on",
    "edge": ", or off if it is on; it lets go by itself after 4 s",
}

HELP_TEXT = """Commands typed here go to the board. Extra commands handled by this tool:
  test relay   switch the relays on and off with the Enter key
  check        is the edge answering, and what does it report for each relay
  help         this text, followed by the board's own command list
  quit         leave
"""


def open_port(path):
    descriptor = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    settings = termios.tcgetattr(descriptor)
    settings[0] = 0
    settings[1] = 0
    settings[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    settings[3] = 0
    settings[4] = BAUD
    settings[5] = BAUD
    termios.tcsetattr(descriptor, termios.TCSANOW, settings)
    return descriptor


class Board:
    def __init__(self, path):
        self.path = path
        self.descriptor = open_port(path)
        self.pending = b""
        self.notes = []

    def close(self):
        os.close(self.descriptor)

    def send(self, line):
        os.write(self.descriptor, (line.strip() + "\n").encode())

    def lines(self, seconds):
        collected = []
        deadline = time.time() + seconds
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            ready, _, _ = select.select([self.descriptor], [], [], min(0.05, remaining))
            if not ready:
                continue
            try:
                self.pending += os.read(self.descriptor, 4096)
            except OSError:
                break
            while b"\n" in self.pending:
                raw, self.pending = self.pending.split(b"\n", 1)
                text = raw.decode("utf-8", "replace").strip()
                if text:
                    collected.append(text)
        return collected

    def role(self):
        self.send("status")
        text = "\n".join(self.lines(IDENTIFY_SECONDS))
        if "pending=" in text:
            return "control"
        if "[starter]" in text:
            return "edge"
        return "unknown"

    def status(self):
        self.notes.extend(self.lines(0.02))
        self.send("status")
        sections = {}
        deadline = time.time() + STATUS_SECONDS
        while time.time() < deadline:
            received = self.lines(STATUS_QUIET_SECONDS)
            if sections and not received:
                break
            for text in received:
                if not text.startswith("[") or "=" not in text:
                    self.notes.append(text)
                    continue
                tag, rest = text[1:].split("]", 1)
                fields = sections.setdefault(tag, {})
                for word in rest.split():
                    if "=" in word:
                        key, value = word.split("=", 1)
                        fields[key] = value
        return sections

    def take_notes(self):
        notes, self.notes = self.notes, []
        return notes


def edge_report(role, sections):
    if role == "edge":
        ignition = sections.get("ign", {})
        starter = sections.get("starter", {})
        answering = True
        ignition_on = ignition.get("on") == "1"
        starter_state = starter.get("state", "?")
        outputs_enabled = ignition.get("enabled") == "1" and starter.get("enabled") == "1"
    else:
        edge = sections.get("edge", {})
        features = edge.get("features", "").split(",")
        answering = sections.get("link", {}).get("alive") == "1"
        ignition_on = edge.get("ign") == "1"
        starter_state = edge.get("starter", "?")
        outputs_enabled = "ign" in features and "starter" in features
    return {
        "answering": answering,
        "ign": ignition_on,
        "starter": starter_state,
        "starter_on": starter_state not in ("off", "?"),
        "outputs_enabled": outputs_enabled,
    }


def describe(report):
    if not report["answering"]:
        return "edge NOT answering"
    return "edge answering, it reports relay 2 (ignition) %s, relay 1 (starter) %s%s" % (
        "ON" if report["ign"] else "off",
        "off" if report["starter"] == "off" else "ON (%s)" % report["starter"],
        "" if report["outputs_enabled"] else ", outputs not enabled yet (needs 'relay check')")


def wait_for_edge(board, role, seconds):
    deadline = time.time() + seconds
    announced = False
    while True:
        report = edge_report(role, board.status())
        if report["answering"]:
            return report
        if time.time() >= deadline:
            return report
        if not announced:
            print("Waiting up to %d s for the edge board to answer..." % seconds)
            announced = True
        time.sleep(0.5)


def find_boards():
    found = []
    for path in sorted(glob.glob(PORT_PATTERN)):
        try:
            board = Board(path)
        except OSError:
            continue
        found.append((path, board.role()))
        board.close()
    return found


def choose_port(wanted_port, wanted_role):
    if wanted_port:
        return wanted_port
    boards = find_boards()
    matching = [path for path, role in boards if role == wanted_role]
    if matching:
        return matching[0]
    listed = ", ".join("%s (%s)" % entry for entry in boards) or "none"
    sys.exit("No %s board found on USB. Boards seen: %s" % (wanted_role, listed))


def show(lines):
    for text in lines:
        alert = any(word in text for word in ALERT_WORDS)
        print(("  ! " if alert else "  < ") + text)


def check(board, role):
    report = wait_for_edge(board, role, 0)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
    return report["answering"]


def watch_inputs(board):
    print("Press the buttons and turn the knob. A new line appears when something changes. Ctrl-C to stop.")
    shown = None
    while True:
        fields = board.status().get("inputs")
        if fields is None:
            print("This board does not report its buttons and knob. Is it the control board with the latest firmware?")
            return
        line = "CDI button %s   starter button %s   knob %s (%s)   armed %s   inputs %s" % (
            "DOWN" if fields.get("cdi_button") == "1" else "up",
            "DOWN" if fields.get("starter_button") == "1" else "up",
            fields.get("knob", "?"), knob_position(fields),
            "yes" if fields.get("armed") == "1" else "no",
            "on" if fields.get("enabled") == "1" else "OFF (type: enable inputs)")
        if line != shown:
            print(line)
            shown = line
        time.sleep(0.2)


def knob_position(inputs):
    millivolts = inputs.get("knob_mv", "")
    if not millivolts.isdigit():
        return "%s us" % inputs.get("knob_us", "?")
    rounded = (int(millivolts) // KNOB_VIEW_STEP_MV) * KNOB_VIEW_STEP_MV
    if inputs.get("enabled") == "1" and inputs.get("knob") == "none":
        return "%d mV, BROKEN WIRE range: check the three knob wires" % rounded
    return "%d mV" % rounded


def throttle_line(sections):
    inputs = sections.get("inputs", {})
    edge = sections.get("edge", {})
    alive = sections.get("link", {}).get("alive") == "1"
    knob_us = inputs.get("knob_us", "0")
    rounded = (int(knob_us) // KNOB_VIEW_STEP_US) * KNOB_VIEW_STEP_US if knob_us.isdigit() else 0
    return "knob %-4s %4d us (%s)   armed %-3s   edge throttle %s us%s%s" % (
        inputs.get("knob", "?"), rounded, knob_position(inputs),
        "yes" if inputs.get("armed") == "1" else "no",
        edge.get("throttle_us", "?") if alive else "?",
        "   LATCHED (turn the knob to its lowest end)" if alive and edge.get("latch") == "1" else "",
        "" if alive else "   EDGE NOT ANSWERING")


def throttle_test(board):
    print("Throttle test with the knob. The throttle cable should be unhooked from the servo arm.")
    report = wait_for_edge(board, "control", EDGE_WAIT_SECONDS)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    if "inputs" not in board.status():
        print("This board does not report its buttons and knob. Is it the control board with the latest firmware?")
        return
    if not report["outputs_enabled"]:
        if not enable_outputs(board, "control")["outputs_enabled"]:
            return
    board.send("enable inputs")
    show(board.lines(REPLY_SECONDS))
    print("Turn the knob to its lowest end first, then up slowly. A new line appears when something changes.")
    print("Ctrl-C to stop: the throttle goes to idle and the knob and buttons are switched off again.")
    shown = None
    try:
        while True:
            line = throttle_line(board.status())
            show(board.take_notes())
            if line != shown:
                print(line)
                shown = line
            time.sleep(0.2)
    except KeyboardInterrupt:
        print()
    finally:
        board.send("disable inputs")
        board.send("throttle idle")
        show(board.lines(REPLY_SECONDS))
        print("Stopped: knob and buttons off, throttle sent to idle.")
        print("To keep the knob and buttons on at every power-up: enable inputs, then save.")


def throttle_answer(board):
    deadline = time.time() + THROTTLE_ANSWER_SECONDS
    while time.time() < deadline:
        for text in board.lines(0.1):
            if text.startswith("throttle") or text.startswith("refused"):
                if any(word in text for word in THROTTLE_ANSWER_WORDS):
                    return text
    return ""


def set_throttle(board, percent, idle_us, max_us):
    width_us = idle_us + (max_us - idle_us) * percent // 100
    board.lines(0.05)
    board.send("throttle idle" if percent == 0 else "throttle %d" % width_us)
    answer = throttle_answer(board)
    sections = board.status()
    edge = sections.get("edge", {})
    if sections.get("link", {}).get("alive") != "1":
        print("  ! The edge is NOT answering. It puts the throttle at idle by itself.")
        return 0
    if "accepted" in answer:
        print("  throttle %d%%: the edge reports %s us" % (percent, edge.get("throttle_us", "?")))
        return percent
    print("  ! not done: %s" % (answer or "no reply from the control board"))
    if edge.get("latch") == "1" or "latched" in answer:
        print("  ! The edge wants idle first. Press Enter, then try again.")
    return 0


def throttle_console(board, idle_us, max_us):
    print(THROTTLE_HELP % THROTTLE_STEP_PERCENT)
    print("0%% sends idle, 100%% sends %d us. The edge keeps every value inside its own limits." % max_us)
    report = wait_for_edge(board, "control", EDGE_WAIT_SECONDS)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    if not report["outputs_enabled"]:
        if not enable_outputs(board, "control")["outputs_enabled"]:
            return
    board.send("disable inputs")
    board.lines(0.3)
    percent = set_throttle(board, 0, idle_us, max_us)
    try:
        while True:
            entry = input("throttle %d%% > " % percent).strip().lower()
            if entry in ("q", "quit", "exit"):
                break
            if entry in ("", "i", "idle"):
                wanted = 0
            elif entry == "+":
                wanted = min(100, percent + THROTTLE_STEP_PERCENT)
            elif entry == "-":
                wanted = max(0, percent - THROTTLE_STEP_PERCENT)
            elif entry.isdigit() and int(entry) <= 100:
                wanted = int(entry)
            else:
                print(THROTTLE_HELP % THROTTLE_STEP_PERCENT)
                continue
            percent = set_throttle(board, wanted, idle_us, max_us)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        set_throttle(board, 0, idle_us, max_us)
    print("Left the throttle at idle.")


def edge_summary(text):
    fields = dict(word.split("=", 1) for word in text.split() if "=" in word)
    return "  edge: ignition %s   starter %s   throttle %s us   rpm %s   pulses %s   temp %s%s%s" % (
        "ON" if fields.get("ign") == "1" else "off", fields.get("starter", "?"),
        fields.get("throttle_us", "?"), fields.get("rpm", "?"), fields.get("pulses", "?"),
        fields.get("temp", "?"),
        "   THROTTLE LATCHED (press 0)" if fields.get("latch") == "1" else "",
        "   STARTER LOCKED (cut the edge's power to reset)" if fields.get("locked") == "1" else "")


def show_drive_lines(lines):
    for text in lines:
        if text.startswith("[edge]"):
            print(edge_summary(text))
        else:
            show([text])


def command_answer(board):
    deadline = time.time() + THROTTLE_ANSWER_SECONDS
    while time.time() < deadline:
        for text in board.lines(0.1):
            if not text.startswith("[") and any(word in text for word in THROTTLE_ANSWER_WORDS):
                return text
    return "no reply from the control board"


def sensors(board):
    print("Sensors on the edge, switched on from here. The edge only needs power, not a USB cable to this computer.")
    report = wait_for_edge(board, "control", EDGE_WAIT_SECONDS)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    for command in SENSOR_SETUP:
        board.lines(0.05)
        board.send(command)
        answer = command_answer(board)
        print("  %s %s" % ("!" if "accepted" not in answer else " ", answer))
    print("Turn the hub by hand: 'pulses' goes up by one per turn.")
    print("Hold the temperature probe tip: 'temp' rises. Ctrl-C to stop.")
    board.send("status")
    try:
        while True:
            show_drive_lines([text for text in board.lines(0.3) if text.startswith("[edge]")])
    except KeyboardInterrupt:
        print()


def drive_throttle(board, percent, idle_us, max_us):
    width_us = idle_us + (max_us - idle_us) * percent // 100
    board.send("throttle idle" if percent == 0 else "throttle %d" % width_us)
    print("  throttle %d%%" % percent)
    return percent


def drive(board, idle_us, max_us):
    print(DRIVE_HELP % THROTTLE_STEP_PERCENT)
    report = wait_for_edge(board, "control", EDGE_WAIT_SECONDS)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    if not report["outputs_enabled"]:
        if not enable_outputs(board, "control")["outputs_enabled"]:
            return
    board.send("disable inputs")
    board.send("throttle idle")
    show_drive_lines(board.lines(0.4))
    keyboard = sys.stdin.fileno()
    keyboard_settings = termios.tcgetattr(keyboard)
    percent = 0
    cranking = False
    space_seen = 0.0
    try:
        tty.setcbreak(keyboard)
        while True:
            ready, _, _ = select.select([keyboard, board.descriptor], [], [], DRIVE_TICK_SECONDS)
            if board.descriptor in ready:
                show_drive_lines(board.lines(0.02))
            keys = os.read(keyboard, 64).decode("utf-8", "replace") if keyboard in ready else ""
            if keyboard in ready and keys == "":
                break
            leave = False
            for key in keys:
                if key == " ":
                    if not cranking:
                        board.send("start")
                        print("  cranking while SPACE is held")
                        cranking = True
                    space_seen = time.time()
                elif key in ("i", "I"):
                    board.send("ign on")
                elif key in ("x", "X"):
                    board.send("stop")
                    print("  STOP sent")
                    percent = 0
                    cranking = False
                elif key in ("+", "="):
                    percent = drive_throttle(board, min(100, percent + THROTTLE_STEP_PERCENT), idle_us, max_us)
                elif key in ("-", "_"):
                    percent = drive_throttle(board, max(0, percent - THROTTLE_STEP_PERCENT), idle_us, max_us)
                elif key == "0":
                    percent = drive_throttle(board, 0, idle_us, max_us)
                elif key in ("q", "Q"):
                    leave = True
            if leave:
                break
            if cranking and (time.time() - space_seen) > CRANK_RELEASE_SECONDS:
                board.send("start off")
                print("  SPACE let go: starter off")
                cranking = False
    except KeyboardInterrupt:
        print()
    finally:
        termios.tcsetattr(keyboard, termios.TCSADRAIN, keyboard_settings)
        board.send("stop")
        show_drive_lines(board.lines(REPLY_SECONDS))
    print("Stopped: ignition off, starter off, throttle idle.")


def confirm(board, role, field, wanted):
    deadline = time.time() + CONFIRM_SECONDS
    while True:
        report = edge_report(role, board.status())
        if not report["answering"] or report[field] == wanted or time.time() >= deadline:
            return report


def switch(board, role, command, field, wanted, relay_name):
    board.send(command)
    report = confirm(board, role, field, wanted)
    show(board.take_notes())
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
    elif report[field] == wanted:
        print("%s is %s (confirmed by the edge)." % (relay_name, "ON" if wanted else "OFF"))
    else:
        print("The edge did NOT switch %s. It stays %s." % (relay_name, "OFF" if wanted else "ON"))
    return report


def enable_outputs(board, role):
    board.send("relay check")
    report = confirm(board, role, "outputs_enabled", True)
    show(board.take_notes())
    if report["outputs_enabled"]:
        print("Outputs enabled on the edge. No relay should have clicked.")
    else:
        print("The edge did NOT enable its outputs.")
    return report


def toggle_starter(board, role, report):
    if role == "edge":
        wanted = not report["starter_on"]
        switch(board, role, "starter on" if wanted else "starter off", "starter_on", wanted, RELAY_1)
        return
    if report["starter_on"]:
        print("%s is ON and lets go by itself." % RELAY_1)
        return
    if not report["ign"]:
        print("Switch relay 2 on first with Enter. The edge refuses the starter while ignition is off.")
        return
    switch(board, role, "start", "starter_on", True, RELAY_1)
    print("It lets go by itself after 4 s. Wait 15 s before the next one; three tries per power-up.")


def all_off(board, role):
    board.send("stop")
    report = confirm(board, role, "ign", False)
    show(board.take_notes())
    if not report["answering"]:
        print("The edge is not answering. It switches ignition off by itself within a second of losing the control board.")
    elif report["ign"] or report["starter_on"]:
        print("WARNING: " + describe(report))
    else:
        print("Both relays OFF (confirmed by the edge).")


def relay_toggle(board, role):
    print(TOGGLE_HELP % STARTER_NOTE[role])
    report = wait_for_edge(board, role, EDGE_WAIT_SECONDS)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    try:
        while True:
            key = input("> ").strip().lower()
            if key == "q":
                break
            if key == "?":
                print(WIRING_HELP)
                continue
            if key not in ("", "1"):
                print(TOGGLE_HELP % STARTER_NOTE[role])
                continue
            report = edge_report(role, board.status())
            show(board.take_notes())
            if not report["answering"]:
                print(EDGE_SILENT_HELP)
                continue
            if not report["outputs_enabled"]:
                report = enable_outputs(board, role)
                if not report["outputs_enabled"]:
                    continue
            if key == "1":
                toggle_starter(board, role, report)
                continue
            wanted = not report["ign"]
            switch(board, role, "ign on" if wanted else "ign off", "ign", wanted, RELAY_2)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        all_off(board, role)
    print("If both relays switched correctly, keep the outputs enabled at every power-up with:")
    print("  python3 scripts/stand.py send relay ok")


def interactive(board, role):
    print("Connected to the %s board on %s. Type help, or quit to leave." % (role, board.path))
    show(board.lines(0.3))
    while True:
        ready, _, _ = select.select([sys.stdin, board.descriptor], [], [])
        if board.descriptor in ready:
            show(board.lines(0.1))
        if sys.stdin not in ready:
            continue
        line = sys.stdin.readline()
        if line == "":
            return
        command = line.strip()
        if command in ("quit", "exit"):
            return
        if command == "test relay":
            relay_toggle(board, role)
            continue
        if command == "check":
            check(board, role)
            continue
        if command == "help":
            print(HELP_TEXT)
        if command:
            board.send(command)
            show(board.lines(REPLY_SECONDS))


def main():
    parser = argparse.ArgumentParser(
        description="Talk to the engine stand's control or edge board over USB.")
    parser.add_argument("action", nargs="?", default="console",
                        choices=["console", "send", "list", "relay-test", "check", "inputs", "throttle-test",
                                 "throttle", "drive", "sensors"],
                        help="console: interactive (default). send: one command. "
                             "list: show connected boards. relay-test: switch the relays with Enter. "
                             "check: is the edge answering and what it reports. "
                             "inputs: live view of the control board's buttons and knob. "
                             "throttle-test: switch the knob on and watch the throttle follow it. "
                             "throttle: set the throttle from the keyboard, in percent. "
                             "drive: ignition, hold-to-crank starter, throttle and stop on single keys. "
                             "sensors: switch the edge's RPM and temperature reading on by radio and watch them.")
    parser.add_argument("command", nargs="*", help="words of the command for 'send'")
    parser.add_argument("--board", default="control", choices=["control", "edge"],
                        help="which board to talk to (default: control)")
    parser.add_argument("--port", help="serial port, if you do not want auto-detection")
    parser.add_argument("--idle-us", type=int, default=1000,
                        help="servo pulse width that 'throttle' treats as 0 percent (default 1000)")
    parser.add_argument("--max-us", type=int, default=2000,
                        help="servo pulse width that 'throttle' sends for 100 percent (default 2000)")
    arguments = parser.parse_args()

    if arguments.action == "list":
        boards = find_boards()
        if not boards:
            print("No boards on USB.")
        for path, role in boards:
            print("%s  %s" % (path, role))
        return

    board = Board(choose_port(arguments.port, arguments.board))
    try:
        if arguments.action == "send":
            if not arguments.command:
                sys.exit("send needs a command, for example: stand.py send ign on")
            board.lines(0.2)
            board.send(" ".join(arguments.command))
            show(board.lines(REPLY_SECONDS))
            print("  " + describe(edge_report(arguments.board, board.status())))
        elif arguments.action == "relay-test":
            board.lines(0.2)
            relay_toggle(board, arguments.board)
        elif arguments.action == "sensors":
            board.lines(0.2)
            sensors(board)
        elif arguments.action == "drive":
            board.lines(0.2)
            drive(board, arguments.idle_us, arguments.max_us)
        elif arguments.action == "throttle":
            board.lines(0.2)
            throttle_console(board, arguments.idle_us, arguments.max_us)
        elif arguments.action == "throttle-test":
            board.lines(0.2)
            throttle_test(board)
        elif arguments.action == "inputs":
            board.lines(0.2)
            watch_inputs(board)
        elif arguments.action == "check":
            board.lines(0.2)
            if not check(board, arguments.board):
                sys.exit(1)
        else:
            interactive(board, arguments.board)
    except KeyboardInterrupt:
        print()
    except OSError:
        print("\nThe %s board was unplugged from the computer." % arguments.board)
    finally:
        try:
            board.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
