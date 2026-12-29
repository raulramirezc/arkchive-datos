#!/bin/bash
# Descarga con reanudación: el servidor del INEGI corta a veces las descargas grandes.  Uso: baja.sh dirección archivo
for i in $(seq 1 14); do curl -fsSL --connect-timeout 40 --speed-limit 2000 --speed-time 90 -C - -o "$2" "$1" && exit 0; r=$?; [ $r = 33 ] && rm -f "$2"; echo "intento $i: $r, $(stat -c %s "$2" 2>/dev/null) bytes" >&2; sleep $((i * 8)); done; exit 1
