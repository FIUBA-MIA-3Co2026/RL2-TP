#!/usr/bin/env bash
# Construye la imagen de transcribe-cli para esta Mac, con transcribe.cpp en el mismo commit fijo que
# ESP32-VAD (server/docker/deploy.sh). Usa el clon de ESP32-VAD si está, así no hace falta bajar nada
# de GitHub; la compilación corre sin red (Dockerfile).
#   tools/transcripcion/construir.sh
#   TRANSCRIBE_SRC=/otro/clon IMAGE=nombre:tag tools/transcripcion/construir.sh
set -euo pipefail
cd "$(dirname "$0")"
commit=275cd50d2c4104c204009a197ac091b9687668e5
image=${IMAGE:-cohere-transcribe:275cd50}
esp=$HOME/Documents/IA_venvs/ESP32-VAD/build/transcribe.cpp
src=${TRANSCRIBE_SRC:-$( [[ -d $esp/.git ]] && echo "$esp" || echo "$PWD/build/transcribe.cpp" )}

[[ -d $src/.git ]] || git clone -q https://github.com/handy-computer/transcribe.cpp "$src"
git -C "$src" cat-file -e "$commit^{commit}" 2>/dev/null || git -C "$src" fetch -q origin
ctx=$(mktemp -d)
trap 'rm -rf "$ctx"' EXIT
git -C "$src" archive --prefix=transcribe.cpp/ "$commit" | tar -C "$ctx" -xf -
cp Dockerfile "$ctx/"
echo "== $image: transcribe.cpp ${commit:0:7} desde $src"
docker build --platform linux/amd64 -t "$image" "$ctx"
