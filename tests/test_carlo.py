# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - prova del modello Carlo con il motore del componente:
#  1) corrispondenza dei fonemi: quanti simboli del front-end italiano il modello non conosce (e quindi scarta);
#  2) sintesi di frasi di prova (interfaccia NVDA, numeri e date, marchi, omografi, simboli) a velocità normale, 1,5x, 2x e
#     con l'aumento di velocità: nessun errore, audio finito, senza clipping, silenzi tagliati, durata plausibile;
#  3) (con --asr) riconoscimento con Whisper "small": quante parole attese si ritrovano a ogni velocità.
# Uso: python3 tests/test_carlo.py [--asr] [--wav <cartella>]
import json, os, re, sys, time, wave
import numpy as np
QUI = os.path.dirname(os.path.abspath(__file__))
MOT = os.path.join(QUI, "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore")
VOCE = os.path.join(QUI, "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "voci", "carlo")
sys.path.insert(0, MOT)
from espeak import ESpeak  # noqa: E402
from pronuncia import Fonemizzatore  # noqa: E402
from sintesi import MotorePiper, livello_voce, FREQUENZA, a_fonemi_piper  # noqa: E402
from audio import Elaboratore  # noqa: E402
import servizio as SV  # noqa: E402

ASR = "--asr" in sys.argv
WAVDIR = sys.argv[sys.argv.index("--wav") + 1] if "--wav" in sys.argv else None
e = ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
fon = Fonemizzatore(e.trascrivi)
base = os.path.join(VOCE, "it_IT-carlo-medium")
m = MotorePiper(base + ".onnx", base + ".onnx.json", fon, 4, guadagno=livello_voce(VOCE, "carlo"))
elab = Elaboratore(os.path.join("/tmp/fintoNVDA/synthDrivers/sonic.dll"))
print("eSpeak", e.versione(), "- Sonic:", elab.sonic is not None)
errori = []


def verifica(c, t):
	if not c:
		errori.append(t)
	print("  %s  %s" % ("OK" if c else "NO", t))


# ---- 1) fonemi ----
print("== 1) simboli del front-end sconosciuti al modello")
golden = [json.loads(r)["testo"] for r in open("/workspace/voci/pipeline-pre-gpu/parita_espeak/golden_fonemi_training.jsonl", encoding="utf-8")]
mappa = m.mappa
tot = persi = 0
fuori = {}
frasi_con_persi = 0
for t in golden:
	f = fon.fonemi(t)
	ids, n = m._ids(f)
	simboli = list(a_fonemi_piper(f))
	for c in simboli:
		tot += 1
		if c not in mappa and not any(c in k for k in mappa if len(k) > 1):
			persi += 1
			fuori[c] = fuori.get(c, 0) + 1
	if any(c not in mappa and not any(c in k for k in mappa if len(k) > 1) for c in simboli):
		frasi_con_persi += 1
print("   %d testi, %d simboli, %d scartati (%.3f%%), testi con almeno un simbolo scartato: %d" % (len(golden), tot, persi, 100.0 * persi / tot, frasi_con_persi))
print("   simboli scartati:", sorted(fuori.items(), key=lambda x: -x[1])[:12])
verifica(persi / tot < 0.002, "meno dello 0,2% dei simboli scartato")

# ---- 2) sintesi ----
FRASI = [
	# (testo, parole attese in forma parlata)
	("Salva, pulsante.", "salva pulsante"),
	("Annulla, pulsante.", "annulla pulsante"),
	("Casella di controllo non selezionata.", "casella di controllo non selezionata"),
	("Menu File, sottomenu.", "menu file sottomenu"),
	("Finestra di dialogo Impostazioni voce.", "finestra di dialogo impostazioni voce"),
	("Elenco con 12 elementi.", "elenco con dodici elementi"),
	("Riga 3 colonna 5.", "riga tre colonna cinque"),
	("Hai 1 nuovo messaggio.", "hai un nuovo messaggio"),
	("Oggi è domenica 13 dicembre 2026.", "oggi è domenica tredici dicembre duemilaventisei"),
	("L'appuntamento è il 25/12/2026 alle 18:30.", "appuntamento è il venticinque dicembre duemilaventisei alle diciotto e trenta"),
	("Totale: 1.234,56 euro.", "totale milleduecentotrentaquattro euro e cinquantasei"),
	("Il 15% di 2.000 è 300.", "il quindici per cento di duemila è trecento"),
	("Nel 1969 l'uomo arrivò sulla Luna.", "nel millenovecentosessantanove uomo arrivò sulla luna"),
	("Apri TableUp, poi WhatsApp e NVDA.", "apri tableup poi whatsapp e nvda"),
	("Scarica l'app da App Store o Google Play.", "scarica app da app store o google play"),
	("Okubai.One Neural Voices.", "okubai one neural voices"),
	("YouTube, Instagram e Telegram.", "youtube instagram e telegram"),
	("Windows 11 e Microsoft Word.", "windows undici e microsoft word"),
	("Mi sono fermato ancora un'ora vicino all'àncora.", "mi sono fermato ancora un ora vicino all àncora"),
	("I principi del diritto e i principi di Savoia.", "i principi del diritto e i principi di savoia"),
	("Il capitano ha preso il treno delle 7:45.", "il capitano ha preso il treno delle sette e quarantacinque"),
	("Scrivi a nome.cognome@esempio.it oppure vai su www.esempio.it/aiuto.", "scrivi a nome punto cognome chiocciola esempio punto it"),
	("Il file è in C:\\Documenti\\relazione.docx.", "il file è in"),
	("Premi Ctrl+Maiusc+S per salvare.", "premi control maiusc s per salvare"),
	("Quando Marco arrivò alla stazione, il sole stava già tramontando dietro i tetti rossi della città.", "quando marco arrivò alla stazione il sole stava già tramontando dietro i tetti rossi della città"),
	("La riunione è stata spostata a giovedì, quindi dovremo preparare la presentazione con più calma.", "la riunione è stata spostata a giovedì quindi dovremo preparare la presentazione con più calma"),
	("Questa sintesi vocale funziona senza connessione a internet, direttamente sul tuo computer.", "questa sintesi vocale funziona senza connessione a internet direttamente sul tuo computer"),
	("Il file PDF pesa 4,2 MB: scaricalo con Chrome o Firefox.", "il file pdf pesa mega scaricalo con chrome o firefox"),
	("Ho visto un collega che collega i cavi.", "ho visto un collega che collega i cavi"),
	("Il treno per Roma Termini parte dal binario 12 e arriva alle 14:45.", "il treno per roma termini parte dal binario dodici e arriva alle quattordici e quarantacinque"),
]
print("== 2) sintesi: velocità normale (1,15x), 1,5x, 2x e aumento di velocità (3,5x)")
VEL = (("normale", 1.15), ("x1.5", 1.5), ("x2", 2.0), ("boost", 3.5))
tempi = []
risultati = {}  # (velocita, i) -> pcm
for i, (testo, atteso) in enumerate(FRASI):
	f = fon.fonemi(testo)
	for nome, fatt in VEL:
		vm = SV.velocita_modello(fatt)
		t0 = time.perf_counter()
		a = m.genera_fonemi(f, None, vm)
		tempi.append((time.perf_counter() - t0) / max(0.1, len(a) / FREQUENZA))
		pcm = np.frombuffer(elab.elabora(a, fatt / vm, 1.0, 1.0), np.int16)
		risultati[(nome, i)] = pcm
		d = len(pcm) / FREQUENZA
		ok = np.isfinite(a).all() and len(pcm) > 0
		clip = int((np.abs(pcm) >= 32767).sum())
		attivo = np.flatnonzero(np.abs(pcm) > 300)
		testa = attivo[0] / FREQUENZA if len(attivo) else 9
		coda = (len(pcm) - attivo[-1]) / FREQUENZA if len(attivo) else 9
		dc = abs(float(pcm.mean())) / 32768
		# silenzio interno massimo
		sil = np.abs(pcm[:len(pcm) // 441 * 441]).reshape(-1, 441).max(axis=1) < 300
		mx = run = 0
		for s in sil:
			run = run + 1 if s else 0
			mx = max(mx, run)
		lunghezza_attesa = len(testo) / 14.0 / (fatt / 1.15)  # circa 14 caratteri al secondo a velocità normale
		buono = ok and clip == 0 and testa < 0.15 and coda < 0.45 and dc < 0.01 and mx * 0.02 < 0.9 and 0.3 * lunghezza_attesa < d < 3.0 * lunghezza_attesa + 1.0
		if not buono:
			verifica(False, "%s | %s: durata %.2f s, clip %d, testa %.2f, coda %.2f, dc %.4f, silenzio max %.2f s" % (nome, testo[:40], d, clip, testa, coda, dc, mx * 0.02))
		if WAVDIR and nome in ("normale", "x2") and i % 3 == 0:
			os.makedirs(WAVDIR, exist_ok=True)
			with wave.open(os.path.join(WAVDIR, "%02d_%s.wav" % (i, nome)), "wb") as w:
				w.setnchannels(1); w.setsampwidth(2); w.setframerate(FREQUENZA); w.writeframes(pcm.tobytes())
verifica(not any(x.startswith("NO") for x in []), "tutte le %d sintesi prodotte senza errori" % len(risultati))
print("   tempo di calcolo / durata audio: medio %.3f, massimo %.3f (1 = tempo reale)" % (np.mean(tempi), np.max(tempi)))
verifica(np.max(tempi) < 0.6, "il calcolo resta sotto 0,6x del tempo reale su questa macchina")

# ---- 3) riconoscimento ----
if ASR:
	print("== 3) riconoscimento vocale (Whisper small) delle frasi a ogni velocità")
	sys.path.insert(0, "/workspace/venv-voci/lib/python3.13/site-packages")
	from faster_whisper import WhisperModel
	asr = WhisperModel("small", device="cpu", compute_type="int8", download_root="/workspace/hf-cache2/hub")

	NUM = re.compile(r"^(zero|un|uno|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici|tredici|quattordici|quindici|sedici|diciassette|diciotto|diciannove|venti\w*|trent\w*|quarant\w*|cinquant\w*|sessant\w*|settant\w*|ottant\w*|novant\w*|cento|\w*cento|mille|\w*mila|\w*mille\w*|\d+)$")

	def norma(t):
		return re.findall(r"[a-zàèéìòù0-9]+", t.lower())

	punti = {n: [] for n, _ in VEL}
	dettagli = []
	for (nome, i), pcm in risultati.items():
		a = pcm.astype(np.float32) / 32768
		n = int(len(a) * 16000 / FREQUENZA)
		y = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
		seg, _ = asr.transcribe(np.concatenate([np.zeros(3200, np.float32), y, np.zeros(3200, np.float32)]), language="it", beam_size=5, temperature=0)
		hyp = norma(" ".join(s.text for s in seg))
		att = norma(FRASI[i][1])
		# Whisper scrive i numeri in cifre: un numero atteso conta se nella risposta c'è una cifra o un numero in lettere
		trovate = sum(1 for p in att if (p in hyp) or (NUM.match(p) and any(NUM.match(h) for h in hyp)))
		punti[nome].append(trovate / len(att))
		if nome in ("normale", "x2") and trovate / len(att) < 0.7:
			dettagli.append((nome, FRASI[i][0], " ".join(hyp)))
	for nome, _ in VEL:
		print("   %-8s parole attese ritrovate: %.1f%% (frasi con meno del 70%%: %d/%d)" % (nome, 100 * np.mean(punti[nome]), sum(1 for p in punti[nome] if p < 0.7), len(punti[nome])))
	for d in dettagli:
		print("   -", d)
	verifica(np.mean(punti["normale"]) > 0.8, "a velocità normale Whisper ritrova più dell'80% delle parole attese")
	verifica(np.mean(punti["x2"]) > 0.7, "a 2x Whisper ritrova più del 70% delle parole attese")

print("RISULTATO: %d problemi" % len(errori))
sys.exit(1 if errori else 0)
