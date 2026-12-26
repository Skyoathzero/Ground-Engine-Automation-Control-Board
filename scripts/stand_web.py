import http.server
import json
import mimetypes
import os
import queue
import shutil
import subprocess
import sys
import threading

import stand_sessions
WEB_HOST = "127.0.0.1"
DEFAULT_WEB_PORT = 8791
PORTS_TO_TRY = 10
COMMAND_HEADER = "X-Stand"
COMMAND_BYTES_LIMIT = 4096
COMMAND_ANSWER_SECONDS = 1.0
REPOSITORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD_DIR = os.path.join(REPOSITORY, "dashboard")
BUILT_DIR = os.path.join(DASHBOARD_DIR, "dist")
BUILT_PAGE = os.path.join(BUILT_DIR, "index.html")
BUILD_INPUTS = ("src", "index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json")
NOT_BUILT_PAGE = (b"<!doctype html><title>Engine stand</title><pre>"
                  b"The dashboard is not built yet. Run:  python3 scripts/stand.py dashboard</pre>")


def newest_change(path):
    if os.path.isfile(path):
        return os.path.getmtime(path)
    newest = 0.0
    for folder, _, names in os.walk(path):
        for name in names:
            newest = max(newest, os.path.getmtime(os.path.join(folder, name)))
    return newest


def dashboard_is_current():
    if not os.path.isfile(BUILT_PAGE):
        return False
    built_at = os.path.getmtime(BUILT_PAGE)
    return all(newest_change(os.path.join(DASHBOARD_DIR, name)) <= built_at for name in BUILD_INPUTS)


def build_dashboard():
    if dashboard_is_current():
        return
    if shutil.which("npm") is None:
        sys.exit("The dashboard needs Node.js to be built once. Install Node.js, then run this again.")
    if not os.path.isdir(os.path.join(DASHBOARD_DIR, "node_modules")):
        print("Fetching the dashboard's packages (once)...")
        subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                       cwd=DASHBOARD_DIR, check=True)
    print("Building the dashboard...")
    subprocess.run(["npm", "run", "build", "--silent"], cwd=DASHBOARD_DIR, check=True)


def built_file(request_path):
    relative = request_path.split("?", 1)[0].lstrip("/") or "index.html"
    wanted = os.path.realpath(os.path.join(BUILT_DIR, relative))
    inside = wanted == BUILT_DIR or wanted.startswith(BUILT_DIR + os.sep)
    return wanted if inside and os.path.isfile(wanted) else None


class WebLink:
    def __init__(self, port, read_view, recorder=None):
        self.commands = queue.Queue()
        self.read_view = read_view
        self.recorder = recorder
        self.server = http.server.ThreadingHTTPServer((WEB_HOST, port), self.handler_class())
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.address = "http://%s:%d/" % (WEB_HOST, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def ask_panel(self, command):
        answer = queue.Queue(1)
        self.commands.put((command, answer))
        try:
            return answer.get(timeout=COMMAND_ANSWER_SECONDS)
        except queue.Empty:
            return {"accepted": False, "reason": "The panel program did not answer"}

    def waiting_commands(self):
        waiting = []
        while True:
            try:
                waiting.append(self.commands.get_nowait())
            except queue.Empty:
                return waiting

    def handler_class(self):
        link = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                return

            def from_this_computer(self):
                allowed = ("%s:%d" % (WEB_HOST, link.port), "localhost:%d" % link.port)
                return self.headers.get("Host", "") in allowed

            def reply(self, status, content_type, body):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def reply_json(self, status, value):
                self.reply(status, "application/json", json.dumps(value).encode())

            def do_GET(self):
                if not self.from_this_computer():
                    return self.reply_json(403, {"reason": "only this computer may read the stand"})
                route = self.path.split("?", 1)[0]
                if route == "/state":
                    return self.reply_json(200, link.read_view())
                if route == "/sessions":
                    active_id = link.recorder.session_id if link.recorder is not None else None
                    return self.reply_json(200, {"sessions": stand_sessions.list_sessions(active_id=active_id)})
                if route.startswith("/sessions/"):
                    target = route[len("/sessions/"):]
                    if target.endswith(".csv"):
                        session_id = target[:-4]
                        csv_bytes = stand_sessions.session_to_csv(session_id)
                        if csv_bytes is None:
                            return self.reply_json(404, {"reason": "session not found"})
                        self.send_response(200)
                        self.send_header("Content-Type", "text/csv; charset=utf-8")
                        self.send_header("Content-Disposition", 'attachment; filename="%s.csv"' % session_id)
                        self.send_header("Content-Length", str(len(csv_bytes)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(csv_bytes)
                        return
                    loaded = stand_sessions.load_session(target)
                    if loaded is None:
                        return self.reply_json(404, {"reason": "session not found"})
                    return self.reply_json(200, loaded)
                path = built_file(self.path)
                if path is None and not os.path.isfile(BUILT_PAGE):
                    return self.reply(200, "text/html", NOT_BUILT_PAGE)
                if path is None:
                    return self.reply(404, "text/plain", b"not found")
                with open(path, "rb") as handle:
                    body = handle.read()
                self.reply(200, mimetypes.guess_type(path)[0] or "application/octet-stream", body)

            def do_POST(self):
                size = self.headers.get("Content-Length", "")
                marked = self.headers.get(COMMAND_HEADER) == "1"
                if not self.from_this_computer() or not marked or self.path != "/command":
                    return self.reply_json(403, {"accepted": False, "reason": "not allowed"})
                if not size.isdigit() or int(size) > COMMAND_BYTES_LIMIT:
                    return self.reply_json(400, {"accepted": False, "reason": "bad command size"})
                try:
                    command = json.loads(self.rfile.read(int(size)))
                except ValueError:
                    command = None
                if not isinstance(command, dict):
                    return self.reply_json(400, {"accepted": False, "reason": "bad command"})
                self.reply_json(200, link.ask_panel(command))

        return Handler
