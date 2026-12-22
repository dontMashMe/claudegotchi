"""Read-only SmallTV-Ultra album check. Run from a PC that can open the TV UI."""
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

PREVIEW = Path(__file__).resolve().parents[1] / 'preview'
FILES = ('cat.gif', 'kitty.gif', 'still.jpg')


def local_address(value):
    value = value.strip()
    url = urlsplit(value if '://' in value else 'http://' + value)
    if url.scheme != 'http' or url.username is not None or url.port not in (None, 80):
        raise ValueError
    address = IPv4Address(url.hostname or '')
    if not any(address in IPv4Network(net) for net in ('192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12')):
        raise ValueError
    return str(address)


def get(address, path):
    conn = HTTPConnection(address, timeout=5)
    try:
        conn.request('GET', path, headers={'Connection': 'close'})
        response = conn.getresponse()
        return response.read(128 * 1024) if response.status == 200 else b''
    except (HTTPException, OSError):
        return b''
    finally:
        conn.close()


def fields(data):
    try:
        obj = json.loads(data)
        return obj if isinstance(obj, dict) else {}
    except (ValueError, RecursionError):
        return {}


def check(read):
    version = fields(read('/v.json'))
    if version.get('m') != 'SmallTV-Ultra':
        print('Could not confirm SmallTV-Ultra. Check the IP under /v.json on this PC.')
        return
    print('SmallTV-Ultra confirmed.')
    settings = fields(read('/app.json'))
    if 'theme' in settings:
        theme = str(settings['theme'])
        if theme.isdigit() and len(theme) <= 3:
            print(f'Theme number {theme}. Check that Settings shows Photo Album.')
    if str(settings.get('autoplay')).lower() in ('true', '1'):
        print('Image auto display appears enabled. Turn it off for manual selection.')
    selected = unquote(str(settings.get('img', ''))).split('/')[-1]
    if selected in FILES:
        print(f'Selected image is {selected}.')
    elif selected:
        print('The selected image is different from the three test files.')
    else:
        print('No selected filename reported. Check Pictures and press SET beside the file.')

    listing = unquote(read('/filelist?dir=/image').decode('utf-8', 'replace'))
    for name in FILES:
        if name != 'cat.gif' and name not in listing and name != selected:
            continue
        data = read('/image/' + name)
        expected = (PREVIEW / name).read_bytes()
        if data == expected:
            print(f'{name} matches the original exactly ({len(data)} bytes).')
        elif data.startswith((b'GIF8', b'\xff\xd8')):
            print(f'{name} differs from the original ({len(data)} vs {len(expected)} bytes).')
        elif name in listing:
            print(f'{name} appears in the album. Firmware did not return the image for comparison.')
        else:
            print(f'Could not verify {name}. Check Pictures > RELOAD for the exact saved filename.')


if __name__ == '__main__':
    try:
        host = local_address(sys.argv[1] if len(sys.argv) > 1 else input('TV IP or local settings URL: '))
    except ValueError:
        sys.exit('Enter the private IPv4 address shown on your TV.')
    check(lambda path: get(host, path))
