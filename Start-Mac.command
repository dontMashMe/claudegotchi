#!/bin/sh
# Double-click in Finder to start the Claudegotchi helper. Press Ctrl+C to stop it.
exec /bin/sh "$(dirname -- "$0")/tools/run-mac.sh" desktop/companion.py "$@"
