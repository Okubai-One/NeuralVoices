# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - ricerca delle voci installate
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Le voci disponibili. Ogni voce sta in una cartella con un file voce.json:

	voce.json                  {"formato": 1, "id": "francesca", "nome": "Francesca", "modello": "it_IT-francesca-medium",
	                            "banca": "francesca.bin", "versione": "0.1.0", "genere": "femminile"}
	<modello>.onnx             il modello (oppure <modello>.enc.onnx e <modello>.dec.onnx, per la sintesi a pezzi)
	<modello>.onnx.json        la configurazione del modello (formato Piper)
	livelli.json               il volume della voce (facoltativo)
	<banca>.bin                le lettere e le cifre già pronte (facoltativo)

Facoltativo in voce.json: "fattore_velocita" (predefinito 1.0, ammesso 0.5-2.0): quanto va accelerata la
voce perché, alla stessa velocità di NVDA, parli al passo di Francesca (1.31 = la voce è il 31% più lenta).
Il motore moltiplica il fattore di velocità di NVDA per questo numero (frasi e lettere allo stesso modo).

Le cartelle delle voci si cercano in tre posti:
- synthDrivers/okubaiOneNeuralVoices/voci/<id>: le voci incluse nel componente (dalla 0.4.0 solo Francesca);
- i pacchetti voce: componenti aggiuntivi di NVDA separati, attivi, che contengono la cartella
  okubaiOneNeuralVoices_voci/<id> (vedi CARTELLA_PACCHETTO); si vedono dopo il riavvio di NVDA;
- cartella di configurazione di NVDA, okubaiOneNeuralVoices/voci/<id>: per aggiungere una
  nuova voce senza reinstallare il componente (basta copiarci la cartella e riavviare NVDA).

Questo modulo non dipende da NVDA, così si può provare da solo."""
import json
import os
import re
from collections import OrderedDict

CARTELLA_VOCI = "voci"
FILE_VOCE = "voce.json"
FORMATO = 1
# cartella, nella radice di un pacchetto voce (componente aggiuntivo separato), che contiene le voci
CARTELLA_PACCHETTO = "okubaiOneNeuralVoices_voci"
VELOCITA_MIN, VELOCITA_MAX = 0.5, 2.0
_ID = re.compile(r"^[a-z][a-z0-9]{0,31}$")

# ordine dell'elenco: prima le voci conosciute, poi le nuove in ordine alfabetico
ORDINE = ("francesca", "carlo", "elena")


def modello_presente(base):
	"""Il modello della voce c'è, intero (.onnx) o diviso in due metà (.enc.onnx e .dec.onnx)."""
	return os.path.isfile(base + ".onnx.json") and (os.path.isfile(base + ".onnx") or (
		os.path.isfile(base + ".enc.onnx") and os.path.isfile(base + ".dec.onnx")))


def leggi_voce(cartella):
	"""La voce di una cartella, o None se la cartella non contiene una voce valida."""
	try:
		with open(os.path.join(cartella, FILE_VOCE), encoding="utf-8-sig") as f:
			info = json.load(f)
	except (OSError, ValueError):
		return None
	if not isinstance(info, dict):
		return None
	try:
		formato = int(info.get("formato") or 1)
	except (TypeError, ValueError):
		return None
	ident = str(info.get("id") or "").strip()
	if formato > FORMATO or not _ID.match(ident):
		return None
	modello = str(info.get("modello") or ident)
	if os.path.basename(modello) != modello or modello.startswith("."):
		return None
	base = os.path.join(cartella, modello)
	if not modello_presente(base):
		return None
	banca = os.path.join(cartella, os.path.basename(str(info.get("banca") or (ident + ".bin"))))
	nome = str(info.get("nome") or ident).strip() or ident
	try:
		velocita = float(info.get("fattore_velocita", 1.0))
	except (TypeError, ValueError):
		velocita = 1.0
	if not (VELOCITA_MIN <= velocita <= VELOCITA_MAX):  # anche NaN
		velocita = 1.0
	return {
		"id": ident,
		"nome": nome,
		"modello": base,
		"banca": banca if os.path.isfile(banca) else None,
		"livelli": cartella,
		"cartella": cartella,
		"versione": str(info.get("versione") or "0"),
		"velocita": velocita,
	}


def _numeri(versione):
	out = []
	for parte in str(versione).split("."):
		m = re.match(r"\d+", parte)
		if not m:
			break
		out.append(int(m.group(0)))
	while len(out) > 1 and out[-1] == 0:
		out.pop()
	return tuple(out)


def cartelle_in(radice):
	"""Le cartelle delle voci dentro `radice` (quelle con un punto nel nome sono lavori a metà
	o copie vecchie: non si usano)."""
	if not radice:
		return []
	try:
		nomi = sorted(os.listdir(radice))
	except OSError:
		return []
	return [os.path.join(radice, n) for n in nomi if "." not in n and os.path.isdir(os.path.join(radice, n))]


def trova_voci(*radici):
	"""OrderedDict id -> voce, cercando in ciascuna cartella `radici`. Se la stessa voce c'è
	in più posti vale la versione più nuova (a parità, quella trovata per prima)."""
	trovate = {}
	for radice in radici:
		for cartella in cartelle_in(radice):
			v = leggi_voce(cartella)
			if v is None:
				continue
			vecchia = trovate.get(v["id"])
			if vecchia is None or _numeri(v["versione"]) > _numeri(vecchia["versione"]):
				trovate[v["id"]] = v
	ordinate = OrderedDict()
	for ident in ORDINE:
		if ident in trovate:
			ordinate[ident] = trovate.pop(ident)
	for ident in sorted(trovate, key=lambda i: (trovate[i]["nome"].lower(), i)):
		ordinate[ident] = trovate[ident]
	return ordinate


def radici_pacchetti(componenti):
	"""Le cartelle delle voci dei pacchetti voce, da un elenco di componenti aggiuntivi di NVDA:
	oggetti addonHandler.Addon (o simili, con .path e, facoltativi, .isDisabled, .isPendingRemove,
	.isPendingInstall) oppure semplici percorsi. Si saltano i componenti disattivati, in attesa di
	rimozione o di installazione: valgono dal prossimo riavvio di NVDA."""
	radici = []
	for c in componenti or ():
		if isinstance(c, str):
			percorso = c
		else:
			if any(getattr(c, a, False) for a in ("isDisabled", "isPendingRemove", "isPendingInstall")):
				continue
			percorso = getattr(c, "path", None)
		if not percorso:
			continue
		# cartelle di NVDA a metà strada (pacchetto.pendingInstall, pacchetto.delete...)
		if "." in os.path.basename(os.path.normpath(percorso)):
			continue
		r = os.path.join(percorso, CARTELLA_PACCHETTO)
		if os.path.isdir(r):
			radici.append(r)
	return sorted(radici)


def radici_pacchetti_da_cartella(cartella_addons, disattivati=()):
	"""Come radici_pacchetti, guardando direttamente la cartella addons di NVDA (se addonHandler
	non risponde). disattivati: nomi delle cartelle da saltare."""
	try:
		nomi = sorted(os.listdir(cartella_addons))
	except (OSError, TypeError):
		return []
	salta = set(disattivati)
	return radici_pacchetti([os.path.join(cartella_addons, n) for n in nomi if n not in salta])


def per_motore(voci):
	"""Le informazioni che servono al motore di sintesi (percorsi e fattore di velocità)."""
	return {i: {"modello": v["modello"], "banca": v["banca"], "livelli": v["livelli"],
		"velocita": v.get("velocita", 1.0)} for i, v in voci.items()}
