#!/bin/bash
# Crawl4AI 0.9.6 (Apache-2.0) aislado en ~/jarvis/herramientas/crawl4ai: no toca el venv de Athena.
set -e
D=~/jarvis/herramientas/crawl4ai
mkdir -p $D
cd $D
if [ ! -x venv/bin/python ]; then
  python3.12 -m venv venv 2>/dev/null || { echo "SIN_VENV"; python3.12 -m pip --version; exit 1; }
fi
venv/bin/pip install -q -U pip
venv/bin/pip install -q "crawl4ai==0.9.6" 2>&1 | tail -3
venv/bin/pip freeze > versiones.txt
venv/bin/python -m playwright install chromium 2>&1 | tail -2
cp /tmp/c4/lector_web.py $D/
echo "== prueba"
timeout 120 venv/bin/python $D/lector_web.py "https://www.obramat.es/aerotermia/" 3000 | head -c 600; echo
echo "== fin $(du -sh $D | cut -f1) + $(du -sh ~/.cache/ms-playwright 2>/dev/null | cut -f1) de navegador"
