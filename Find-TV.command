#!/bin/sh
# Double-click in Finder to look for the SmallTV on the guest Wi-Fi.
exec /bin/sh "$(dirname -- "$0")/tools/run-mac.sh" tools/check_tv.py --find "$@"
