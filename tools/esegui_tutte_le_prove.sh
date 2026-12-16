#!/bin/bash
# Okubai.One Neural Voices - tutte le prove (su Linux, con eSpeak NG e Sonic compilati: tools/prepara_espeak_linux.sh).
# Prima: pip install --target /tmp/calpkgs pyloudnorm scipy pefile configobj   (solo per calibrazione e verifiche)
# Scrive i risultati in notes/verifica/.
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
O=notes/verifica; mkdir -p $O
PKG=release/Okubai.One-Neural-Voices-0.3.0.nvda-addon
M=src/synthDrivers/okubaiOneNeuralVoices/motore
fail=0
run() { n=$1; shift; "$@" > $O/$n.log 2>&1; e=$?; echo "$n: exit $e - $(grep -E 'RISULTATO|^OK|Ran |controlli:|tutte le dipendenze' $O/$n.log | tail -1)"; [ $e -eq 0 ] || fail=1; }
[ -d /tmp/fintoNVDA/synthDrivers ] || ./tools/prepara_espeak_linux.sh
run norm_088        python3 tests/pronuncia/test_norm_088.py $M
run norm_0812       python3 tests/pronuncia/test_norm_0812.py $M
run punto_fonemi    python3 tests/pronuncia/test_punto_dopo_fonemi.py $M
run barra_nomi      python3 tests/pronuncia/test_barra_nomi_0811.py $M
run a_fonemi_piper  python3 tests/pronuncia/test_a_fonemi_piper_0812.py
run isolamento      python3 tests/test_isolamento.py
run driver_sorgenti python3 tests/test_driver.py
run francesca       env HF_HOME=/workspace/hf-cache2 python3 tests/test_francesca.py --asr
run carlo           env HF_HOME=/workspace/hf-cache2 python3 tests/test_carlo.py --asr
run elena           env HF_HOME=/workspace/hf-cache2 python3 tests/test_elena.py --asr
run pacchetto       python3 tools/verifica_pacchetto.py $PKG /tmp/okubai_pkg_estratto
run dipendenze_pe   python3 tools/verifica_dipendenze_pe.py $PKG
run driver_pacchetto python3 tests/test_driver.py /tmp/okubai_pkg_estratto/synthDrivers
sha256sum $PKG | tee $O/sha256.txt; ls -l $PKG | tee -a $O/sha256.txt
echo "fail=$fail"; exit $fail
