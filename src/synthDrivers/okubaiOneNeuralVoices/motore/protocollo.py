# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - formato dei messaggi tra il driver e il motore di sintesi
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Il driver (dentro NVDA) e il motore (processo separato) parlano attraverso
lo standard input e output del motore.

Driver -> motore: 4 byte di lunghezza (little endian) + JSON in UTF-8.
Motore -> driver: 1 byte di tipo + 4 byte di generazione + 4 byte di lunghezza + dati.
"""
import json
import struct

AUDIO = b"A"   # PCM 16 bit mono a 24000 Hz
INDICE = b"I"  # dati: numero dell'indice NVDA (int32)
FINE = b"F"    # fine di una richiesta di lettura
PRONTO = b"P"  # motore pronto (JSON con informazioni)
REGISTRO = b"R"  # riga per il registro di NVDA (UTF-8)
ERRORE = b"E"  # errore (UTF-8)

_TESTA = struct.Struct("<cII")
_LUNG = struct.Struct("<I")


def codifica_comando(diz):
	dati = json.dumps(diz, ensure_ascii=False).encode("utf-8")
	return _LUNG.pack(len(dati)) + dati


def leggi_comando(flusso):
	"""Legge un comando dal flusso binario; None se il flusso è chiuso."""
	testa = _leggi_esatti(flusso, _LUNG.size)
	if testa is None:
		return None
	(n,) = _LUNG.unpack(testa)
	dati = _leggi_esatti(flusso, n)
	if dati is None:
		return None
	return json.loads(dati.decode("utf-8"))


def codifica_pacchetto(tipo, generazione, dati=b""):
	return _TESTA.pack(tipo, generazione & 0xFFFFFFFF, len(dati)) + dati


def leggi_pacchetto(flusso):
	"""Restituisce (tipo, generazione, dati) oppure None se il flusso è chiuso."""
	testa = _leggi_esatti(flusso, _TESTA.size)
	if testa is None:
		return None
	tipo, gen, n = _TESTA.unpack(testa)
	dati = _leggi_esatti(flusso, n) if n else b""
	if dati is None:
		return None
	return tipo, gen, dati


def _leggi_esatti(flusso, n):
	parti = []
	while n > 0:
		b = flusso.read(n)
		if not b:
			return None
		parti.append(b)
		n -= len(b)
	return b"".join(parti)
