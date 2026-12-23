import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from desktop.companion import Preview, USAGE_FILE, user_plugin
from desktop.integration import IntegrationError


class PluginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'User folder Ž'
        self.home.mkdir()
        self.state = self.home / 'last-event'
        self.plugin = user_plugin(self.home / '.claude', self.state)
        self.dest = self.plugin.dest

    def request(self, action=None, origin='http://127.0.0.1:8080', status=200):
        body = json.dumps({'action':action}).encode()
        raw = (f'{"POST" if action else "GET"} /integration HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n'
               f'Origin: {origin}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        output = io.BytesIO()
        sock = SimpleNamespace(makefile=lambda *_: io.BytesIO(raw + body), sendall=output.write)
        Preview(sock, ('127.0.0.1', 1), SimpleNamespace(server_port=8080, integration=self.plugin))
        head, data = output.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(f' {status} '.encode(), head.splitlines()[0])
        return json.loads(data) if status == 200 else None

    def test_opt_in_and_removal_leave_other_claude_configuration_alone(self):
        self.assertFalse(self.request()['enabled'])
        self.request('enable', origin='https://other.invalid', status=403)
        self.assertFalse(self.dest.parent.exists())
        self.dest.parent.mkdir(parents=True)
        other = self.dest.parent / 'other-plugin'
        settings = self.home / '.claude/settings.json'
        other.mkdir()
        settings.write_bytes(b'{"hooks": {"Stop": []}}')
        self.assertTrue(self.request('enable')['enabled'])
        self.assertTrue(self.request('enable')['enabled'])
        self.assertTrue(user_plugin(self.home / '.claude', self.state).check())
        self.assertFalse(self.request('disable')['enabled'])
        self.assertFalse(self.request('disable')['enabled'])
        self.assertFalse(self.dest.exists())
        self.assertTrue(other.is_dir())
        self.assertEqual(settings.read_bytes(), b'{"hooks": {"Stop": []}}')

    def test_commands_work_outside_playground_and_usage_target_is_shared(self):
        self.request('enable')
        project = self.home / 'Unrelated project'
        project.mkdir()
        hooks = json.loads((self.dest / 'hooks/hooks.json').read_text())
        self.assertIn('PermissionRequest',hooks['hooks'])
        for event, groups in hooks['hooks'].items():
            hook = groups[0]['hooks'][0]
            cmd = [hook['command'], *hook['args']]
            subprocess.run(cmd, input=b'{"prompt":"private"}', cwd=project, check=True, timeout=3)
            self.assertEqual(self.state.read_text(), event)
        self.assertEqual(list(project.iterdir()), [])
        js = (self.dest / 'hooks' / hooks['modules'][0]).read_text(encoding='utf-8')
        self.assertIn(json.dumps(str(self.home / USAGE_FILE)), js)
        self.assertFalse(self.request('disable')['enabled'])

    def test_modified_files_are_preserved(self):
        self.request('enable')
        extra = self.dest / 'notes.txt'
        extra.write_text('custom')
        self.request('disable', status=409)
        self.assertEqual(extra.read_text(), 'custom')
        extra.unlink()
        (self.dest / 'hooks/register.js').write_text('custom')
        for action in ['enable','disable']:
            with self.assertRaises(IntegrationError):
                self.plugin.command(action)
        self.assertEqual((self.dest / 'hooks/register.js').read_text(), 'custom')
