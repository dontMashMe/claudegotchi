"""One session-local SmallTV. Only explicit commands can upload or start following."""
from functools import partial
import re
import zlib
from threading import Lock
from time import monotonic
from urllib.parse import unquote

from desktop import usage_gif
from tools.check_tv import (PREVIEW, TVError, album, confirm, ensure_image, ensure_images,
                            fields, free_space, local_address, request)

LOOPS = {'idle': 'cgnap.gif', 'working': 'cgwork.gif', 'waiting': 'cgwave.gif',
         'done': 'cgdone.gif', 'offline': 'cgoff.gif'}
# The Ultra can return an HTML table. Never pass through HTML or arbitrary paths.
IMAGE = re.compile(r'(?<![\w.-])[a-zA-Z0-9_-]{1,40}\.(?:gif|jpe?g)(?![\w.-])', re.I | re.ASCII)


USAGE_SLOTS = ('cguse1.gif', 'cguse2.gif')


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


class SmallTV:
    def __init__(self):
        self.lock = Lock()
        self.info = {}
        self.retry_at = 0
        self.last_slot = None
        self.last_values = (None, None)
        self.next_upload = 0

    def update(self, **changes):
        # HTTP readers can take a snapshot even during a slow upload.
        self.info = {**self.info, **changes}

    def refresh(self, send):
        settings = fields(send('/app.json')[1])
        files = sorted(set(IMAGE.findall(album(send))), key=str.lower)
        selected = unquote(str(settings.get('img', ''))).split('/')[-1]
        if self.last_slot not in files:
            self.last_slot = None
        self.update(files=[name for name in files if name.lower() not in USAGE_SLOTS],
                    selected=selected if selected in files else None,
                    brightness=read_brightness(send, settings), free=free_space(send),
                    theme=number(settings.get('theme')),
                    autoplay=str(settings.get('autoplay')).lower() in ('true', '1'))
        if not set(LOOPS.values()).issubset(files):
            self.update(ready=False, follow=False, warning=None)
        if self.info['theme'] != 3 or self.info['autoplay']:
            self.update(follow=False, warning=None)

    def set_value(self, send, setting):
        status, _ = send('/set?' + setting)
        if status != 200:
            raise TVError(f'TV did not confirm the command ({status}). Try Refresh.')

    def show(self, send, filename):
        self.set_value(send, 'img=/image/' + filename)
        self.update(last=filename, selected=None, warning=None)

    def command(self, action, address, value):
        try:
            host = local_address(address)
        except ValueError:
            raise TVError('Enter the private IPv4 address shown on your TV.') from None
        with self.lock:
            if action == 'connect':
                send = partial(request, host)
                version = str(confirm(send).get('v', ''))
                self.last_slot = None
                self.info = dict(address=host, usage=False, ready=False, follow=False, loops=LOOPS,
                                 version=version if re.fullmatch(r'[\w.-]{1,32}', version) else '')
                self.refresh(send)
                return self.info
            if host != self.info.get('address'):
                raise TVError('Connect to this TV first.')
            if action == 'disconnect':
                self.info = {}
                return self.info
            if action == 'usage' and type(value) is bool:
                self.update(usage=value, usageError=None, usageStatus=None)
                return self.info
            if action == 'stop':
                self.update(follow=False, warning=None, usageStatus=None)
                return self.info

            send = partial(request, host)
            confirm(send)
            if action == 'refresh':
                self.refresh(send)
            elif action == 'brightness' and type(value) is int and 11 <= value <= 100:
                self.set_value(send, f'brt={value}')
                self.update(brightness=read_brightness(send, fields(send('/app.json')[1])))
            elif action == 'album':
                self.set_value(send, 'theme=3')
                self.refresh(send)
            elif action == 'prepare':
                images = {name: (PREVIEW / 'album' / f'{pose}.gif').read_bytes()
                          for pose, name in LOOPS.items()}
                self.update(follow=False, ready=False, warning=None)
                try:
                    ensure_images(send, images, lambda message: self.update(progress=message))
                finally:
                    self.update(progress=None)
                self.refresh(send)
                if not set(LOOPS.values()).issubset(self.info['files']):
                    raise TVError('GIFs verified, but the album list is incomplete. Try Prepare again.')
                self.update(ready=True)
            elif action == 'show' and value in self.info.get('files', []):
                self.update(follow=False)
                self.show(send, value)
            elif action == 'follow':
                if not self.info.get('ready'):
                    raise TVError('Prepare the five animations first.')
                if self.info.get('theme') != 3 or self.info.get('autoplay'):
                    raise TVError('Choose Photo Album and turn off automatic picture rotation.')
                self.retry_at = 0
                self.update(follow=True, last=None, selected=None, warning=None)
            else:
                raise TVError('Unsupported TV command or value.')
            return self.info

    def usage_image(self, send, values):
        """Keep two alternating files. Verify ownership again before every overwrite."""
        listing = album(send).lower()
        empty, owned = [], []
        for slot in USAGE_SLOTS:
            if slot not in listing:
                empty.append(slot)
                continue
            status, data = send('/image/' + slot)
            found = usage_gif.identify(data) if status == 200 else None
            if found == values:
                return slot
            if found is not None:
                owned.append(slot)
        available = empty + owned
        if not available:
            raise TVError('Usage GIFs could not be verified. Existing files were left alone.')
        active = self.info.get('last') or self.info.get('selected')
        slot = next((s for s in available if s != active and s != self.last_slot), available[0])
        gif = usage_gif.render(values)
        free = free_space(send)
        if free is not None and free < len(gif):
            raise TVError('Not enough space for a usage GIF.')
        if slot in listing and (slot == active or not active):
            self.show(send, LOOPS['idle'])
        if slot == self.last_slot:
            self.last_slot = None
        ensure_image(send, slot, gif, exists=False, report=lambda msg: self.update(progress=msg))
        self.update(free=free_space(send))
        return slot

    def sync(self, pose, limits=None, current=None):
        """Called by the helper, independent of browser tabs and hook processes."""
        name = LOOPS[pose]
        with self.lock:
            now = monotonic()
            if not self.info.get('follow') or now < self.retry_at:
                return
            send = partial(request, self.info['address'])
            values = usage_gif.readings(limits)
            dynamic = pose == 'idle' and self.info.get('usage') and values != (None, None)
            if dynamic:
                if self.last_slot and same_bucket(self.last_values, values):
                    name = self.last_slot
                elif now >= self.next_upload:
                    self.next_upload = now + 120
                    try:
                        confirm(send)
                        name = self.usage_image(send, values)
                        self.last_slot, self.last_values = name, values
                        self.update(usageError=None)
                    except (TVError, OSError, ValueError, zlib.error) as exc:
                        self.update(usageError=str(exc) if isinstance(exc, TVError)
                                    else 'Cannot render the usage GIF. Check the idle scene.')
                    finally:
                        self.update(progress=None)
                    # A new prompt or expiration during an upload takes priority.
                    if current and current() != (pose, values):
                        return
                else:
                    self.update(usageStatus='Usage update queued. Showing the regular nap.')
            if name in USAGE_SLOTS:
                labels = ['—' if n is None else f'{n}%' for n in self.last_values]
                self.update(usageStatus=f'Last snapshot · 5h {labels[0]} · 7d {labels[1]}')
            elif not dynamic:
                waiting = pose == 'idle' and self.info.get('usage')
                self.update(usageStatus='Waiting for fresh usage.' if waiting else None)
            if self.info.get('last') == name and not self.info.get('warning'):
                return
            try:
                confirm(send)
                self.show(send, name)
            except TVError:
                self.retry_at = monotonic() + 10
                self.update(warning='TV unavailable. Retrying in 10 seconds.')
