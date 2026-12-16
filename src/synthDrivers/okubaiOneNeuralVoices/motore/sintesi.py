# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - motore di sintesi (modelli VITS in formato Piper)
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
import json
import os
import re
import threading
import unicodedata

import numpy as np
import onnxruntime as ort

FREQUENZA = 22050
# volume comune delle voci (vedi build/calibra_volume.py): picco massimo -1,5 dBFS
TETTO = 0.84


class Annullato(Exception):
	pass


# --- Motore Piper (VITS): un modello per ciascuna voce ---
FREQUENZA_PIPER = 22050
PIPER_NOISE = 0.5      # variazione del generatore (scelta con prove di ascolto)
PIPER_NOISE_W = 0.333  # variazione delle durate
PIPER_MAX_CARATTERI = 400
_VOCALI = "aeiouɛɔɪʊ"
_RE_GLIDE = re.compile("([iɪ]ː?)(?=[ˈˌ]?[aeoɛɔʊɪu]|r(?![ˈˌ]?[aeiouɛɔɪʊ]))")


def a_fonemi_piper(f):
	"""Dai fonemi di eSpeak NG di NVDA a quelli su cui sono state addestrate le voci Piper
	(eSpeak NG con i dati di Piper): la "r" è un battito (ɾ) tranne tra due vocali e nei
	gruppi "rr", e dopo "i" davanti a vocale compare il glide "ʲ"."""
	f = unicodedata.normalize("NFD", f)
	f = _RE_GLIDE.sub(lambda m: m.group(1) + "ʲ", f)
	out = []
	for i, c in enumerate(f):
		if c == "r":
			prec = f[i - 1] if i else " "
			if prec == "ʲ":
				prec = "i"
			elif prec == "ː" and i >= 2:  # vocale lunga (aˈɛːreo): conta la vocale prima del segno di lunghezza
				prec = f[i - 2]
			succ = f[i + 1:i + 2]
			if succ in ("ˈ", "ˌ"):
				succ = f[i + 2:i + 3]
			# "" in _VOCALI è vero in Python: una "r" a fine testo (per, far, bar) non sta tra due vocali
			if (prec and prec in _VOCALI and succ and succ in _VOCALI) or f[i + 1:i + 2] in ("r", "ɾ"):
				out.append("r")
			else:
				out.append("ɾ")
		else:
			out.append(c)
	return "".join(out)


def _filtri_frazionari(taps=16):
	"""Filtri per stimare il segnale a 1/4, 2/4 e 3/4 tra un campione e l'altro."""
	k = np.arange(taps) - taps // 2 + 1
	w = np.hanning(taps + 2)[1:-1]
	return [(np.sinc(k - f) * w).astype(np.float32)[::-1] for f in (0.25, 0.5, 0.75)]


_FILTRI = _filtri_frazionari()


def _picco_vero(x):
	"""Valore assoluto del segnale compresi i punti tra un campione e l'altro (sovracampionamento
	per quattro): è il picco che avrà il suono ricostruito dalla scheda audio."""
	out = np.abs(x)
	if len(x) < 2:
		return out
	for h in _FILTRI:
		y = np.convolve(x, h, mode="full")[len(h) // 2 - 1:len(h) // 2 - 1 + len(x)]
		np.maximum(out, np.abs(y), out=out)
	return out


class Limitatore:
	"""Limitatore di picco morbido: abbassa il volume solo per pochi millisecondi intorno
	ai picchi più forti, così il volume generale resta alto senza distorsione (niente
	tosatura). Guarda avanti di due blocchi (circa 3 ms): per questo trattiene gli ultimi
	campioni di ogni pezzo fino al pezzo successivo. Lo stato resta tra un pezzo e l'altro."""

	BLOCCO = 32       # campioni (circa 1,5 ms a 22050 Hz)
	RILASCIO = 0.004  # risalita del guadagno per blocco (circa 60 ms per tornare a 1 da -2 dB)

	def __init__(self, tetto=None):
		self.tetto = TETTO if tetto is None else tetto
		self.g = 1.0
		self.attesa = np.zeros(0, np.float32)

	def elabora(self, audio, ultimo=True):
		b = self.BLOCCO
		x = np.concatenate([self.attesa, audio]) if self.attesa.size else np.asarray(audio, np.float32)
		if not ultimo:
			# gli ultimi due blocchi aspettano il pezzo successivo (servono per guardare avanti)
			n = max(0, ((len(x) - 2 * b) // b) * b)
			self.attesa = x[n:]
		else:
			n = len(x)
			self.attesa = np.zeros(0, np.float32)
		if n == 0:
			return x[:0]
		nb = -(-n // b)
		pad = np.zeros((nb + 2) * b, np.float32)
		m = min(len(x), (nb + 2) * b)
		pad[:m] = _picco_vero(x[:m])
		picchi = pad.reshape(nb + 2, b).max(axis=1)
		if picchi.max() <= self.tetto and self.g >= 0.9999:
			return x[:n]
		v = np.minimum(1.0, self.tetto / np.maximum(picchi, 1e-9))
		# il guadagno di ogni blocco tiene conto anche del blocco seguente: tra un blocco e
		# l'altro il guadagno passa in modo lineare restando sempre sotto il necessario
		w = np.minimum(v[:nb], v[1:nb + 1])
		g = np.empty(nb, np.float32)
		corrente = min(self.g, float(v[0]))
		inizio = corrente
		for i in range(nb):
			corrente = min(float(w[i]), corrente + self.RILASCIO)
			g[i] = corrente
		self.g = corrente
		punti = np.concatenate([[inizio], g]).astype(np.float32)
		pos = np.arange(n, dtype=np.float32) / b
		guadagno = np.interp(pos, np.arange(nb + 1, dtype=np.float32), punti).astype(np.float32)
		out = x[:n] * guadagno
		np.clip(out, -self.tetto, self.tetto, out=out)  # sicurezza
		return out


def _sessione(modello, thread):
	so = ort.SessionOptions()
	so.intra_op_num_threads = thread
	so.inter_op_num_threads = 1
	so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
	so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
	so.add_session_config_entry("session.intra_op.allow_spinning", "1")
	so.add_session_config_entry("session.inter_op.allow_spinning", "0")
	# i numeri piccolissimi (denormali) trattati come zero: calcolo più rapido, stesso suono
	so.add_session_config_entry("session.set_denormal_as_zero", "1")
	return ort.InferenceSession(modello, so, providers=["CPUExecutionProvider"])


def livello_voce(cartella, nome):
	"""Guadagno (fattore) che porta la voce al volume comune, da livelli.json."""
	try:
		with open(os.path.join(cartella, "livelli.json"), encoding="utf-8") as f:
			db = float(json.load(f)["voci"][nome]["guadagno_db"])
		return 10.0 ** (db / 20.0)
	except (OSError, ValueError, KeyError, TypeError):
		return None


class MotorePiper:
	"""Voce Piper in ONNX; l'audio è restituito a 22050 Hz, la frequenza del modello.

	Se accanto al modello ci sono le due metà (nome.enc.onnx: testo -> rappresentazione
	del suono; nome.dec.onnx: rappresentazione -> onda), la frase si genera intera ma
	l'onda viene prodotta a pezzi: il primo pezzo esce dopo pochi millisecondi e la frase
	conserva la sua intonazione naturale. Il risultato è identico a quello del modello intero."""

	PRIMO = 16    # fotogrammi del primo pezzo (16 x 256 campioni = circa 0,19 s)
	BLOCCO = 32   # fotogrammi dei pezzi successivi (circa 0,37 s)
	MARGINE = 10  # fotogrammi di contesto su ogni lato (rende i pezzi identici al calcolo intero)
	SALTO = 256   # campioni per fotogramma nelle voci Piper medium

	def __init__(self, modello, configurazione, fonemizzatore, thread=4, guadagno=None):
		with open(configurazione, encoding="utf-8") as f:
			cfg = json.load(f)
		self.mappa = cfg["phoneme_id_map"]
		self.cluster = [tuple(c) for c in cfg.get("vowel_clusters", [])]
		# correzioni di pronuncia valide solo per questa voce (fonemi -> fonemi)
		self.fonemi_voce = sorted(cfg.get("fonemi_voce", {}).items(), key=lambda kv: -len(kv[0]))
		self.frequenza = int(cfg["audio"]["sample_rate"])
		radice = modello[:-5] if modello.endswith(".onnx") else modello
		self.enc = self.dec = self.sessione = None
		self.avvio_pausa = False
		if os.path.isfile(radice + ".enc.onnx") and os.path.isfile(radice + ".dec.onnx"):
			self.enc = _sessione(radice + ".enc.onnx", thread)
			self.dec = _sessione(radice + ".dec.onnx", thread)
			self._nome_z = self.dec.get_inputs()[0].name
			# modello enc con l'uscita "durate": la frase si genera con una pausa davanti e
			# l'onda parte dal primo suono vero (vedi genera_flusso)
			self.avvio_pausa = len(self.enc.get_outputs()) > 1
		else:
			self.sessione = _sessione(modello, thread)
		self.guadagno = guadagno
		# equalizzatore della voce (filtro FIR a fase minima, dal .onnx.json): toglie il rombo sotto
		# i 100 Hz e attenua il fruscio sopra i 4-5 kHz, dove le voci ne hanno di più
		self.eq = None
		try:
			taps = cfg.get("equalizzatore")
			if taps:
				self.eq = np.asarray(taps, np.float32)
		except (TypeError, ValueError):
			self.eq = None
		self.fon = fonemizzatore
		self._lock = threading.Lock()
		self._opzioni = None
		self._annullato = False

	@property
	def a_pezzi(self):
		return self.enc is not None

	def annulla(self):
		with self._lock:
			self._annullato = True
			if self._opzioni is not None:
				self._opzioni.terminate = True

	def frasi(self, fonemi):
		"""Divide dopo la punteggiatura forte e, se serve, dopo le virgole o le parole."""
		pezzi = [p.strip() for p in re.split(r"(?<=[.!?…;:])\s+", fonemi) if p.strip()]
		out = []
		for p in pezzi:
			if len(p) <= PIPER_MAX_CARATTERI:
				out.append(p)
				continue
			cur = ""
			for q in re.split(r"(?<=,)\s+|\s+", p):
				if len(cur) + 1 + len(q) > PIPER_MAX_CARATTERI and cur:
					out.append(cur)
					cur = q
				else:
					cur = (cur + " " + q).strip()
			if cur:
				out.append(cur)
		return out

	def _ids(self, fonemi):
		for prima, dopo in self.fonemi_voce:
			fonemi = fonemi.replace(prima, dopo)
		simboli = list(a_fonemi_piper(fonemi))
		if self.cluster:
			unite = []
			i = 0
			massimo = max(len(c) for c in self.cluster)
			while i < len(simboli):
				for n in range(min(massimo, len(simboli) - i), 1, -1):
					if tuple(simboli[i:i + n]) in self.cluster:
						unite.append("".join(simboli[i:i + n]))
						i += n
						break
				else:
					unite.append(simboli[i])
					i += 1
			simboli = unite
		ids = list(self.mappa["^"])
		ids += self.mappa["_"]
		n = 0
		for c in simboli:
			if c in self.mappa:
				ids += self.mappa[c]
				ids += self.mappa["_"]
				n += 1
		ids += self.mappa["$"]
		return ids, n

	def _esegui(self, sessione, ingressi):
		opzioni = ort.RunOptions()
		with self._lock:
			if self._annullato:
				raise Annullato()
			self._opzioni = opzioni
		try:
			return sessione.run(None, ingressi, opzioni)[0]
		except Exception:
			if opzioni.terminate:
				raise Annullato()
			raise
		finally:
			with self._lock:
				self._opzioni = None
			if opzioni.terminate:
				raise Annullato()

	def _primo_suono(self, ids):
		"""Posizione (negli ids) del primo simbolo che non è inizio, separatore, virgola o spazio."""
		vuoti = set()
		for c in ("^", "_", ",", " "):
			vuoti.update(self.mappa.get(c, []))
		for i, x in enumerate(ids):
			if x not in vuoti:
				return i
		return 0

	def _esegui_tutto(self, sessione, ingressi):
		opzioni = ort.RunOptions()
		with self._lock:
			if self._annullato:
				raise Annullato()
			self._opzioni = opzioni
		try:
			return sessione.run(None, ingressi, opzioni)
		except Exception:
			if opzioni.terminate:
				raise Annullato()
			raise
		finally:
			with self._lock:
				self._opzioni = None
			if opzioni.terminate:
				raise Annullato()

	def genera_flusso(self, fonemi, velocita=1.0):
		"""Genera l'audio di una frase (fonemi) a pezzi: float32 a 22050 Hz, già al volume
		comune, senza silenzio all'inizio e alla fine. Il primo pezzo arriva il prima possibile."""
		with self._lock:
			self._annullato = False
		ids, n = self._ids(fonemi)
		if n == 0:
			return
		salta = 0
		if self.avvio_pausa:
			# Alcune voci dicono male il primo suono quando la frase
			# parte dal silenzio ("pulsante" quasi "tulsante"). Con una virgola davanti il modello
			# lo pronuncia come dentro una frase; poi si salta la parte prima del primo suono.
			ids, n = self._ids(", " + fonemi)
			primo = self._primo_suono(ids)
			vocali = set()
			for c in "aeiouɛɔəˈˌ":
				vocali.update(self.mappa.get(c, []))
			# davanti a una consonante si tengono 3 fotogrammi (la chiusura prima dello scoppio),
			# davanti a una vocale solo 1, se no resta un piccolo "d" della virgola
			indietro = 1 if ids[primo] in vocali else 3
		ingressi = {
			"input": np.array([ids], dtype=np.int64),
			"input_lengths": np.array([len(ids)], dtype=np.int64),
			"scales": np.array([PIPER_NOISE, 1.0 / max(0.1, velocita), PIPER_NOISE_W], dtype=np.float32),
		}
		post = _Rifinitura(self.guadagno, self.eq)
		if self.enc is None:
			audio = self._esegui(self.sessione, ingressi).ravel().astype(np.float32)
			out = post.pezzo(audio, ultimo=True)
			if len(out):
				yield out
			return
		if self.avvio_pausa:
			z, durate = self._esegui_tutto(self.enc, ingressi)
			# fotogrammi prima del primo suono vero (un fotogramma = 256 campioni, circa 12 ms)
			salta = max(0, int(durate.ravel()[:primo].sum()) - indietro)
		else:
			z = self._esegui(self.enc, ingressi)
		tot = z.shape[2]
		s = min(salta, max(0, tot - 1))
		passo = self.PRIMO
		while s < tot:
			e = min(tot, s + passo)
			if tot - e < self.BLOCCO // 2:
				e = tot  # l'ultimo pezzo piccolo si unisce a questo
			a = max(0, s - self.MARGINE)
			b = min(tot, e + self.MARGINE)
			onda = self._esegui(self.dec, {self._nome_z: np.ascontiguousarray(z[:, :, a:b])}).ravel()
			onda = onda[(s - a) * self.SALTO:(e - a) * self.SALTO].astype(np.float32)
			out = post.pezzo(onda, ultimo=(e >= tot))
			if len(out):
				yield out
			s = e
			passo = self.BLOCCO

	def genera_fonemi(self, fonemi, voce=None, velocita=1.0):
		"""Audio float32 a 22050 Hz di una frase intera (`voce` non serve)."""
		pezzi = list(self.genera_flusso(fonemi, velocita))
		if not pezzi:
			return np.zeros(0, np.float32)
		return np.concatenate(pezzi)


class Equalizzatore:
	"""Filtro FIR applicato pezzo per pezzo: lo stato (gli ultimi campioni) passa da un pezzo
	al successivo, quindi il risultato è identico a quello sulla frase intera."""

	def __init__(self, taps):
		self.h = np.asarray(taps, np.float32)
		self.coda = np.zeros(len(self.h) - 1, np.float32)

	def elabora(self, x):
		x = np.asarray(x, np.float32)
		if not len(x):
			return x
		y = np.convolve(np.concatenate([self.coda, x]), self.h, mode="valid").astype(np.float32)
		n = len(self.h) - 1
		self.coda = np.concatenate([self.coda, x])[-n:] if n else self.coda
		return y


def equalizza(audio, taps):
	"""Equalizzatore su un audio intero (banca dei caratteri): nessun ritardo, coda inclusa."""
	if taps is None or not len(audio):
		return audio
	return np.convolve(np.asarray(audio, np.float32), np.asarray(taps, np.float32))[:len(audio) + len(taps) - 1].astype(np.float32)


class _Rifinitura:
	"""Volume comune, equalizzatore della voce, limitatore, taglio del silenzio iniziale e finale
	e pause interne accorciate, fatto pezzo per pezzo durante la generazione."""

	def __init__(self, guadagno, eq=None):
		self.guadagno = guadagno
		self.eq = Equalizzatore(eq) if eq is not None and len(eq) else None
		self.limitatore = Limitatore()
		self.iniziato = False
		self.riserva = np.zeros(0, np.float32)  # coda trattenuta: potrebbe essere silenzio finale

	def pezzo(self, onda, ultimo):
		g = self.guadagno
		if g is None:
			# voce senza livello misurato: volume dal picco del pezzo (come le versioni precedenti)
			p = float(np.max(np.abs(onda))) if len(onda) else 0.0
			g = self.guadagno = (0.9 / p) if p > 1e-6 else 1.0
		if self.eq is not None:
			onda = self.eq.elabora(onda)
		a = self.limitatore.elabora(onda * np.float32(g), ultimo)
		if not self.iniziato:
			attivo = np.flatnonzero(np.abs(a) > SOGLIA)
			if not len(attivo):
				return a[:0]
			a = a[max(0, attivo[0] - 110):].copy()
			n = min(66, len(a) // 2)
			if n > 1:
				a[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
			self.iniziato = True
		if self.riserva.size:
			a = np.concatenate([self.riserva, a])
			self.riserva = np.zeros(0, np.float32)
		if ultimo:
			return comprimi_pause(taglia_coda(a))
		# si trattiene il silenzio in fondo al pezzo: se la frase finisce lì, va tolto
		voce = np.flatnonzero(np.abs(a) > SOGLIA_CODA)
		fine = (voce[-1] + 1) if len(voce) else 0
		self.riserva = a[fine:]
		return comprimi_pause(a[:fine])


SOGLIA = 0.01


SOGLIA_CODA = 0.004  # la fine di una parola si spegne piano: soglia più bassa per non tagliarla


def taglia_coda(audio, dopo=1100, sfuma_coda=220):
	"""Toglie il silenzio finale (restano 50 ms, con sfumatura)."""
	coda = np.flatnonzero(np.abs(audio) > SOGLIA_CODA)
	if not len(coda):
		return audio[:0]
	a = audio[:coda[-1] + dopo].copy()
	n = min(sfuma_coda, len(a) // 2)
	if n > 1:
		a[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
	return a


def taglia_silenzi(audio, prima=110, dopo=1100, sfuma=66, sfuma_coda=220):
	"""Toglie il silenzio iniziale e finale (restano 5 ms prima e 50 ms dopo, con sfumature)."""
	attivo = np.flatnonzero(np.abs(audio) > SOGLIA)
	if not len(attivo):
		return audio[:0]
	coda = np.flatnonzero(np.abs(audio) > SOGLIA_CODA)
	fine = max(attivo[-1], coda[-1])
	a = audio[max(0, attivo[0] - prima):fine + dopo].copy()
	n = min(sfuma, len(a) // 2)
	if n > 1:
		a[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
	n = min(sfuma_coda, len(a) // 2)
	if n > 1:
		a[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
	return a


def comprimi_pause(audio, massimo=0.14, finestra=240):
	"""Accorcia le pause interne più lunghe di `massimo` secondi."""
	n = len(audio) // finestra
	if n < 3:
		return audio
	energia = np.abs(audio[:n * finestra]).reshape(n, finestra).max(axis=1)
	muto = energia < SOGLIA
	max_f = int(massimo * FREQUENZA / finestra)
	pezzi = []
	pos = 0
	i = 0
	while i < n:
		if not muto[i]:
			i += 1
			continue
		j = i
		while j < n and muto[j]:
			j += 1
		if j - i > max_f and i > 0 and j < n:
			# si tiene metà della pausa massima all'inizio e metà alla fine
			meta = max_f // 2
			pezzi.append(audio[pos:(i + meta) * finestra])
			pos = (j - (max_f - meta)) * finestra
		i = j
	if not pezzi:
		return audio
	pezzi.append(audio[pos:])
	return np.concatenate(pezzi)
