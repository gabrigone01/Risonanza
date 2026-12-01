#!/bin/bash
# Risonanza dai sorgenti: apre la finestra dell'app (che avvia QLC+ 4 nascosto e il controller nel browser).
# Doppio clic nel Finder, oppure:  ./Risonanza/avvia.command [--cli e opzioni di riga di comando]
# Usa il Python di build/venv (numpy + sounddevice); se manca lo crea.
cd "$(dirname "$0")"
PY=build/venv/bin/python
if [ ! -x "$PY" ]; then
  python3 -m venv build/venv && "$PY" -m pip install -q --upgrade pip && "$PY" -m pip install -q numpy sounddevice
fi
exec "$PY" -m risonanza "$@"
