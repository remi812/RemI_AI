#!/bin/sh
set -eu
exec "${PYTHON:-python3}" -X utf8 "$(dirname "$0")/setup_demo.py" "$@"
