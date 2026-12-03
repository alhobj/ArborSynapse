#!/bin/sh
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    if ! command -v python3 >/dev/null 2>&1; then
        echo 'Installer Python 3.10 eller nyere før du starter ArborSynapse.' >&2
        exit 1
    fi
    python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import flask, openpyxl, docx, pypdf, waitress' >/dev/null 2>&1; then
    .venv/bin/python -m pip install -r requirements.txt
fi
if [ "${1:-}" = "--prepare" ]; then exit 0; fi
exec .venv/bin/python run.py --open-browser
