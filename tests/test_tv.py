from contextlib import redirect_stdout
from io import StringIO
import unittest

from tools.check_tv import PREVIEW, check, local_address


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
