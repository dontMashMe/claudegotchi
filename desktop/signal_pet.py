"""One-way Claude hook. No output, permission decisions, or hook payload storage."""
import os
import sys
import tempfile
from pathlib import Path


def emit(target, event):
    # Claude sends JSON even when we need only the configured event name.
    # Drain it without parsing, copying it to disk, or writing to stdout.
    while sys.stdin.buffer.read(65536):
        pass
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(event.encode("ascii"))
    try:
        os.replace(tmp.name, target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        emit(Path(sys.argv[1]), sys.argv[2])
    except OSError:
        # A stopped or unavailable pet should never interfere with a session.
        pass
