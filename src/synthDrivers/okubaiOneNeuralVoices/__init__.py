# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - driver di sintesi vocale per NVDA
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Voci neurali italiane che funzionano offline. Sono incluse Francesca (predefinita), Carlo ed Elena; altre voci si potranno
aggiungere in futuro mettendo la loro cartella in voci/ (vedi voci.py).

La sintesi avviene in un processo separato (motore/servizio.py, eseguito con il
Python incluso nel componente): NVDA resta reattivo e non carica nel proprio
processo le librerie del modello."""
import os
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict

import config
import globalVars
import nvwave
from logHandler import log
from speech.commands import (
	BreakCommand,
	CharacterModeCommand,
	IndexCommand,
	LangChangeCommand,
	PitchCommand,
)
from synthDriverHandler import (
	SynthDriver as _SynthDriverBase,
	VoiceInfo,
	synthDoneSpeaking,
	synthIndexReached,
)

from .motore import protocollo as P
from . import voci as V

QUI = os.path.dirname(os.path.abspath(__file__))
MOTORE = os.path.join(QUI, "motore")
PYTHON = os.path.join(QUI, "python", "python.exe")
SERVIZIO = os.path.join(MOTORE, "servizio.py")
FREQUENZA = 22050  # la frequenza delle voci: l'audio arriva così com'è, senza ricampionamento

VOCE_PREDEFINITA = "francesca"
CARTELLA_VOCI = os.path.join(QUI, V.CARTELLA_VOCI)
NOME_CARTELLA_CONFIG = "okubaiOneNeuralVoices"  # dentro la cartella di configurazione di NVDA


def _cartella_config():
	"""La cartella di questo componente dentro la configurazione di NVDA; None nelle
	schermate protette di Windows."""
	args = getattr(globalVars, "appArgs", None)
	if args is None or getattr(args, "secure", False) or not getattr(args, "configPath", None):
		return None
	return os.path.join(args.configPath, NOME_CARTELLA_CONFIG)


def cartella_voci_utente():
	"""Dove si possono aggiungere voci nuove senza reinstallare il componente:
	<configurazione di NVDA>/okubaiOneNeuralVoices/voci/<id>."""
	c = _cartella_config()
	return os.path.join(c, "voci") if c else None


def radici_pacchetti_voce():
	"""Le cartelle delle voci dei pacchetti voce installati e attivi (componenti aggiuntivi separati,
	"Okubai.One Neural Voices - Voce ..."). Se addonHandler non risponde si guarda la cartella dei
	componenti che contiene questo."""
	try:
		import addonHandler
		return V.radici_pacchetti(list(addonHandler.getAvailableAddons()))
	except Exception:
		log.debugWarning("Okubai.One Neural Voices: addonHandler non disponibile, cerco i pacchetti voce nella cartella", exc_info=True)
	# synthDrivers/okubaiOneNeuralVoices -> <componente> -> addons
	return V.radici_pacchetti_da_cartella(os.path.dirname(os.path.dirname(os.path.dirname(QUI))))


def _trova_voci():
	"""Le voci incluse nel componente, quelle dei pacchetti voce e quelle aggiunte dall'utente."""
	return V.trova_voci(CARTELLA_VOCI, *radici_pacchetti_voce(), cartella_voci_utente())


ATTESA_AVVIO = 15.0  # secondi
# Se resta meno di così da ascoltare, la nuova frase si divide in pezzi brevi per partire subito.
MARGINE_URGENZA = 0.6  # secondi
CREATE_NO_WINDOW = 0x08000000
ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000


# Messaggio "cap %s" di NVDA (la traduzione italiana lo lascia "cap"): la voce dice "maiuscola".
# Solo quando è proprio il messaggio di NVDA ("cap " seguito dalla lettera da compitare), non per
# esempio l'etichetta "CAP" di un modulo.
MESSAGGIO_CAP = "cap "


def _percorso_espeak():
	return os.path.join(globalVars.appDir, "synthDrivers", "espeak.dll")


def _percorso_sonic():
	p = os.path.join(globalVars.appDir, "synthDrivers", "sonic.dll")
	return p if os.path.isfile(p) else None


def _cartella_cache():
	c = _cartella_config()
	return os.path.join(c, "cache") if c else None


class SynthDriver(_SynthDriverBase):
	name = "okubaiOneNeuralVoices"
	description = "Okubai.One Neural Voices"

	supportedSettings = (
		_SynthDriverBase.VoiceSetting(),
		_SynthDriverBase.RateSetting(),
		_SynthDriverBase.RateBoostSetting(),
		_SynthDriverBase.PitchSetting(),
		_SynthDriverBase.VolumeSetting(),
	)
	supportedCommands = {
		IndexCommand,
		CharacterModeCommand,
		BreakCommand,
		PitchCommand,
		LangChangeCommand,
	}
	supportedNotifications = {synthIndexReached, synthDoneSpeaking}

	@classmethod
	def check(cls):
		return bool(_trova_voci()) and all(os.path.isfile(p) for p in (PYTHON, SERVIZIO, _percorso_espeak()))

	def __init__(self):
		super().__init__()
		self._voce = VOCE_PREDEFINITA
		self._rate = 50
		self._pitch = 50
		self._volume = 100
		self._rateBoost = False
		self._gen = 1
		self._attese = 0  # richieste di lettura senza risposta nella generazione corrente
		self._fine_prevista = 0.0  # quando finirà, più o meno, l'audio già consegnato
		self._lock = threading.Lock()
		self._lock_scrittura = threading.Lock()
		self._processo = None
		self._file_errori = None
		self._lettore = None
		self._pronto = threading.Event()
		self._errore_avvio = None
		self._chiusura = False
		self._riavvii = []
		self._voci = _trova_voci()
		log.info("Okubai.One Neural Voices: voci trovate: %s" % ", ".join(self._voci))
		self._player = nvwave.WavePlayer(
			channels=1,
			samplesPerSec=FREQUENZA,
			bitsPerSample=16,
			outputDevice=config.conf["audio"]["outputDevice"],
		)
		self._avvia_processo()
		# NVDA deve preparare il testo in italiano anche nei documenti in altre lingue
		self._italiano = None
		try:
			from .italiano import Italiano
			self._italiano = Italiano(self)
			log.info("Okubai.One Neural Voices: lettura in italiano (%s)" % ", ".join(self._italiano.installa()))
		except Exception:
			log.error("Okubai.One Neural Voices: impossibile fissare la lingua italiana", exc_info=True)

	# --- processo di sintesi ---
	def _avvia_processo(self):
		self._pronto.clear()
		self._errore_avvio = None
		ambiente = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
		registro = os.path.join(tempfile.gettempdir(), "okubaiOneNeuralVoices.log")
		try:
			# si conserva il registro dei riavvii precedenti, ma senza farlo crescere troppo
			grande = os.path.isfile(registro) and os.path.getsize(registro) > 1000000
			self._file_errori = open(registro, "wb" if grande else "ab")
		except OSError:
			self._file_errori = subprocess.DEVNULL
		self._processo = subprocess.Popen(
			[PYTHON, "-X", "utf8", SERVIZIO],
			stdin=subprocess.PIPE,
			stdout=subprocess.PIPE,
			stderr=self._file_errori,
			cwd=MOTORE,
			env=ambiente,
			creationflags=(CREATE_NO_WINDOW | ABOVE_NORMAL_PRIORITY_CLASS) if os.name == "nt" else 0,
		)
		self._lettore = threading.Thread(
			target=self._leggi, args=(self._processo,), name="okubaiOneNeuralVoices.lettore", daemon=True
		)
		self._lettore.start()
		self._manda({
			"cmd": "avvia",
			"espeak": _percorso_espeak(),
			"espeak_dati": os.path.join(globalVars.appDir, "synthDrivers"),
			"sonic": _percorso_sonic(),
			"cache_utente": _cartella_cache(),
			"voce": self._voce,
			"voci": V.per_motore(self._voci),
		})
		if not self._pronto.wait(ATTESA_AVVIO) or self._errore_avvio:
			errore = self._errore_avvio or "nessuna risposta dal motore di sintesi"
			self._ferma_processo()
			raise RuntimeError("Okubai.One Neural Voices: " + errore)

	def _manda(self, comando):
		processo = self._processo
		if processo is None or processo.stdin is None:
			return False
		try:
			with self._lock_scrittura:
				processo.stdin.write(P.codifica_comando(comando))
				processo.stdin.flush()
			return True
		except (OSError, ValueError):
			return False

	def _ferma_processo(self):
		processo, self._processo = self._processo, None
		if processo is None:
			return
		try:
			with self._lock_scrittura:
				processo.stdin.write(P.codifica_comando({"cmd": "esci"}))
				processo.stdin.close()
		except (OSError, ValueError):
			pass
		try:
			processo.wait(2)
		except subprocess.TimeoutExpired:
			processo.kill()
		try:
			processo.stdout.close()
		except (OSError, ValueError, AttributeError):
			pass
		if self._file_errori not in (None, subprocess.DEVNULL):
			try:
				self._file_errori.close()
			except OSError:
				pass

	def _assicura_processo(self):
		"""Riavvia il motore se si è chiuso (al massimo tre volte al minuto)."""
		if self._processo is not None and self._processo.poll() is None:
			return True
		ora = time.monotonic()
		self._riavvii = [t for t in self._riavvii if ora - t < 60]
		if len(self._riavvii) >= 3:
			return False
		self._riavvii.append(ora)
		log.warning("Okubai.One Neural Voices: riavvio del motore di sintesi")
		try:
			self._ferma_processo()
			self._avvia_processo()
		except Exception:
			log.error("Okubai.One Neural Voices: il motore non riparte", exc_info=True)
			return False
		return True

	def _leggi(self, processo):
		flusso = processo.stdout
		while True:
			try:
				pacchetto = P.leggi_pacchetto(flusso)
			except Exception:
				pacchetto = None
			if pacchetto is None:
				break
			tipo, gen, dati = pacchetto
			try:
				self._gestisci(tipo, gen, dati)
			except Exception:
				log.error("Okubai.One Neural Voices: errore nella riproduzione", exc_info=True)
		if not self._chiusura and processo is self._processo:
			log.error("Okubai.One Neural Voices: il motore di sintesi si è chiuso (vedi %s)"
				% os.path.join(tempfile.gettempdir(), "okubaiOneNeuralVoices.log"))
			if not self._pronto.is_set():
				self._errore_avvio = "il motore di sintesi si è chiuso all'avvio"
				self._pronto.set()
			else:
				with self._lock:
					attese, self._attese = self._attese, 0
				if attese:
					synthDoneSpeaking.notify(synth=self)

	def _gestisci(self, tipo, gen, dati):
		if tipo == P.AUDIO:
			if gen != self._gen:
				return
			ora = time.monotonic()
			self._fine_prevista = max(ora, self._fine_prevista) + len(dati) / (2.0 * FREQUENZA)
			self._player.feed(dati)
			if gen != self._gen:
				# annullato mentre l'audio veniva consegnato
				self._player.stop()
		elif tipo == P.INDICE:
			if gen != self._gen:
				return
			indice = int.from_bytes(dati[:4], "little", signed=True)
			self._player.feed(None, 0, onDone=lambda i=indice: synthIndexReached.notify(synth=self, index=i))
		elif tipo == P.FINE:
			with self._lock:
				if gen != self._gen:
					return
				self._attese = max(0, self._attese - 1)
				ultimo = self._attese == 0
			if ultimo:
				self._player.idle()
				if gen == self._gen:
					synthDoneSpeaking.notify(synth=self)
		elif tipo == P.PRONTO:
			log.info("Okubai.One Neural Voices: motore avviato %s" % dati.decode("utf-8", "replace"))
			self._pronto.set()
		elif tipo == P.REGISTRO:
			log.debug("Okubai.One Neural Voices: " + dati.decode("utf-8", "replace"))
		elif tipo == P.ERRORE:
			testo = dati.decode("utf-8", "replace")
			log.error("Okubai.One Neural Voices: " + testo)
			if not self._pronto.is_set():
				self._errore_avvio = testo
				self._pronto.set()

	# --- lettura ---
	def _elementi(self, sequenza):
		"""Testi e comandi nel formato del motore. I testi restano separati come li manda
		NVDA (nome, ruolo, stato...): il motore li unisce o usa i pezzi già pronti in cache.

		Ogni testo porta "c" (modo carattere) e "d": la variazione di tono chiesta da NVDA
		(PitchCommand, per le maiuscole "Percentuale cambio di tono per le maiuscole", 30 di base),
		nella scala 0-100 di NVDA. Il motore la applica per intero con un cambio di tono che
		conserva il timbro della voce, quindi la maiuscola si sente chiaramente più alta
		senza diventare una voce da bambina."""
		elementi = []
		carattere = False
		delta = 0
		sequenza = list(sequenza)
		for n, voce in enumerate(sequenza):
			if isinstance(voce, str):
				if voce and not voce.isspace():
					testo = voce
					if voce == MESSAGGIO_CAP:
						# "cap " detto da NVDA prima della lettera maiuscola (Leggi cap prima delle maiuscole)
						dopo = next((x for x in sequenza[n + 1:] if isinstance(x, str)), "")
						if len(dopo) == 1 and dopo.isupper():
							testo = "maiùscola"
					elementi.append({"t": testo, "c": carattere, "p": self._pitch, "d": delta})
			elif isinstance(voce, IndexCommand):
				elementi.append({"i": voce.index})
			elif isinstance(voce, CharacterModeCommand):
				carattere = voce.state
			elif isinstance(voce, BreakCommand):
				elementi.append({"b": voce.time})
			elif isinstance(voce, PitchCommand):
				# la variazione chiesta da NVDA (per le maiuscole l'offset di "Percentuale cambio di
				# tono per le maiuscole"), indipendente dal tono impostato
				try:
					delta = int(voce.offset)
				except Exception:
					try:
						delta = int(voce.newValue) - self._pitch
					except Exception:
						delta = 0
			# LangChangeCommand: le voci parlano solo italiano, il cambio di lingua si ignora
		return elementi

	def speak(self, speechSequence):
		elementi = self._elementi(speechSequence)
		if not self._assicura_processo():
			# senza motore si segnalano comunque indici e fine, perché NVDA non resti in attesa
			for el in elementi:
				if "i" in el:
					synthIndexReached.notify(synth=self, index=el["i"])
			synthDoneSpeaking.notify(synth=self)
			return
		with self._lock:
			gen = self._gen
			# se non c'è altro in lettura (navigazione, scrittura) la voce deve partire subito;
			# nella lettura continua le frasi arrivano in anticipo e restano intere
			ancora = self._fine_prevista - time.monotonic()
			urgente = self._attese == 0 and ancora < MARGINE_URGENZA
			self._attese += 1
		self._manda({
			"cmd": "parla",
			"gen": gen,
			"urgente": urgente,
			"voce": self._voce,
			"vel": self._rate,
			"boost": self._rateBoost,
			"tono": self._pitch,
			"volume": self._volume,
			"elementi": elementi,
		})

	def cancel(self):
		with self._lock:
			vecchia = self._gen
			self._gen += 1
			self._attese = 0
			self._fine_prevista = 0.0
		self._manda({"cmd": "annulla", "gen": vecchia})
		self._player.stop()

	def pause(self, switch):
		self._player.pause(switch)

	def terminate(self):
		if getattr(self, "_italiano", None):
			self._italiano.chiudi()
		self._chiusura = True
		try:
			self.cancel()
		except Exception:
			pass
		self._ferma_processo()
		try:
			self._player.close()
		except Exception:
			pass
		self._player = None
		super().terminate()

	def ricarica_voci(self):
		"""Rilegge le voci installate: una voce aggiunta nella cartella di configurazione è
		subito disponibile, senza riavviare NVDA."""
		self._voci = _trova_voci()
		self.__dict__.pop("_availableVoices", None)
		log.info("Okubai.One Neural Voices: voci trovate: %s" % ", ".join(self._voci))
		self._manda({"cmd": "voci", "voci": V.per_motore(self._voci)})
		if self._voce not in self._voci:
			self._voce = VOCE_PREDEFINITA if VOCE_PREDEFINITA in self._voci else next(iter(self._voci), VOCE_PREDEFINITA)
		# il motore può essere passato a Francesca durante lascia_voce(): si torna alla voce scelta
		self._manda({"cmd": "voce", "nome": self._voce})
		return list(self._voci)

	def lascia_voce(self, ident):
		"""Il motore dimentica la voce indicata e ne chiude i file (prima di sostituirla o rimuoverla:
		su Windows un file aperto non si può spostare). Poi va chiamata ricarica_voci()."""
		voci = OrderedDict((i, v) for i, v in self._voci.items() if i != ident)
		self._manda({"cmd": "voci", "voci": V.per_motore(voci)})

	# --- impostazioni ---
	def _getAvailableVoices(self):
		voci = OrderedDict()
		for ident, v in self._voci.items():
			voci[ident] = VoiceInfo(ident, v["nome"], "it_IT")
		return voci

	def _get_voice(self):
		return self._voce

	def _set_voice(self, ident):
		if ident not in self.availableVoices:
			ident = VOCE_PREDEFINITA if VOCE_PREDEFINITA in self._voci else next(iter(self._voci), VOCE_PREDEFINITA)
		self._voce = ident
		self._manda({"cmd": "voce", "nome": ident})

	def languageIsSupported(self, lang):
		"""Ogni etichetta del documento viene accettata, ma letta in italiano.
		Non significa che il modello sappia parlare altre lingue.
		"""
		return True

	def _get_language(self):
		return "it_IT"

	def _get_rate(self):
		return self._rate

	def _set_rate(self, valore):
		self._rate = max(0, min(100, int(valore)))

	def _get_rateBoost(self):
		return self._rateBoost

	def _set_rateBoost(self, valore):
		self._rateBoost = bool(valore)

	def _get_pitch(self):
		return self._pitch

	def _set_pitch(self, valore):
		self._pitch = max(0, min(100, int(valore)))

	def _get_volume(self):
		return self._volume

	def _set_volume(self, valore):
		self._volume = max(0, min(100, int(valore)))
