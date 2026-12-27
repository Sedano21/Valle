#!/bin/bash
# Respalda la base y los archivos en un solo archivo cifrado con AES-256, y borra los que pasan de RESPALDO_DIAS.
set -euo pipefail
: "${RESPALDO_CLAVE:?Falta RESPALDO_CLAVE}" "${VG_DATABASE_URL:?Falta VG_DATABASE_URL}"
destino=${RESPALDO_DIR:-/respaldos}
archivos=${VG_ARCHIVOS_DIR:-/datos/archivos}
tmp=$(mktemp -d)
nombre="valle-$(date +%Y%m%d-%H%M%S).tar.gz.enc"
trap 'rm -rf "$tmp" "$destino/$nombre.parcial"' EXIT

pg_dump --format=custom --no-owner --file="$tmp/base.dump" "${VG_DATABASE_URL/+psycopg/}"
mkdir -p "$archivos"
tar -C "$tmp" -czf - base.dump --transform='s,^\./,archivos/,' -C "$(realpath "$archivos")" . \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:RESPALDO_CLAVE -out "$destino/$nombre.parcial"

# Comprueba que se puede descifrar y leer antes de darlo por bueno.
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:RESPALDO_CLAVE -in "$destino/$nombre.parcial" | tar -tzf - >/dev/null
mv "$destino/$nombre.parcial" "$destino/$nombre"
find "$destino" -maxdepth 1 -name 'valle-*.tar.gz.enc' -mtime "+${RESPALDO_DIAS:-30}" -delete
echo "Respaldo listo: $nombre ($(du -h "$destino/$nombre" | cut -f1))"
