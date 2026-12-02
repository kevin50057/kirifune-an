#!/bin/sh
# Run a command against the project preview and stop our server when it exits.
set -eu
tools_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
port=${PORT:-8765}
ready=$(mktemp)
python3 "$tools_dir/serve.py" "$port" > "$ready" &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; rm -f "$ready"' 0
trap 'exit 1' HUP INT TERM
while [ ! -s "$ready" ]; do
  kill -0 "$server_pid" 2>/dev/null || exit 1
  sleep 0.1
done
"$@"
