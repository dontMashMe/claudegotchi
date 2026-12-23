"""Exercise the actual command, storage and HTTP handler without opening a socket."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest

from desktop.usage_gif import identify
from desktop.companion import ASSETS, POSES, USAGE_FILE, Preview, prepare, read_limits, snapshot


class Request:
    def __init__(self, path, host):
        self.body = f"GET {path} HTTP/1.1\r\nHost: {host}\r\n\r\n".encode()
        self.output = io.BytesIO()

    def makefile(self, *args):
        return io.BytesIO(self.body)

    def sendall(self, data):
        self.output.write(data)


class HelperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Test with spaces Ž"
        self.project, self.state = prepare(self.root, interrupt=True)
        self.file = self.project / ".claude/settings.local.json"
        self.server = SimpleNamespace(server_port=8888, state=self.state, started=0)

    def request(self, path, status=200, host="127.0.0.1:8888"):
        socket = Request(path, host)
        Preview(socket, ("127.0.0.1", 1), self.server)
        header, body = socket.output.getvalue().split(b"\r\n\r\n", 1)
        self.assertIn(f" {status} ".encode(), header.splitlines()[0])
        return body

    def test_command_to_preview(self):
        settings = json.loads(self.file.read_text())
        self.assertEqual(set(settings["hooks"]), set(POSES))
        for event, expected in POSES.items():
            hook = settings["hooks"][event][0]["hooks"][0]
            self.assertEqual(hook["onFailure"], "continue")
            data = json.dumps({"hook_event_name":event, "prompt":"private"*20000}).encode()
            result = subprocess.run([hook["command"], *hook["args"]], cwd=self.project,
                                    input=data, capture_output=True, timeout=3, check=True)
            self.assertEqual(result.stdout+result.stderr, b"")
            self.assertEqual(self.state.read_bytes(), event.encode())
            response = json.loads(self.request("/activity"))
            self.assertIsNone(response.pop("limits", None))
            self.assertEqual(response, dict(pose=expected, event=event, stale=False))

    def test_usage_mod_configuration(self):
        plugin = self.project / ".claude/skills/claudegotchi-usage"
        manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], plugin.name)
        module = json.loads((plugin / "hooks/hooks.json").read_text())["modules"][0]
        script = plugin / "hooks" / module
        self.assertIn(json.dumps(str(self.root / USAGE_FILE)), script.read_text())
        script.write_text("// local customization")
        prepare(self.root, interrupt=True)
        self.assertEqual(script.read_text(), "// local customization")

    def test_live_response_keeps_only_fresh_plan_fields(self):
        self.state.write_text("PermissionRequest")
        plan = self.root / USAGE_FILE
        plan.write_text(json.dumps({
            "five_hour": {"percent": 0, "reset": None, "other": "private"},
            "seven_day": {"percent": 94.2, "reset": 1},
            "spend_limit": {"percent": 12},
        }))
        data = json.loads(self.request("/activity"))
        self.assertEqual(data["limits"], {"five_hour":{"percent":0,"reset":None}})
        self.assertEqual(data["pose"], "waiting")
        self.assertEqual(data["measured"], plan.stat().st_mtime)

    def test_usage_outlives_quiet_and_closed_sessions(self):
        plan = self.root / USAGE_FILE
        now = time.time()
        limits = {"five_hour": {"percent": 12, "reset": now + 3600}}
        plan.write_text(json.dumps(limits))
        os.utime(plan, (now - 1200, now - 1200))
        self.state.write_text("Stop")
        os.utime(self.state, (now - 1200, now - 1200))
        data = json.loads(self.request("/activity"))
        self.assertTrue(data["stale"])
        self.assertEqual(data["pose"], "offline")
        self.assertEqual(data["limits"], limits)
        self.assertAlmostEqual(data["measured"], now - 1200, places=2)
        self.state.write_text("SessionEnd")
        self.assertEqual(json.loads(self.request("/activity"))["limits"], limits)

    def test_independent_expiry_and_stale_usage(self):
        path = self.root / USAGE_FILE
        limits = {"five_hour":{"percent":99.9,"reset":1200}, "seven_day":{"percent":100,"reset":3000}}
        path.write_text(json.dumps(limits))
        os.utime(path, (1000, 1000))
        self.assertEqual(read_limits(path, 0, 1199), limits)
        self.assertEqual(read_limits(path, 0, 1200), {"seven_day":limits["seven_day"]})
        self.assertEqual(read_limits(path, 0, 2999), {"seven_day":limits["seven_day"]})
        self.assertIsNone(read_limits(path, 0, 3000))
        # Same-tick writes can look newer than the clock. A far future file is invalid.
        self.assertEqual(read_limits(path, 0, 999.999), limits)
        self.assertIsNone(read_limits(path, 0, 990))
        self.assertIsNone(read_limits(path, 1001, 1200))
        path.write_text('{"five_hour":{"percent":5,"reset":null}}')
        os.utime(path, (1000, 1000))
        self.assertEqual(read_limits(path, 0, 1599), {"five_hour":{"percent":5,"reset":None}})
        self.assertIsNone(read_limits(path, 0, 1600))
        for bad in (-1, 101, "10", True, float("nan")):
            path.write_text(json.dumps({"five_hour":{"percent":bad}}))
            self.assertEqual(read_limits(path, 0, time.time()+1), {})
        path.write_text('{"five_hour":')
        self.assertIsNone(read_limits(path, 0, time.time()+1))

    def test_preview_serves_only_fixed_routes(self):
        for path in ASSETS:
            self.assertTrue(self.request(path))
        self.assertIn(b'<body class="live">', self.request("/"))
        self.request("/.claude/settings.local.json", 404)
        self.request("/../README.md", 404)
        self.request("/activity", 403, "other.test")

    def test_completion_and_stale_timeout(self):
        self.state.write_text("Stop")
        os.utime(self.state, (1000,1000))
        self.assertEqual(snapshot(self.state, 0, 1002)["pose"], "done")
        self.assertEqual(snapshot(self.state, 0, 1003)["pose"], "idle")
        self.assertTrue(snapshot(self.state, 0, 1600)["stale"])
        self.assertIsNone(snapshot(self.state, 1001, 1200)["event"])
        self.state.write_text("not a real event")
        self.assertIsNone(snapshot(self.state, 0, time.time())["event"])

    def test_relaunch_preserves_settings(self):
        data = json.loads(self.file.read_text())
        data["other"] = True
        self.file.write_text(json.dumps(data))
        prepare(self.root, interrupt=True)
        self.assertEqual(json.loads(self.file.read_text()), data)
        self.file.write_text('{"hooks":{}}')
        with self.assertRaises(ValueError):
            prepare(self.root)
        self.assertEqual(self.file.read_text(), '{"hooks":{}}')

    def test_default_supports_older_clients(self):
        project, _ = prepare(self.root / "other")
        config = json.loads((project / ".claude/settings.local.json").read_text())
        self.assertNotIn("Interrupt", config["hooks"])
        self.assertIn("Stop", config["hooks"])

    def test_usage_gif_is_live_only_and_sample_is_separate(self):
        self.assertEqual(identify(self.request("/sample.gif")), (37, 64))
        self.request("/usage.gif", 404)
        self.state.write_text("SessionStart")
        path = self.root / USAGE_FILE
        path.write_text('{"five_hour":{"percent":99.9}}')
        self.assertEqual(identify(self.request("/usage.gif")), (99, None))
        os.utime(path, (1, 1))
        self.request("/usage.gif", 404)
