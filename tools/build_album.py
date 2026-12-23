"""Rebuild the five stock Ultra loops with Node and ImageMagick 6."""
from pathlib import Path
import subprocess
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'preview' / 'album'
OUT.mkdir(exist_ok=True)
for pose, delay in [('idle', 24), ('working', 13), ('waiting', 18), ('done', 13), ('offline', 24)]:
    ppm = subprocess.check_output(['node', ROOT / 'tools/album-demo.cjs', pose])
    gif = subprocess.check_output(['convert', '-delay', str(delay), '-dispose', 'None', 'ppm:-',
                                   '-loop', '0', '-interlace', 'none', '-strip', 'gif:-'], input=ppm)
    # IM6 adds a gamma extension per frame even with -strip. Match the tested kitty.gif.
    gif = gif.replace(b'!\xff\x0bImageMagick\x0egamma=0.454545\x00', b'')
    decoded = subprocess.check_output(['convert', 'gif:-', '-depth', '8', 'rgb:-'], input=gif)
    if decoded != ppm.replace(b'P6\n240 240\n255\n', b''):
        raise ValueError(f'Pixel mismatch in {pose}')
    (OUT / f'{pose}.gif').write_bytes(gif)

    if pose == 'idle':
        # The helper only needs the animated scene. It draws its own 64px footer.
        palette = {}
        frames = bytearray()
        for start in range(0, len(decoded), 240*240*3):
            for i in range(start, start + 240*176*3, 3):
                rgb = decoded[i:i+3]
                frames.append(palette.setdefault(rgb, len(palette)))
        if len(palette) > 56:
            raise ValueError('Reserve eight palette entries for the usage panel')
        template = b''.join(palette).ljust(56*3, b'\0') + frames
        (OUT / 'idle.zlib').write_bytes(zlib.compress(template, 9))
