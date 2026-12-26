import time
from collections import deque
from math import isfinite

WINDOW_MS = 1000
MAX_SPREAD_C = 20.0
RECOVERY_MS = 3000
MAX_CELSIUS = 1023.75


class TemperatureSignal:
    def __init__(self):
        self.latest = ("none", None, None)
        self.received_ms = None
        self.window = deque()
        self.stable_since = None
        self.pending = "checking"

    def reset(self):
        self.window.clear()
        self.stable_since = None
        self.pending = "checking"

    def receive(self, text):
        now_ms = time.monotonic_ns() // 1_000_000
        state, _, value = text.partition(":")
        raw = None
        if state == "ok":
            try:
                raw = float(value)
            except ValueError:
                state = "invalid"
            if raw is not None and not isfinite(raw):
                raw = None
        quality, reading = self.classify(now_ms, state, raw)
        self.latest = (quality, reading, raw)
        self.received_ms = now_ms

    def reading(self, connected):
        if not connected or self.received_ms is None:
            self.reset()
            self.received_ms = None
            return ("stale" if not connected else "none"), None, None
        if time.monotonic_ns() // 1_000_000 - self.received_ms > WINDOW_MS:
            self.reset()
            return "stale", None, None
        return self.latest

    def classify(self, now_ms, state, raw):
        if state != "ok":
            self.reset()
            return state, None
        if not isinstance(raw, (int, float)) or not isfinite(raw) or not 0 < raw <= MAX_CELSIUS:
            self.reset()
            return ("zero" if raw == 0 else "invalid"), None
        if self.window and not 0 <= now_ms - self.window[-1][0] <= WINDOW_MS:
            self.reset()
        if self.stable_since is None:
            self.stable_since = now_ms
        while self.window and self.window[0][0] < now_ms - WINDOW_MS:
            self.window.popleft()
        if any(abs(raw - previous) >= MAX_SPREAD_C for _, previous in self.window):
            self.stable_since = now_ms
            self.pending = "unstable"
        self.window.append((now_ms, raw))
        if now_ms - self.stable_since < RECOVERY_MS:
            return self.pending, None
        return "ok", raw

    def assess_recording(self, frame):
        view = frame["view"]
        if "temp_raw_celsius" in view:
            return
        raw = view.get("temp_celsius")
        state = view.get("temp_state", "none")
        if not view.get("edge_alive") or view.get("board") != "connected":
            state = "stale"
        view["temp_raw_celsius"] = raw
        view["temp_state"], view["temp_celsius"] = self.classify(frame["t_ms"], state, raw)
