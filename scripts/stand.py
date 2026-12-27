#!/usr/bin/env python3
import argparse
import contextlib
import json
import os
import platform
import subprocess
import queue
import select
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import stand_serial
import stand_sessions
from stand_temperature import TemperatureSignal
import stand_view
import stand_web
IDENTIFY_SECONDS = 1.2
REPLY_SECONDS = 1.5
STATUS_SECONDS = 0.6
STATUS_QUIET_SECONDS = 0.1
ALERT_WORDS = ("not answering", "no answer", "stopped answering", "refused", "not been heard",
               "broken-wire", "FAILED")
ANSWER_WORDS = ("accepted", "refused", "no answer")

PANEL_TICK_SECONDS = 0.05
POLL_SECONDS = 0.2
FRESH_SECONDS = 1.5
CONNECT_GRACE_SECONDS = 1.5
SILENT_RECONNECT_SECONDS = 4.5
SCAN_SECONDS = 2.0
QUEUE_STEP_SECONDS = 2.5
CRANK_RELEASE_SECONDS = 0.7
CRANK_REPEAT_SECONDS = 0.25
NOTICE_SECONDS = 6.0
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
LOGGED_FIELDS = ("board", "edge_alive", "ignition", "starter", "rocker", "ignition_wanted", "starter_button",
                 "screen_hold", "knob", "outputs_enabled", "starter_locked", "throttle_latched", "firmware_old",
                 "cdi_volts_state", "cdi_volts", "servo_volts_state", "servo_volts",
                 "wind_state", "wind_m_s", "fuel_state", "fuel_grams",
                 "flow_state", "flow_ml_min", "flow_used_ml")
LOGGED_STEPS = {"cdi_volts": 0.5, "servo_volts": 0.5, "wind_m_s": 1.0, "fuel_grams": 10,
                "flow_ml_min": 1, "flow_used_ml": 1}
FUEL_GRAMS_PER_LITRE = 740.0
FUEL_FLOW_WINDOW_SECONDS = 30.0
FUEL_FLOW_MIN_SECONDS = 10.0
THROTTLE_STEP_PERCENT = 5
THROTTLE_RESYNC_SECONDS = 1.5
PANEL_WIDTH = 92
SENSOR_SETUP = ("edge rpm sensor", "edge enable rpm", "edge enable temp", "edge save")
ESCAPE = "\x1b"
BACKSPACE_KEYS = ("\x7f", "\b")
CLEAR_LINE_KEY = "\x15"

OLD_FIRMWARE_NOTE = ("The control board runs firmware from before the keys and the screen were merged with "
                     "the physical controls. Flash firmware/control first. STOP still works.")
STARTING_LINE = "Engine stand panel. Keys act at once, without Enter. ? shows the help, q stops and quits."

PANEL_HELP = """One panel for the whole stand. Keys act at once, without Enter. Nothing here waits:
a key that cannot work says why in one line and the panel carries on.

  i            ignition on, or off if the edge reports it on (relay 2)
  hold SPACE   crank while held; let go and the starter stops (relay 1)
  + or -       throttle %d percent up or down
  0            throttle to idle
  x            STOP: ignition off, starter off, throttle idle
  e            enable ignition, starter and servo outputs NOW (relay check)
  s            switch the edge's RPM and temperature reading on by radio, and keep them on
  b            knob, CDI switch and starter button on, or off if they are on
  c            start or stop session recording
  r            reset to initial state (STOP, clear timers, fresh status check)
  d            open the dashboard in the browser
  :            type a control board command, for example  status  or  edge enable flow
  ?            this text and the relay wiring checks
  q            STOP, then quit

Before any relay check isolate both loads, disarm the starter and disconnect the servo linkage.
The keys, the screen in the browser and the physical controls all work at the same time and
do the same thing at the edge. The CDI switch is the boss of ignition: at O ignition is off
and neither i nor the screen can switch it on. At I it is on, and i, the screen button or a
STOP can switch it off; it comes back with i, the screen button, or the switch flipped off
and on. The starter cranks while the button, SPACE or the screen button is held. The throttle
follows whichever of knob, keys and screen moved last.
RPM protection off means the edge shows RPM but does not act on it. Type  edge guard on  to
make it let the starter go when the engine runs and cut ignition on overspeed or a lost signal.
The EDGE lines show what the edge reports, not what was sent."""

WIRING_HELP = """Relay safety: the panel shows commanded states, NOT contact feedback.
  GPIO7 = starter CH1; GPIO10 = ignition CH2. Verify both with dummy loads only.
  Legacy SRD-12VDC: the old JD-VCC drawing applies only to that module.
  SONGLE SLA-05VDC: isolate the old 12 V coil feed. Check the 5 V supply, COM,
  both trigger selectors and driver polarity. Do not short a trigger to ground.
  A previously saved relay ok can enable outputs at boot. A polarity change
  requires a fresh relay check before relay ok. See docs/step-cards/relay-5v.svg.

AICHI OF05ZAT: verify suffix and signal levels before connecting GPIO15.
  The edge USB console's flow check <mL> previews a measured factor without saving.
  No pulses can also mean a disconnected sensor. See docs/step-cards/flow-of05.svg."""


def status_fields(text):
    if not text.startswith("[") or "]" not in text:
        return None
    tag, rest = text[1:].split("]", 1)
    fields = dict(word.split("=", 1) for word in rest.split() if "=" in word)
    return (tag, fields) if fields else None


def parse_volts(text):
    state, _, millivolts = text.partition(":")
    if state == "ok" and millivolts.isdigit():
        return ("ok", int(millivolts) / 1000.0)
    if state == "over":
        return ("over", None)
    return ("off", None)


def parse_wind(text):
    state, _, cm_s = text.partition(":")
    if state == "ok" and cm_s.isdigit():
        return ("ok", int(cm_s) / 100.0)
    return ("off", None)


def parse_fuel(text):
    parts = text.split(":")
    state = parts[0]
    if state == "ok" and len(parts) >= 2 and parts[1].isdigit():
        grams = int(parts[1])
        percent = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else None
        return ("ok", grams, percent)
    if state in ("silent", "uncalibrated"):
        return (state, None, None)
    return ("off", None, None)


def parse_flow(text):
    parts = text.split(":")
    state = parts[0]
    if state == "ok" and len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
        ml_min = int(parts[1])
        used_ml = int(parts[2])
        return ("ok", ml_min, used_ml, round(ml_min * 60.0 / 1000.0, 3))
    if state == "uncalibrated":
        return ("uncalibrated", None, None, None)
    return ("off", None, None, None)


def logged_values(view, logged):
    values = {name: view[name] for name in LOGGED_FIELDS}
    for name, step in LOGGED_STEPS.items():
        before = logged.get(name)
        if values[name] is None:
            continue
        if before is not None and abs(values[name] - before) < step:
            values[name] = before
        else:
            values[name] = round(values[name] / step) * step
    return values


class Board:
    def __init__(self, path):
        self.path = path
        self.serial = stand_serial.SerialPort(path)
        self.pending = b""

    def close(self):
        self.serial.close()

    def send(self, line):
        self.serial.write((line.strip() + "\n").encode("utf-8"))

    def split_pending(self):
        collected = []
        while b"\n" in self.pending:
            raw, self.pending = self.pending.split(b"\n", 1)
            text = raw.decode("utf-8", "replace").strip()
            if text:
                collected.append(text)
        return collected

    def read_ready(self):
        received = self.serial.read_ready()
        if not received:
            return []
        self.pending += received
        return self.split_pending()

    def lines(self, seconds):
        collected = []
        deadline = time.time() + seconds
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            if self.serial.wait_readable(min(0.05, remaining)):
                collected.extend(self.read_ready())
        return collected
    def role(self):
        with contextlib.suppress(OSError):
            self.read_ready()
        self.serial.write(b"\nstatus\n")
        deadline = time.monotonic() + IDENTIFY_SECONDS
        resent = False
        seen = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "unknown"
            if not resent and remaining <= IDENTIFY_SECONDS - 0.45:
                self.serial.write(b"\nstatus\n")
                resent = True
            if self.serial.wait_readable(min(0.03, remaining)):
                batch = self.read_ready()
                if batch:
                    seen.extend(batch)
                    joined = "\n".join(seen)
                    if "pending=" in joined:
                        return "control"
                    if "[starter]" in joined:
                        return "edge"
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


def find_boards_with_warnings():
    ports, warnings = stand_serial.discover_ports()
    found = []
    for path in ports:
        board = None
        try:
            board = Board(path)
            role = board.role()
        except OSError:
            continue
        finally:
            if board is not None:
                with contextlib.suppress(OSError):
                    board.close()
        found.append((path, role))
    return found, warnings


def connect_control_board():
    ports, warnings = stand_serial.discover_ports()
    others = []
    for path in ports:
        board = None
        try:
            board = Board(path)
            role = board.role()
        except OSError:
            if board is not None:
                with contextlib.suppress(OSError):
                    board.close()
            continue
        if role == "control":
            return board, others, warnings
        with contextlib.suppress(OSError):
            board.close()
        others.append((path, role))
    return None, others, warnings


def find_boards():
    found, _ = find_boards_with_warnings()
    return found


def choose_port(wanted_port, wanted_role):
    if wanted_port:
        return wanted_port
    boards, warnings = find_boards_with_warnings()
    matching = [path for path, role in boards if role == wanted_role]
    if matching:
        return matching[0]
    listed = ", ".join("%s (%s)" % entry for entry in boards) or "none"
    extra = ("\n" + "\n".join(warnings)) if warnings else ""
    sys.exit("No %s board found on USB. Boards seen: %s%s" % (wanted_role, listed, extra))


def existing_dashboard_url(port):
    url = "http://%s:%d/" % (stand_web.WEB_HOST, port)
    try:
        with urllib.request.urlopen(url + "state", timeout=0.4) as response:
            if response.status != 200:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            return url if isinstance(payload, dict) and "status_count" in payload else None
    except (OSError, ValueError, urllib.error.URLError):
        return None

def probe_running_dashboards(base_port):
    found = []
    for port in range(base_port, base_port + stand_web.PORTS_TO_TRY):
        url = "http://%s:%d/" % (stand_web.WEB_HOST, port)
        try:
            with urllib.request.urlopen(url + "state", timeout=0.4) as response:
                if response.status != 200:
                    continue
                payload = json.loads(response.read().decode("utf-8"))
                if isinstance(payload, dict) and "status_count" in payload:
                    found.append({"url": url, "port": port, "state": payload})
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return found


def git_info():
    repo = stand_web.REPOSITORY
    head = None
    dirty = []
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        head = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=repo, stderr=subprocess.DEVNULL
        ).decode("utf-8", "replace").strip()
        status_out = subprocess.check_output(
            ["git", "status", "--short"], cwd=repo, stderr=subprocess.DEVNULL
        ).decode("utf-8", "replace")
        dirty = [line for line in status_out.splitlines() if line.strip()][:20]
    return {"head": head, "dirty": dirty}


def latest_log_tail(max_lines=20):
    log_dir = stand_sessions.LOG_DIR
    if not os.path.isdir(log_dir):
        return {"file": None, "lines": []}
    logs = sorted(
        name for name in os.listdir(log_dir)
        if name.startswith("stand-") and name.endswith(".log")
    )
    if not logs:
        return {"file": None, "lines": []}
    path = os.path.join(log_dir, logs[-1])
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = [line.rstrip("\r\n") for line in handle.readlines()[-max_lines:]]
        return {"file": path, "lines": lines}
    except OSError:
        return {"file": path, "lines": []}


def collect_diagnostics(web_port):
    running = probe_running_dashboards(web_port)
    held_ports = {
        entry["state"].get("board_path")
        for entry in running
        if entry["state"].get("board_path")
    }
    ports, warnings = stand_serial.discover_ports()
    boards = []
    for path in ports:
        if path in held_ports:
            boards.append({"port": path, "role": "in_use_by_dashboard", "status_lines": []})
            continue
        board = None
        try:
            board = Board(path)
            role = board.role()
            board.lines(STATUS_QUIET_SECONDS)
            board.send("status")
            status_lines = board.lines(STATUS_SECONDS)
            boards.append({"port": path, "role": role, "status_lines": status_lines})
        except OSError as exc:
            boards.append({"port": path, "role": "error", "error": str(exc), "status_lines": []})
        finally:
            if board is not None:
                with contextlib.suppress(OSError):
                    board.close()
    recorded_hash = stand_web.read_build_hash()
    actual_hash = stand_web.sources_hash()
    sessions = stand_sessions.list_sessions()
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "repo": stand_web.REPOSITORY,
        "git": git_info(),
        "dashboard": {
            "built": os.path.isfile(stand_web.BUILT_PAGE),
            "current": stand_web.dashboard_is_current(),
            "recorded_hash": recorded_hash[:12] if recorded_hash else None,
            "sources_hash": actual_hash[:12],
            "npm_installed": stand_web.npm_executable() is not None,
        },
        "running_dashboards": running,
        "serial": {
            "ports": ports,
            "warnings": warnings,
            "boards": boards,
        },
        "sessions": {
            "count": len(sessions),
            "recent": sessions[:5],
        },
        "latest_log": latest_log_tail(),
    }


def print_diagnostics(report):
    print("=== Stand Diagnostics ===")
    print("Platform:   %s (Python %s)" % (report["platform"], report["python"]))
    print("Repo:       %s" % report["repo"])
    print("Git HEAD:   %s (dirty: %d)" % (
        report["git"]["head"] or "not a git checkout", len(report["git"]["dirty"])
    ))
    for line in report["git"]["dirty"]:
        print("            %s" % line)
    dash = report["dashboard"]
    print("Dashboard:  built=%s current=%s hash=%s/%s npm=%s" % (
        dash["built"], dash["current"], dash["recorded_hash"] or "none",
        dash["sources_hash"], dash["npm_installed"]
    ))
    running = report["running_dashboards"]
    if running:
        for entry in running:
            st = entry["state"]
            print("Running:    %s (board=%s path=%s control_fresh=%s edge_alive=%s inputs_on=%s session=%s)" % (
                entry["url"], st.get("board"), st.get("board_path") or "-",
                st.get("control_fresh"), st.get("edge_alive"), st.get("inputs_on"),
                st.get("session"),
            ))
    else:
        print("Running:    none on %s:%d-%d" % (
            stand_web.WEB_HOST, stand_web.DEFAULT_WEB_PORT,
            stand_web.DEFAULT_WEB_PORT + stand_web.PORTS_TO_TRY - 1,
        ))
    serial_info = report["serial"]
    print("USB Ports:  %s" % (", ".join(serial_info["ports"]) or "none"))
    for warning in serial_info["warnings"]:
        print("Warning:    %s" % warning)
    for item in serial_info["boards"]:
        extra = (" error=%s" % item["error"]) if item.get("error") else ""
        print("Board:      %s -> %s%s" % (item["port"], item["role"], extra))
        for line in item["status_lines"]:
            print("            %s" % line)
    print("Sessions:   %d saved" % report["sessions"]["count"])
    for s in report["sessions"]["recent"]:
        print("            %s (%.1fs, peak=%s rpm, samples=%s)" % (
            s.get("id"), s.get("duration_s", 0.0), s.get("peak_rpm", 0), s.get("samples", 0)
        ))
    log_info = report["latest_log"]
    if log_info["file"]:
        print("Latest Log: %s (last %d lines)" % (log_info["file"], len(log_info["lines"])))
        for line in log_info["lines"]:
            print("            %s" % line)
def marked(text):
    alert = any(word in text for word in ALERT_WORDS)
    return ("  ! " if alert else "  < ") + text


def show(lines):
    for text in lines:
        print(marked(text))


class Panel:
    def __init__(self, wanted_port, idle_us, max_us, web_port, keyboard, open_browser):
        self.keyboard = keyboard
        self.log = self.open_log()
        stand_sessions.import_stand_logs()
        self.recorder = stand_sessions.SessionRecorder()
        self.logged = {}
        coloured = keyboard is not None and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
        self.paint = stand_view.Painter(coloured)
        self.web_port = web_port
        self.open_browser = open_browser
        self.web = None
        self.shown = {}
        self.status_count = 0
        self.said = None
        self.notice = None
        self.notice_at = 0.0
        self.crank_sent_at = 0.0
        self.stopped_at_ms = 0.0
        self.turning_seconds = 0.0
        self.ticked_at = time.monotonic()
        self.wanted_port = wanted_port
        self.idle_us = idle_us
        self.max_us = max_us
        self.board = None
        self.connected_at = 0.0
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
        self.fuel_points = []
        self.temperature = TemperatureSignal()

    def open_log(self):
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            return open(os.path.join(LOG_DIR, time.strftime("stand-%Y%m%d.log")), "a", encoding="utf-8")
        except OSError:
            return None

    def record(self, text):
        if self.log is None:
            return
        now = time.time()
        self.log.write("%s.%03d %s\n" % (time.strftime("%H:%M:%S", time.localtime(now)), int(now * 1000) % 1000, text))
        self.log.flush()

    def record_changes(self, view):
        current = logged_values(view, self.logged)
        changed = ["%s=%s" % (name, current[name]) for name in LOGGED_FIELDS if current[name] != self.logged.get(name)]
        if view["edge_alive"] and view["pulses"] < self.logged.get("pulses", 0):
            changed.append("EDGE RESTARTED: its pulse count fell from %d to %d" % (self.logged["pulses"], view["pulses"]))
        if changed:
            self.record("state  " + "  ".join(changed) + "   (rpm %d, throttle %d us, tries %d, rest %.1f s)" % (
                view["rpm"], view["throttle_us"], view["tries"], view["rest_seconds"]))
        self.logged = current
        self.logged["pulses"] = view["pulses"] if view["edge_alive"] else self.logged.get("pulses", 0)

    def width(self):
        return max(40, min(PANEL_WIDTH, shutil.get_terminal_size((PANEL_WIDTH, 24)).columns - 1))

    def erase(self):
        if self.drawn:
            sys.stdout.write("\x1b[%dA\r\x1b[J" % len(self.drawn))
        self.drawn = []

    def draw(self, force=False):
        if self.keyboard is None:
            return
        address = self.web.address if self.web is not None else None
        lines = stand_view.render(self.view(), address, self.typing, self.paint, self.width())
        if lines == self.drawn and not force:
            return
        self.erase()
        sys.stdout.write("".join(text + "\n" for text in lines))
        sys.stdout.flush()
        self.drawn = lines

    def say(self, text):
        self.said = text
        self.record("panel  " + text.strip())
        alert = text.startswith("  !")
        if alert:
            self.notice = text[3:].strip()
            self.notice_at = time.time()
        self.erase()
        sys.stdout.write((self.paint(text, "red") if alert else text) + "\n")
        self.draw(force=True)

    def note(self, text):
        if text == self.last_note:
            return
        self.last_note = text
        self.say(marked(text))

    def control_fresh(self):
        if self.board is None:
            return False
        now = time.time()
        if (now - self.control_heard_at) < FRESH_SECONDS:
            return True
        return self.control_heard_at == 0.0 and (now - self.connected_at) < CONNECT_GRACE_SECONDS

    def edge_alive(self):
        return (self.board is not None
                and (time.time() - self.control_heard_at) < FRESH_SECONDS
                and self.sections.get("link", {}).get("alive") == "1")
    def inputs_on(self):
        return self.sections.get("inputs", {}).get("enabled") == "1"

    def firmware_is_old(self):
        return self.inputs_on() and "wanted" not in self.sections.get("inputs", {})

    def reported_percent(self):
        width = self.sections.get("edge", {}).get("throttle_us", "")
        span = self.max_us - self.idle_us
        if not width.isdigit() or span <= 0:
            return 0.0
        return round(max(0.0, min(100.0, (int(width) - self.idle_us) * 100.0 / span)), 1)
    def number(self, section, name, fallback=0):
        text = self.sections.get(section, {}).get(name, "")
        return int(text) if text.isdigit() else fallback

    def record_fuel_sample(self, fields, now):
        fuel_state, fuel_grams, _ = parse_fuel(fields.get("fuel_g", "off"))
        if fuel_state != "ok" or fuel_grams is None:
            self.fuel_points = []
            return
        if self.sections.get("link", {}).get("alive") != "1":
            return
        self.fuel_points.append((now, fuel_grams))
        cutoff = now - FUEL_FLOW_WINDOW_SECONDS
        self.fuel_points = [(t, g) for t, g in self.fuel_points if t >= cutoff]

    def fuel_flow(self, fuel_state, now):
        if fuel_state != "ok":
            self.fuel_points = []
            return (None, None)
        cutoff = now - FUEL_FLOW_WINDOW_SECONDS
        self.fuel_points = [(t, g) for t, g in self.fuel_points if t >= cutoff]
        if len(self.fuel_points) < 2:
            return (None, None)
        if (self.fuel_points[-1][0] - self.fuel_points[0][0]) < FUEL_FLOW_MIN_SECONDS:
            return (None, None)
        t0 = self.fuel_points[0][0]
        count = len(self.fuel_points)
        xs = [t - t0 for t, _ in self.fuel_points]
        ys = [g for _, g in self.fuel_points]
        mean_x = sum(xs) / count
        mean_y = sum(ys) / count
        denom = sum((x - mean_x) ** 2 for x in xs)
        if denom <= 0.0:
            return (None, None)
        slope_g_per_s = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
        flow_g_min = max(0.0, -slope_g_per_s * 60.0)
        flow_l_h = flow_g_min * 60.0 / FUEL_GRAMS_PER_LITRE
        return (round(flow_g_min, 2), round(flow_l_h, 3))

    def view(self):
        now = time.time()
        edge = self.sections.get("edge", {})
        inputs = self.sections.get("inputs", {})
        features = edge.get("features", "").split(",")
        edge_alive = self.edge_alive()
        temp_state, celsius, raw_celsius = self.temperature.reading(edge_alive and bool(edge))
        cdi_volts_state, cdi_volts = parse_volts(edge.get("cdi_mv", "off"))
        servo_volts_state, servo_volts = parse_volts(edge.get("servo_mv", "off"))
        wind_state, wind_m_s = parse_wind(edge.get("wind_cms", "off"))
        fuel_state, fuel_grams, fuel_percent = parse_fuel(edge.get("fuel_g", "off"))
        fuel_flow_g_min, fuel_flow_l_h = self.fuel_flow(fuel_state, now)
        flow_state, flow_ml_min, flow_used_ml, flow_l_h = parse_flow(edge.get("flow_ml", "off"))
        board = "missing" if self.board is None else ("connected" if self.control_fresh() else "silent")
        return {
            "status_count": self.status_count,
            "board": board,
            "edge_alive": edge_alive,
            "edge_heard": bool(edge),
            "rpm": self.number("edge", "rpm"),
            "engine": edge.get("engine", "?"),
            "pulses": self.number("edge", "pulses"),
            "ignition": edge.get("ign") == "1",
            "starter": edge.get("starter", "off"),
            "throttle_us": self.number("edge", "throttle_us", self.idle_us),
            "throttle_percent": self.reported_percent(),
            "idle_us": self.idle_us,
            "max_us": self.max_us,
            "throttle_latched": edge.get("latch") == "1",
            "starter_locked": edge.get("locked") == "1",
            "outputs_enabled": "ign" in features and "starter" in features,
            "rpm_guard": edge.get("guard") == "1",
            "temp_state": temp_state,
            "temp_celsius": celsius,
            "temp_raw_celsius": raw_celsius,
            "cdi_volts_state": cdi_volts_state,
            "cdi_volts": cdi_volts,
            "servo_volts_state": servo_volts_state,
            "servo_volts": servo_volts,
            "wind_state": wind_state,
            "wind_m_s": wind_m_s,
            "fuel_state": fuel_state,
            "fuel_grams": fuel_grams,
            "fuel_percent": fuel_percent,
            "fuel_flow_g_min": fuel_flow_g_min,
            "fuel_flow_l_h": fuel_flow_l_h,
            "flow_state": flow_state,
            "flow_ml_min": flow_ml_min,
            "flow_used_ml": flow_used_ml,
            "flow_l_h": flow_l_h,
            "inputs_on": self.inputs_on(),
            "rocker": inputs.get("cdi_switch") == "1",
            "ignition_wanted": inputs.get("wanted") == "1",
            "starter_button": inputs.get("starter_button") == "1",
            "screen_hold": inputs.get("screen_hold") == "1",
            "knob": inputs.get("knob", "none"),
            "knob_us": self.number("inputs", "knob_us", self.idle_us),
            "knob_mv": self.number("inputs", "knob_mv"),
            "knob_armed": inputs.get("armed") == "1",
            "tries": self.number("edge", "tries"),
            "rest_seconds": float(edge.get("rest_s", "0")) if edge.get("rest_s", "0").replace(".", "").isdigit() else 0.0,
            "board_path": self.board.path if self.board is not None else "",
            "edge_silent_seconds": int(now - self.edge_silent_since),
            "firmware_old": self.firmware_is_old(),
            "turning_seconds": round(self.turning_seconds, 1),
            "session": self.recorder.status(),
            "notice": OLD_FIRMWARE_NOTE if self.firmware_is_old() else (
                self.notice if (now - self.notice_at) < NOTICE_SECONDS else None),
        }

    def count_turning(self):
        now = time.monotonic()
        elapsed = max(0.0, min(2.0, now - self.ticked_at))
        self.ticked_at = now
        edge = self.sections.get("edge", {})
        turning = edge.get("ign") == "1" and edge.get("starter") == "off" and self.number("edge", "rpm") > 0
        if self.edge_alive() and turning:
            self.turning_seconds += elapsed

    def start_web(self):
        self.shown = self.view()
        if self.web_port is None:
            return
        for port in range(self.web_port, self.web_port + stand_web.PORTS_TO_TRY):
            try:
                self.web = stand_web.WebLink(port, lambda: self.shown, self.recorder)
                break
            except OSError:
                continue
        if self.web is None:
            self.say("  ! The screen could not start: ports %d to %d are all in use. The keys still work." % (
                self.web_port, self.web_port + stand_web.PORTS_TO_TRY - 1))
            return
        self.say("  Dashboard: %s" % self.web.address)
        self.connect()
        if self.board is not None:
            with contextlib.suppress(OSError):
                for text in self.board.lines(0.25):
                    self.take_line(text)
            self.shown = self.view()
        if self.open_browser:
            webbrowser.open(self.web.address)
    def open_dashboard(self):
        if self.web is None:
            self.say("  ! The dashboard is not running, so there is nothing to open.")
            return
        webbrowser.open(self.web.address)
        self.say("  Dashboard opened in the browser: %s" % self.web.address)

    def screen_command(self, command):
        kind = command.get("type")
        sent_at_ms = command.get("at")
        self.said = None
        if kind == "stop":
            self.stop()
        elif kind == "reset":
            self.reset_stand()
        elif kind == "recording" and isinstance(command.get("on"), bool):
            self.set_recording(command["on"])
        elif kind == "enable_inputs":
            self.enable_inputs()
        elif type(sent_at_ms) not in (int, float) or sent_at_ms < self.stopped_at_ms:
            self.say("  ! A screen command from before the last STOP was dropped.")
        elif kind == "ignition" and isinstance(command.get("on"), bool):
            self.set_ignition(command["on"])
        elif kind == "crank" and command.get("held") is True:
            self.crank()
        elif kind == "crank":
            self.release_crank("screen button let go")
        elif kind == "throttle" and type(command.get("us")) is int:
            self.set_throttle_us(command["us"])
        elif kind == "relay_check":
            self.relay_check()
        else:
            self.say("  ! The screen sent a command the panel does not know.")
        answer = self.said or ""
        return {"accepted": not answer.startswith("  !"), "reason": answer.strip(" !")}
    def serve_screen(self):
        self.shown = self.view()
        self.record_changes(self.shown)
        self.recorder.record(self.shown)
        if self.web is None:
            return
        for command, answer in self.web.waiting_commands():
            answer.put(self.screen_command(command))

    def drop_board(self, reason):
        if self.board is not None:
            with contextlib.suppress(OSError):
                self.board.close()
        self.board = None
        self.connected_at = 0.0
        self.control_heard_at = 0.0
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
        self.record("sent   " + command)
        self.last_note = None
        return True

    def connect(self):
        now = time.time()
        if self.board is not None or (now - self.scanned_at) < SCAN_SECONDS:
            return
        self.scanned_at = now
        board = None
        others = []
        warnings = []
        if self.wanted_port is not None:
            try:
                board = Board(self.wanted_port)
            except OSError:
                board = None
        else:
            board, others, warnings = connect_control_board()
        self.scanned_at = time.time()
        if board is None:
            if others:
                edge_ports = [path for path, role in others if role == "edge"]
                if edge_ports:
                    self.note("Found Engine (Edge) board on %s. Plug in the Control Board USB cable too (both can stay plugged in)."
                              % ", ".join(edge_ports))
                else:
                    listed = ", ".join("%s (%s)" % entry for entry in others)
                    self.note("Only this is on USB: %s. The panel works through the control board." % listed)
            elif warnings:
                self.note(warnings[0])
            return
        self.board = board
        self.connected_at = time.time()
        self.control_heard_at = 0.0
        self.polled_at = 0.0
        self.sections = {}
        self.fuel_points = []
        self.last_note = None
        self.say("  Control board on %s." % board.path)
        with contextlib.suppress(OSError):
            self.board.send("status")

    def take_line(self, text):
        parsed = status_fields(text)
        if parsed is None:
            if text == "[edge] nothing heard yet":
                self.sections.pop("edge", None)
                self.fuel_points = []
                return
            self.record("board  " + text)
            if self.queue and self.queue_sent_at and any(word in text for word in ANSWER_WORDS):
                self.queue.pop(0)
                self.queue_sent_at = 0.0
            self.note(text)
            return
        tag, fields = parsed
        self.sections[tag] = fields
        if tag == "edge":
            self.temperature.receive(fields.get("temp", "none"))
            self.record_fuel_sample(fields, time.time())
            return
        if tag != "link":
            return
        self.status_count += 1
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
        self.stopped_at_ms = time.time() * 1000
        if self.send("stop"):
            self.say("  STOP sent")

    def reset_stand(self):
        self.queue = []
        self.cranking = False
        self.percent = 0
        self.turning_seconds = 0.0
        self.fuel_points = []
        self.temperature.reset()
        self.notice = None
        self.notice_at = 0.0
        self.last_note = None
        self.stopped_at_ms = time.time() * 1000
        if self.recorder.enabled:
            self.recorder.start_recording()
        if self.board is None:
            self.scanned_at = 0.0
            self.connect()
            if self.board is None:
                self.say("  Reset to initial state (waiting for control board).")
                return
        self.send("stop")
        with contextlib.suppress(OSError):
            self.board.send("status")
        self.say("  Reset to initial state (STOP sent, timers cleared).")

    def set_recording(self, on):
        if on:
            self.recorder.start_recording()
            self.say("  Recording started.")
        else:
            self.recorder.stop_recording()
            self.say("  Recording stopped and saved.")

    def enable_inputs(self):
        if self.send("enable inputs"):
            self.say("  Physical control box inputs enabled.")

    def set_throttle_us(self, width_us):
        span = self.max_us - self.idle_us
        width_us = max(self.idle_us, min(self.max_us, width_us))
        if not self.send("throttle idle" if width_us == self.idle_us else "throttle %d" % width_us):
            return False
        self.percent = (width_us - self.idle_us) * 100 // span if span > 0 else 0
        self.throttle_key_at = time.time()
        return True

    def set_throttle(self, percent):
        if self.set_throttle_us(self.idle_us + (self.max_us - self.idle_us) * percent // 100):
            self.say("  throttle %d%% sent" % percent)

    def set_ignition(self, on):
        if on and self.firmware_is_old():
            self.say("  ! " + OLD_FIRMWARE_NOTE)
            return
        if on and not self.edge_alive():
            self.say("  ! No fresh report from the edge, so ignition on is not sent. STOP is always sent.")
            return
        self.send("ign on" if on else "ign off")

    def toggle_ignition(self):
        if not self.edge_alive():
            self.say("  ! No fresh report from the edge, so i sends nothing. x sends STOP.")
            return
        self.set_ignition(self.sections.get("edge", {}).get("ign") != "1")

    def relay_check(self):
        if self.send("relay check"):
            self.say("  relay check sent. No relay should click.")

    def toggle_inputs(self):
        if not self.control_fresh() or "inputs" not in self.sections:
            self.say("  ! The control board is not replying, so b sends nothing.")
            return
        self.send("disable inputs" if self.inputs_on() else "enable inputs")

    def crank(self):
        if self.firmware_is_old():
            if (time.time() - self.space_seen_at) > CRANK_RELEASE_SECONDS:
                self.say("  ! " + OLD_FIRMWARE_NOTE)
            self.space_seen_at = time.time()
            return
        if not self.cranking:
            if not self.send("start"):
                return
            self.cranking = True
            self.crank_sent_at = time.time()
            self.say("  cranking while it is held")
        self.space_seen_at = time.time()

    def repeat_crank(self):
        now = time.time()
        if not self.cranking or not self.inputs_on() or (now - self.crank_sent_at) < CRANK_REPEAT_SECONDS:
            return
        if self.send("start"):
            self.crank_sent_at = now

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
            self.relay_check()
        elif key in ("s", "S"):
            self.queue = list(SENSOR_SETUP)
            self.queue_sent_at = 0.0
            self.say("  switching the edge's RPM and temperature reading on")
        elif key in ("b", "B"):
            self.toggle_inputs()
        elif key in ("c", "C"):
            self.set_recording(not self.recorder.enabled)
        elif key in ("r", "R"):
            self.reset_stand()
        elif key in ("d", "D"):
            self.open_dashboard()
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
        self.serve_screen()
        if self.cranking and (now - self.space_seen_at) > CRANK_RELEASE_SECONDS:
            self.release_crank("let go")
        self.repeat_crank()
        self.count_turning()
        if (now - self.throttle_key_at) > THROTTLE_RESYNC_SECONDS and self.edge_alive():
            self.percent = self.reported_percent()
        if self.board is not None:
            last_ok = max(self.control_heard_at, self.connected_at)
            if last_ok > 0.0 and (now - last_ok) > SILENT_RECONNECT_SECONDS:
                self.drop_board("Control board stopped replying; reconnecting...")
        self.connect()
        self.run_queue()
        self.poll()
        self.draw()

    def leave(self):
        self.recorder.close()
        self.erase()
        if self.web is not None:
            with contextlib.suppress(OSError):
                self.web.close()
            self.web = None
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
        keyboard = self.keyboard
        print(STARTING_LINE if keyboard is not None else
              "No keyboard here, so the stand is run from the screen and the physical controls. Ctrl-C quits.")
        try:
            with stand_serial.TerminalSession(keyboard is not None) as terminal:
                self.start_web()
                while not self.leaving:
                    serial_port = self.board.serial if self.board is not None else None
                    board_ready, key_ready = terminal.wait_events(serial_port, PANEL_TICK_SECONDS)
                    if board_ready and self.board is not None:
                        self.read_board()
                    if key_ready:
                        keys = terminal.read_keys()
                        if keys is None:
                            break
                        if keys:
                            self.take_keys(keys)
                    self.tick()
        except KeyboardInterrupt:
            pass
        finally:
            self.leave()


def console(board, role):
    print("Connected to the %s board on %s. Type help, or quit to leave." % (role, board.path))
    show(board.lines(0.3))
    if os.name != "nt":
        while True:
            ready, _, _ = select.select([sys.stdin, board.serial.fileno()], [], [])
            if board.serial.fileno() in ready:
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
    incoming = queue.Queue()

    def read_stdin():
        while True:
            line = sys.stdin.readline()
            incoming.put(line)
            if line == "":
                return

    threading.Thread(target=read_stdin, daemon=True).start()
    while True:
        show(board.read_ready())
        try:
            line = incoming.get(timeout=0.02)
        except queue.Empty:
            continue
        if line == "":
            return
        command = line.strip()
        if command in ("quit", "exit"):
            return
        if command:
            board.send(command)


def main():
    stand_serial.configure_console()
    parser = argparse.ArgumentParser(
        description="Run the engine stand from one panel, or talk to one of its boards over USB.")
    parser.add_argument("action", nargs="?", default="panel",
                        choices=["panel", "dashboard", "console", "send", "list", "diagnose"],
                        help="panel: the whole stand on single keys, through the control board (default). "
                             "dashboard: the panel, and the browser screen opened automatically. "
                             "console: type commands to one board and read its replies. "
                             "send: one command. list: show connected boards. "
                             "diagnose: print a read-only hardware/software debug report.")
    parser.add_argument("--json", action="store_true",
                        help="emit machine-readable JSON (used with 'diagnose')")
    parser.add_argument("--board", default="control", choices=["control", "edge"],
                        help="which board 'console' and 'send' talk to (default: control)")
    parser.add_argument("--port", help="serial port, if you do not want auto-detection")
    parser.add_argument("--idle-us", type=int, default=1000,
                        help="servo pulse width the panel treats as 0 percent throttle (default 1000)")
    parser.add_argument("--max-us", type=int, default=2000,
                        help="servo pulse width the panel sends for 100 percent throttle (default 2000)")
    parser.add_argument("--web-port", type=int, default=stand_web.DEFAULT_WEB_PORT,
                        help="port of the browser screen on this computer (default %d, the next free one "
                             "is taken if it is in use), 0 for no screen"
                             % stand_web.DEFAULT_WEB_PORT)
    parser.add_argument("--no-browser", action="store_true",
                        help="start the browser screen without automatically opening a browser tab")
    parser.add_argument("--rebuild", action="store_true",
                        help="force rebuilding the dashboard from dashboard/src (requires Node.js)")
    arguments = parser.parse_args()

    if arguments.action == "list":
        boards, warnings = find_boards_with_warnings()
        for warning in warnings:
            print("  ! " + warning)
        if not boards:
            print("No boards on USB.")
        for path, role in boards:
            print("%s  %s" % (path, role))
        return
    if arguments.action == "diagnose":
        report = collect_diagnostics(arguments.web_port or stand_web.DEFAULT_WEB_PORT)
        if arguments.json:
            print(json.dumps(report, indent=2))
        else:
            print_diagnostics(report)
        return

    if arguments.action in ("panel", "dashboard") and arguments.board == "control":
        with_screen = arguments.action == "dashboard"
        if with_screen and arguments.web_port and not arguments.rebuild:
            running_url = existing_dashboard_url(arguments.web_port)
            if running_url is not None:
                print("Dashboard is already running at %s" % running_url)
                if not arguments.no_browser:
                    webbrowser.open(running_url)
                return
        keyboard = sys.stdin.fileno() if sys.stdin.isatty() else None
        if keyboard is None and not with_screen:
            sys.exit("The panel needs a terminal. For the browser screen use: stand.py dashboard. "
                     "For one command use: stand.py send <command>")
        if with_screen or arguments.rebuild:
            stand_web.build_dashboard(force=arguments.rebuild)
        Panel(arguments.port, arguments.idle_us, arguments.max_us, arguments.web_port or None,
              keyboard, with_screen and not arguments.no_browser).run()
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
