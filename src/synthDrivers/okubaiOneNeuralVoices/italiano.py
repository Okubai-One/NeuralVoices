# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - lettura sempre in italiano
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Le voci parlano solo italiano: anche la preparazione del testo fatta da NVDA deve
restare in italiano.

Quando un documento dichiara un'altra lingua (per esempio en-US) e in NVDA è attivo il
cambio automatico della lingua, NVDA prepara punteggiatura, simboli e lettere con la
lingua del documento ("comma" invece di "virgola") e, dato che la sintesi parla solo
italiano, annuncia "Inglese (Stati Uniti) non supportato". Questo succede prima che il
testo arrivi al driver, quindi va evitato a monte.

Mentre è in uso la sintesi Okubai.One Neural Voices (e solo allora):
- NVDA non segue la lingua del documento (languageHandling.shouldMakeLangChangeCommand);
- la lingua di lavoro di NVDA per simboli e lettere è l'italiano (getCurrentLanguage);
- se un comando di cambio lingua arriva comunque, viene riportato alla lingua predefinita
  (filtro della sequenza vocale).
Con un'altra sintesi NVDA si comporta esattamente come prima: nessuna impostazione
dell'utente viene modificata."""

LINGUA = "it_IT"


class Italiano:
	def __init__(self, synth):
		self.synth = synth
		self.sostituzioni = []
		self.filtro = None
		self.installate = []

	def attivo(self):
		try:
			import synthDriverHandler
			return synthDriverHandler.getSynth() is self.synth
		except Exception:
			return False

	def _sostituisci(self, modulo, nome, funzione):
		originale = getattr(modulo, nome, None)
		if not callable(originale):
			return False

		def sostituto(*a, **k):
			if self.attivo():
				return funzione(originale, *a, **k)
			return originale(*a, **k)

		sostituto.__name__ = getattr(originale, "__name__", nome)
		sostituto.__doc__ = getattr(originale, "__doc__", None)
		sostituto.__wrapped__ = originale
		setattr(modulo, nome, sostituto)
		self.sostituzioni.append((modulo, nome, originale, sostituto))
		self.installate.append("%s.%s" % (modulo.__name__, nome))
		return True

	def installa(self):
		"""Ogni parte è indipendente: se una versione futura di NVDA cambia un nome,
		le altre restano attive. Restituisce l'elenco delle parti installate."""
		try:
			from speech import languageHandling
			self._sostituisci(languageHandling, "shouldMakeLangChangeCommand", lambda originale: False)
		except Exception:
			pass
		try:
			import speech
			from speech import speech as parlato
			self._sostituisci(parlato, "getCurrentLanguage", lambda originale: LINGUA)
			self._sostituisci(speech, "getCurrentLanguage", lambda originale: LINGUA)
		except Exception:
			pass
		try:
			from speech.extensions import filter_speechSequence
			self.filtro = self._filtra
			filter_speechSequence.register(self.filtro)
			self.installate.append("filter_speechSequence")
		except Exception:
			self.filtro = None
		return list(self.installate)

	def _filtra(self, speechSequence):
		if not self.attivo():
			return speechSequence
		from speech.commands import LangChangeCommand
		if not any(isinstance(x, LangChangeCommand) and x.lang for x in speechSequence):
			return speechSequence
		return [LangChangeCommand(None) if isinstance(x, LangChangeCommand) else x for x in speechSequence]

	def chiudi(self):
		for modulo, nome, originale, sostituto in reversed(self.sostituzioni):
			# si ripristina solo se nessun altro ha sostituito la funzione nel frattempo
			if getattr(modulo, nome, None) is sostituto:
				setattr(modulo, nome, originale)
		self.sostituzioni.clear()
		if self.filtro is not None:
			try:
				from speech.extensions import filter_speechSequence
				filter_speechSequence.unregister(self.filtro)
			except Exception:
				pass
			self.filtro = None
		self.installate = []
