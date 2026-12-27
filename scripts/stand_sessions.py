import csv
import io
import json
import os
import re
import time

from stand_temperature import TemperatureSignal

REPOSITORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(REPOSITORY, "logs")
SESSIONS_DIR = os.path.join(LOG_DIR, "sessions")
SAFE_ID = re.compile(r"^[A-Za-z0-9._-]+$")
ACTIVE_SAMPLE_SECONDS = 0.2
IDLE_SAMPLE_SECONDS = 1.0
META_FLUSH_SECONDS = 2.0

CSV_COLUMNS = (
    "iso_time",
    "t_s",
    "board",
    "edge_alive",
    "engine",
    "rpm",
    "pulses",
    "ignition",
    "starter",
    "throttle_percent",
    "throttle_us",
    "knob_us",
    "knob_mv",
    "temp_state",
    "temp_celsius",
    "cdi_volts_state",
    "cdi_volts",
    "servo_volts_state",
    "servo_volts",
    "flow_state",
    "flow_ml_min",
    "flow_used_ml",
    "flow_l_h",
    "fuel_state",
    "fuel_grams",
    "fuel_percent",
    "wind_state",
    "wind_m_s",
    "rocker",
    "starter_button",
    "outputs_enabled",
    "turning_seconds",
    "temp_raw_celsius",
)


def session_paths(session_id):
    if not session_id or not SAFE_ID.match(session_id):
        return None, None
    data_path = os.path.join(SESSIONS_DIR, session_id + ".jsonl")
    meta_path = os.path.join(SESSIONS_DIR, session_id + ".meta.json")
    return data_path, meta_path


def update_summary(summary, ts_ms, t_ms, view):
    if summary["started_at_ms"] is None:
        summary["started_at_ms"] = ts_ms
    summary["updated_at_ms"] = ts_ms
    summary["duration_s"] = round(max(0.0, t_ms / 1000.0), 1)
    summary["samples"] += 1
    rpm = int(view.get("rpm") or 0)
    if rpm > summary["peak_rpm"]:
        summary["peak_rpm"] = rpm
    if view.get("edge_alive") and view.get("board") == "connected":
        raw = view.get("temp_raw_celsius")
        if raw is not None and (summary["max_raw_temp_c"] is None or raw > summary["max_raw_temp_c"]):
            summary["max_raw_temp_c"] = raw
        temp = view.get("temp_celsius")
        if (view.get("temp_state") == "ok" and temp is not None
                and (summary["max_temp_c"] is None or temp > summary["max_temp_c"])):
            summary["max_temp_c"] = temp
    flow = view.get("flow_ml_min")
    if isinstance(flow, (int, float)) and flow > summary["max_flow_ml_min"]:
        summary["max_flow_ml_min"] = int(flow)
    used = view.get("flow_used_ml")
    if isinstance(used, (int, float)) and used > summary["fuel_used_ml"]:
        summary["fuel_used_ml"] = int(used)


def empty_summary(session_id):
    return {
        "id": session_id,
        "started_at_ms": None,
        "updated_at_ms": None,
        "duration_s": 0.0,
        "samples": 0,
        "peak_rpm": 0,
        "max_temp_c": None,
        "max_raw_temp_c": None,
        "max_flow_ml_min": 0,
        "fuel_used_ml": 0,
    }


def write_meta(meta_path, summary):
    tmp_path = meta_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle)
    os.replace(tmp_path, meta_path)


def scan_summary(session_id, data_path):
    summary = empty_summary(session_id)
    temperature = TemperatureSignal()
    try:
        with open(data_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                frame = json.loads(line)
                temperature.assess_recording(frame)
                update_summary(summary, int(frame.get("ts_ms", 0)), int(frame.get("t_ms", 0)), frame.get("view", {}))
    except (OSError, ValueError):
        return None
    return summary if summary["samples"] > 0 else None


class SessionRecorder:
    def __init__(self, sessions_dir=SESSIONS_DIR):
        self.sessions_dir = sessions_dir
        self.enabled = True
        self.session_id = None
        self.last_session_id = None
        self.data_path = None
        self.meta_path = None
        self.handle = None
        self.started_mono = None
        self.last_written_mono = 0.0
        self.last_meta_mono = 0.0
        self.summary = None

    def open_if_needed(self, now_ms, now_mono):
        if self.handle is not None:
            return True
        try:
            os.makedirs(self.sessions_dir, exist_ok=True)
            base = time.strftime("session-%Y%m%d-%H%M%S", time.localtime(now_ms / 1000.0))
            candidate = base
            suffix = 1
            while os.path.exists(os.path.join(self.sessions_dir, candidate + ".jsonl")):
                candidate = "%s-%d" % (base, suffix)
                suffix += 1
            self.session_id = candidate
            self.last_session_id = candidate
            self.data_path = os.path.join(self.sessions_dir, candidate + ".jsonl")
            self.meta_path = os.path.join(self.sessions_dir, candidate + ".meta.json")
            self.handle = open(self.data_path, "a", encoding="utf-8")
            self.started_mono = now_mono
            self.summary = empty_summary(candidate)
            return True
        except OSError:
            self.handle = None
            return False

    def record(self, view):
        if not self.enabled:
            return
        if view.get("board") == "missing" and not view.get("edge_alive"):
            return
        now_mono = time.monotonic()
        interval = ACTIVE_SAMPLE_SECONDS if view.get("edge_alive") else IDLE_SAMPLE_SECONDS
        if self.handle is not None and (now_mono - self.last_written_mono) < interval:
            return
        now_ms = int(time.time() * 1000)
        if not self.open_if_needed(now_ms, now_mono):
            return
        t_ms = int(max(0.0, (now_mono - self.started_mono) * 1000.0))
        payload = {"ts_ms": now_ms, "t_ms": t_ms, "view": view}
        try:
            self.handle.write(json.dumps(payload, separators=(",", ":")) + "\n")
            self.handle.flush()
            self.last_written_mono = now_mono
            update_summary(self.summary, now_ms, t_ms, view)
            if (now_mono - self.last_meta_mono) >= META_FLUSH_SECONDS or self.summary["samples"] == 1:
                write_meta(self.meta_path, self.summary)
                self.last_meta_mono = now_mono
        except OSError:
            return

    def stop_recording(self):
        self.enabled = False
        self.close()

    def start_recording(self):
        self.close()
        self.enabled = True
        self.last_written_mono = 0.0

    def status(self):
        if self.summary is None or self.summary["samples"] == 0:
            return {
                "session_id": self.last_session_id,
                "recording": False,
                "enabled": self.enabled,
                "duration_s": 0.0,
                "samples": 0,
            }
        return {
            "session_id": self.session_id,
            "recording": self.enabled and self.handle is not None,
            "enabled": self.enabled,
            "duration_s": self.summary["duration_s"],
            "samples": self.summary["samples"],
        }

    def close(self):
        if self.handle is not None:
            try:
                if self.summary is not None and self.summary["samples"] > 0:
                    write_meta(self.meta_path, self.summary)
                    self.last_session_id = self.session_id
                self.handle.close()
            except OSError:
                pass
            self.handle = None
        self.session_id = None
        self.data_path = None
        self.meta_path = None
        self.started_mono = None
        self.summary = None

def list_sessions(active_id=None, sessions_dir=SESSIONS_DIR):
    if not os.path.isdir(sessions_dir):
        return []
    found = []
    for name in os.listdir(sessions_dir):
        if not name.endswith(".jsonl"):
            continue
        session_id = name[:-6]
        if not SAFE_ID.match(session_id):
            continue
        data_path = os.path.join(sessions_dir, name)
        meta_path = os.path.join(sessions_dir, session_id + ".meta.json")
        summary = None
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    summary = json.load(handle)
            except (OSError, ValueError):
                summary = None
        if not isinstance(summary, dict) or summary.get("samples", 0) <= 0 or "max_raw_temp_c" not in summary:
            summary = scan_summary(session_id, data_path)
            if summary is not None and session_id != active_id:
                try:
                    write_meta(meta_path, summary)
                except OSError:
                    pass
        if summary is not None:
            item = dict(summary)
            item["active"] = session_id == active_id
            found.append(item)
    found.sort(key=lambda item: (item.get("started_at_ms") or 0, item["id"]), reverse=True)
    return found


def load_session(session_id, sessions_dir=SESSIONS_DIR):
    if not session_id or not SAFE_ID.match(session_id):
        return None
    data_path = os.path.join(sessions_dir, session_id + ".jsonl")
    if not os.path.isfile(data_path):
        return None
    frames = []
    summary = empty_summary(session_id)
    temperature = TemperatureSignal()
    try:
        with open(data_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                frame = json.loads(line)
                view = frame.get("view")
                if not isinstance(view, dict):
                    continue
                temperature.assess_recording(frame)
                ts_ms = int(frame.get("ts_ms", 0))
                t_ms = int(frame.get("t_ms", 0))
                frames.append({"ts_ms": ts_ms, "t_ms": t_ms, "view": view})
                update_summary(summary, ts_ms, t_ms, view)
    except (OSError, ValueError):
        return None
    if not frames:
        return None
    return {"id": session_id, "summary": summary, "frames": frames}


def session_to_csv(session_id, sessions_dir=SESSIONS_DIR):
    loaded = load_session(session_id, sessions_dir=sessions_dir)
    if loaded is None:
        return None
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    for frame in loaded["frames"]:
        view = frame["view"]
        iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(frame["ts_ms"] / 1000.0)) + ".%03dZ" % (frame["ts_ms"] % 1000)
        row = [iso, "%.3f" % (frame["t_ms"] / 1000.0)]
        for col in CSV_COLUMNS[2:]:
            val = view.get(col)
            row.append("" if val is None else val)
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def import_stand_logs(log_dir=LOG_DIR, sessions_dir=SESSIONS_DIR):
    if not os.path.isdir(log_dir):
        return
    os.makedirs(sessions_dir, exist_ok=True)
    line_re = re.compile(
        r"^(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s+state\s+(.*?)\s+\(rpm\s+(\d+),\s+throttle\s+(\d+)\s+us,\s+tries\s+(\d+),\s+rest\s+([0-9.]+)\s+s\)$"
    )
    for name in sorted(os.listdir(log_dir)):
        m = re.match(r"^stand-(\d{8})\.log$", name)
        if not m:
            continue
        day = m.group(1)
        session_id = "imported-%s" % day
        data_path = os.path.join(sessions_dir, session_id + ".jsonl")
        meta_path = os.path.join(sessions_dir, session_id + ".meta.json")
        if os.path.exists(data_path):
            continue
        base_struct = time.strptime(day, "%Y%m%d")
        day_epoch = int(time.mktime(base_struct))
        state = {
            "status_count": 0,
            "board": "missing",
            "edge_alive": False,
            "edge_heard": False,
            "rpm": 0,
            "engine": "stopped",
            "pulses": 0,
            "ignition": False,
            "starter": "off",
            "throttle_us": 1000,
            "throttle_percent": 0.0,
            "idle_us": 1000,
            "max_us": 2000,
            "throttle_latched": False,
            "starter_locked": False,
            "outputs_enabled": False,
            "rpm_guard": False,
            "temp_state": "none",
            "temp_celsius": None,
            "cdi_volts_state": "off",
            "cdi_volts": None,
            "servo_volts_state": "off",
            "servo_volts": None,
            "wind_state": "off",
            "wind_m_s": None,
            "fuel_state": "off",
            "fuel_grams": None,
            "fuel_percent": None,
            "fuel_flow_g_min": None,
            "fuel_flow_l_h": None,
            "flow_state": "off",
            "flow_ml_min": None,
            "flow_used_ml": None,
            "flow_l_h": None,
            "inputs_on": True,
            "rocker": False,
            "ignition_wanted": False,
            "starter_button": False,
            "screen_hold": False,
            "knob": "idle",
            "knob_us": 1000,
            "knob_mv": 0,
            "knob_armed": True,
            "tries": 0,
            "rest_seconds": 0.0,
            "board_path": "",
            "edge_silent_seconds": 0,
            "firmware_old": False,
            "turning_seconds": 0.0,
            "notice": None,
        }
        frames = []
        first_ts_ms = None
        last_ts_ms = None
        try:
            with open(os.path.join(log_dir, name), encoding="utf-8") as handle:
                for raw in handle:
                    hit = line_re.match(raw.strip())
                    if not hit:
                        continue
                    hh, mm, ss, ms = int(hit.group(1)), int(hit.group(2)), int(hit.group(3)), int(hit.group(4))
                    ts_ms = (day_epoch + hh * 3600 + mm * 60 + ss) * 1000 + ms
                    for token in hit.group(5).split():
                        if "=" not in token:
                            continue
                        key, val = token.split("=", 1)
                        if val == "True":
                            state[key] = True
                        elif val == "False":
                            state[key] = False
                        elif val == "None":
                            state[key] = None
                        else:
                            try:
                                state[key] = float(val) if "." in val else int(val)
                            except ValueError:
                                state[key] = val
                    rpm = int(hit.group(6))
                    thr_us = int(hit.group(7))
                    state["rpm"] = rpm
                    state["throttle_us"] = thr_us
                    state["throttle_percent"] = round(max(0.0, min(100.0, (thr_us - 1000) * 100.0 / 1000.0)), 1)
                    state["tries"] = int(hit.group(8))
                    state["rest_seconds"] = float(hit.group(9))
                    state["status_count"] += 1
                    if state["edge_alive"]:
                        state["edge_heard"] = True
                    if state.get("flow_state") == "ok" and isinstance(state.get("flow_ml_min"), (int, float)):
                        state["flow_l_h"] = round(float(state["flow_ml_min"]) * 60.0 / 1000.0, 3)
                    if state["edge_alive"] and state["ignition"] and state["starter"] == "off" and rpm > 0 and last_ts_ms is not None:
                        dt = min(5.0, max(0.0, (ts_ms - last_ts_ms) / 1000.0))
                        state["turning_seconds"] = round(state["turning_seconds"] + dt, 1)
                    last_ts_ms = ts_ms
                    if not state["edge_heard"]:
                        continue
                    if first_ts_ms is None:
                        first_ts_ms = ts_ms
                    frames.append({"ts_ms": ts_ms, "t_ms": max(0, ts_ms - first_ts_ms), "view": dict(state)})
        except OSError:
            continue
        if len(frames) < 2:
            continue
        summary = empty_summary(session_id)
        try:
            with open(data_path, "w", encoding="utf-8") as out:
                for frame in frames:
                    out.write(json.dumps(frame, separators=(",", ":")) + "\n")
                    update_summary(summary, frame["ts_ms"], frame["t_ms"], frame["view"])
            write_meta(meta_path, summary)
        except OSError:
            continue
