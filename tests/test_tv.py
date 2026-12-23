from contextlib import redirect_stdout
from email.parser import BytesParser
from email.policy import default
from functools import partial
from io import BytesIO, StringIO
from unittest.mock import Mock, patch
import unittest

from tools.check_tv import PREVIEW, TVError, check, find_tv, local_address, request, upload_gif


class AlbumTests(unittest.TestCase):
    def test_address(self):
        self.assertEqual(local_address('http://192.168.1.9/settings.html'), '192.168.1.9')
        self.assertEqual(local_address('10.0.0.8'), '10.0.0.8')
        for bad in ['localhost','8.8.8.8','http://192.168.1.9@host','127.0.0.1']:
            with self.assertRaises(ValueError):
                local_address(bad)

    def test_read_only_album(self):
        answers = {
            '/v.json': b'{"m":"SmallTV-Ultra","v":"Ultra-V9.0.55"}',
            '/app.json': b'{"theme":3,"autoplay":0,"img":"%2Fimage%2Fcat.gif","other":"private"}',
            '/filelist?dir=/image': b'["private.jpg","cat.gif","kitty.gif"]',
            '/image/cat.gif': (PREVIEW / 'cat.gif').read_bytes(),
            '/image/kitty.gif': b'GIF89a',
        }
        with redirect_stdout(StringIO()) as output:
            check(answers.__getitem__)
        report = output.getvalue()
        self.assertIn('Selected image is cat.gif', report)
        self.assertIn('cat.gif matches', report)
        self.assertIn('kitty.gif differs', report)
        self.assertNotIn('private', report)

    def test_unconfirmed_model_stops_after_version(self):
        with redirect_stdout(StringIO()) as output:
            check({'/v.json': b'<html>Unexpected response</html>'}.__getitem__)
        self.assertIn('Could not confirm', output.getvalue())


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.gif = (PREVIEW / 'kitty.gif').read_bytes()
        self.responses = {
            '/v.json': (200, b'{"m":"SmallTV-Ultra","v":"Ultra-V9.0.55"}'),
            '/filelist?dir=/image': (200, b'<td>kitty.gif</td><td>0</td><td>still.jpg</td>'),
            '/space.json': (200, b'{"free":900000}'),
            '/doUpload?dir=/image/': (200, b'OK'),
            '/image/purr.gif': (200, self.gif),
            '/set?img=/image/purr.gif': (200, b'OK'),
        }
        self.paths = []

    def run_upload(self):
        def send(path, *args):
            self.paths.append(path)
            return self.responses[path]

        with patch('tools.check_tv.sleep'), redirect_stdout(StringIO()) as output:
            result = upload_gif(send)
        self.report = output.getvalue()
        return result

    def test_wire_format_and_selection_order(self):
        # Exercise http.client with an in-memory socket and parse what it sends.
        requests = []

        def connect(*args, **kwargs):
            sock = Mock()
            wire = BytesIO()
            sock.sendall.side_effect = wire.write

            def reply(*args, **kwargs):
                line, content = wire.getvalue().split(b'\r\n', 1)
                method, path, _ = line.decode().split()
                requests.append((method, path, content))
                status, data = self.responses[path]
                return BytesIO(f'HTTP/1.1 {status} OK\r\nContent-Length: {len(data)}\r\n\r\n'.encode() + data)

            sock.makefile.side_effect = reply
            return sock

        with patch('socket.create_connection', connect), redirect_stdout(StringIO()):
            self.assertTrue(upload_gif(partial(request, '192.168.1.5')))
        self.assertEqual([path for _, path, _ in requests], list(self.responses))
        self.assertEqual([method for method, _, _ in requests], ['GET'] * 3 + ['POST', 'GET', 'GET'])
        message = BytesParser(policy=default).parsebytes(requests[3][2])
        self.assertEqual(int(message['Content-Length']), len(requests[3][2].split(b'\r\n\r\n', 1)[1]))
        part, = message.iter_parts()
        self.assertEqual(part.get_filename(), 'purr.gif')
        self.assertEqual(part.get_param('name', header='Content-Disposition'), 'file')
        self.assertEqual(part.get_content_type(), 'image/gif')
        self.assertEqual(part.get_payload(decode=True), self.gif)

    def test_missing_model_listing_or_space_stops_before_upload(self):
        for path, response in [
            ('/v.json', (200, b'{"m":"Other"}')),
            ('/filelist?dir=/image', (404, b'')),
            ('/space.json', (200, b'{"free":"123"}')),
        ]:
            with self.subTest(path=path), patch.dict(self.responses, {path: response}):
                self.paths.clear()
                self.assertFalse(self.run_upload())
                self.assertEqual(self.paths[-1], path)

    def test_zero_bytes_and_changed_bytes_never_selected(self):
        for data in (b'', self.gif[:-1] + b'X'):
            self.paths.clear()
            self.responses['/image/purr.gif'] = 200, data
            self.assertFalse(self.run_upload())
            self.assertIn(f'{len(data)} bytes received', self.report)
            self.assertEqual(self.paths.count('/doUpload?dir=/image/'), 1)
            self.assertNotIn('/set?img=/image/purr.gif', self.paths)

    def test_no_overwrite_on_rerun(self):
        self.responses['/filelist?dir=/image'] = 200, b'%2Fimage%2Fpurr.gif'
        self.assertTrue(self.run_upload())
        self.responses['/image/purr.gif'] = 200, b'different'
        self.assertFalse(self.run_upload())
        self.assertNotIn('/doUpload?dir=/image/', self.paths)
        self.assertEqual(self.paths.count('/set?img=/image/purr.gif'), 1)

    def test_lost_upload_response_still_checks_file(self):
        self.responses['/doUpload?dir=/image/'] = 'RemoteDisconnected', b''
        self.assertTrue(self.run_upload())
        self.assertEqual(self.paths.count('/doUpload?dir=/image/'), 1)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        route = patch('tools.check_tv.route_address', return_value=None)
        self.route = route.start()
        self.addCleanup(route.stop)

    @patch('tools.check_tv.request')
    def test_dashboard_search_stays_local_and_skips_pc(self, send):
        self.route.return_value = '192.168.10.2'
        def answer(host, path, *, timeout):
            self.assertEqual(path, '/v.json')
            return 200, b'{"m":"SmallTV-Ultra"}' if host == '192.168.10.8' else b'{"m":"SmallTV-Pro"}'
        send.side_effect = answer
        progress = []
        self.assertEqual(find_tv(current_network=True, report=progress.append), '192.168.10.8')
        self.assertIn('192.168.10.x', progress[0])
        hosts = [call.args[0] for call in send.call_args_list]
        self.assertNotIn(self.route.return_value, hosts)
        self.assertTrue(all(host.startswith('192.168.10.') for host in hosts))

    @patch('tools.check_tv.request')
    def test_dashboard_checks_hotspot_first(self, send):
        self.route.return_value = '192.168.4.2'
        send.return_value = (200, b'{"m":"SmallTV-Ultra"}')
        self.assertEqual(find_tv(current_network=True, report=Mock()), '192.168.4.1')
        send.assert_called_once_with('192.168.4.1', '/v.json', timeout=5)

    @patch('tools.check_tv.request')
    def test_dashboard_needs_a_private_route(self, send):
        for local in (None, '127.0.0.1', '203.0.113.1'):
            self.route.return_value = local
            with self.assertRaises(TVError):
                find_tv(current_network=True)
        send.assert_not_called()

    @patch('tools.check_tv.request')
    def test_last_known_address_first(self, send):
        send.return_value = (200, b'{"m":"SmallTV-Ultra"}')
        with redirect_stdout(StringIO()):
            self.assertEqual(find_tv(), '192.168.20.122')
        send.assert_called_once_with('192.168.20.122', '/v.json', timeout=5)

    @patch('tools.check_tv.request')
    def test_skip_other_devices_and_stop_after_match(self, send):
        def answer(host, path, *, timeout):
            self.assertEqual(path, '/v.json')
            if host.endswith('.3'):
                return 200, b'{"m":"SmallTV-Ultra"}'
            if host.endswith('.122'):
                return 200, b'{"m":"SmallTV-Pro"}'
            return 200, b'<html>router</html>'
        send.side_effect = answer
        with redirect_stdout(StringIO()):
            self.assertEqual(find_tv(), '192.168.20.3')
        self.assertLessEqual(send.call_count, 13)

    @patch('tools.check_tv.request')
    def test_only_guest_network_hosts_once_when_missing(self, send):
        send.return_value = ('TimeoutError', b'')
        with redirect_stdout(StringIO()) as output:
            self.assertIsNone(find_tv())
        self.assertIn('253/253', output.getvalue())
        self.assertCountEqual([c.args[0] for c in send.call_args_list],
                              [f'192.168.20.{i}' for i in range(1, 255)])

    @patch('tools.check_tv.request')
    def test_routing_hint_and_previous_failure(self, send):
        self.route.return_value = '192.168.1.12'
        send.return_value = ('TimeoutError', b'')
        with redirect_stdout(StringIO()) as output:
            self.assertIsNone(find_tv())
        self.assertIn('192.168.1.12', output.getvalue())
        self.assertIn('different IP range', output.getvalue())
        self.assertIn('192.168.20.122: TimeoutError', output.getvalue())

    @patch('tools.check_tv.request')
    def test_pc_received_previous_tv_address(self, send):
        self.route.return_value = '192.168.20.122'
        send.return_value = ('TimeoutError', b'')
        with redirect_stdout(StringIO()) as output:
            self.assertIsNone(find_tv())
        self.assertIn('PC now has the old TV address', output.getvalue())
        self.assertNotIn(self.route.return_value, [c.args[0] for c in send.call_args_list])
