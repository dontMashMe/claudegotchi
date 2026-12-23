"""Loopback HTTP handler through to a simulated Ultra, without network I/O."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from email.parser import BytesParser
from email.policy import default
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from desktop.companion import Preview, follow_tv
from desktop.tv import LOOPS, SLOTS, USAGE_SLOTS, SmallTV
from desktop.usage_gif import identify

ADDRESS = '192.168.10.8'
HOST = '127.0.0.1:8000'


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.tv = SmallTV()
        self.requests = []
        self.files = {'purr.gif': b'original', 'still.jpg': b'original'}
        self.settings = {'theme': 3, 'brt': 45, 'other': 'private'}
        self.model = 'SmallTV-Ultra'
        fake = patch('desktop.tv.request', self.device)
        fake.start()
        self.addCleanup(fake.stop)

    def device(self, host, path, body=None, content_type=None, **options):
        self.assertEqual(host, ADDRESS)
        self.requests.append(path)
        if path == '/v.json':
            return 200, json.dumps({'m': self.model, 'v': 'Ultra-V9.0.55'}).encode()
        if path == '/delay.json':
            return 200, json.dumps({'delay':self.settings.get('delay', 0)}).encode()
        if path == '/wifi.json?q=1':
            return 200, json.dumps({'aps':[
                {'ss':'My Wi-Fi', 'r':'41'}, {'ss':'', 'r':100},
                {'ss':'My Wi-Fi','r':80,'pw':'hidden'}, {'ss':'Café', 'r':90}
            ]}).encode()
        if path.startswith('/wifisave?'):
            return 200, b'OK'
        if path == '/app.json':
            return 200, json.dumps(self.settings).encode()
        if path == '/brt.json':
            return 200, b'{"brt":55}'
        if path == '/space.json':
            return 200, b'{"free":800000}'
        if path == '/filelist?dir=/image':
            return 200, ''.join(f'<td>%2Fimage%2F{name}</td>' for name in self.files).encode()
        if path == '/doUpload?dir=/image/':
            part, = BytesParser(policy=default).parsebytes(
                f'Content-Type: {content_type}\r\n\r\n'.encode() + body).iter_parts()
            if part.get_filename() in self.files:
                name = part.get_filename()
                pose = next(p for p, names in SLOTS.items() if name in names)
                self.assertIsNotNone(identify(self.files[name], pose))
                self.assertNotEqual(self.settings.get('img'), '/image/' + name)  # Never the playing file
            self.files[part.get_filename()] = part.get_payload(decode=True)
            return 200, b'OK'
        if path.startswith('/image/'):
            return 200, self.files[path[7:]]
        if path.startswith('/set?'):
            key, value = path[5:].split('=')
            if key == 'img':
                self.assertIn(value[7:], self.files)
            self.settings[key] = value
            return 200, b'OK'
        self.fail(path)

    def call(self, action=None, value=None, status=200, address=ADDRESS,
             origin='http://' + HOST, content_type='application/json'):
        payload = dict(action=action, value=value)
        if address is not None:
            payload['address'] = address
        body = json.dumps(payload).encode()
        method = 'POST' if action else 'GET'
        raw = (f'{method} /tv HTTP/1.1\r\nHost: {HOST}\r\nOrigin: {origin}\r\n'
               f'Content-Type: {content_type}\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        output = io.BytesIO()
        sock = SimpleNamespace(makefile=lambda *_: io.BytesIO(raw + body), sendall=output.write)
        Preview(sock, ('127.0.0.1', 1), SimpleNamespace(server_port=8000, tv=self.tv))
        head, data = output.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(f' {status} '.encode(), head.splitlines()[0])
        return json.loads(data) if status == 200 else None

    @patch('desktop.tv.find_tv', return_value=ADDRESS)
    def test_find_connects_read_only_and_remembers_last_match(self, finder):
        self.call('find', address=None, origin='https://outside.invalid', status=403)
        finder.assert_not_called()
        info = self.call('find', address=None)
        self.assertTrue(finder.call_args.kwargs['current_network'])
        self.assertEqual(info['address'], ADDRESS)
        self.assertFalse(info['follow'])
        self.assertFalse(any(path.startswith(('/set', '/doUpload')) for path in self.requests))
        self.call('find', address=None, status=400)
        finder.assert_called_once()
        self.assertEqual(self.call(), info)
        self.call('disconnect')
        finder.return_value = None
        self.call('find', address=None, status=400)
        self.assertEqual(finder.call_args.kwargs['previous'], ADDRESS)
        self.assertEqual(self.call(), {})

    @patch('desktop.tv.find_tv')
    def test_cancel_search_during_progress(self, finder):
        def in_progress(**options):
            options['report']('Looking for the TV')
            self.assertEqual(self.call(), {'searching': True, 'progress': 'Looking for the TV'})
            self.call('find', address=None, status=400)
            self.call('cancelFind', address=None)
            self.assertTrue(options['cancelled'].is_set())
            return ADDRESS
        finder.side_effect = in_progress
        self.assertEqual(self.call('find', address=None), {'cancelled': True})
        self.assertEqual(self.requests, [])
        self.assertEqual(self.call(), {})
        self.assertEqual(self.call('connect')['address'], ADDRESS)

    def test_cancel_while_reading_discovered_tv_settings(self):
        def slow_device(host, path, **options):
            if path == '/app.json':
                self.assertTrue(self.call()['searching'])
                self.call('cancelFind', address=None)
            return self.device(host, path, **options)
        with patch('desktop.tv.find_tv', return_value=ADDRESS), patch('desktop.tv.request', slow_device):
            self.assertEqual(self.call('find', address=None), {'cancelled': True})
        self.assertEqual(self.call(), {})

    def test_prepare_once_manual_control_and_follow(self):
        self.assertEqual(self.call(), {})
        connected = self.call('connect')
        self.assertEqual(connected['files'], ['purr.gif', 'still.jpg'])
        self.assertNotIn('private', str(connected))
        self.assertFalse(any(path.startswith('/set') for path in self.requests))
        self.assertFalse(connected['ready'])
        self.assertTrue(self.call('follow')['ready'])
        self.assertEqual(len(self.files), 7)
        self.assertEqual(self.files['purr.gif'], b'original')
        self.call('usage', 'off')
        self.call('stop')
        self.call('follow')
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 5)
        for name in LOOPS.values():
            self.assertEqual(self.files[name][:10], b'GIF89a\xf0\x00\xf0\x00')
            self.assertEqual(self.files[name].count(b'\x21\xf9\x04'), 8)
            self.assertEqual(self.call('show', name)['last'], name)
        self.call('follow')
        self.requests.clear()
        for pose in ['idle', 'working', 'working', 'waiting', 'done', 'idle', 'offline']:
            self.tv.sync(pose)
        self.assertEqual([x for x in self.requests if x.startswith('/set')], [
            '/set?img=/image/' + LOOPS[p] for p in ['idle','working','waiting','done','idle','offline']])
        self.assertFalse(self.call('stop')['follow'])
        self.requests.clear()
        self.tv.sync('idle')
        self.assertFalse(self.requests)
        self.call('show', 'purr.gif')
        self.assertEqual(self.call('disconnect'), {})
        self.call('show', 'purr.gif', status=400)

    def test_actions_require_local_origin_connected_device_and_known_values(self):
        self.call('connect', origin='https://other.invalid', status=403)
        self.call('connect', content_type='text/plain', status=403)
        self.call('connect', address='8.8.8.8', status=400)
        self.call('show', 'purr.gif', status=400)
        self.assertFalse(self.requests)
        self.call('connect')
        self.call('show', '../purr.gif', status=400)
        self.call('show', 'purr.gif&brt=0', status=400)
        self.call('show', 'purr.gif', address='10.1.1.1', status=400)
        self.call('brightness', 110, status=400)
        self.call('brightness', True, status=400)
        self.call('delete', 'purr.gif', status=400)
        self.model = 'Some other device'
        self.call('follow', status=400)
        self.assertFalse(any(path.startswith(('/set','/doUpload')) for path in self.requests))

    def test_refresh_theme_brightness_and_conflicting_file(self):
        del self.settings['brt']
        self.settings['theme'] = 1
        self.assertEqual(self.call('connect')['theme'], 1)
        self.assertEqual(self.call()['brightness'], 55)
        self.assertEqual(self.call('album')['theme'], 3)
        self.assertEqual(self.call('brightness', 35)['brightness'], 35)
        self.files['cgnap.gif'] = b'different'
        with patch('tools.check_tv.sleep'):
            self.call('follow', status=400)
        self.assertFalse(self.call()['ready'])
        self.assertEqual(self.files['cgnap.gif'], b'different')
        self.assertNotIn('/doUpload?dir=/image/', self.requests)

    def test_helper_tracks_activity_without_a_browser(self):
        self.call('connect')
        self.call('usage', 'off')
        self.call('follow')
        with TemporaryDirectory() as tmp:
            state = Path(tmp) / 'last-event'
            server = SimpleNamespace(tv=self.tv, started=0, state=state)
            events = iter(['SessionStart', 'UserPromptSubmit', 'PostToolUse', 'Stop'])

            def wait(seconds):
                event = next(events, None)
                if event is None:
                    return True
                state.write_text(event)
                return False

            follow_tv(server, SimpleNamespace(wait=wait))
            self.assertEqual([x for x in self.requests if x.startswith('/set')], [
                '/set?img=/image/cgnap.gif', '/set?img=/image/cgwork.gif', '/set?img=/image/cgdone.gif'])

    def test_follow_recovers_on_latest_pose_and_stops_on_missing_file(self):
        self.call('connect')
        self.call('follow')
        self.model = ''
        self.tv.sync('working')
        self.assertTrue(self.call()['warning'])
        self.model = 'SmallTV-Ultra'
        self.tv.sync('waiting')
        self.assertNotIn('img', self.settings)
        self.tv.retry_at = 0
        self.tv.sync('idle')
        self.assertIsNone(self.call()['warning'])
        self.assertEqual(self.settings['img'], '/image/cgnap.gif')
        del self.files['cgdone.gif']
        self.assertFalse(self.call('refresh')['follow'])

    def settle(self, pose, limits, times=8):
        for _ in range(times):
            self.tv.sync(pose, limits)

    def test_usage_is_on_by_default_in_every_state(self):
        self.assertEqual(self.call('connect')['usage'], 'all')
        self.call('follow')
        self.requests.clear()
        readings = {'five_hour': {'percent': 37.9}, 'seven_day': {'percent': 64}}
        # The pose changes at once. Each call then uploads one file at most.
        self.tv.sync('working', readings)
        self.assertEqual(self.tv.info['last'], LOOPS['working'])
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 1)
        self.tv.sync('working', readings)
        self.assertIn(self.tv.info['last'], SLOTS['working'])
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 2)
        self.settle('working', readings)
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 5)
        for pose in LOOPS:
            self.tv.sync(pose, readings)
            name = self.tv.info['last']
            self.assertIn(name, SLOTS[pose])
            self.assertEqual(identify(self.files[name], pose),
                             (None, None) if pose == 'offline' else (37, 64))
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 5)
        self.assertFalse(set(self.call('refresh')['files']) & set(USAGE_SLOTS))
        self.call('usage', 'off')
        self.tv.sync('done', readings)
        self.assertEqual(self.tv.info['last'], LOOPS['done'])

    def test_usage_only_while_napping(self):
        self.call('connect')
        for bad in (True, 'nap', None, ['idle']):
            self.call('usage', bad, status=400)
        self.call('usage', 'idle')
        self.call('follow')
        self.requests.clear()
        readings = {'five_hour': {'percent': 37}, 'seven_day': {'percent': 64}}
        self.settle('working', readings)
        self.assertEqual(self.tv.info['last'], LOOPS['working'])
        # The nap is prepared ahead of time, and nothing else is stored.
        self.assertEqual(set(self.files) & set(USAGE_SLOTS), {SLOTS['idle'][0]})
        for pose in LOOPS:
            self.tv.sync(pose, readings)
            self.assertEqual(self.tv.info['last'], SLOTS['idle'][0] if pose == 'idle' else LOOPS[pose])
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 1)
        # Switching applies while following, and the choice survives a reconnect.
        self.call('usage', 'all')
        self.settle('working', readings)
        self.assertIn(self.tv.info['last'], SLOTS['working'])
        self.call('usage', 'idle')
        self.tv.sync('working', readings)
        self.assertEqual(self.tv.info['last'], LOOPS['working'])
        self.call('disconnect')
        self.assertEqual(self.call('connect')['usage'], 'idle')

    def test_usage_updates_are_grouped_rotated_and_reused(self):
        def limits(percent):
            return {'five_hour': {'percent': percent}}
        def uploads():
            return self.requests.count('/doUpload?dir=/image/')
        self.call('connect')
        self.call('follow')
        self.requests.clear()
        self.settle('idle', limits(37))
        first = self.tv.info['last']
        self.assertEqual(uploads(), 5)
        self.settle('idle', limits(39))
        self.assertEqual((self.tv.info['last'], uploads()), (first, 5))
        # A new 5% step waits for the interval. A small lag stays up, a jump or a drop does not.
        self.settle('idle', limits(41))
        self.assertEqual((self.tv.info['last'], uploads()), (first, 5))
        for percent in (60, 2):
            self.tv.sync('idle', limits(percent))
            self.assertEqual(self.tv.info['last'], LOOPS['idle'])
        for percent, total in [(41, 9), (37, 9), (52, 13)]:
            self.tv.next_target = 0
            self.settle('idle', limits(percent))
            self.assertEqual(identify(self.files[self.tv.info['last']]), (percent, None))
            self.assertEqual(uploads(), total)
        self.assertEqual(len(self.files), 2 + 5 + 9)
        self.tv.sync('idle', None)
        self.assertEqual(self.tv.info['last'], LOOPS['idle'])
        # Reconnecting finds the verified files again.
        self.call('connect')
        self.call('follow')
        self.settle('idle', limits(52))
        self.assertEqual(uploads(), 13)
        self.assertEqual(identify(self.files[self.tv.info['last']]), (52, None))

    def test_user_files_and_failed_verification_never_selected(self):
        self.call('connect')
        self.call('follow')
        self.requests.clear()
        self.files.update(dict.fromkeys(SLOTS['idle'], b'unrelated'))
        self.settle('idle', {'five_hour': {'percent': 100}})
        # Other poses still update, and the problem stays visible.
        self.assertEqual(self.requests.count('/doUpload?dir=/image/'), 4)
        self.assertIn('could not be verified', self.tv.info['usageError'])
        self.assertEqual(self.tv.info['last'], LOOPS['idle'])
        del self.files[SLOTS['idle'][0]]
        self.tv.usage_retry = {}
        self.settle('idle', {'five_hour': {'percent': 100}})
        self.assertEqual(self.tv.info['last'], SLOTS['idle'][0])
        self.assertIsNone(self.tv.info['usageError'])
        self.assertEqual(self.files[SLOTS['idle'][1]], b'unrelated')

    def test_failed_gif_download_keeps_hooks_working(self):
        self.call('connect')
        self.call('follow')
        def corrupt(host, path, *args):
            if path.startswith('/image/cgu'):
                return 200, b''
            return self.device(host, path, *args)
        with patch('desktop.tv.request', corrupt), patch('tools.check_tv.sleep'):
            self.settle('idle', {'five_hour': {'percent': 0}})
            attempts = self.requests.count('/doUpload?dir=/image/')
            self.settle('idle', {'five_hour': {'percent': 0}})
            self.assertEqual(self.requests.count('/doUpload?dir=/image/'), attempts)
        self.assertIn('Cannot verify', self.tv.info['usageError'])
        self.assertEqual(self.tv.info['last'], LOOPS['idle'])
        self.tv.sync('waiting')
        self.assertEqual(self.tv.info['last'], LOOPS['waiting'])

    def test_network_scan_save_and_reconnect(self):
        self.call('connect')
        self.assertEqual(self.call('scan'), {'networks':[
            {'ssid':'Café','signal':90}, {'ssid':'My Wi-Fi','signal':80}]})
        self.assertNotIn('Café', str(self.call()))
        self.assertEqual(self.call('delay', 22)['delay'], 22)
        result = self.call('join', {'confirm':'JOIN', 'ssid':'Café + A&B', 'password':'a?b#c/+ &%'})
        self.assertEqual(result, {'acknowledged':True})
        self.assertEqual(self.requests[-1], '/wifisave?s=Caf%C3%A9%20%2B%20A%26B&p=a%3Fb%23c%2F%2B%20%26%25')
        self.assertNotIn('/config.json', self.requests)
        self.assertEqual(self.call(), {})
        self.call('connect')
        self.call('join', {'confirm':'JOIN','ssid':'Open','password':'','open':True})
        self.assertEqual(self.requests[-1], '/wifisave?s=Open&p=')

    def test_safety_checks_precede_device_changes(self):
        self.call('connect')
        for action,value in [('delay',-1),('delay',True),('reset',None),('reset','REBOOT'),
                             ('reboot',None), ('join',{'ssid':'network','password':'pass'}),
                             ('join',{'confirm':'JOIN','ssid':'','password':'','open':True}),
                             ('join',{'confirm':'JOIN','ssid':'network','password':''}),
                             ('join',{'confirm':'JOIN','ssid':'é'*20,'password':'pwd'})]:
            self.call(action, value, status=400)
        self.call('reset', 'RESET', origin='https://other.invalid', status=403)
        self.call('reset', 'RESET', address='10.1.1.1', status=400)
        self.model = 'Other'
        self.call('reset','RESET',status=400)
        self.assertFalse(any(path.startswith(('/wifisave','/set?')) for path in self.requests))

    def test_confirmed_operators_send_once_then_detach(self):
        for action in ['reboot','reset']:
            self.call('connect')
            self.call('follow')
            self.assertTrue(self.call(action, action.upper())['acknowledged'])
            self.assertEqual(self.requests.count(f'/set?{action}=1'), 1)
            self.assertEqual(self.call(), {})
            self.call(action, action.upper(), status=400)
            self.assertEqual(self.requests.count(f'/set?{action}=1'), 1)

    def test_dropped_reset_is_not_retried(self):
        self.call('connect')
        with patch('desktop.tv.request', side_effect=[
                (200, b'{"m":"SmallTV-Ultra"}'), ('RemoteDisconnected', b'')]) as sender:
            self.assertFalse(self.call('reset', 'RESET')['acknowledged'])
            self.assertEqual(sender.call_count, 2)
            self.assertEqual(self.call(), {})

    def test_hotspot_setup_does_not_depend_on_the_album(self):
        def no_album(host, path, *args, **kwargs):
            if path == '/filelist?dir=/image':
                return 404, b''
            return self.device(host, path, *args, **kwargs)
        with patch('desktop.tv.request', no_album):
            self.assertTrue(self.call('connect')['albumError'])
            self.assertEqual(self.call('brightness', 65)['brightness'], 65)
            self.assertEqual(self.call('scan')['networks'][0]['signal'], 90)
            self.call('follow', status=400)
            self.assertFalse(self.call()['follow'])
        self.assertFalse(self.call('refresh')['albumError'])
