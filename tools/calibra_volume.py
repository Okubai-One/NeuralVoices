# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - calibrazione del volume di una voce (livelli.json)
# Stesso metodo usato per le altre voci Piper del progetto: guadagno che porta il parlato a -14 LUFS
# (ITU-R BS.1770-4) dopo il limitatore del motore (tetto -1,51 dBFS), con la voce a velocità 1,15.
# Uso: python calibra_volume.py <cartella voce> <id> [<cartella voce di confronto> <id>]
import json, os, sys
import numpy as np
QUI = os.path.dirname(os.path.abspath(__file__))
MOT = os.path.join(QUI, "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore")
sys.path.insert(0, MOT)
sys.path.insert(0, os.environ.get("CALPKGS", "/tmp/calpkgs"))
import pyloudnorm as pyln  # noqa: E402
from espeak import ESpeak  # noqa: E402
from pronuncia import Fonemizzatore  # noqa: E402
from sintesi import MotorePiper, FREQUENZA  # noqa: E402

TESTO = [
	"Il documento che hai aperto contiene tre capitoli, due tabelle e un indice analitico alla fine.",
	"Salva, pulsante. Annulla, pulsante. Casella di controllo selezionata.",
	"Oggi è domenica 13 dicembre 2026, sono le ore 12:30 e la temperatura è di 8 gradi.",
	"Hai ricevuto un nuovo messaggio su WhatsApp da Marco: ci vediamo domani alle 18.",
	"La mattina presto il panettiere accendeva il forno, e il profumo del pane riempiva tutta la strada.",
	"Per favore, controlla la posta elettronica e rispondi entro venerdì prossimo.",
	"Il treno per Roma Termini parte dal binario 12 e arriva alle 14 e 45.",
	"Premi Invio per aprire il file, oppure Escape per tornare indietro.",
	"Nel 1969 l'uomo mise piede sulla Luna, e il mondo intero rimase davanti alla televisione.",
	"La riunione è stata spostata a giovedì, quindi dovremo preparare la presentazione con più calma.",
	"Questa sintesi vocale funziona senza connessione a internet, direttamente sul tuo computer.",
	"Quando Marco arrivò alla stazione, il sole stava già tramontando dietro i tetti rossi della città.",
	"Il prezzo è di 24,90 euro, spedizione inclusa, e il pagamento avviene alla consegna.",
	"Aprire le impostazioni, scegliere la categoria voce, e regolare la velocità secondo le proprie preferenze.",
]


def audio_voce(cartella, ident, guadagno, fon):
	info = json.load(open(os.path.join(cartella, "voce.json"), encoding="utf-8"))
	base = os.path.join(cartella, info["modello"])
	m = MotorePiper(base + ".onnx", base + ".onnx.json", fon, 4, guadagno=guadagno)
	return m


def misura(m, fon, g):
	m.guadagno = g
	pezzi = []
	for t in TESTO:
		a = m.genera_fonemi(fon.fonemi(t), None, 1.15)
		pezzi.append(a)
		pezzi.append(np.zeros(int(0.3 * FREQUENZA), np.float32))
	x = np.concatenate(pezzi).astype(np.float64)
	meter = pyln.Meter(FREQUENZA)
	return meter.integrated_loudness(x), 20 * np.log10(np.abs(x).max() + 1e-12)


def main():
	cart, ident = sys.argv[1], sys.argv[2]
	e = ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
	fon = Fonemizzatore(e.trascrivi)
	m = audio_voce(cart, ident, 1.0, fon)
	lufs0, pk0 = misura(m, fon, 1.0)
	print("grezzo: %.2f LUFS" % lufs0)
	lo, hi = 0.0, 30.0
	for _ in range(14):
		mid = (lo + hi) / 2
		l, p = misura(m, fon, 10 ** (mid / 20))
		if l < -14.0:
			lo = mid
		else:
			hi = mid
	db = (lo + hi) / 2
	l, p = misura(m, fon, 10 ** (db / 20))
	print("guadagno %.2f dB -> %.2f LUFS, picco campione %.2f dBFS" % (db, l, p))
	if len(sys.argv) > 4:
		m2 = audio_voce(sys.argv[3], sys.argv[4], 1.0, fon)
		cfr = json.load(open(os.path.join(sys.argv[3], "livelli.json")))["voci"][sys.argv[4]]["guadagno_db"]
		l2, p2 = misura(m2, fon, 10 ** (cfr / 20))
		print("confronto %s con il suo guadagno %.2f dB: %.2f LUFS, picco %.2f dBFS" % (sys.argv[4], cfr, l2, p2))
	out = {"obiettivo_lufs": -14.0, "tetto_dbfs": -1.51,
		"metodo": "ITU-R BS.1770-4, 14 frasi di prova (tools/calibra_volume.py), velocità 1.15, dopo il limitatore del motore",
		"voci": {ident: {"guadagno_db": round(db, 2), "lufs_grezzo": round(lufs0, 3), "lufs": round(l, 3),
			"picco_campione_dbfs": round(p, 3), "equalizzatore": False}}}
	json.dump(out, open(os.path.join(cart, "livelli.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
	open(os.path.join(cart, "livelli.json"), "a").write("\n")


main()
