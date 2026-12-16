#!/bin/bash
# Okubai.One Neural Voices - prova del driver sui pacchetti finiti di release/<versione>:
# estrae il componente base e i pacchetti voce in una cartella "addons" finta (come li installa NVDA)
# e lancia tests/test_driver.py con FINTO_ADDONS, così le voci si trovano tramite addonHandler.
# Uso: tools/prova_pacchetti.sh [versione] [cartella addons]   (predefiniti: versione del manifest, /tmp/okubai_addons)
cd "$(dirname "$0")/.."
V=${1:-$(sed -n 's/^version *= *//p' src/manifest.ini)}
A=${2:-/tmp/okubai_addons}
R=release/$V
[ -f "$R/Okubai.One-Neural-Voices-$V.nvda-addon" ] || { echo "manca $R/Okubai.One-Neural-Voices-$V.nvda-addon"; exit 2; }
rm -rf "$A"; mkdir -p "$A/okubaiOneNeuralVoices"
unzip -q "$R/Okubai.One-Neural-Voices-$V.nvda-addon" -d "$A/okubaiOneNeuralVoices" || exit 2
for p in "$R"/Okubai.One-Neural-Voices-Voce-*-"$V".nvda-addon; do
  nome=$(basename "$p" | sed "s/^Okubai.One-Neural-Voices-Voce-//; s/-$V.nvda-addon$//")
  unzip -q "$p" -d "$A/okubaiOneNeuralVoicesVoce$nome" || exit 2
done
echo "componenti estratti in $A: $(ls "$A" | wc -l)"
[ -d /tmp/fintoNVDA/synthDrivers ] || ./tools/prepara_espeak_linux.sh
PYTHONDONTWRITEBYTECODE=1 FINTO_ADDONS="$A" python3 tests/test_driver.py "$A/okubaiOneNeuralVoices/synthDrivers"
