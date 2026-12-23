"""One session-local SmallTV. Only explicit commands can upload or start following."""
from functools import partial
import re
import zlib
from threading import Event, Lock
from time import monotonic
from urllib.parse import quote, unquote, urlencode

from desktop import usage_gif
from tools.check_tv import (PREVIEW, TVError, album, confirm, ensure_image, ensure_images,
                            fields, find_tv, free_space, local_address, request)

LOOPS = {'idle': 'cgnap.gif', 'working': 'cgwork.gif', 'waiting': 'cgwave.gif',
         'done': 'cgdone.gif', 'offline': 'cgoff.gif'}
# The Ultra can return an HTML table. Never pass through HTML or arbitrary paths.
IMAGE = re.compile(r'(?<![\w.-])[a-zA-Z0-9_-]{1,40}\.(?:gif|jpe?g)(?![\w.-])', re.I | re.ASCII)


# Two files per pose, so an update never overwrites the GIF that is playing.
# Offline never shows readings. One file with dashes is enough.
SLOTS = {'idle': ('cguse1.gif', 'cguse2.gif'), 'working': ('cguwk1.gif', 'cguwk2.gif'),
         'waiting': ('cguwt1.gif', 'cguwt2.gif'), 'done': ('cgudn1.gif', 'cgudn2.gif'),
         'offline': ('cguof1.gif',)}
USAGE_SLOTS = tuple(name for names in SLOTS.values() for name in names)
# Dashboard choice: which poses show usage on the TV.
USAGE_MODES = {'all': tuple(SLOTS), 'idle': ('idle',), 'off': ()}
NO_USAGE = (None, None)
USAGE_INTERVAL = 120


def close_enough(shown, current):
    """An older snapshot can stay up while its update waits, unless usage fell or jumped."""
    return all(a == b or (a is not None and b is not None and 0 < b - a < 10)
               for a, b in zip(shown, current))


def same_bucket(previous, current):
    # A reset, missing window or move into a new 5% band invalidates the snapshot.
    return all(a == b or (a is not None and b is not None and a < b and a // 5 == b // 5)
               for a, b in zip(previous, current))


def number(value):
    text = str(value)
    return int(text) if re.fullmatch('[0-9]{1,3}', text) else None


def read_brightness(send, settings):
    level = number(settings.get('brt'))
    if level is None:
        level = number(fields(send('/brt.json')[1]).get('brt'))
    return level if level is not None and 0 <= level <= 100 else None


def scan_wifi(send):
    status, data = send('/wifi.json?q=1', timeout=12)
    rows = fields(data).get('aps')
    if status != 200 or not isinstance(rows, list):
        raise TVError('The TV could not scan for Wi-Fi. Try again or enter the network name.')
    strongest = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name, strength = row.get('ss'), number(row.get('r'))
        if not valid_name(name):
            continue
        signal = strength if strength is not None and strength <= 100 else -1
        strongest[name] = max(signal, strongest.get(name, -1))
    return [{'ssid': name, 'signal': signal if signal >= 0 else None}
            for name, signal in sorted(strongest.items(), key=lambda item: -item[1])]


def valid_name(name):
    return (isinstance(name, str) and bool(name.strip()) and name.isprintable()
            and len(name.encode('utf-8')) <= 32)


def wifi_save_path(value):
    if not isinstance(value, dict) or value.get('confirm') != 'JOIN':
        raise TVError('Confirm the network change first.')
    ssid, password = value.get('ssid'), value.get('password')
    if not valid_name(ssid):
        raise TVError('Enter a Wi-Fi name of up to 32 bytes.')
    if (not isinstance(password, str) or not password.isprintable()
            or len(password.encode('utf-8')) > 64
            or (not password and value.get('open') is not True)):
        raise TVError('Enter the Wi-Fi password or select an open network.')
    # The stock TV requires a GET. Keep this URL out of the browser and logs.
    return '/wifisave?' + urlencode({'s': ssid, 'p': password}, quote_via=quote)


class SmallTV:
    def __init__(self):
        self.lock = Lock()
        self.info = {}
        self.cancel_search = Event()
        self.previous = None
        self.usage = 'all'  # Kept when reconnecting during this helper run
        self.retry_at = 0
        self.reset_usage()

    def reset_usage(self):
        self.snapshots = {}  # pose: (filename, values), verified on this TV
        self.target = None  # Values that every active pose should show next
        self.next_target = 0
        self.usage_retry = {}  # pose: earliest time for another attempt

    def update(self, **changes):
        # HTTP readers can take a snapshot even during a slow upload.
        self.info = {**self.info, **changes}

    def read_settings(self, send, *, connecting=False):
        settings = fields(send('/app.json')[1])
        problem = None
        try:
            files = sorted(set(IMAGE.findall(album(send))), key=str.lower)
        except TVError:
            if not connecting:
                raise
            # Keep Wi-Fi and brightness available during first-time setup.
            files = []
            problem = 'Album unavailable. Check the TV network or refresh.'

        selected = unquote(str(settings.get('img', ''))).split('/')[-1]
        self.snapshots = {pose: item for pose, item in self.snapshots.items() if item[0] in files}
        data = dict(albumError=problem, files=[name for name in files if name.lower() not in USAGE_SLOTS],
                    selected=selected if selected in files else None,
                    brightness=read_brightness(send, settings), free=free_space(send),
                    delay=number(fields(send('/delay.json')[1]).get('delay')),
                    theme=number(settings.get('theme')),
                    autoplay=str(settings.get('autoplay')).lower() in ('true', '1'))
        if not set(LOOPS.values()).issubset(files):
            data.update(ready=False, follow=False, warning=None)
        if data['theme'] != 3 or data['autoplay']:
            data.update(follow=False, warning=None)
        return data

    def refresh(self, send):
        self.update(**self.read_settings(send))

    def set_value(self, send, setting):
        status, _ = send('/set?' + setting)
        if status != 200:
            raise TVError(f'TV did not confirm the command ({status}). Try Refresh.')

    def show(self, send, filename):
        self.set_value(send, 'img=/image/' + filename)
        self.update(last=filename, selected=None, warning=None)

    def prepare(self, send):
        images = {name: (PREVIEW / 'album' / f'{pose}.gif').read_bytes()
                  for pose, name in LOOPS.items()}
        self.update(ready=False, warning=None)
        try:
            ensure_images(send, images, lambda message: self.update(progress=message))
            self.refresh(send)
            if not set(LOOPS.values()).issubset(self.info['files']):
                raise TVError('The album list is incomplete. Try Follow Claude again.')
            if self.info['theme'] != 3 or self.info['autoplay']:
                raise TVError('The album settings changed. Refresh and check Photo Album.')
            self.update(ready=True)
        finally:
            self.update(progress=None)

    def restart(self, send, action, value):
        if action == 'join':
            path = wifi_save_path(value)
        elif action == 'reboot' and value == 'REBOOT':
            path = '/set?reboot=1'
        elif action == 'reset' and value == 'RESET':
            path = '/set?reset=1'
        else:
            raise TVError('Confirm the device action first.')
        # A reboot may close the socket before a reply. Never resend automatically.
        self.update(follow=False, warning=None, usageStatus=None)
        status, body = send(path, timeout=10)
        if isinstance(status, int) and not 200 <= status < 300:
            raise TVError('Request unconfirmed. Check the TV before trying again.')
        self.info = {}
        self.reset_usage()
        return {'acknowledged': status == 200 and body.strip().lower() not in (b'fail', b'failed', b'error')}

    def connect(self, host):
        send = partial(request, host)
        version = str(confirm(send).get('v', ''))
        # Publish the connection only when settings are ready, so a search
        # can still be cancelled while the TV responds.
        settings = self.read_settings(send, connecting=True)
        if self.info.get('searching') and self.cancel_search.is_set():
            return {'cancelled': True}
        self.previous = host
        self.reset_usage()
        self.info = dict(address=host, usage=self.usage, ready=False, follow=False,
                         version=version if re.fullmatch(r'[\w.-]{1,32}', version) else '') | settings
        return self.info

    def discover(self):
        if not self.lock.acquire(blocking=False):
            raise TVError('The TV helper is busy. Please wait.')
        try:
            if self.info.get('address'):
                raise TVError('Disconnect the current TV before searching.')
            self.cancel_search.clear()
            self.info = {'searching': True}
            found = find_tv(current_network=True, previous=self.previous,
                            report=lambda text: self.update(progress=text), cancelled=self.cancel_search)
            if self.cancel_search.is_set():
                return {'cancelled': True}
            if not found:
                raise TVError('No SmallTV Ultra found. Check that both devices share Wi-Fi, '
                              'enter the IP manually or open Network for GIFTV setup.')
            self.update(progress=f'Found {found}. Reading TV settings…')
            return self.connect(local_address(found))
        finally:
            if self.info.get('searching'):
                self.info = {}
            self.lock.release()

    def command(self, action, address, value):
        if action == 'find':
            return self.discover()
        if action == 'cancelFind':
            if self.info.get('searching'):
                self.cancel_search.set()
            return {}
        try:
            host = local_address(address)
        except ValueError:
            raise TVError('Enter the private IPv4 address shown on your TV.') from None
        with self.lock:
            if action == 'connect':
                return self.connect(host)
            if host != self.info.get('address'):
                raise TVError('Connect to this TV first.')
            if action == 'disconnect':
                self.info = {}
                return self.info
            if action == 'usage' and isinstance(value, str) and value in USAGE_MODES:
                self.usage = value
                self.usage_retry = {}
                self.update(usage=value, usageError=None, usageStatus=None)
                return self.info
            if action == 'stop':
                self.update(follow=False, warning=None, usageStatus=None)
                return self.info

            send = partial(request, host)
            confirm(send)
            if action == 'scan':
                return {'networks': scan_wifi(send)}
            if action in ('join', 'reboot', 'reset'):
                return self.restart(send, action, value)
            if action == 'delay' and type(value) is int and 0 <= value <= 999:
                self.set_value(send, f'delay={value}')
                self.update(delay=number(fields(send('/delay.json')[1]).get('delay')))
            elif action == 'refresh':
                self.refresh(send)
            elif action == 'brightness' and type(value) is int and 11 <= value <= 100:
                self.set_value(send, f'brt={value}')
                self.update(brightness=read_brightness(send, fields(send('/app.json')[1])))
            elif action == 'album':
                self.set_value(send, 'theme=3')
                self.refresh(send)
            elif action == 'show' and value in self.info.get('files', []):
                self.update(follow=False)
                self.show(send, value)
            elif action == 'follow':
                if self.info.get('theme') != 3 or self.info.get('autoplay'):
                    raise TVError('Choose Photo Album and turn off automatic picture rotation.')
                if not self.info.get('ready'):
                    self.prepare(send)
                self.retry_at = 0
                self.update(follow=True, last=None, selected=None, warning=None)
            else:
                raise TVError('Unsupported TV command or value.')
            return self.info

    def usage_image(self, send, pose, values):
        """Store one snapshot. Verify ownership again before every overwrite."""
        listing = album(send).lower()
        empty, owned = [], []
        for slot in SLOTS[pose]:
            if slot not in listing:
                empty.append(slot)
                continue
            status, data = send('/image/' + slot)
            found = usage_gif.identify(data, pose) if status == 200 else None
            if found == values:
                return slot
            if found is not None:
                owned.append(slot)
        available = empty + owned
        if not available:
            raise TVError('Usage GIFs could not be verified. Existing files were left alone.')
        active = self.info.get('last') or self.info.get('selected')
        previous = self.snapshots.get(pose, (None,))[0]
        slot = next((s for s in available if s not in (active, previous)), available[0])
        gif = usage_gif.render(values, pose)
        free = free_space(send)
        if free is not None and free < len(gif):
            raise TVError('Not enough space for a usage GIF.')
        if slot in listing and (slot == active or not active):
            self.show(send, LOOPS[pose])
        if slot == previous:
            del self.snapshots[pose]
        ensure_image(send, slot, gif, exists=False, report=lambda msg: self.update(progress=msg))
        self.update(free=free_space(send))
        return slot

    def upload_usage(self, send, pose, poses, now):
        """Bring at most one pose up to date, so an activity change waits for one file only."""
        for name in sorted(poses, key=lambda p: p != pose):  # Current pose first
            values = NO_USAGE if name == 'offline' else self.target
            if (values is None or self.snapshots.get(name, (None, None))[1] == values
                    or now < self.usage_retry.get(name, 0)):
                continue
            try:
                confirm(send)
                self.snapshots[name] = self.usage_image(send, name, values), values
                self.usage_retry.pop(name, None)
                if not self.usage_retry:
                    self.update(usageError=None)
            except (TVError, OSError, ValueError, zlib.error) as exc:
                self.usage_retry[name] = monotonic() + USAGE_INTERVAL
                self.update(usageError=str(exc) if isinstance(exc, TVError)
                            else 'Cannot render the usage GIF. Check the bundled scenes.')
            finally:
                self.update(progress=None)
            return

    def sync(self, pose, limits=None):
        """Called by the helper, independent of browser tabs and hook processes."""
        with self.lock:
            now = monotonic()
            if not self.info.get('follow') or now < self.retry_at:
                return
            send = partial(request, self.info['address'])
            poses = USAGE_MODES[self.info['usage']]
            readings = usage_gif.readings(limits)
            if poses and readings != NO_USAGE and now >= self.next_target and not (
                    self.target and same_bucket(self.target, readings)):
                self.target = readings
                self.next_target = now + USAGE_INTERVAL

            # Switch pose first. The plain loop covers a missing or outdated snapshot.
            wanted = NO_USAGE if pose == 'offline' else readings
            name, status = LOOPS[pose], None
            if pose in poses:
                slot, shown = self.snapshots.get(pose, (None, NO_USAGE))
                if slot and (pose == 'offline' or wanted != NO_USAGE) and close_enough(shown, wanted):
                    name = slot
                    if pose != 'offline':
                        labels = ['—' if n is None else f'{n}%' for n in shown]
                        status = f'Last snapshot · 5h {labels[0]} · 7d {labels[1]}'
                elif pose != 'offline':
                    status = ('Waiting for fresh usage.' if wanted == NO_USAGE
                              else 'Usage update queued. Showing the regular animation.')
            self.update(usageStatus=status)
            if self.info.get('last') != name or self.info.get('warning'):
                try:
                    confirm(send)
                    self.show(send, name)
                except TVError:
                    self.retry_at = monotonic() + 10
                    self.update(warning='TV unavailable. Retrying in 10 seconds.')
                    return
            if poses:
                self.upload_usage(send, pose, poses, now)
