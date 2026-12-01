#!/bin/sh
# usage: serve.sh <cmd...>  — starts the static server for the duration of the command
(cd /home/claude/kyoto-ryokan && exec python3 -m http.server 8765 >/dev/null 2>&1) &
SP=$!; sleep 1; "$@"; kill $SP 2>/dev/null
