import shutil
import subprocess
import unittest
import zlib

from desktop.usage_gif import DELAYS, SCENES, footer, identify, render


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
        self.assertIsNone(identify((SCENES / 'idle.gif').read_bytes()))
        self.assertNotEqual(footer((None, 0)), footer((0, 0)))

    def test_every_pose_has_its_own_scene_and_timing(self):
        gifs = {pose: render((37, 64), pose) for pose in DELAYS}
        self.assertEqual(len(set(gifs.values())), 5)
        for pose, data in gifs.items():
            self.assertLess(len(data), 48 * 1024)
            # Same frame timing as the plain loop for this pose.
            plain = (SCENES / f'{pose}.gif').read_bytes()
            at = plain.index(b'\x21\xf9\x04')
            self.assertEqual(plain[at + 4], DELAYS[pose])
            self.assertEqual(data.count(b'\x21\xf9\x04\x04' + bytes([DELAYS[pose], 0])), 8)
            for other in DELAYS:
                self.assertEqual(identify(data, other), (37, 64) if other == pose else None)

    @unittest.skipUnless(shutil.which('giftopnm'), 'Netpbm decoder not installed')
    def test_independent_decoder_matches_all_pixels(self):
        for values, pose in [((37, 64), 'idle'), ((100, 0), 'working'), ((None, 89), 'waiting'),
                             ((5, 6), 'done'), ((None, None), 'offline')]:
            template = zlib.decompress((SCENES / f'{pose}.zlib').read_bytes())[168:]
            data = render(values, pose)
            rgb = subprocess.check_output(['giftopnm','-image=all'],input=data)
            header = b'P6\n240 240\n255\n'
            palette = [data[i:i+3] for i in range(13, 205, 3)]
            size = 240 * 176
            frames = [template[t:t+size] + footer(values) for t in range(0,len(template),size)]
            expected = b''.join(header + b''.join(palette[i] for i in frame) for frame in frames)
            self.assertTrue(rgb == expected)
