#!/bin/sh
set -eu
repo=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "${PAYPAD_PYTHON:-$repo/.venv/bin/python}" "$repo/scripts/distribute.py" install
