# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - processo di sintesi avviato dal driver di NVDA
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Il driver avvia questo programma con il Python incluso nel componente e
gli manda i comandi sullo standard input (vedi protocollo.py).
Così un eventuale errore della sintesi non può bloccare NVDA."""
import hashlib
import json
import os
import queue
import struct
import sys
import threading
import time
import traceback

QUI = os.path.dirname(os.path.abspath(__file__))
if QUI not in sys.path:
	sys.path.insert(0, QUI)

import numpy as np  # noqa: E402

import protocollo as P  # noqa: E402
from audio import Elaboratore, FREQUENZA  # noqa: E402
from pronuncia import nome_carattere as _nome  # noqa: E402,F401
from cache import Cache, chiave, a_int16, a_float  # noqa: E402
from espeak import ESpeak  # noqa: E402
from pronuncia import Fonemizzatore, nome_carattere  # noqa: E402
import pronuncia as _P  # noqa: E402


def _lessico_android():
	# parole aggiunte per Android (lessico_android.tsv), caricate dopo lessico_it.tsv con la stessa
	# precedenza dell'app Android (ponte.py): i due prodotti pronunciano allo stesso modo
	percorso = os.path.join(QUI, "lessico_android.tsv")
	if os.path.exists(percorso):
		_P.LESSICO.update(_P.carica_lessico(percorso))


_lessico_android()
import sistema  # noqa: E402
import banca  # noqa: E402
from tono import cambia_tono  # noqa: E402

VERSIONE = "0.4.0"
VOCE_PREDEFINITA = "francesca"


def voci_predefinite():
	"""Le voci incluse nel componente (voci/<id>), se il driver non manda l'elenco delle voci installate."""
	from_voci = os.path.join(os.path.dirname(QUI), "voci")
	out = {}
	try:
		nomi = sorted(os.listdir(from_voci))
	except OSError:
		return out
	for nome in nomi:
		cartella = os.path.join(from_voci, nome)
		try:
			with open(os.path.join(cartella, "voce.json"), encoding="utf-8-sig") as f:
				info = json.load(f)
			base = os.path.join(cartella, info["modello"])
		except (OSError, ValueError, KeyError, TypeError):
			continue
		if esiste_voce(base):
			banca = os.path.join(cartella, info.get("banca") or (info["id"] + ".bin"))
			out[info["id"]] = {"modello": base, "banca": banca if os.path.isfile(banca) else None, "livelli": cartella}
	return out
# frasi di prova all'avvio: preparano la memoria per tutte le misure dei pezzi
PROVE_RISCALDAMENTO = ("tʃˈao", "kazˈɛlla di kontrˈɔllo",
	"il dokumˈɛnto ke ˈai apˈɛrto kontjˈɛne trˈe kapitˈɔli, dˈue tabˈɛlle e un ˈindit͡ʃe analˈitiko allˈa fˈine.")
ATTESA_PRIMA_DI_PREPARARE = 1.5  # secondi di silenzio prima di preparare parole in cache
PREPARATE_PER_GIRO = 3
# pause aggiunte tra un pezzo e l'altro (secondi, a velocità normale)
# 0.8.9: dopo . ! ? … la pausa è un po' più lunga della virgola
# (50 ms di coda della frase + questa pausa: circa 0,27 s in tutto)
PAUSA_FRASE = 0.22   # dopo . ! ? …
PAUSA_MEDIA = 0.05   # dopo ; :
PAUSA_VIRGOLA = 0.03
# Cambio di tono chiesto da NVDA (scala 0-100) -> semitoni. Con il valore di base di NVDA per le
# maiuscole (30) la lettera sale di circa 6,6 semitoni (il valore si può fissare per
# ogni voce nel suo .onnx.json, "maiuscole_semitoni_per_punto"): si sente subito, e siccome il timbro resta
# quello della voce (tono.py) non diventa una voce da bambina.
SEMITONI_PER_PUNTO = 0.22
MAX_SEMITONI = 10.0


def semitoni(delta, per_punto=None):
	f = SEMITONI_PER_PUNTO if per_punto is None else per_punto
	return max(-MAX_SEMITONI, min(MAX_SEMITONI, float(delta) * f))


def esiste_voce(base):
	"""Vero se c'è il modello della voce, intero (.onnx) o diviso in due metà."""
	return os.path.isfile(base + ".onnx") or (
		os.path.isfile(base + ".enc.onnx") and os.path.isfile(base + ".dec.onnx"))


def fattore_velocita(vel, boost):
	"""Da 0-100 al fattore di velocità.
	Normale: 0.48x - 1.15x (a 50) - 2.76x. Con l'aumento di velocità: 2x - 3.7x (a 50) - 7x."""
	vel = max(0, min(100, vel))
	if boost:
		return 2.0 * 3.5 ** (vel / 100.0)
	return 1.15 * 2.4 ** ((vel - 50) / 50.0)


def fattore_tono(tono):
	"""Da 0-100 a un fattore di tono: mezza ottava in giù o in su (6 semitoni)."""
	tono = max(0, min(100, tono))
	return 2.0 ** (((tono - 50) / 50.0) * 0.5)


def velocita_modello(f):
	"""Parte della velocità affidata al modello (suona più naturale e si calcola prima); il resto lo fa Sonic."""
	return max(0.8, min(1.5, f))


def _n_fonemi(parola):
	return sum(1 for c in parola if c.isalpha() or c in "ɛɔʃʒɲʎ")


def pezzi_rapidi(fonemi):
	"""Primo pezzo minimo di una frase (1-3 parole, almeno ~8 suoni o fino alla prima
	virgola), perché la voce parta subito; poi il resto della frase intero. L'onda di
	ogni pezzo esce già a pezzi mentre viene calcolata, quindi il resto non ha bisogno
	di altre divisioni e conserva la sua intonazione."""
	parole = fonemi.split(" ")
	if len(parole) <= 3:
		return [fonemi]
	i = 0
	suoni = 0
	while i < len(parole) and i < 3:
		suoni += _n_fonemi(parole[i])
		i += 1
		if parole[i - 1].endswith(",") or suoni >= 8:
			break
	return [" ".join(parole[:i]), " ".join(parole[i:])]


def pausa_dopo(fonemi):
	f = fonemi.rstrip()
	if not f:
		return 0.0
	c = f[-1]
	if c in ".!?…":
		return PAUSA_FRASE
	if c in ";:":
		return PAUSA_MEDIA
	if c == ",":
		return PAUSA_VIRGOLA
	return 0.0


class Servizio:
	def __init__(self):
		self.uscita = sys.stdout.buffer
		self._lock_uscita = threading.Lock()
		self.coda = queue.Queue()
		self.annullata = -1
		self.motore = None
		self.modello_pronto = threading.Event()
		self.errore_modello = None
		self.motori = {}
		self._lock_motori = threading.Lock()
		self.cache = {}
		self.banche = {}
		self.st_maiuscole = {}  # semitoni per punto del cambio di tono, per voce (dal .onnx.json)
		self.nome_voce = None
		self.voci = {}
		self.riscaldando = False
		self.parole = []
		self.ultima_attivita = time.monotonic()

	# --- uscita ---
	def manda(self, tipo, gen=0, dati=b""):
		with self._lock_uscita:
			self.uscita.write(P.codifica_pacchetto(tipo, gen, dati))
			self.uscita.flush()

	def registro(self, testo):
		self.manda(P.REGISTRO, 0, testo.encode("utf-8"))

	# --- avvio ---
	def avvia(self, cmd):
		t0 = time.perf_counter()
		self.info_sistema = sistema.prepara_processo()
		self.espeak = ESpeak(cmd["espeak"], cmd["espeak_dati"])
		self.fon = Fonemizzatore(self.espeak.trascrivi)
		self.elab = Elaboratore(cmd.get("sonic"))
		self.cartella_utente = cmd.get("cache_utente")
		voci = cmd.get("voci")
		self.voci = dict(voci) if isinstance(voci, dict) and voci else voci_predefinite()
		self.registro("voci: %s" % ", ".join(sorted(self.voci)))
		self.thread = int(cmd.get("thread") or sistema.thread_consigliati())
		h = hashlib.sha1(VERSIONE.encode("ascii"))
		for nome in ("lessico_it.tsv", "lessico_android.tsv", "accenti_it.tsv", "inglese_it.tsv", "caratteri_it.tsv", "pronuncia.py", "omografi.py", "numeri_it.py", "sintesi.py", "banca.py"):
			with open(os.path.join(QUI, nome), "rb") as f:
				h.update(f.read())
		self._impronta_pronuncia = h
		self.parole = []
		for nome in ("parole_ui.txt", "parole_frequenti.txt"):
			try:
				with open(os.path.join(QUI, nome), encoding="utf-8") as f:
					self.parole += [r.strip() for r in f if r.strip() and not r.startswith("#")]
			except OSError:
				pass
		self._pulisci_cache_vecchie()
		self.cambia_voce(cmd.get("voce") or VOCE_PREDEFINITA)
		threading.Thread(target=self._carica_modello, name="caricamento", daemon=True).start()
		info = {
			"espeak": self.espeak.versione(),
			"sonic": self.elab.sonic is not None,
			"thread": self.thread,
			"sistema": self.info_sistema,
			"ms": round((time.perf_counter() - t0) * 1000),
		}
		self.manda(P.PRONTO, 0, json.dumps(info).encode("utf-8"))

	def _carica_modello(self):
		"""Carica il motore della voce corrente (all'avvio, in un altro thread)."""
		try:
			self._motore_per(self.nome_voce)
			# se nel frattempo la voce è cambiata si carica anche il motore giusto
			self._motore_per(self.nome_voce)
		finally:
			self.modello_pronto.set()

	def _pulisci_cache_vecchie(self):
		if not self.cartella_utente:
			return
		"""Toglie le cache delle voci delle versioni precedenti, che non ci sono più."""
		try:
			nomi = os.listdir(self.cartella_utente)
		except OSError:
			return
		for nome in nomi:
			radice, est = os.path.splitext(nome)
			if est == ".bin" and radice not in self.voci:
				try:
					os.remove(os.path.join(self.cartella_utente, nome))
				except OSError:
					pass

	def _motore_per(self, nome):
		"""Il motore della voce `nome` (un modello Piper per voce); lo carica se manca."""
		with self._lock_motori:
			m = self.motori.get(nome)
			if m is None:
				t0 = time.perf_counter()
				try:
					from sintesi import MotorePiper
					from sintesi import livello_voce
					v = self.voci[nome]
					base = v["modello"]
					m = MotorePiper(base + ".onnx", base + ".onnx.json", self.fon, self.thread,
						guadagno=livello_voce(v["livelli"], nome))
					t1 = time.perf_counter()
					# esecuzioni a vuoto di lunghezze diverse: le prime chiamate preparano la memoria
					for prova in PROVE_RISCALDAMENTO:
						m.genera_fonemi(prova, None)
					self.registro("motore %s pronto in %d ms (riscaldamento %d ms, a pezzi: %s)" % (
						nome, (time.perf_counter() - t0) * 1000, (time.perf_counter() - t1) * 1000, m.a_pezzi))
					self.motori[nome] = m
				except Exception:
					self.errore_modello = traceback.format_exc()
					self.registro("errore nel caricamento del motore %s:\n%s" % (nome, self.errore_modello))
					m = None
		if nome == self.nome_voce:
			self.motore = m
		return m

	def cambia_voce(self, nome):
		if nome not in self.voci:
			self.registro("voce sconosciuta: %s" % nome)
			if self.nome_voce is not None:
				return
			nome = VOCE_PREDEFINITA
			if nome not in self.voci:
				return
		v = self.voci[nome]
		base = v["modello"]
		if not esiste_voce(base):
			self.registro("voce mancante: %s" % nome)
			return
		if nome not in self.cache:
			h = self._impronta_pronuncia.copy()
			with open(base + ".onnx.json", "rb") as f:
				h.update(f.read())
			for est in (".onnx", ".enc.onnx", ".dec.onnx"):
				if os.path.isfile(base + est):
					h.update((est + str(os.path.getsize(base + est))).encode("ascii"))
			try:
				with open(os.path.join(v["livelli"], "livelli.json"), "rb") as f:
					h.update(f.read())
			except OSError:
				pass
			versione = VERSIONE + "|" + h.hexdigest()[:16]
			utente = os.path.join(self.cartella_utente, nome + ".bin") if self.cartella_utente else None
			# cache già pronta, fornita insieme alla voce (facoltativa): voci/<id>/cache.bin
			self.cache[nome] = Cache(os.path.join(v["livelli"], "cache.bin"), utente, versione, max_memoria=1000)
		if nome not in self.banche:
			self.banche[nome] = banca.carica(v["banca"]) if v.get("banca") else {}
			try:
				with open(base + ".onnx.json", encoding="utf-8") as f:
					self.st_maiuscole[nome] = float(json.load(f)["maiuscole_semitoni_per_punto"])
			except (OSError, ValueError, KeyError, TypeError):
				self.st_maiuscole[nome] = None
		self.nome_voce = nome
		if self.modello_pronto.is_set():
			self.motore = self.motori.get(nome)
			if self.motore is None:
				self._motore_per(nome)

	def aggiorna_voci(self, voci):
		"""Nuovo elenco delle voci installate (voce aggiunta, aggiornata o tolta mentre NVDA è
		in funzione): si dimenticano i motori delle voci cambiate, che si ricaricano quando servono."""
		nuove = dict(voci) if isinstance(voci, dict) and voci else voci_predefinite()
		with self._lock_motori:
			for nome in set(self.motori) | set(self.cache) | set(self.banche):
				if nuove.get(nome) != self.voci.get(nome):
					self.motori.pop(nome, None)
					self.cache.pop(nome, None)
					self.banche.pop(nome, None)
					self.st_maiuscole.pop(nome, None)
			self.voci = nuove
		self.registro("voci: %s" % ", ".join(sorted(self.voci)))
		corrente = self.nome_voce
		if corrente not in self.motori or corrente not in self.cache:
			self.nome_voce = None
			self.motore = None
			self.cambia_voce(corrente if corrente in self.voci else VOCE_PREDEFINITA)

	def velocita_voce(self, nome):
		"""Fattore di velocità della voce (1.0 se manca o non è valido)."""
		try:
			v = float((self.voci.get(nome) or {}).get("velocita", 1.0))
		except (TypeError, ValueError, AttributeError):
			return 1.0
		return v if 0.5 <= v <= 2.0 else 1.0

	def voce(self):
		return None  # le voci Piper non usano un vettore di stile

	# --- comandi in arrivo ---
	def leggi_comandi(self):
		ingresso = sys.stdin.buffer
		while True:
			try:
				cmd = P.leggi_comando(ingresso)
			except Exception:
				cmd = None
			if cmd is None:
				self.coda.put(None)
				return
			tipo = cmd.get("cmd")
			if tipo == "annulla":
				self.annullata = max(self.annullata, cmd.get("gen", 0))
				if self.motore is not None:
					self.motore.annulla()
			elif tipo == "esci":
				self.coda.put(None)
				return
			else:
				if tipo == "parla" and self.riscaldando and self.motore is not None:
					self.motore.annulla()
				self.ultima_attivita = time.monotonic()
				self.coda.put(cmd)

	# --- lavoro ---
	def esegui(self):
		threading.Thread(target=self.leggi_comandi, name="comandi", daemon=True).start()
		while True:
			try:
				cmd = self.coda.get(timeout=0.25)
			except queue.Empty:
				self._prepara_parola()
				continue
			if cmd is None:
				return
			try:
				if cmd["cmd"] == "voce":
					self.cambia_voce(cmd["nome"])
				elif cmd["cmd"] == "voci":
					self.aggiorna_voci(cmd.get("voci"))
				elif cmd["cmd"] == "parla":
					self.parla(cmd)
			except Exception:
				self.registro("errore:\n" + traceback.format_exc())
				if cmd.get("cmd") == "parla":
					self.manda(P.FINE, cmd.get("gen", 0))
			self.ultima_attivita = time.monotonic()

	def _annullata(self, gen):
		return gen <= self.annullata

	def _attendi_modello(self, gen):
		while not self.modello_pronto.wait(0.05):
			if self._annullata(gen):
				return False
		return self.motore is not None

	@staticmethod
	def gruppi(elementi):
		"""Unisce i testi consecutivi con lo stesso tono (non in modo carattere) in gruppi:
		{"g": [testi], "p": tono, "d": variazione}; gli altri elementi restano come sono."""
		out = []
		for el in elementi:
			if "t" in el and not el.get("c"):
				ultimo = out[-1] if out else None
				if ultimo is not None and "g" in ultimo and ultimo["p"] == el.get("p") and ultimo.get("d", 0) == el.get("d", 0):
					ultimo["g"].append(el["t"])
				else:
					out.append({"g": [el["t"]], "p": el.get("p"), "d": el.get("d", 0)})
			else:
				out.append(el)
		return out

	def parla(self, cmd):
		from sintesi import Annullato
		gen = cmd["gen"]
		if self._annullata(gen):
			return
		if cmd.get("voce") and cmd["voce"] != self.nome_voce:
			self.cambia_voce(cmd["voce"])
		cache = self.cache[self.nome_voce]
		# fattore della voce (voce.json "fattore_velocita"): alla stessa impostazione tutte le voci
		# parlano al passo di Francesca; vale per frasi, parole in cache e lettere della banca
		f = fattore_velocita(cmd.get("vel", 50), cmd.get("boost", False)) * self.velocita_voce(self.nome_voce)
		volume = max(0, min(100, cmd.get("volume", 100))) / 100.0
		tono_base = cmd.get("tono", 50)
		stato = {"urgente": bool(cmd.get("urgente", True)), "inizio": True}
		try:
			for el in self.gruppi(cmd.get("elementi", ())):
				if self._annullata(gen):
					return
				if "i" in el:
					self.manda(P.INDICE, gen, struct.pack("<i", el["i"]))
				elif "b" in el:
					n = int(FREQUENZA * el["b"] / 1000.0)
					if n > 0:
						self.manda(P.AUDIO, gen, bytes(2 * n))
				elif "t" in el or "g" in el:
					tono = fattore_tono(tono_base if el.get("p") is None else el["p"])
					if "t" in el:
						sorgente = self._audio_carattere(el["t"], f, cache, gen)
					else:
						sorgente = self._audio_gruppo(el["g"], f, cache, gen, stato)
					if el.get("d"):
						sorgente = self._con_tono(sorgente, semitoni(el["d"], self.st_maiuscole.get(self.nome_voce)))
					flusso = None
					try:
						for audio, vel_modello, fine in sorgente:
							if self._annullata(gen):
								return
							if flusso is None:
								flusso = self.elab.flusso(f / vel_modello, tono, volume)
							pcm = flusso.scrivi(audio, fine)
							if fine:
								flusso = None
							if pcm:
								self.manda(P.AUDIO, gen, pcm)
							stato["inizio"] = False
					finally:
						if flusso is not None:
							flusso.chiudi()
		except Annullato:
			return
		if not self._annullata(gen):
			self.manda(P.FINE, gen)

	@staticmethod
	def _con_tono(sorgente, st):
		"""Testi con un cambio di tono di NVDA (maiuscole): sono brevi, si raccolgono interi
		e si alza il tono conservando il timbro; la pausa finale resta com'è."""
		pezzi, vm = [], 1.0
		for audio, vm, fine in sorgente:
			pezzi.append(audio)
		if not pezzi:
			return
		a = np.concatenate(pezzi)
		voce = np.flatnonzero(np.abs(a) > 1e-4)
		fine = (voce[-1] + 1) if len(voce) else len(a)
		yield np.concatenate([cambia_tono(a[:fine], st), a[fine:]]), vm, True

	def _audio_carattere(self, testo, f, cache, gen):
		if len(testo) == 1:
			b = self.banche.get(self.nome_voce, {}).get(testo.lower())
			if b is not None:
				yield a_float(b), 1.0, True
				return
			a = cache.cerca(chiave(testo.lower(), True))
			if a is not None:
				yield a_float(a), 1.0, True
				return
			testo = nome_carattere(testo)
			yield from self._sintetizza(testo, f, cache, gen, False, normalizzato=True)
		else:
			yield from self._audio_gruppo([testo], f, cache, gen, {"urgente": True, "inizio": True})

	def _audio_gruppo(self, testi, f, cache, gen, stato):
		"""Audio per testi consecutivi. Prima si cerca il gruppo intero in cache; nella
		navigazione (richiesta urgente) si usano anche i singoli pezzi già pronti,
		così "Salva pulsante" parte subito se "pulsante" o "Salva" sono in cache."""
		testi = [t for t in testi if t and t.strip()]
		if not testi:
			return
		tutto = " ".join(testi)
		a = cache.cerca(chiave(tutto))
		if a is not None:
			yield a_float(a), 1.0, True
			return
		if not stato["urgente"] or len(testi) == 1:
			yield from self._sintetizza(tutto, f, cache, gen, stato["urgente"] and stato["inizio"])
			return
		i = 0
		while i < len(testi):
			trovato = None
			for j in range(len(testi), i, -1):
				a = cache.cerca(chiave(" ".join(testi[i:j])))
				if a is not None:
					trovato = (j, a)
					break
			if trovato is not None:
				i, a = trovato
				yield a_float(a), 1.0, True
				stato["inizio"] = False
				continue
			# testi non in cache fino al prossimo pezzo pronto: si sintetizzano insieme
			m = i + 1
			while m < len(testi) and cache.cerca(chiave(testi[m])) is None:
				m += 1
			yield from self._sintetizza(" ".join(testi[i:m]), f, cache, gen, stato["inizio"])
			stato["inizio"] = False
			i = m

	def _sintetizza(self, testo, f, cache, gen, rapido, normalizzato=False):
		"""Genera (audio float32, velocità usata dal modello) per un testo non in cache."""
		k = chiave(testo)
		if not self._attendi_modello(gen):
			return
		# il fattore della voce lo fa tutto Sonic (lineare e uguale a ogni velocità); al modello va
		# la stessa velocità che avrebbe Francesca, così il timbro e la naturalezza non cambiano
		vm = velocita_modello(f / self.velocita_voce(self.nome_voce))
		k_vel = k if (k is None or abs(vm - 1.0) < 1e-3) else k + "@%.2f" % vm
		if k_vel != k:
			a = cache.cerca(k_vel)
			if a is not None:
				yield a_float(a), vm, True
				return
		fonemi = self.fon.fonemi(testo, normalizzato=normalizzato)
		frasi = self.motore.frasi(fonemi)
		pezzi = []
		for n, fr in enumerate(frasi):
			if rapido and n == 0:
				rp = pezzi_rapidi(fr)
				pezzi += [(p, j < len(rp) - 1) for j, p in enumerate(rp)]
			else:
				pezzi.append((fr, False))
		ultimo = len(pezzi) - 1
		for i, (pz, interno) in enumerate(pezzi):
			raccolti = [] if (k_vel is not None and len(pezzi) == 1) else None
			# l'onda arriva a pezzi: si consegna ognuno appena pronto
			qualcosa = False
			for onda in self.motore.genera_flusso(pz, vm):
				qualcosa = True
				if raccolti is not None:
					raccolti.append(onda)
				yield onda, vm, False
			if not qualcosa:
				continue
			if raccolti:
				cache.ricorda(k_vel, a_int16(np.concatenate(raccolti)))
			coda = np.zeros(0, np.float32)
			if not interno:
				pausa = pausa_dopo(pz)
				# anche in fondo all'ultimo pezzo, se la frase finisce con . ! ? …
				if pausa > 0 and (i < ultimo or pz.rstrip()[-1:] in ".!?…"):
					coda = np.zeros(int(pausa * FREQUENZA / vm), np.float32)
			yield coda, vm, True

	def _prepara_parola(self):
		"""Nei momenti di pausa prepara l'audio delle parole più comuni, salvandolo per le volte successive."""
		if not self.modello_pronto.is_set() or self.motore is None or not self.parole:
			return
		if time.monotonic() - self.ultima_attivita < ATTESA_PRIMA_DI_PREPARARE:
			return
		from sintesi import Annullato
		cache = self.cache[self.nome_voce]
		if not cache.file_utente:
			return
		fatte = 0
		for p in self.parole:
			k = chiave(p)
			if k is None or cache.contiene(k):
				continue
			if not self.coda.empty():
				return
			self.riscaldando = True
			try:
				audio = self.motore.genera_fonemi(self.fon.fonemi(p), self.voce(), 1.0)
			except Annullato:
				return
			except Exception:
				# una parola che non si riesce a preparare non deve fermare la sintesi
				self.registro("parola non preparata %r:\n%s" % (p, traceback.format_exc()))
				self.parole = [x for x in self.parole if x != p]
				return
			finally:
				self.riscaldando = False
			cache.salva_utente(k, a_int16(audio))
			fatte += 1
			if fatte >= PREPARATE_PER_GIRO:
				return  # torna a controllare la coda


def main():
	s = Servizio()
	cmd = P.leggi_comando(sys.stdin.buffer)
	if not cmd or cmd.get("cmd") != "avvia":
		return 1
	try:
		s.avvia(cmd)
	except Exception:
		s.manda(P.ERRORE, 0, traceback.format_exc().encode("utf-8"))
		return 1
	s.esegui()
	return 0


if __name__ == "__main__":
	sys.exit(main())
