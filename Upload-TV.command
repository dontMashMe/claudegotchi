#!/bin/sh
# Double-click in Finder to upload and show purr.gif on the SmallTV.
exec /bin/sh "$(dirname -- "$0")/tools/run-mac.sh" tools/check_tv.py --upload "$@"
