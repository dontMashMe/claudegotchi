from contextlib import redirect_stdout
from email.parser import BytesParser
from email.policy import default
from functools import partial
from io import BytesIO, StringIO
from unittest.mock import Mock, patch
import unittest

from tools.check_tv import PREVIEW, check, local_address, request, upload_gif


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
