"""One session-local SmallTV. Only explicit commands can upload or start following."""
from functools import partial
import re
from threading import Lock
from time import monotonic
from urllib.parse import unquote

from tools.check_tv import (PREVIEW, TVError, album, confirm, ensure_images, fields,
                            free_space, local_address, request)

LOOPS = {'idle': 'cgnap.gif', 'working': 'cgwork.gif', 'waiting': 'cgwave.gif',
         'done': 'cgdone.gif', 'offline': 'cgoff.gif'}
# The Ultra can return an HTML table. Never pass through HTML or arbitrary paths.
IMAGE = re.compile(r'(?<![\w.-])[a-zA-Z0-9_-]{1,40}\.(?:gif|jpe?g)(?![\w.-])', re.I | re.ASCII)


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

    def update(self, **changes):
        # HTTP readers can take a snapshot even during a slow upload.
        self.info = {**self.info, **changes}

    def refresh(self, send):
        settings = fields(send('/app.json')[1])
        files = sorted(set(IMAGE.findall(album(send))), key=str.lower)
        selected = unquote(str(settings.get('img', ''))).split('/')[-1]
        self.update(files=files, selected=selected if selected in files else None,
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
                self.info = dict(address=host, ready=False, follow=False, loops=LOOPS,
                                 version=version if re.fullmatch(r'[\w.-]{1,32}', version) else '')
                self.refresh(send)
                return self.info
            if host != self.info.get('address'):
                raise TVError('Connect to this TV first.')
            if action == 'disconnect':
                self.info = {}
                return self.info
            if action == 'stop':
                self.update(follow=False, warning=None)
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

    def sync(self, pose):
        """Called by the helper, independent of browser tabs and hook processes."""
        name = LOOPS[pose]
        with self.lock:
            if not self.info.get('follow') or monotonic() < self.retry_at:
                return
            if self.info.get('last') == name and not self.info.get('warning'):
                return
            send = partial(request, self.info['address'])
            try:
                confirm(send)
                self.show(send, name)
            except TVError:
                self.retry_at = monotonic() + 10
                self.update(warning='TV unavailable. Retrying in 10 seconds.')
