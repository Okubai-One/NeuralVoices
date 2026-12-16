#!/bin/bash
# Prepara in /tmp/fintoNVDA una finta cartella synthDrivers di NVDA (solo per le prove su Linux):
# espeak.dll = libespeak-ng 1.53.0 (la stessa di NVDA 2026.3) + espeak-ng-data.
# Variante vecchia (eSpeak 1.52.0.1 di NVDA 2026.1/2026.2): ESPEAK_BUILD=b0b605c8
set -e
B=${ESPEAK_BUILD:-f13549940}
P=/workspace/voci/pipeline-pre-gpu/parita_espeak
D=/tmp/fintoNVDA/synthDrivers
rm -rf /tmp/fintoNVDA; mkdir -p $D
cp $P/build_$B/src/libespeak-ng/libespeak-ng.so.1 $D/espeak.dll
cp -r $P/build_$B/espeak-ng-data $D/espeak-ng-data
echo "pronto: $D (build $B)"
# Sonic (la stessa libreria che NVDA porta come sonic.dll), compilata dal sorgente
S=$P/build_724808c/_deps/sonic-git-src
gcc -shared -fPIC -O2 -o $D/sonic.dll $S/sonic.c -lm && echo "sonic compilata"
