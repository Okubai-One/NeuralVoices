# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - audio già pronto per caratteri, tasti e parole frequenti
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""L'audio in cache è salvato a velocità normale: velocità, tono e volume
si applicano dopo, quindi vale per qualsiasi impostazione.

Formato dei file .bin: intestazione MAGIA + riga di versione, poi una serie di
record [lunghezza chiave uint16][chiave UTF-8][campioni uint32][byte uint32][dati].
I dati sono il PCM int16 compresso senza perdita: differenze tra campioni successivi,
byte bassi e alti separati, poi zlib (circa il 30% in meno di zlib da solo).
Si legge anche il formato della 0.1 (MAGIA_1, PCM non compresso)."""
import collections
import os
import struct
import threading
import zlib

import numpy as np

MAGIA = b"OONV2\n"
MAGIA_1 = b"OONV1\n"
_K = struct.Struct("<H")
_N = struct.Struct("<I")


def comprimi(audio16):
	a = np.asarray(audio16, np.int16).astype(np.int32)
	d = np.diff(a, prepend=0).astype(np.int16).view(np.uint8).reshape(-1, 2)
	return zlib.compress(np.concatenate([d[:, 0], d[:, 1]]).tobytes(), 9)


def decomprimi(dati, n):
	b = np.frombuffer(zlib.decompress(dati), np.uint8)
	d = np.empty((n, 2), np.uint8)
	d[:, 0] = b[:n]
	d[:, 1] = b[n:2 * n]
	return np.cumsum(d.reshape(-1).view(np.int16), dtype=np.int16)
MAX_CARATTERI = 40


def chiave(testo, carattere=False):
	"""Chiave di ricerca, oppure None se il testo è troppo lungo per la cache."""
	if carattere:
		return "c:" + testo
	t = " ".join(testo.split())
	if not t or len(t) > MAX_CARATTERI:
		return None
	# "Ciao" e "ciao" si pronunciano uguali; "IT" e "it" no
	if t.islower() or (t[0].isupper() and (len(t) == 1 or t[1:].islower())):
		t = t.lower()
	return "t:" + t


def leggi_file(percorso, versione=None):
	"""Restituisce {chiave: (dati compressi, campioni) oppure array int16};
	vuoto se il file manca o è di un'altra versione."""
	voci = {}
	try:
		with open(percorso, "rb") as f:
			dati = f.read()
	except OSError:
		return voci
	if dati.startswith(MAGIA):
		compresso = True
	elif dati.startswith(MAGIA_1):
		compresso = False
	else:
		return voci
	pos = len(MAGIA)
	fine_riga = dati.find(b"\n", pos)
	if fine_riga < 0:
		return voci
	if versione is not None and dati[pos:fine_riga].decode("utf-8", "replace") != versione:
		return voci
	pos = fine_riga + 1
	try:
		while pos < len(dati):
			(lk,) = _K.unpack_from(dati, pos)
			pos += _K.size
			k = dati[pos:pos + lk].decode("utf-8")
			pos += lk
			(n,) = _N.unpack_from(dati, pos)
			pos += _N.size
			if compresso:
				(nb,) = _N.unpack_from(dati, pos)
				pos += _N.size
				if pos + nb > len(dati):
					break  # record troncato (per esempio spegnimento durante la scrittura)
				voci[k] = (dati[pos:pos + nb], n)
				pos += nb
			else:
				if pos + 2 * n > len(dati):
					break
				voci[k] = np.frombuffer(dati, np.int16, n, pos)
				pos += 2 * n
	except (struct.error, UnicodeDecodeError):
		pass
	return voci


def audio_di(voce):
	"""Array int16 da una voce letta con leggi_file."""
	if isinstance(voce, tuple):
		try:
			return decomprimi(*voce)
		except (zlib.error, ValueError):
			return None
	return voce


def record(k, audio16):
	kb = k.encode("utf-8")
	c = comprimi(audio16)
	return _K.pack(len(kb)) + kb + _N.pack(len(audio16)) + _N.pack(len(c)) + c


def scrivi_file(percorso, versione, voci):
	tmp = percorso + ".tmp"
	with open(tmp, "wb") as f:
		f.write(MAGIA + versione.encode("utf-8") + b"\n")
		for k, a in voci.items():
			f.write(record(k, audio_di(a)))
	os.replace(tmp, percorso)


def a_int16(audio):
	return (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)


def a_float(audio16):
	return audio16.astype(np.float32) / 32767.0


class Cache:
	"""Cache di una voce: file fornito con il componente, file dell'utente
	(parole preparate nei momenti di pausa) e memoria per le frasi brevi recenti."""

	def __init__(self, file_base, file_utente, versione, max_memoria=400):
		self._lock = threading.Lock()
		self.base = leggi_file(file_base)
		self.file_utente = file_utente
		self.versione = versione
		self.utente = leggi_file(file_utente, versione) if file_utente else {}
		self.memoria = collections.OrderedDict()
		self.max_memoria = max_memoria

	def cerca(self, k):
		if k is None:
			return None
		with self._lock:
			a = self.base.get(k)
			if a is None:
				a = self.utente.get(k)
			if a is None:
				a = self.memoria.get(k)
				if a is not None:
					self.memoria.move_to_end(k)
				return a
		return audio_di(a)

	def contiene(self, k):
		with self._lock:
			return k in self.base or k in self.utente

	def ricorda(self, k, audio16):
		if k is None:
			return
		with self._lock:
			self.memoria[k] = audio16
			self.memoria.move_to_end(k)
			while len(self.memoria) > self.max_memoria:
				self.memoria.popitem(last=False)

	def salva_utente(self, k, audio16):
		"""Aggiunge una voce al file dell'utente (scrittura in coda)."""
		if not self.file_utente or k is None:
			return
		with self._lock:
			if k in self.utente:
				return
			self.utente[k] = audio16
			try:
				nuovo = not os.path.exists(self.file_utente)
				if not nuovo:
					with open(self.file_utente, "rb") as f:
						testa = f.read(len(MAGIA) + 200)
					riga = testa[len(MAGIA):].split(b"\n", 1)[0].decode("utf-8", "replace")
					nuovo = not testa.startswith(MAGIA) or riga != self.versione
				if nuovo:
					os.makedirs(os.path.dirname(self.file_utente), exist_ok=True)
					scrivi_file(self.file_utente, self.versione, {k: audio16})
				else:
					with open(self.file_utente, "ab") as f:
						f.write(record(k, audio16))
			except OSError:
				pass
