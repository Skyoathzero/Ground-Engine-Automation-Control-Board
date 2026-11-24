#!/usr/bin/env python3
import argparse
import glob
import os
import select
import shutil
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
ALERT_WORDS = ("not answering", "no answer", "stopped answering", "refused", "not been heard",
               "broken-wire", "FAILED")
ANSWER_WORDS = ("accepted", "refused", "no answer")

PANEL_TICK_SECONDS = 0.05
POLL_SECONDS = 0.3
FRESH_SECONDS = 1.5
SCAN_SECONDS = 2.0
QUEUE_STEP_SECONDS = 2.5
CRANK_RELEASE_SECONDS = 0.7
THROTTLE_STEP_PERCENT = 5
THROTTLE_RESYNC_SECONDS = 1.5
KNOB_VIEW_STEP_MV = 50
PANEL_WIDTH = 100
SENSOR_SETUP = ("edge rpm sensor", "edge enable rpm", "edge enable temp", "edge save")
ESCAPE = "\x1b"
BACKSPACE_KEYS = ("\x7f", "\b")
CLEAR_LINE_KEY = "\x15"

KEY_LINES = (
    "i ignition   hold SPACE crank   + - throttle   0 idle   x STOP",
    "e enable outputs   s sensors on   b knob+switch+button   : type a command   ? help   q STOP+quit",
)
TYPING_LINE = "Enter sends   Esc cancels   Ctrl-C is STOP and quit"

PANEL_HELP = """One panel for the whole stand. Keys act at once, without Enter. Nothing here waits:
a key that cannot work says why in one line and the panel carries on.

  i            ignition on, or off if the edge reports it on (relay 2); only with the inputs off
  hold SPACE   crank while held; let go and the starter stops (relay 1); only with the inputs off
  + or -       throttle %d percent up or down
  0            throttle to idle
  x            STOP: ignition off, starter off, throttle idle
  e            enable the edge's outputs (relay check). No relay should click.
  s            switch the edge's RPM and temperature reading on by radio, and keep them on
  b            knob, CDI switch and starter button on, or off if they are on
  :            type any board command, for example  relay ok  or  edge crank 30  or  edge guard on
  ?            this text and the relay wiring checks
  q            STOP, then quit

Relay click test: press e once, then i for relay 2, then hold SPACE for relay 1.
With the knob, switch and button on (b) the physical controls own the engine: the CDI switch
is ignition (I on, O stop), the button cranks while it is held, and the i and SPACE keys are
refused. With the switch at O the button and the knob do nothing.
RPM protection off means the edge shows RPM but does not act on it. Type  edge guard on  to
make it let the starter go when the engine runs and cut ignition on overspeed or a lost signal.
The EDGE lines show what the edge reports, not what was sent."""

WIRING_HELP = """When the panel shows a relay ON and the relay does not move,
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

The relay moves the opposite way to what the panel shows: the relay polarity setting is wrong.
  It is corrected with 'relay level high' on the edge console."""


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


def status_fields(text):
    if not text.startswith("[") or "]" not in text:
        return None
    tag, rest = text[1:].split("]", 1)
    fields = dict(word.split("=", 1) for word in rest.split() if "=" in word)
    return (tag, fields) if fields else None


class Board:
    def __init__(self, path):
        self.path = path
        self.descriptor = open_port(path)
        self.pending = b""

    def close(self):
        os.close(self.descriptor)

    def send(self, line):
        os.write(self.descriptor, (line.strip() + "\n").encode())

    def split_pending(self):
        collected = []
        while b"\n" in self.pending:
            raw, self.pending = self.pending.split(b"\n", 1)
            text = raw.decode("utf-8", "replace").strip()
            if text:
                collected.append(text)
        return collected

    def read_ready(self):
        try:
            received = os.read(self.descriptor, 4096)
        except BlockingIOError:
            return []
        if received == b"":
            raise OSError("the board is gone")
        self.pending += received
        return self.split_pending()

    def lines(self, seconds):
        collected = []
        deadline = time.time() + seconds
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            ready, _, _ = select.select([self.descriptor], [], [], min(0.05, remaining))
            if ready:
                collected.extend(self.read_ready())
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
        self.send("status")
        sections = {}
        deadline = time.time() + STATUS_SECONDS
        while time.time() < deadline:
            received = self.lines(STATUS_QUIET_SECONDS)
            if sections and not received:
                break
            for text in received:
                parsed = status_fields(text)
                if parsed is not None:
                    sections.setdefault(parsed[0], {}).update(parsed[1])
        return sections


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
        "outputs_enabled": outputs_enabled,
    }


def describe(report):
    if not report["answering"]:
        return "edge NOT answering"
    return "edge answering, it reports relay 2 (ignition) %s, relay 1 (starter) %s%s" % (
        "ON" if report["ign"] else "off",
        "off" if report["starter"] == "off" else "ON (%s)" % report["starter"],
        "" if report["outputs_enabled"] else ", outputs not enabled yet (needs 'relay check')")


def find_boards():
    found = []
    for path in sorted(glob.glob(PORT_PATTERN)):
        try:
            board = Board(path)
            role = board.role()
            board.close()
        except OSError:
            continue
        found.append((path, role))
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


def marked(text):
    alert = any(word in text for word in ALERT_WORDS)
    return ("  ! " if alert else "  < ") + text


def show(lines):
    for text in lines:
        print(marked(text))


def knob_position(inputs):
    millivolts = inputs.get("knob_mv", "")
    if not millivolts.isdigit():
        return "%s us" % inputs.get("knob_us", "?")
    rounded = (int(millivolts) // KNOB_VIEW_STEP_MV) * KNOB_VIEW_STEP_MV
    if inputs.get("knob") == "none":
        return "%d mV, BROKEN WIRE range: check the three knob wires" % rounded
    return "%d mV, %s us" % (rounded, inputs.get("knob_us", "?"))


class Panel:
    def __init__(self, wanted_port, idle_us, max_us):
        self.wanted_port = wanted_port
        self.idle_us = idle_us
        self.max_us = max_us
        self.board = None
        self.scanned_at = 0.0
        self.polled_at = 0.0
        self.sections = {}
        self.control_heard_at = 0.0
        self.edge_silent_since = time.time()
        self.percent = 0
        self.throttle_key_at = 0.0
        self.cranking = False
        self.space_seen_at = 0.0
        self.queue = []
        self.queue_sent_at = 0.0
        self.typing = None
        self.last_note = None
        self.drawn = []
        self.leaving = False

    def width(self):
        return max(40, min(PANEL_WIDTH, shutil.get_terminal_size((PANEL_WIDTH, 24)).columns - 1))

    def erase(self):
        if self.drawn:
            sys.stdout.write("\x1b[%dA\r\x1b[J" % len(self.drawn))
        self.drawn = []

    def draw(self, force=False):
        lines = [text[:self.width()] for text in self.dashboard()]
        if lines == self.drawn and not force:
            return
        self.erase()
        sys.stdout.write("".join(text + "\n" for text in lines))
        sys.stdout.flush()
        self.drawn = lines

    def say(self, text):
        self.erase()
        sys.stdout.write(text + "\n")
        self.draw(force=True)

    def note(self, text):
        if text == self.last_note:
            return
        self.last_note = text
        self.say(marked(text))

    def control_fresh(self):
        return self.board is not None and (time.time() - self.control_heard_at) < FRESH_SECONDS

    def edge_alive(self):
        return self.control_fresh() and self.sections.get("link", {}).get("alive") == "1"

    def inputs_on(self):
        return self.sections.get("inputs", {}).get("enabled") == "1"

    def reported_percent(self):
        width = self.sections.get("edge", {}).get("throttle_us", "")
        span = self.max_us - self.idle_us
        if not width.isdigit() or span <= 0:
            return 0
        return max(0, min(100, (int(width) - self.idle_us) * 100 // span))

    def edge_lines(self):
        edge = self.sections.get("edge", {})
        if not edge:
            return ["  no report from the edge yet", ""]
        features = edge.get("features", "").split(",")
        outputs = "outputs enabled" if "ign" in features and "starter" in features \
            else "OUTPUTS NOT ENABLED: press e"
        flags = ""
        if edge.get("latch") == "1":
            flags += "   THROTTLE LATCHED: press 0"
        if edge.get("locked") == "1":
            flags += "   STARTER LOCKED: cut the edge's power to reset"
        if edge.get("rest_s", "0.0") not in ("0.0", "0"):
            flags += "   starter resting %s s" % edge.get("rest_s")
        guard = "" if edge.get("guard") == "1" else "   RPM protection off"
        prefix = "  " if self.edge_alive() else "  last report: "
        return [
            "%signition %s   starter %s   throttle %d%% (%s us)   %s%s" % (
                prefix, "ON" if edge.get("ign") == "1" else "off", edge.get("starter", "?"),
                self.reported_percent(), edge.get("throttle_us", "?"), outputs, flags),
            "%srpm %s (%s)   pulses %s   temp %s   starter tries %s%s" % (
                prefix, edge.get("rpm", "?"), edge.get("engine", "?"), edge.get("pulses", "?"),
                edge.get("temp", "?"), edge.get("tries", "?"), guard),
        ]

    def headline(self):
        if self.board is None:
            return "CONTROL BOARD is not on USB. Plug it in; looking again every %d s." % SCAN_SECONDS
        if not self.control_fresh():
            return "CONTROL BOARD on %s is not replying." % self.board.path
        if not self.edge_alive():
            return "EDGE NOT ANSWERING for %d s. Is it powered, and within a few metres?" % (
                time.time() - self.edge_silent_since)
        return "EDGE answering"

    def knob_line(self):
        inputs = self.sections.get("inputs")
        if not self.control_fresh() or inputs is None:
            return "KNOB  ?"
        if not self.inputs_on():
            return "KNOB, CDI switch and starter button are off: press b"
        return "KNOB  %s (%s)   armed %s   CDI switch %s   starter button %s" % (
            inputs.get("knob", "?"), knob_position(inputs),
            "yes" if inputs.get("armed") == "1" else "no",
            self.switch_text(inputs),
            "DOWN" if inputs.get("starter_button") == "1" else "up")

    def switch_text(self, inputs):
        return "I" if inputs.get("cdi_switch") == "1" else "O"

    def dashboard(self):
        bottom = ["> " + self.typing + "_", TYPING_LINE] if self.typing is not None else list(KEY_LINES)
        return ["-" * self.width(), self.headline()] + self.edge_lines() + [self.knob_line()] + bottom

    def drop_board(self, reason):
        if self.board is not None:
            try:
                self.board.close()
            except OSError:
                pass
        self.board = None
        self.queue = []
        self.cranking = False
        self.say("  ! " + reason)

    def send(self, command):
        if self.board is None:
            self.say("  ! Not sent, the control board is not on USB: %s" % command)
            return False
        try:
            self.board.send(command)
        except OSError:
            self.drop_board("The control board was unplugged. Not sent: %s" % command)
            return False
        self.last_note = None
        return True

    def connect(self):
        now = time.time()
        if self.board is not None or (now - self.scanned_at) < SCAN_SECONDS:
            return
        self.scanned_at = now
        path = self.wanted_port
        others = []
        if path is None:
            boards = find_boards()
            matching = [found for found, role in boards if role == "control"]
            others = ["%s (%s)" % entry for entry in boards if entry[1] != "control"]
            path = matching[0] if matching else None
        self.scanned_at = time.time()
        if path is None:
            if others:
                self.note("Only this is on USB: %s. The panel works through the control board." %
                          ", ".join(others))
            return
        try:
            self.board = Board(path)
        except OSError:
            self.board = None
            return
        self.sections = {}
        self.last_note = None
        self.say("  Control board on %s." % path)

    def take_line(self, text):
        parsed = status_fields(text)
        if parsed is None:
            if text == "[edge] nothing heard yet":
                self.sections.pop("edge", None)
                return
            if self.queue and self.queue_sent_at and any(word in text for word in ANSWER_WORDS):
                self.queue.pop(0)
                self.queue_sent_at = 0.0
            self.note(text)
            return
        tag, fields = parsed
        self.sections[tag] = fields
        if tag != "link":
            return
        now = time.time()
        self.control_heard_at = now
        if fields.get("alive") == "1":
            self.edge_silent_since = now

    def read_board(self):
        try:
            for text in self.board.read_ready():
                self.take_line(text)
        except OSError:
            self.drop_board("The control board was unplugged.")

    def run_queue(self):
        if not self.queue or self.board is None:
            return
        now = time.time()
        if self.queue_sent_at and (now - self.queue_sent_at) < QUEUE_STEP_SECONDS:
            return
        if self.queue_sent_at:
            self.say("  ! no answer to: %s" % self.queue.pop(0))
            self.queue_sent_at = 0.0
            if not self.queue:
                return
        if self.send(self.queue[0]):
            self.queue_sent_at = now

    def poll(self):
        now = time.time()
        if self.board is None or (now - self.polled_at) < POLL_SECONDS:
            return
        self.polled_at = now
        try:
            self.board.send("status")
        except OSError:
            self.drop_board("The control board was unplugged.")

    def release_crank(self, reason):
        if not self.cranking:
            return
        self.cranking = False
        if self.send("start off"):
            self.say("  %s: starter off" % reason)

    def stop(self):
        self.queue = []
        self.cranking = False
        self.percent = 0
        if self.send("stop"):
            self.say("  STOP sent")

    def set_throttle(self, percent):
        if self.inputs_on() and percent != 0:
            self.say("  ! The knob is on and owns the throttle. Press b to switch it off, then use + and -.")
            return
        width_us = self.idle_us + (self.max_us - self.idle_us) * percent // 100
        if self.send("throttle idle" if percent == 0 else "throttle %d" % width_us):
            self.percent = percent
            self.throttle_key_at = time.time()
            self.say("  throttle %d%% sent" % percent)

    def toggle_ignition(self):
        if not self.edge_alive():
            self.say("  ! No fresh report from the edge, so i sends nothing. x sends STOP.")
            return
        if self.inputs_on():
            self.say("  ! The CDI switch owns ignition while the inputs are on. Use the switch, or press b first.")
            return
        on = self.sections.get("edge", {}).get("ign") == "1"
        self.send("ign off" if on else "ign on")

    def toggle_inputs(self):
        if not self.control_fresh() or "inputs" not in self.sections:
            self.say("  ! The control board is not replying, so b sends nothing.")
            return
        self.send("disable inputs" if self.inputs_on() else "enable inputs")

    def crank(self):
        if self.inputs_on():
            if (time.time() - self.space_seen_at) > CRANK_RELEASE_SECONDS:
                self.say("  ! The starter button owns the starter while the inputs are on. Use the button, or press b first.")
            self.space_seen_at = time.time()
            return
        if not self.cranking:
            if not self.send("start"):
                return
            self.cranking = True
            self.say("  cranking while SPACE is held")
        self.space_seen_at = time.time()

    def press(self, key):
        if key == " ":
            self.crank()
        elif key in ("i", "I"):
            self.toggle_ignition()
        elif key in ("x", "X"):
            self.stop()
        elif key in ("+", "="):
            self.set_throttle(min(100, self.percent + THROTTLE_STEP_PERCENT))
        elif key in ("-", "_"):
            self.set_throttle(max(0, self.percent - THROTTLE_STEP_PERCENT))
        elif key == "0":
            self.set_throttle(0)
        elif key in ("e", "E"):
            if self.send("relay check"):
                self.say("  relay check sent. No relay should click.")
        elif key in ("s", "S"):
            self.queue = list(SENSOR_SETUP)
            self.queue_sent_at = 0.0
            self.say("  switching the edge's RPM and temperature reading on")
        elif key in ("b", "B"):
            self.toggle_inputs()
        elif key in (":", "\n", "\r"):
            self.release_crank("typing a command")
            self.typing = ""
        elif key == "?":
            self.say(PANEL_HELP % THROTTLE_STEP_PERCENT + "\n\n" + WIRING_HELP)
        elif key in ("q", "Q"):
            self.leaving = True

    def type_key(self, key):
        if key in ("\n", "\r"):
            command = self.typing.strip()
            self.typing = None
            if command in ("quit", "exit"):
                self.leaving = True
            elif command:
                if self.send(command):
                    self.say("  > " + command)
        elif key in BACKSPACE_KEYS:
            self.typing = self.typing[:-1]
        elif key == CLEAR_LINE_KEY:
            self.typing = ""
        elif key.isprintable():
            self.typing += key

    def take_keys(self, keys):
        if keys.startswith(ESCAPE):
            self.typing = None
            return
        for key in keys:
            if self.typing is not None:
                self.type_key(key)
            else:
                self.press(key)

    def tick(self):
        now = time.time()
        if self.cranking and (now - self.space_seen_at) > CRANK_RELEASE_SECONDS:
            self.release_crank("SPACE let go")
        if (now - self.throttle_key_at) > THROTTLE_RESYNC_SECONDS and self.edge_alive():
            self.percent = self.reported_percent()
        self.connect()
        self.run_queue()
        self.poll()
        self.draw()

    def leave(self):
        self.erase()
        if self.board is None:
            print("No control board on USB, so nothing was sent on the way out.")
            return
        try:
            self.board.send("stop")
            show(text for text in self.board.lines(REPLY_SECONDS) if status_fields(text) is None)
            self.board.close()
            print("STOP sent: ignition off, starter off, throttle idle.")
        except OSError:
            print("The control board was unplugged. The edge stops by itself when it loses the control board.")

    def run(self):
        keyboard = sys.stdin.fileno()
        keyboard_settings = termios.tcgetattr(keyboard)
        print(PANEL_HELP % THROTTLE_STEP_PERCENT)
        try:
            tty.setcbreak(keyboard)
            while not self.leaving:
                watched = [keyboard] + ([self.board.descriptor] if self.board is not None else [])
                ready, _, _ = select.select(watched, [], [], PANEL_TICK_SECONDS)
                if self.board is not None and self.board.descriptor in ready:
                    self.read_board()
                if keyboard in ready:
                    keys = os.read(keyboard, 64).decode("utf-8", "replace")
                    if keys == "":
                        break
                    self.take_keys(keys)
                self.tick()
        except KeyboardInterrupt:
            pass
        finally:
            termios.tcsetattr(keyboard, termios.TCSADRAIN, keyboard_settings)
            self.leave()


def console(board, role):
    print("Connected to the %s board on %s. Type help, or quit to leave." % (role, board.path))
    show(board.lines(0.3))
    while True:
        ready, _, _ = select.select([sys.stdin, board.descriptor], [], [])
        if board.descriptor in ready:
            show(board.read_ready())
        if sys.stdin not in ready:
            continue
        line = sys.stdin.readline()
        if line == "":
            return
        command = line.strip()
        if command in ("quit", "exit"):
            return
        if command:
            board.send(command)


def main():
    parser = argparse.ArgumentParser(
        description="Run the engine stand from one panel, or talk to one of its boards over USB.")
    parser.add_argument("action", nargs="?", default="panel",
                        choices=["panel", "console", "send", "list"],
                        help="panel: the whole stand on single keys, through the control board (default). "
                             "console: type commands to one board and read its replies. "
                             "send: one command. list: show connected boards.")
    parser.add_argument("command", nargs="*", help="words of the command for 'send'")
    parser.add_argument("--board", default="control", choices=["control", "edge"],
                        help="which board 'console' and 'send' talk to (default: control)")
    parser.add_argument("--port", help="serial port, if you do not want auto-detection")
    parser.add_argument("--idle-us", type=int, default=1000,
                        help="servo pulse width the panel treats as 0 percent throttle (default 1000)")
    parser.add_argument("--max-us", type=int, default=2000,
                        help="servo pulse width the panel sends for 100 percent throttle (default 2000)")
    arguments = parser.parse_args()

    if arguments.action == "list":
        boards = find_boards()
        if not boards:
            print("No boards on USB.")
        for path, role in boards:
            print("%s  %s" % (path, role))
        return

    if arguments.action == "panel" and arguments.board == "control":
        if not sys.stdin.isatty():
            sys.exit("The panel needs a terminal. For one command use: stand.py send <command>")
        Panel(arguments.port, arguments.idle_us, arguments.max_us).run()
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
        else:
            console(board, arguments.board)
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
