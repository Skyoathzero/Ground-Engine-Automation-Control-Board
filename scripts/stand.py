#!/usr/bin/env python3
import argparse
import glob
import os
import select
import sys
import termios
import time

PORT_PATTERN = "/dev/cu.usbmodem*"
BAUD = termios.B115200
IDENTIFY_SECONDS = 1.2
REPLY_SECONDS = 1.5
STATUS_SECONDS = 0.6
SETTLE_SECONDS = 1.0
EDGE_WAIT_SECONDS = 20
ALERT_WORDS = ("not answering", "no answer", "stopped answering", "refused", "not been heard")

EDGE_SILENT_HELP = """The edge board is NOT answering. Nothing was sent to the relays.
  1. Is the edge board powered? Its red power light must be on.
  2. Is it within a few metres of the control board?
  3. Unplug its USB power, plug it back in, and run this again."""

WIRING_HELP = {
    "l": """The relay's LED lights but it does not click: the input side works, the coil has no 12 V.
  Measure between JD-VCC and GND on the relay's 3-pin header. It must read about 12 V.
  If it reads 0 V, check the fuse and the two battery wires.""",
    "n": """No LED and no click, while the edge reports the output ON: the fault is in the three wires
between the ESP32 and the relay module, not in the radio or the program.
  1. Read the white lettering on the relay board, not the position: VCC, IN1, IN2.
     ESP32 pin 5V goes to VCC, pin 7 to IN1, pin 10 to IN2.
  2. Measure between relay VCC and an ESP32 G pin. It must read about 5 V.
  3. Quick test without the computer: pull the wire off ESP32 pin 10 and touch it to an
     ESP32 G pin. Relay 2 must click. If it does, that wire was on the wrong ESP32 pin.""",
    "o": "Write down what you saw at this step and report it.",
}

RELAY_TEST = [
    ("relay check", 6.0, "Nothing clicks. This is the polarity test."),
    ("ign on", 2.0, "Relay 2 clicks ON and its LED lights."),
    ("ign off", 2.0, "Relay 2 clicks OFF."),
    ("ign on", 2.0, "Relay 2 clicks ON again."),
    ("start", 6.0, "Relay 1 clicks ON, then lets go by itself after about 4 seconds."),
    ("stop", 2.0, "Relay 2 clicks OFF. Both relays are now off."),
]

HELP_TEXT = """Commands typed here go to the board. Extra commands handled by this tool:
  test relay   guided relay test, one step at a time, asking what you saw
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
        self.lines(0.05)
        self.send("status")
        sections = {}
        for text in self.lines(STATUS_SECONDS):
            if not text.startswith("[") or "]" not in text:
                continue
            tag, rest = text[1:].split("]", 1)
            fields = sections.setdefault(tag, {})
            for word in rest.split():
                if "=" in word:
                    key, value = word.split("=", 1)
                    fields[key] = value
        return sections


def edge_report(role, sections):
    if role == "edge":
        return {
            "answering": True,
            "ign": sections.get("ign", {}).get("on") == "1",
            "starter": sections.get("starter", {}).get("state", "?"),
            "outputs_enabled": sections.get("ign", {}).get("enabled") == "1"
            and sections.get("starter", {}).get("enabled") == "1",
        }
    edge = sections.get("edge", {})
    features = edge.get("features", "").split(",")
    return {
        "answering": sections.get("link", {}).get("alive") == "1",
        "ign": edge.get("ign") == "1",
        "starter": edge.get("starter", "?"),
        "outputs_enabled": "ign" in features and "starter" in features,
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


def ask_choice(question, choices):
    while True:
        answer = input(question + " ").strip().lower()
        if answer in choices:
            return answer


def check(board, role):
    report = wait_for_edge(board, role, 0)
    print(describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
    return report["answering"]


def ask(question):
    while True:
        answer = input(question + " [y/n/q] ").strip().lower()
        if answer in ("y", "n", "q"):
            return answer


def relay_test(board, role):
    print("Relay test. Watch and listen at the relay module. All six screws should be empty.")
    report = wait_for_edge(board, role, EDGE_WAIT_SECONDS)
    print("Before starting: " + describe(report))
    if not report["answering"]:
        print(EDGE_SILENT_HELP)
        return
    if ask("Ready to start?") != "y":
        return
    results = []
    for number, (command, seconds, expectation) in enumerate(RELAY_TEST, start=1):
        print("\nStep %d of %d: sending '%s'" % (number, len(RELAY_TEST), command))
        print("  Expect: " + expectation)
        board.send(command)
        replies = board.lines(SETTLE_SECONDS)
        show(replies)
        report = edge_report(role, board.status())
        print("  Now: " + describe(report))
        if not report["answering"]:
            print(EDGE_SILENT_HELP)
            print("Test stopped at step %d." % number)
            return
        if any("refused" in text or "no answer" in text for text in replies):
            print("  The edge did not carry out '%s'. Test stopped at step %d." % (command, number))
            return
        show(board.lines(max(0.0, seconds - SETTLE_SECONDS - STATUS_SECONDS)))
        answer = ask("  Did exactly that happen?")
        if answer == "q":
            board.send("stop")
            show(board.lines(REPLY_SECONDS))
            print("Stopped.")
            return
        if answer == "n" and number == 1:
            board.send("stop")
            print("A click at 'relay check' means the relay polarity setting is wrong.")
            print("Unplug the edge board's USB power now and report it.")
            return
        seen = "y"
        if answer == "n":
            seen = ask_choice("  What did you see? [l] LED lit but no click  [n] nothing at all  [o] other:",
                              ("l", "n", "o"))
        results.append((command, seen))
    print("\nResult:")
    for command, seen in results:
        print("  %-12s %s" % (command, "ok" if seen == "y" else "NOT as expected"))
    failures = sorted({seen for _, seen in results if seen != "y"})
    if not failures:
        print("All steps passed. Type 'relay ok' to keep the outputs enabled at every power-up.")
        return
    print("At least one step failed. Do not type 'relay ok'.")
    print("The edge accepted every command, so the radio link and the program are working.")
    for seen in failures:
        print()
        print(WIRING_HELP[seen])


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
            relay_test(board, role)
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
                        choices=["console", "send", "list", "relay-test", "check"],
                        help="console: interactive (default). send: one command. "
                             "list: show connected boards. relay-test: guided relay test. "
                             "check: is the edge answering and what it reports.")
    parser.add_argument("command", nargs="*", help="words of the command for 'send'")
    parser.add_argument("--board", default="control", choices=["control", "edge"],
                        help="which board to talk to (default: control)")
    parser.add_argument("--port", help="serial port, if you do not want auto-detection")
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
            relay_test(board, arguments.board)
        elif arguments.action == "check":
            board.lines(0.2)
            if not check(board, arguments.board):
                sys.exit(1)
        else:
            interactive(board, arguments.board)
    except KeyboardInterrupt:
        print()
    finally:
        board.close()


if __name__ == "__main__":
    main()
