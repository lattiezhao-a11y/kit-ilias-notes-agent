#!/bin/sh
# Kept for existing systemd units; the logic lives in run_agent.py.
exec python3 "$(dirname "$0")/run_agent.py" "$@"
