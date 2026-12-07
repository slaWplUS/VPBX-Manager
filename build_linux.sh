#!/usr/bin/env bash
# Buduje VPBX Manager jako POJEDYNCZY plik: dist/VPBX-Manager
# (można go skopiować w dowolne miejsce, nie potrzebuje folderu _internal).
set -euo pipefail
cd "$(dirname "$0")"

PY=.venv/bin/python
[ -x "$PY" ] || { echo "Brak .venv. Utwórz: python3 -m venv .venv"; exit 1; }
"$PY" -m pip install -q -r requirements.txt pyinstaller

# stary wynik (folder) blokowałby plik o tej samej nazwie
rm -rf dist/VPBX-Manager build VPBX-Manager.spec

"$PY" -m PyInstaller --noconfirm --clean --onefile --name VPBX-Manager \
  --collect-all customtkinter \
  --collect-all tkcalendar \
  --hidden-import babel.numbers \
  --collect-all keyring \
  --hidden-import keyring.backends.SecretService \
  --collect-all truststore \
  --collect-all tzdata \
  --collect-all wilga \
  --collect-all onnxruntime \
  --hidden-import lameenc \
  --hidden-import numpy \
  --add-data "assets/fonts:assets/fonts" \
  main.py

echo
echo "Gotowe: $(pwd)/dist/VPBX-Manager"
echo "Skopiuj ten jeden plik, gdzie chcesz. Ustawienia: ~/.config/VPBX-Manager/"
