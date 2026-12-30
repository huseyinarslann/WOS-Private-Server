#!/usr/bin/env sh
cd "$(dirname "$0")"
exec python3 tools/mock_server.py --host 0.0.0.0 --port 30101 "$@"
