# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - audio scelto per le lettere singole
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Per ogni voce, l'audio di ogni lettera dell'alfabeto detta da sola (eco della tastiera,
lettura per caratteri, compitazione), preparato una volta per tutte: tra molte versioni
generate dalla stessa voce si è tenuta quella che si distingue meglio dalle lettere simili
(p, b, t, d, v...). File dati/caratteri/<voce>.bin, stesso formato compresso senza perdita
della cache (cache.py)."""
import os
import struct

import numpy as np

from cache import MAGIA, decomprimi

_K = struct.Struct("<H")
_N = struct.Struct("<I")


def carica(percorso):
	"""{carattere: audio int16} oppure {} se il file manca o non è valido."""
	out = {}
	try:
		with open(percorso, "rb") as f:
			dati = f.read()
	except OSError:
		return out
	if not dati.startswith(MAGIA):
		return out
	pos = dati.index(b"\n", len(MAGIA)) + 1  # riga di versione
	try:
		while pos < len(dati):
			(lk,) = _K.unpack_from(dati, pos); pos += _K.size
			k = dati[pos:pos + lk].decode("utf-8"); pos += lk
			(n,) = _N.unpack_from(dati, pos); pos += _N.size
			(nb,) = _N.unpack_from(dati, pos); pos += _N.size
			out[k] = decomprimi(dati[pos:pos + nb], n)
			pos += nb
	except (struct.error, ValueError, UnicodeDecodeError):
		return out
	return out


def scrivi(percorso, voci, versione="banca 1"):
	from cache import comprimi
	with open(percorso, "wb") as f:
		f.write(MAGIA + versione.encode("utf-8") + b"\n")
		for k, a in voci.items():
			a = np.asarray(a, np.int16)
			c = comprimi(a)
			kb = k.encode("utf-8")
			f.write(_K.pack(len(kb)) + kb + _N.pack(len(a)) + _N.pack(len(c)) + c)
