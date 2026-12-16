# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - anteprime delle voci per l'elenco (0.5.0): una frase breve per voce,
# detta dal motore vero del componente con un NVDA finto (come tests/test_driver.py).
# Uso: python3 tools/crea_anteprime.py <cartella di uscita>   (prima: tools/prepara_espeak_linux.sh)
import json, os, sys, threading, time, wave
QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.normpath(os.path.join(QUI, ".."))
sys.path.insert(0, os.path.join(RADICE, "tests", "finto_nvda"))
sys.path.insert(0, os.path.join(RADICE, "src", "synthDrivers"))
USCITA = sys.argv[1]
os.environ.setdefault("FINTO_CONFIG", "/tmp/fintoConfigAnteprime")
import okubaiOneNeuralVoices as D  # noqa: E402
import synthDriverHandler as S  # noqa: E402
import nvwave  # noqa: E402

D.PYTHON = os.environ.get("PYTHON_MOTORE") or sys.executable
FRASE = "Ciao, sono %s, una delle voci di Okubai One Neural Voices."
fine = threading.Event()
S.synthDoneSpeaking.register(lambda synth=None, **k: fine.set())
d = D.SynthDriver()
S._corrente[0] = d
p = nvwave.WavePlayer.ultimo
p.velocita_simulazione = 1000.0
os.makedirs(USCITA, exist_ok=True)
for ident, v in D._trova_voci().items():
	d.voice = ident
	time.sleep(0.3)
	for prova in range(2):  # la prima frase di una voce appena caricata a volte serve a scaldare il motore
		fine.clear()
		p.pcm = bytearray()
		d.speak([FRASE % v["nome"]])
		if not fine.wait(120):
			raise SystemExit("nessuna fine lettura per " + ident)
		time.sleep(0.1)
	pcm = bytes(p.pcm)
	if len(pcm) < 22050:
		raise SystemExit("anteprima troppo corta per " + ident)
	n = os.path.join(USCITA, "Okubai.One-Neural-Voices-anteprima-%s.wav" % ident)
	with wave.open(n, "wb") as w:
		w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(pcm)
	print(ident, "%.2f s" % (len(pcm) / 2 / 22050), n)
d.terminate()
