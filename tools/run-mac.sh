#!/bin/sh
# Shared by the .command launchers. Finds Python 3.10+ and runs a project script with it.
# Plain POSIX sh, so it also works on Linux and WSL.
CDPATH= cd -- "$(dirname -- "$0")/.." || exit 1

# Finder can start Terminal without the Homebrew or python.org folders on PATH.
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin"
export PATH

for name in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
  python=$(command -v "$name") || continue
  # Without Apple's developer tools, /usr/bin/python3 only opens an install dialog.
  if [ "$python" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ]; then
    xcode-select -p >/dev/null 2>&1 || continue
  fi
  if "$python" -I -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    exec "$python" -I "$@"
  fi
done

echo 'Claudegotchi needs Python 3.10 or later. The version included with Apple tools may be older.' >&2
echo 'Install it from https://www.python.org/downloads/ or with: brew install python' >&2
echo 'Then open this launcher again.' >&2
exit 1
