"""Install a self-contained, removable Claude Code plugin for this OS account."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock


class IntegrationError(Exception):
    pass


class Integration:
    def __init__(self, dest, hooks, module):
        self.dest = dest
        self.lock = Lock()
        manifest = {
            'name': self.dest.name, 'version': '1.0.0',
            'description': 'Send local activity and plan usage to Claudegotchi.',
        }
        self.files = {
            '.claude-plugin/plugin.json': json.dumps(manifest, indent=2).encode(),
            'hooks/hooks.json': json.dumps({'modules': ['./register.js'], 'hooks': hooks},
                                           indent=2).encode(),
            'hooks/register.js': module.encode(),
            'signal_pet.py': Path(__file__).with_name('signal_pet.py').read_bytes(),
        }

    def check(self):
        for folder in (self.dest.parent.parent, self.dest.parent, self.dest):
            if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
                raise IntegrationError('Claude plugin path is linked or unavailable. Left it untouched.')
        if not self.dest.exists():
            return False
        # Never replace or remove a customized plugin, even if its name matches.
        expected = set(self.files) | {'hooks', '.claude-plugin'}
        entries = list(self.dest.rglob('*'))
        if (any(p.is_symlink() for p in entries)
                or {p.relative_to(self.dest).as_posix() for p in entries} != expected
                or any(not (self.dest / p).is_file() or (self.dest / p).read_bytes() != data
                       for p, data in self.files.items())):
            raise IntegrationError('Existing claudegotchi-usage plugin differs. Left it untouched. '
                                   'Check the original helper location and setup.')
        return True

    def command(self, action):
        with self.lock:
            try:
                enabled = self.check()
                if action == 'status' or (action == 'enable' and enabled) or (action == 'disable' and not enabled):
                    return {'enabled': enabled}
                if action not in ('enable', 'disable'):
                    raise IntegrationError('Unknown Claude integration action.')
                self.dest.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=self.dest.parent) as tmp:
                    staged = Path(tmp) / 'plugin'
                    if action == 'enable':
                        for name, data in self.files.items():
                            path = staged / name
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_bytes(data)
                        staged.rename(self.dest)
                    else:
                        self.dest.rename(staged)
                return {'enabled': action == 'enable'}
            except OSError as exc:
                raise IntegrationError('Cannot access the Claude plugin folder. Check file permissions.') from exc
