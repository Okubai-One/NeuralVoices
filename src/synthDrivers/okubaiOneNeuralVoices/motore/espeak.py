# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - trascrizione in fonemi con eSpeak NG
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Collegamento diretto alla libreria eSpeak NG (la stessa che NVDA porta con sé).

Si usa solo la funzione espeak_TextToPhonemes, con la voce italiana fissa.
La punteggiatura viene conservata, perché guida l'intonazione delle frasi.
"""
import ctypes
import os
import re
import threading

AUDIO_OUTPUT_SYNCHRONOUS = 0x02
ESPEAK_INITIALIZE_DONT_EXIT = 0x8000
ESPEAK_CHARS_UTF8 = 1
# fonemi IPA, separati da "_" (poi tolti): è la stessa forma su cui è stato addestrato il modello
MODO_FONEMI = ord("_") << 8 | 0x02

APERTURE = "¡¿«“({["
SEGNI = ';:,.!?¡¿—…"«»“”(){}[]'
_PROTEGGI = {".": "\ue000", ",": "\ue001", ":": "\ue002"}
_RIPRISTINA = {ord(v): k for k, v in _PROTEGGI.items()}
_RE_NUMERI = re.compile(r"(?<=\d)[.,:](?=\d)")
_RE_SEGNI = re.compile("([" + re.escape(SEGNI) + "]+)")


class ESpeak:
	def __init__(self, percorso_libreria, cartella_dati):
		"""percorso_libreria: espeak.dll (Windows) o libespeak-ng.so;
		cartella_dati: la cartella che contiene espeak-ng-data."""
		self._lock = threading.Lock()
		lib = ctypes.cdll.LoadLibrary(percorso_libreria)
		lib.espeak_Initialize.restype = ctypes.c_int
		lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
		lib.espeak_SetVoiceByName.restype = ctypes.c_int
		lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
		lib.espeak_TextToPhonemes.restype = ctypes.c_char_p
		lib.espeak_TextToPhonemes.argtypes = [ctypes.POINTER(ctypes.c_char_p), ctypes.c_int, ctypes.c_int]
		lib.espeak_Info.restype = ctypes.c_char_p
		lib.espeak_Info.argtypes = [ctypes.c_void_p]
		self._lib = lib
		dati = os.fsencode(cartella_dati)  # come fa NVDA
		esito = lib.espeak_Initialize(AUDIO_OUTPUT_SYNCHRONOUS, 0, dati, ESPEAK_INITIALIZE_DONT_EXIT)
		if esito <= 0:
			raise OSError("eSpeak NG non si avvia (codice %d)" % esito)
		if lib.espeak_SetVoiceByName(b"it") != 0:
			raise OSError("eSpeak NG non ha la voce italiana")

	def versione(self):
		v = self._lib.espeak_Info(None)
		return v.decode("utf-8", "replace") if v else "?"

	def _frase(self, testo):
		testo = testo.strip()
		if not testo:
			return ""
		buf = ctypes.c_char_p(testo.encode("utf-8"))
		ptr = ctypes.pointer(buf)
		pezzi = []
		while ptr.contents.value is not None:
			f = self._lib.espeak_TextToPhonemes(ptr, ESPEAK_CHARS_UTF8, MODO_FONEMI)
			if f:
				pezzi.append(f.decode("utf-8", "replace"))
		f = " ".join(pezzi)
		f = f.replace("\n", " ").replace("_ ", " ").replace("_", "")
		return re.sub(r"\s+", " ", f).strip()

	def trascrivi(self, testo):
		"""Fonemi IPA del testo (italiano), con la punteggiatura al suo posto."""
		with self._lock:
			out = []
			apertura = ""
			# la punteggiatura dentro i numeri (1.500, 3,5, 10:30) non divide il testo
			testo = _RE_NUMERI.sub(lambda m: _PROTEGGI[m.group(0)], testo)
			pezzi = _RE_SEGNI.split(testo)
			for i, pezzo in enumerate(pezzi):
				if not pezzo:
					continue
				if _RE_SEGNI.fullmatch(pezzo):
					segue_spazio = i + 1 < len(pezzi) and pezzi[i + 1][:1].isspace()
					for c in pezzo:
						chiude = c not in APERTURE
						if c == '"':
							chiude = bool(out) and (segue_spazio or i + 1 >= len(pezzi))
						if chiude and out and not apertura:
							out[-1] = out[-1] + c
						else:
							apertura += c
				elif pezzo.strip():
					f = self._frase(pezzo.translate(_RIPRISTINA))
					if f:
						out.append(apertura + f)
						apertura = ""
			if apertura:
				out.append(apertura)
			return " ".join(out).strip()
