"""Render full, opaque GIF89a frames for the Ultra, using only the standard library."""
from functools import lru_cache
from pathlib import Path
import zlib

SCENES = Path(__file__).resolve().parents[1] / 'preview/album'
# Frame delays in hundredths of a second, matching tools/build_album.py. Order sets the marker.
DELAYS = {'idle': 24, 'working': 13, 'waiting': 18, 'done': 13, 'offline': 24}
SIZE = b'\xf0\x00\xf0\x00'
HEADER = b'GIF89a' + SIZE + b'\xf5\x00\x00'  # 64 colours, global table
FOOTER_COLORS = bytes.fromhex('201c40 514973 fff9ec 89f3d9 c2a3ff ffdc87 ff9fbc')
NAVY, TRACK, WHITE, MINT, LILAC, GOLD, PINK = range(56, 63)
# Same 5 x 7 glyphs as the canvas.
FONT = dict(zip('0123456789HD%-', map(bytes.fromhex, (
    '0e11131519110e', '040c040404040e', '0e11010204081f', '1e01010e01011e',
    '02060a121f0202', '1f10101e01011e', '0e10101e11110e', '1f010204080808',
    '0e11110e11110e', '0e11110f01010e', '1111111f111111', '1e11111111111e',
    '18190204081303', '0000001f000000'
))))


def readings(limits):
    return tuple(int(limits[key]['percent']) if limits and key in limits else None
                 for key in ('five_hour', 'seven_day'))


def footer(values):
    pixels = bytearray([NAVY]) * (240 * 64)

    def rect(x, y, width, height, color):
        row = bytes([color]) * width
        for offset in range(y * 240 + x, (y + height) * 240 + x, 240):
            pixels[offset:offset + width] = row

    def text(string, x, y, scale, color):
        for char in string:
            for j, bits in enumerate(FONT[char]):
                for i in range(5):
                    if bits & (16 >> i):
                        rect(x + i*scale, y + j*scale, scale, scale, color)
            x += 6 * scale

    rect(119, 12, 2, 40, TRACK)
    for i, value in enumerate(values):
        x = 10 + i * 120
        color = MINT if i == 0 else LILAC
        if value is not None and value >= 80:
            color = PINK if value == 100 else GOLD
        text('7D' if i else '5H', x, 17, 2, WHITE)
        label = '--' if value is None else f'{value}%'
        text(label, x + 103 - len(label)*18, 12, 3, color)
        rect(x, 41, 100, 9, TRACK)
        if value:
            rect(x, 41, value, 9, color)
    return pixels


def compress(pixels):
    """GIF LZW with 6-bit palette indices, little-endian codes and 255-byte blocks."""
    stream = bytearray()
    pending = bits = 0
    width = 7

    def emit(code):
        nonlocal pending, bits
        pending |= code << bits
        bits += width
        while bits >= 8:
            stream.append(pending & 255)
            pending >>= 8
            bits -= 8

    emit(64)  # Clear
    table = {}
    prefix = pixels[0]
    for index in pixels[1:]:
        key = (prefix << 6) | index
        match = table.get(key)
        if match is not None:
            prefix = match
            continue
        emit(prefix)
        code = 66 + len(table)
        if code == 4096:
            emit(64)
            table.clear()
            width = 7
        else:
            if code == 1 << width:
                width += 1
            table[key] = code
        prefix = index
    emit(prefix)
    if 66 + len(table) == 1 << width and width < 12:
        width += 1
    emit(65)  # End of information
    if bits:
        stream.append(pending)
    blocks = bytearray([6])
    for offset in range(0, len(stream), 255):
        block = stream[offset:offset+255]
        blocks.append(len(block))
        blocks.extend(block)
    blocks.append(0)
    return blocks


@lru_cache(maxsize=12)
def render(values, pose='idle'):
    if len(values) != 2 or any(v is not None and (type(v) is not int or not 0 <= v <= 100)
                               for v in values):
        raise ValueError('Invalid usage percentages')
    template = zlib.decompress((SCENES / f'{pose}.zlib').read_bytes())
    frame_size = 240 * 176
    if len(template) != 168 + 8 * frame_size:
        raise ValueError(f'Incomplete {pose} scene')
    # Unused palette entry 63 records which pose and numbers can reproduce this file.
    marker = bytes([marker_id(pose), *(255 if v is None else v for v in values)])
    gif = bytearray(HEADER + template[:168] + FOOTER_COLORS + marker)
    gif.extend(b'!\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00')
    panel = footer(values)
    for start in range(168, len(template), frame_size):
        gif.extend(b'!\xf9\x04\x04' + bytes([DELAYS[pose]]) + b'\x00\x00\x00,\x00\x00\x00\x00' + SIZE + b'\x00')
        gif.extend(compress(template[start:start+frame_size] + panel))
    gif.append(0x3b)
    return bytes(gif)


def marker_id(pose):
    return 0xc7 + list(DELAYS).index(pose)


def identify(data, pose='idle'):
    """Only allow reuse of a slot when the entire file can be reproduced."""
    marker = data[len(HEADER)+189:len(HEADER)+192]
    if len(marker) != 3 or marker[0] != marker_id(pose):
        return None
    values = tuple(None if v == 255 else v for v in marker[1:])
    if all(v is None or v <= 100 for v in values) and render(values, pose) == data:
        return values
    return None
