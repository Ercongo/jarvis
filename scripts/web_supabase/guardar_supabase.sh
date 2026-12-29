#!/bin/bash
# Guarda las claves de Supabase de la web de Asuka sin mostrarlas y comprueba que funcionan.
set -u
D="$HOME/.config/athena-web"; mkdir -p "$D"; chmod 700 "$D"
echo "1) Project URL (Supabase → Project Settings → API; empieza por https://…supabase.co):"
read -r URL; URL="$(printf '%s' "$URL" | tr -d '[:space:]')"; URL="${URL%/}"
echo "2) Clave PÚBLICA (anon / publishable, la que puede ir en una web). No se verá:"
read -rs PUB; echo; PUB="$(printf '%s' "$PUB" | tr -d '[:space:]')"
echo "3) Clave SECRETA (service_role / secret). No se verá:"
read -rs SEC; echo; SEC="$(printf '%s' "$SEC" | tr -d '[:space:]')"
python3 - "$URL" "$PUB" "$SEC" "$D/supabase.json" <<'P'
import json, sys, urllib.request, os
url, pub, sec, dest = sys.argv[1:5]
def pedir(clave, ruta):
    h = {"apikey": clave}
    if clave.startswith("eyJ"):
        h["Authorization"] = "Bearer " + clave
    req = urllib.request.Request(f"{url}/rest/v1/{ruta}", headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status
try:
    a = pedir(pub, "comentarios?select=id&estado=eq.publicado&limit=1")
    b = pedir(sec, "comentarios?select=id,estado&estado=eq.pendiente&limit=1")
except Exception as e:
    print("NO funciona:", str(e)[:200]); print("¿Ejecutaste el SQL (comentarios.sql) en el SQL Editor? ¿Copiaste bien las claves?"); sys.exit(1)
old = os.umask(0o077)
json.dump({"url": url, "publica": pub, "secreta": sec}, open(dest, "w"))
os.umask(old); os.chmod(dest, 0o600)
print(f"OK: claves válidas y guardadas en {dest} (permisos 600). Lectura pública {a}, lectura de Athena {b}.")
P
unset PUB SEC
