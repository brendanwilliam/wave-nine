#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then echo "Wave Nine needs Python 3.9 or newer: https://www.python.org/downloads/"; exit 1; fi
exec python3 -m wavenine "$@"
