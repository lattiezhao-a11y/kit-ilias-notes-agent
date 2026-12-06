#!/bin/sh
# Kept for compatibility; the installer is install.py (Linux, macOS and Windows).
exec python3 "$(dirname "$0")/install.py" "$@"
