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
        print("  < " + text)


def ask(question):
    while True:
        answer = input(question + " [y/n/q] ").strip().lower()
        if answer in ("y", "n", "q"):
            return answer


def relay_test(board):
    print("Relay test. Watch and listen at the relay module. All six screws should be empty.")
    if ask("Ready to start?") != "y":
        return
    results = []
    for number, (command, seconds, expectation) in enumerate(RELAY_TEST, start=1):
        print("\nStep %d of %d: sending '%s'" % (number, len(RELAY_TEST), command))
        print("  Expect: " + expectation)
        board.send(command)
        show(board.lines(seconds))
        answer = ask("  Did exactly that happen?")
        if answer == "q":
            board.send("stop")
            show(board.lines(REPLY_SECONDS))
            print("Stopped.")
            return
        results.append((command, answer == "y"))
        if number == 1 and answer == "n":
            board.send("stop")
            print("A click at 'relay check' means the relay polarity setting is wrong.")
            print("Unplug the edge board's USB power now and report it.")
            return
    print("\nResult:")
    for command, passed in results:
        print("  %-12s %s" % (command, "ok" if passed else "NOT as expected"))
    if all(passed for _, passed in results):
        print("All steps passed. Type 'relay ok' to keep the outputs enabled at every power-up.")
    else:
        print("At least one step failed. Do not type 'relay ok'. Report which step.")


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
            relay_test(board)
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
                        choices=["console", "send", "list", "relay-test"],
                        help="console: interactive (default). send: one command. "
                             "list: show connected boards. relay-test: guided relay test.")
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
        elif arguments.action == "relay-test":
            board.lines(0.2)
            relay_test(board)
        else:
            interactive(board, arguments.board)
    except KeyboardInterrupt:
        print()
    finally:
        board.close()


if __name__ == "__main__":
    main()
