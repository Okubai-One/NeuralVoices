# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - banca delle lettere e delle cifre di una voce (voci/<id>/<id>.bin)
# Ogni carattere (a-z, 0-9) è sintetizzato dal motore con la stessa strada che userebbe a
# tastiera (nome italiano del carattere -> fonemi -> modello -> volume, limitatore, taglio dei
# silenzi) e salvato in formato compresso senza perdita (banca.py): l'eco della tastiera parte
# subito, senza aspettare il modello.
# Tra più prese (variazione del rumore del modello e piccole cornici di punteggiatura) si tiene
# la prima che Whisper (faster-whisper "small") riconosce come la lettera giusta e che non è
# troppo breve; se nessuna è riconosciuta resta la presa di durata migliore (e si segnala).
# Uso: python crea_banca.py <cartella voce> [--wav <cartella>]
import json, os, re, sys, wave
import numpy as np
QUI = os.path.dirname(os.path.abspath(__file__))
MOT = os.path.join(QUI, "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore")
sys.path.insert(0, MOT)
from espeak import ESpeak  # noqa: E402
from pronuncia import Fonemizzatore, nome_carattere  # noqa: E402
import sintesi  # noqa: E402
from sintesi import MotorePiper, livello_voce, FREQUENZA  # noqa: E402
from cache import a_int16  # noqa: E402
import banca  # noqa: E402

CARATTERI = "abcdefghijklmnopqrstuvwxyz0123456789"
# risposte di Whisper accettate per ogni carattere (già senza punteggiatura e in minuscolo)
ALIAS = {
	"a": {"a"}, "b": {"b", "bi", "be"}, "c": {"c", "ci", "cie"}, "d": {"d", "di", "de"}, "e": {"e", "è"},
	"f": {"f", "effe", "eff", "èffe"}, "g": {"g", "gi", "ge"}, "h": {"h", "acca", "hacca"}, "i": {"i"},
	"j": {"j", "i lunga", "ilunga", "ilung"}, "k": {"k", "cappa", "kappa", "capa"}, "l": {"l", "elle"},
	"m": {"m", "emme"}, "n": {"n", "enne"}, "o": {"o", "oh"}, "p": {"p", "pi"}, "q": {"q", "cu", "qu"},
	"r": {"r", "erre"}, "s": {"s", "esse"}, "t": {"t", "ti", "te"}, "u": {"u"}, "v": {"v", "vu", "vi"},
	"w": {"w", "doppia vu", "dopia vu", "doppiavu"}, "x": {"x", "ics", "icsa"}, "y": {"y", "ipsilon", "ìpsilon", "ipsilon"},
	"z": {"z", "zeta", "zèta"},
	"0": {"0", "zero"}, "1": {"1", "uno"}, "2": {"2", "due"}, "3": {"3", "tre"}, "4": {"4", "quattro"},
	"5": {"5", "cinque"}, "6": {"6", "sei"}, "7": {"7", "sette"}, "8": {"8", "otto"}, "9": {"9", "nove"},
}
CORNICI = ("{}", "{}.", "{},", "{}!", "e {}.")  # l'ultima serve solo a trovare la lettera nel mezzo (non usata)
MIN_DURATA = {"e": 0.12}  # secondi (tutte le altre almeno 0,16)


def norma(t):
	return re.sub(r"[^\w ]", "", t.lower()).strip()


def main():
	cart = sys.argv[1]
	wav = sys.argv[sys.argv.index("--wav") + 1] if "--wav" in sys.argv else None
	info = json.load(open(os.path.join(cart, "voce.json"), encoding="utf-8"))
	base = os.path.join(cart, info["modello"])
	e = ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
	fon = Fonemizzatore(e.trascrivi)
	m = MotorePiper(base + ".onnx", base + ".onnx.json", fon, 4, guadagno=livello_voce(cart, info["id"]))
	from faster_whisper import WhisperModel
	asr = WhisperModel("small", device="cpu", compute_type="int8", download_root="/workspace/hf-cache2/hub")

	def ascolta(a):
		n = int(len(a) * 16000 / FREQUENZA)
		y = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
		y = np.concatenate([np.zeros(4800, np.float32), y, np.zeros(4800, np.float32)])
		seg, _ = asr.transcribe(y, language="it", beam_size=5, temperature=0)
		return norma(" ".join(s.text for s in seg))

	voci, esito = {}, {}
	for c in CARATTERI:
		nome = nome_carattere(c)
		scelta = None
		migliore = None
		prove = 0
		for cornice in CORNICI[:4]:
			for rumore in (0.5, 0.4, 0.6, 0.3, 0.7):
				sintesi.PIPER_NOISE = rumore
				a = m.genera_fonemi(fon.fonemi(cornice.format(nome), normalizzato=True), None, 1.0)
				prove += 1
				d = len(a) / FREQUENZA
				if d < MIN_DURATA.get(c, 0.16):
					continue
				if migliore is None:
					migliore = a
				if ascolta(a) in ALIAS[c]:
					scelta = a
					break
			if scelta is not None:
				break
		sintesi.PIPER_NOISE = 0.5
		riconosciuta = scelta is not None
		a = scelta if riconosciuta else (migliore if migliore is not None else m.genera_fonemi(fon.fonemi(nome, normalizzato=True), None, 1.0))
		voci[c] = a_int16(a)
		esito[c] = (riconosciuta, prove, round(len(a) / FREQUENZA, 2))
		print("%s -> %r  riconosciuta=%s prese=%d durata=%.2f s" % (c, nome, riconosciuta, prove, len(a) / FREQUENZA), flush=True)
		if wav:
			os.makedirs(wav, exist_ok=True)
			with wave.open(os.path.join(wav, c + ".wav"), "wb") as w:
				w.setnchannels(1); w.setsampwidth(2); w.setframerate(FREQUENZA); w.writeframes(voci[c].tobytes())
	banca.scrivi(os.path.join(cart, info.get("banca") or (info["id"] + ".bin")), voci, "banca %s 1" % info["id"])
	ok = sum(1 for v in esito.values() if v[0])
	print("banca scritta: %d caratteri, %d riconosciuti da Whisper" % (len(voci), ok))
	print("non riconosciuti:", [c for c, v in esito.items() if not v[0]])
	json.dump(esito, open(os.path.join(QUI, "..", "notes", "banca_esito.json"), "w"), indent=1)


main()
