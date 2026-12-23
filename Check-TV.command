#!/bin/sh
# Double-click in Finder to check the SmallTV album. Read-only.
exec /bin/sh "$(dirname -- "$0")/tools/run-mac.sh" tools/check_tv.py "$@"
