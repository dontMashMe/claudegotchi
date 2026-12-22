"""Local Claudegotchi preview for one Claude Code test project. Python 3.10+."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
# -I omits the repository even when running this file directly.
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
from desktop.tv import SmallTV, TVError

HOST = "127.0.0.1"
MAX_AGE = 600
USAGE_FILE = "claudegotchi-usage.json"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/preview/style.css": ("preview/style.css", "text/css"),
    "/preview/pet.js": ("preview/pet.js", "text/javascript"),
    "/preview/display.js": ("preview/display.js", "text/javascript"),
    "/preview/tv.js": ("preview/tv.js", "text/javascript"),
    "/preview/simulator.js": ("preview/simulator.js", "text/javascript"),
}
POSES = {
    "SessionStart": "idle",
    "UserPromptSubmit": "working",
    "PermissionRequest": "waiting",
    "PostToolUse": "working",
    "PostToolUseFailure": "working",
    "Stop": "done",
    "StopFailure": "idle",
    "Interrupt": "idle",
    "SessionEnd": "offline",
}


def settings(state, interrupt):
    # Exec form preserves path boundaries on Windows, macOS and Linux.
    hooks = {}
    for event in POSES:
        if event == "Interrupt" and not interrupt:
            continue  # Only available from Claude Code 2.1.335.
        command = {
            "type": "command",
            "command": sys.executable,
            "args": ["-I", "-S", str(HERE / "signal_pet.py"), str(state), event],
            "timeout": 3,
            "onFailure": "continue",
        }
        hooks[event] = [{"hooks": [command]}]
    return {"hooks": hooks}


def prepare(home, interrupt=False):
    project = home / "Playground"
    config = project / ".claude" / "settings.local.json"
    state = home / "last-event"
    data = settings(state, interrupt)
    if not config.exists() and (state.exists() or project.exists()):
        raise ValueError(f"Existing data in {home}. Use --home with a new folder.")
    config.parent.mkdir(parents=True, exist_ok=True)
    if config.exists():
        existing = json.loads(config.read_text(encoding="utf-8-sig"))
        if not isinstance(existing, dict) or existing.get("hooks") != data["hooks"]:
            raise ValueError(f"Different hooks already exist. Left {config} untouched. "
                             "Use --home with a new folder for a fresh test.")
    else:
        with config.open("x", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
    try:
        install_usage_mod(project, home / USAGE_FILE)
    except (OSError, UnicodeError) as exc:
        print(f"Usage setup failed. Activity hooks remain available. {exc}")
    return project, state


def install_usage_mod(project, target):
    """Keep the mod in this Playground. Never overwrite an existing plugin."""
    dest = project / ".claude/skills/claudegotchi-usage"
    files = {}
    for path in (".claude-plugin/plugin.json", "hooks/hooks.json", "hooks/register.js"):
        text = (HERE / "usage-mod" / path).read_text(encoding="utf-8")
        if path == "hooks/register.js":
            text = text.replace(f"'{USAGE_FILE}'", json.dumps(str(target)))
        files[dest / path] = text
    if dest.exists():
        if any(not p.is_file() or p.read_text(encoding="utf-8") != v for p, v in files.items()):
            print(f"Usage mod differs at {dest}. Left it untouched. Try --home with a new folder.")
        return
    if target.exists() or target.is_symlink():
        print(f"Usage mod skipped to preserve {target}. Try --home with a new folder.")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / dest.name
        for path, text in files.items():
            out = staged / path.relative_to(dest)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        staged.rename(dest)


def read_limits(path, started, now):
    """None means no fresh measurement. An empty dict means no usable windows."""
    try:
        with path.open("rb") as file:
            stamp = os.fstat(file.fileno()).st_mtime
            if stamp < started or not 0 <= now - stamp < MAX_AGE:
                return None
            raw = json.loads(file.read(1024))
    except (OSError, ValueError, RecursionError):
        # A reader can catch a partial mod write. Retry on the next poll.
        return None
    if not isinstance(raw, dict):
        return None
    limits = {}
    for key in ("five_hour", "seven_day"):
        window = raw.get(key)
        if not isinstance(window, dict):
            continue
        percent, reset = window.get("percent"), window.get("reset")
        if type(percent) not in (int, float) or not 0 <= percent <= 100:
            continue
        if reset is not None and (type(reset) not in (int, float) or not now < reset < 253402300800):
            continue
        limits[key] = {"percent": percent, "reset": reset}
    return limits


def snapshot(state, started, now):
    # File timestamps identify the last signal. No transcript or session IDs.
    try:
        with state.open("rb") as file:
            event = file.read(64).decode("ascii")
            stamp = os.fstat(file.fileno()).st_mtime
    except (OSError, UnicodeError):
        event, stamp = None, 0
    if stamp < started or event not in POSES:
        return {"pose": "idle", "event": None, "stale": False}
    age = now - stamp
    pose = POSES[event]
    if pose == "done" and age >= 3:
        pose = "idle"
    stale = age >= MAX_AGE and pose != "offline"
    return {"pose": "offline" if stale else pose, "event": event, "stale": stale}


class Preview(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
            self.send_error(403)
            return
        if self.path == "/activity":
            now = time.time()
            state = self.server.state
            data = snapshot(state, self.server.started, now)
            if data["event"] and data["pose"] != "offline":
                data["limits"] = read_limits(state.with_name(USAGE_FILE), self.server.started, now)
            body, content_type = json.dumps(data).encode(), "application/json"
        elif self.path == "/tv":
            body, content_type = json.dumps(self.server.tv.info).encode(), "application/json"
        elif self.path in ASSETS:
            name, content_type = ASSETS[self.path]
            body = (HERE.parent / name).read_bytes()
            if self.path == "/":
                body = body.replace(b"<body>", b'<body class="live">', 1)
        else:
            self.send_error(404)
            return
        self.respond(body, content_type)

    def do_POST(self):
        origin = f"{HOST}:{self.server.server_port}"
        if (self.headers.get("Host") != origin or self.headers.get("Origin") != "http://" + origin
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        if self.path != "/tv":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("address"), str):
                raise ValueError
            info = self.server.tv.command(data.get("action"), data["address"], data.get("value"))
        except (ValueError, RecursionError):
            self.send_error(400)
        except TVError as exc:
            self.respond(json.dumps({"error": str(exc)}).encode(), "application/json", 400)
        except OSError:
            self.respond(b'{"error":"Could not read the bundled animations."}', "application/json", 500)
        else:
            self.respond(json.dumps(info).encode(), "application/json")

    def respond(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)


def check():
    with tempfile.TemporaryDirectory() as tmp:
        project, state = prepare(Path(tmp), interrupt=True)
        config = json.loads((project / ".claude/settings.local.json").read_text())
        for event, groups in config["hooks"].items():
            hook = groups[0]["hooks"][0]
            result = subprocess.run([hook["command"], *hook["args"]], input=b'{"prompt":"test"}',
                                    capture_output=True, timeout=3, check=True)
            data = snapshot(state, 0, time.time())
            if result.stdout or result.stderr or data["event"] != event:
                raise RuntimeError(f"Signal check failed for {event}")
            print(f"{event} -> {data['pose']}")
    print("Local signal check passed. Claude and the browser were not invoked.")


def follow_tv(server, stop):
    while not stop.wait(0.5):
        if server.tv.info.get("follow"):
            data = snapshot(server.state, server.started, time.time())
            server.tv.sync(data["pose"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / "Claudegotchi-Test")
    parser.add_argument("--interrupt", action="store_true", help="Enable Interrupt on Claude Code 2.1.335+")
    parser.add_argument("--check", action="store_true", help="Exercise hooks with synthetic input")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
        return
    with ThreadingHTTPServer((HOST, 0), Preview) as server:
        home = args.home.expanduser().resolve()
        project, server.state = prepare(home, args.interrupt)
        server.tv = SmallTV()
        server.started = time.time()
        url = f"http://{HOST}:{server.server_port}/"
        print(f"Preview  {url}\n\nIn Claude Desktop, start a local Code session in\n{project}\n")
        print("Open a new session to load the Playground usage mod. Press Ctrl+C here to stop.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        stop = Event()
        worker = Thread(target=follow_tv, args=(server, stop), daemon=True)
        worker.start()
        try:
            server.serve_forever()
        finally:
            stop.set()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
