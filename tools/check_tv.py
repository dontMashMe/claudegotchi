"""Check the SmallTV-Ultra album. Read-only unless --upload is supplied."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
from secrets import token_hex
import socket
import sys
from time import sleep
from urllib.parse import unquote, urlsplit

PREVIEW = Path(__file__).resolve().parents[1] / 'preview'
TARGET = 'purr.gif'
FILES = {name: name for name in ('cat.gif', 'kitty.gif', 'still.jpg')}
FILES[TARGET] = 'kitty.gif'


def local_address(value):
    value = value.strip()
    url = urlsplit(value if '://' in value else 'http://' + value)
    if url.scheme != 'http' or url.username is not None or url.port not in (None, 80):
        raise ValueError
    address = IPv4Address(url.hostname or '')
    if not any(address in IPv4Network(net) for net in ('192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12')):
        raise ValueError
    return str(address)


def request(address, path, body=None, content_type=None, *, timeout=5):
    headers = {'Connection': 'close'}
    if body is not None:
        headers['Content-Type'] = content_type
    conn = HTTPConnection(address, timeout=20 if body is not None else timeout)
    try:
        conn.request('POST' if body is not None else 'GET', path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(128 * 1024) if response.status == 200 else b''
    except (HTTPException, OSError) as exc:
        return type(exc).__name__, b''
    finally:
        conn.close()


def fields(data):
    try:
        obj = json.loads(data)
        return obj if isinstance(obj, dict) else {}
    except (ValueError, RecursionError):
        return {}


def route_address(target):
    """Ask the OS which local IPv4 address it would use. No datagram is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((target, 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def find_tv(*, current_network=False, previous=None, report=print, cancelled=None):
    """Match the stock Ultra on one local /24. The standalone command targets guest Wi-Fi."""
    def probe(address, timeout=1.5):
        status, data = request(address, '/v.json', timeout=timeout)
        if status == 200 and fields(data).get('m') == 'SmallTV-Ultra':
            return 'SmallTV-Ultra'
        if isinstance(status, int):
            return f'HTTP {status}, could not confirm SmallTV-Ultra'
        return status

    previous = previous or '192.168.20.122'
    local = route_address(previous)
    network = IPv4Network('192.168.20.0/24')
    if current_network:
        try:
            local = local_address(local or '')
        except ValueError:
            raise TVError('No private IPv4 network detected. Check Wi-Fi or enter the TV address.') from None
        network = IPv4Network(f'{local}/24', strict=False)
        if network.network_address == IPv4Address('192.168.4.0'):
            previous = '192.168.4.1'
    elif local:
        report(f'PC address used to reach the TV network: {local}')
        if IPv4Address(local) not in network:
            report('PC is using a different IP range. Check guest Wi-Fi, Ethernet and VPN routing.')
    else:
        report('Could not determine the PC route. Check the Wi-Fi connection.')

    hosts = [str(ip) for ip in network.hosts() if str(ip) != local]
    if local == previous:
        report(f'This PC now has the old TV address ({previous}).')
    elif previous in hosts:
        hosts.remove(previous)
        report(f'Checking {previous}...')
        result = probe(previous, timeout=5)
        if result == 'SmallTV-Ultra':
            return previous
        report(f'{previous}: {result}')

    prefix = str(network.network_address).rsplit('.', 1)[0]
    batch = 12
    with ThreadPoolExecutor(max_workers=batch) as pool:
        for i in range(0, len(hosts), batch):
            if cancelled and cancelled.is_set():
                return None
            report(f'Looking for SmallTV-Ultra on {prefix}.x ({i}/{len(hosts)} checked)...')
            checks = {pool.submit(probe, host): host for host in hosts[i:i+batch]}
            for future in as_completed(checks):
                if future.result() == 'SmallTV-Ultra':
                    return checks[future]
    report(f'Finished checking {prefix}.x ({len(hosts)}/{len(hosts)} remaining addresses checked).')
    return None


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
        print('The selected image is different from the test files.')
    else:
        print('No selected filename reported. Check Pictures and press SET beside the file.')

    listing = unquote(read('/filelist?dir=/image').decode('utf-8', 'replace'))
    for name, source in FILES.items():
        if name != 'cat.gif' and name not in listing and name != selected:
            continue
        data = read('/image/' + name)
        expected = (PREVIEW / source).read_bytes()
        if data == expected:
            print(f'{name} matches the original exactly ({len(data)} bytes).')
        elif data.startswith((b'GIF8', b'\xff\xd8')):
            print(f'{name} differs from the original ({len(data)} vs {len(expected)} bytes).')
        elif name in listing:
            print(f'{name} appears in the album. Firmware did not return the image for comparison.')
        else:
            print(f'Could not verify {name}. Check Pictures > RELOAD for the exact saved filename.')


class TVError(Exception):
    pass


def confirm(send):
    version = fields(send('/v.json')[1])
    if version.get('m') != 'SmallTV-Ultra':
        raise TVError('Could not confirm SmallTV-Ultra. Check the IP and Wi-Fi.')
    return version


def album(send):
    status, listing = send('/filelist?dir=/image')
    if status != 200 or not listing.strip() or len(listing) >= 128 * 1024:
        raise TVError(f'Could not check the album ({status}). Try Refresh.')
    return unquote(listing.decode('utf-8', 'replace'))


def free_space(send):
    free = str(fields(send('/space.json')[1]).get('free', ''))
    return int(free) if free.isdecimal() and len(free) <= 12 else None


def ensure_images(send, images, report):
    """Use only bundled names and bytes. Never replace a listed file."""
    listing = album(send).lower()
    needed = sum(len(data) for name, data in images.items() if name not in listing)
    if needed:
        free = free_space(send)
        if free is None:
            report('TV did not report free space.')
        else:
            report(f'TV reports {free} bytes free.')
            if free < needed:
                raise TVError(f'Not enough free space. Need {needed} bytes.')

    for name, original in images.items():
        ensure_image(send, name, original, name in listing, report)


def ensure_image(send, name, original, exists, report):
    path = '/image/' + name
    if exists:
        report(f'{name} already exists. Checking it without overwriting it.')
    else:
        boundary = '----Claudegotchi' + token_hex(12)
        body = (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            'Content-Type: image/gif\r\n\r\n'
        ).encode('ascii') + original + f'\r\n--{boundary}--\r\n'.encode('ascii')
        report(f'Uploading {name} ({len(original)} bytes)...')
        status, _ = send('/doUpload?dir=/image/', body, 'multipart/form-data; boundary=' + boundary)
        report(f'Upload response: {status}. Checking the saved file.')

    # Some versions may close the connection before acknowledging a write.
    # Retry only the download, never the upload.
    for delay in (0, 0.5, 1.5):
        if delay:
            sleep(delay)
        status, data = send(path)
        if status == 200 and data == original:
            break
    else:
        raise TVError(f'Cannot verify {name} ({status}, {len(data)} bytes received, '
                      f'{len(original)} expected). Check Pictures > RELOAD.')

    report(f'Verified {name} ({len(data)} bytes), exact match.')


def upload_gif(send):
    try:
        confirm(send)
        ensure_images(send, {TARGET: (PREVIEW / FILES[TARGET]).read_bytes()}, print)
    except TVError as exc:
        print(exc)
        return False
    path = '/image/' + TARGET
    status, _ = send('/set?img=' + path)
    if status != 200:
        print(f'Selection response: {status}. Try Pictures > SET beside {TARGET}.')
        return False
    print(f'Asked the TV to display {TARGET}. Check for animation in Photo Album (theme 3).')
    return True


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('address', nargs='?', help='TV IP or local settings URL')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--find', action='store_true', help='find the Ultra on 192.168.20.x')
    modes.add_argument('--upload', action='store_true', help='upload, verify and select purr.gif')
    args = parser.parse_args()
    if args.find:
        if args.address:
            parser.error('--find searches 192.168.20.x and takes no address')
        try:
            found = find_tv()
        except KeyboardInterrupt:
            sys.exit('Search cancelled.')
        if not found:
            sys.exit('No Ultra identified. Photo Album can keep playing offline.\n'
                     'Power-cycle the TV and look for GIFTV Wi-Fi in the first minute.\n'
                     'If it appears, join GIFTV and open http://192.168.4.1/network.html\n'
                     'Otherwise check the router guest client list for the current TV IP.')
        print(f'\nSmallTV-Ultra found at {found}\nOpen http://{found}/settings.html')
        sys.exit(0)
    if args.upload:
        print('This will add kitty.gif as purr.gif and select it after verification.')
    try:
        host = local_address(args.address or input('TV IP or local settings URL: '))
    except ValueError:
        sys.exit('Enter the private IPv4 address shown on your TV.')
    if args.upload:
        sys.exit(0 if upload_gif(partial(request, host)) else 1)
    check(lambda path: request(host, path)[1])
