from pathlib import Path
import shutil
import subprocess
import unittest
import zlib

from desktop.usage_gif import SCENE, footer, identify, render


class GifTests(unittest.TestCase):
    def test_usage_gif_is_reproducible_and_corruption_fails_closed(self):
        for values in [(0, None), (None, 100), (37, 64)]:
            data = render(values)
            self.assertEqual(data[:10], b'GIF89a\xf0\x00\xf0\x00')
            self.assertIn(b'NETSCAPE2.0', data)
            self.assertEqual(data.count(b'\x21\xf9\x04\x04\x18\x00'), 8)
            self.assertEqual(identify(data), values)
            self.assertIsNone(identify(data[:-1]))
            self.assertLess(len(data), 128 * 1024)
        self.assertIsNone(identify(Path(SCENE).with_name('idle.gif').read_bytes()))
        self.assertNotEqual(footer((None, 0)), footer((0, 0)))

    @unittest.skipUnless(shutil.which('giftopnm'), 'Netpbm decoder not installed')
    def test_independent_decoder_matches_all_pixels(self):
        template = zlib.decompress(SCENE.read_bytes())[168:]
        for values in [(37, 64), (100, 0), (None, 89)]:
            data = render(values)
            rgb = subprocess.check_output(['giftopnm','-image=all'],input=data)
            header = b'P6\n240 240\n255\n'
            palette = [data[i:i+3] for i in range(13, 205, 3)]
            size = 240 * 176
            frames = [template[t:t+size] + footer(values) for t in range(0,len(template),size)]
            expected = b''.join(header + b''.join(palette[i] for i in frame) for frame in frames)
            self.assertTrue(rgb == expected)
