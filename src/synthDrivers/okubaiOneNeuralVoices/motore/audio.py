# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - velocità, tono e volume dell'audio
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Velocità e tono si applicano all'audio già generato, così lo stesso audio
(anche quello in cache) va bene per qualsiasi impostazione.
Si usa la libreria Sonic che NVDA porta con sé; se manca, un'elaborazione
più semplice fatta con numpy."""
import ctypes
import numpy as np

FREQUENZA = 22050  # la frequenza delle voci: nessun ricampionamento


class _Sonic:
	def __init__(self, percorso):
		lib = ctypes.cdll.LoadLibrary(percorso)
		lib.sonicCreateStream.restype = ctypes.c_void_p
		lib.sonicCreateStream.argtypes = [ctypes.c_int, ctypes.c_int]
		lib.sonicDestroyStream.restype = None
		lib.sonicDestroyStream.argtypes = [ctypes.c_void_p]
		lib.sonicWriteFloatToStream.restype = ctypes.c_int
		lib.sonicWriteFloatToStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
		lib.sonicReadShortFromStream.restype = ctypes.c_int
		lib.sonicReadShortFromStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
		lib.sonicFlushStream.restype = ctypes.c_int
		lib.sonicFlushStream.argtypes = [ctypes.c_void_p]
		lib.sonicSamplesAvailable.restype = ctypes.c_int
		lib.sonicSamplesAvailable.argtypes = [ctypes.c_void_p]
		for nome in ("sonicSetSpeed", "sonicSetPitch", "sonicSetVolume"):
			f = getattr(lib, nome)
			f.restype = None
			f.argtypes = [ctypes.c_void_p, ctypes.c_float]
		self.qualita = hasattr(lib, "sonicSetQuality")
		if self.qualita:
			lib.sonicSetQuality.restype = None
			lib.sonicSetQuality.argtypes = [ctypes.c_void_p, ctypes.c_int]
		self.lib = lib

	def apri(self, velocita, tono, volume):
		"""Flusso Sonic che resta aperto per tutti i pezzi di una frase (niente giunture)."""
		lib = self.lib
		s = lib.sonicCreateStream(FREQUENZA, 1)
		if not s:
			raise MemoryError()
		lib.sonicSetSpeed(s, velocita)
		lib.sonicSetPitch(s, tono)
		lib.sonicSetVolume(s, volume)
		if self.qualita:
			lib.sonicSetQuality(s, 1)
		return s

	def scrivi(self, s, audio, fine=False):
		lib = self.lib
		a = np.ascontiguousarray(audio, dtype=np.float32)
		if len(a) and not lib.sonicWriteFloatToStream(s, a.ctypes.data, len(a)):
			raise MemoryError()
		if fine and not lib.sonicFlushStream(s):
			raise MemoryError()
		n = lib.sonicSamplesAvailable(s)
		if n <= 0:
			return b""
		out = np.empty(n, dtype=np.int16)
		letti = lib.sonicReadShortFromStream(s, out.ctypes.data, n)
		return out[:letti].tobytes()

	def chiudi(self, s):
		self.lib.sonicDestroyStream(s)

	def elabora(self, audio, velocita, tono, volume):
		lib = self.lib
		s = lib.sonicCreateStream(FREQUENZA, 1)
		if not s:
			raise MemoryError()
		try:
			lib.sonicSetSpeed(s, velocita)
			lib.sonicSetPitch(s, tono)
			lib.sonicSetVolume(s, volume)
			if self.qualita:
				lib.sonicSetQuality(s, 1)
			a = np.ascontiguousarray(audio, dtype=np.float32)
			if not lib.sonicWriteFloatToStream(s, a.ctypes.data, len(a)):
				raise MemoryError()
			if not lib.sonicFlushStream(s):
				raise MemoryError()
			n = lib.sonicSamplesAvailable(s)
			out = np.empty(n, dtype=np.int16)
			letti = lib.sonicReadShortFromStream(s, out.ctypes.data, n)
			return out[:letti].tobytes()
		finally:
			lib.sonicDestroyStream(s)


def wsola(audio, velocita, finestra=480, ricerca=240):
	"""Cambia la durata senza cambiare il tono (sovrapposizione con ricerca della forma d'onda)."""
	if abs(velocita - 1.0) < 1e-3 or len(audio) < finestra * 2:
		return audio
	passo_out = finestra // 2
	passo_in = passo_out * velocita
	w = np.hanning(finestra).astype(np.float32)
	n_out = int(len(audio) / velocita) + finestra
	out = np.zeros(n_out + finestra, np.float32)
	norma = np.zeros_like(out)
	x = np.concatenate([np.zeros(ricerca, np.float32), audio, np.zeros(finestra + ricerca * 2, np.float32)])
	prec = 0.0
	k = 0
	pos_prec = None
	while True:
		centro = int(k * passo_in) + ricerca
		if centro + finestra + ricerca > len(x) or k * passo_out + finestra > len(out):
			break
		if pos_prec is None:
			pos = centro
		else:
			# continuazione naturale del pezzo precedente
			rif = x[pos_prec + passo_out: pos_prec + passo_out + finestra]
			zona = x[centro - ricerca: centro + ricerca + finestra]
			c = np.correlate(zona, rif, mode="valid")
			pos = centro - ricerca + int(np.argmax(c))
		o = k * passo_out
		out[o:o + finestra] += x[pos:pos + finestra] * w
		norma[o:o + finestra] += w
		pos_prec = pos
		k += 1
	n = min(len(out), int(len(audio) / velocita))
	norma[norma < 1e-3] = 1.0
	return (out / norma)[:n]


def ricampiona(audio, fattore):
	"""Ricampionamento lineare: fattore > 1 accorcia (tono più alto)."""
	if abs(fattore - 1.0) < 1e-3:
		return audio
	n = int(len(audio) / fattore)
	if n < 2:
		return audio
	pos = np.arange(n, dtype=np.float64) * fattore
	return np.interp(pos, np.arange(len(audio)), audio).astype(np.float32)


class Flusso:
	"""Elaborazione di una frase che arriva a pezzi: velocità e tono con un solo flusso
	Sonic aperto dall'inizio alla fine, oppure solo volume quando non servono."""

	def __init__(self, elaboratore, velocita, tono, volume):
		self.e = elaboratore
		self.velocita, self.tono, self.volume = velocita, tono, volume
		self.s = None
		self.semplice = abs(velocita - 1) <= 1e-3 and abs(tono - 1) <= 1e-3
		if not self.semplice and elaboratore.sonic is not None:
			self.s = elaboratore.sonic.apri(velocita, tono, volume)

	def scrivi(self, audio, fine=False):
		if self.s is not None:
			try:
				return self.e.sonic.scrivi(self.s, audio, fine)
			finally:
				if fine:
					self.chiudi()
		if not len(audio):
			return b""
		if self.semplice:
			a = np.clip(audio * self.volume, -1.0, 1.0)
			return (a * 32767.0).astype(np.int16).tobytes()
		return self.e.elabora(audio, self.velocita, self.tono, self.volume)

	def chiudi(self):
		if self.s is not None:
			self.e.sonic.chiudi(self.s)
			self.s = None


class Elaboratore:
	def __init__(self, percorso_sonic=None):
		self.sonic = None
		if percorso_sonic:
			try:
				self.sonic = _Sonic(percorso_sonic)
			except OSError:
				self.sonic = None

	def flusso(self, velocita=1.0, tono=1.0, volume=1.0):
		return Flusso(self, velocita, tono, volume)

	def elabora(self, audio, velocita=1.0, tono=1.0, volume=1.0):
		"""audio float32 a 22050 Hz -> PCM 16 bit (bytes)."""
		if len(audio) == 0:
			return b""
		if self.sonic is not None and (abs(velocita - 1) > 1e-3 or abs(tono - 1) > 1e-3):
			return self.sonic.elabora(audio, velocita, tono, volume)
		a = audio
		if abs(tono - 1) > 1e-3:
			a = ricampiona(a, tono)
			velocita = velocita / tono
		a = wsola(a, velocita)
		a = np.clip(a * volume, -1.0, 1.0)
		return (a * 32767.0).astype(np.int16).tobytes()
