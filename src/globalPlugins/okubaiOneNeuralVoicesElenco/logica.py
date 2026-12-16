# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - elenco delle voci: catalogo, download, verifica, installazione
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Parte dell'elenco delle voci che non dipende da NVDA (si può provare da sola).

Il catalogo è il file voci.json dell'ultima release del repository GitHub Okubai-One/NeuralVoices:
	https://github.com/Okubai-One/NeuralVoices/releases/latest/download/voci.json
(non si usa api.github.com, che accetta solo 60 richieste all'ora). Il formato è descritto in
CONTRATTO.md (formato 1). Ogni voce scaricabile è un pacchetto .nvda-addon che contiene
okubaiOneNeuralVoices_voci/<id>/ (voce.json, modello, banca, livelli): la finestra dell'elenco
lo scarica, ne controlla misura e SHA-256, ne estrae solo la cartella della voce in
<configurazione di NVDA>/okubaiOneNeuralVoices/voci/<id> e la rende subito disponibile."""
import hashlib
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request
import zipfile
from collections import OrderedDict

URL_CATALOGO = "https://github.com/Okubai-One/NeuralVoices/releases/latest/download/voci.json"
URL_DOWNLOAD = "https://github.com/Okubai-One/NeuralVoices/releases/download/"
FORMATO = 1
ATTESA_RETE = 20            # secondi, per il catalogo e le anteprime
ATTESA_DOWNLOAD = 60 * 5    # secondi senza dati prima di rinunciare al download
BLOCCO = 64 * 1024
MASSIMO_CATALOGO = 512 * 1024
MASSIMO_ANTEPRIMA = 8 * 1024 * 1024
AGENTE = "OkubaiOneNeuralVoices-elenco"
NOME_BASE = "okubaiOneNeuralVoices"
PREFISSO_VOCE = "okubaiOneNeuralVoicesVoce"
CARTELLA_PACCHETTO = "okubaiOneNeuralVoices_voci"   # come synthDrivers/okubaiOneNeuralVoices/voci.py
FILE_VOCE = "voce.json"
_ID = re.compile(r"^[a-z][a-z0-9]{0,31}$")
_HEX = re.compile(r"^[0-9a-f]{64}$")
_NOME_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
SBARRA_INVERSA = chr(92)

CARTELLA = "cartella"      # voce installata dall'elenco (cartella di configurazione): si cambia subito
COMPONENTE = "componente"  # voce installata come pacchetto separato (0.4.0): componente aggiuntivo di NVDA


class ErroreAggiornamento(Exception):
	"""Errore con un messaggio già in italiano, da mostrare all'utente."""


class Annullato(Exception):
	pass


# --------------------------------------------------------------------------- versioni
def versione_in_numeri(testo):
	"""'0.4.0' -> (0, 4); le parti non numeriche finali si ignorano ('1.2b' -> (1, 2))."""
	numeri = []
	for parte in str(testo or "").strip().lstrip("vV").split("."):
		m = re.match(r"\d+", parte)
		if not m:
			break
		numeri.append(int(m.group(0)))
	while len(numeri) > 1 and numeri[-1] == 0:
		numeri.pop()
	return tuple(numeri)


def e_piu_nuova(remota, locale):
	return versione_in_numeri(remota) > versione_in_numeri(locale)


def nome_componente_voce(ident):
	return PREFISSO_VOCE + ident[:1].upper() + ident[1:]


def megabyte(n):
	return max(1, int(round((n or 0) / 1e6)))


# --------------------------------------------------------------------------- catalogo
def indirizzo_valido(url, consenti_http=False):
	try:
		p = urllib.parse.urlsplit(str(url))
	except ValueError:
		return False
	if p.scheme == "https" and p.netloc:
		return True
	return bool(consenti_http and p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"))


def risolvi(base_url, nome, consenti_http=False):
	"""URL completo di un file della release: assoluto se già lo è, altrimenti base_url + nome."""
	nome = str(nome or "").strip()
	if not nome:
		return None
	if nome.startswith(("https://", "http://")):
		return nome if indirizzo_valido(nome, consenti_http) else None
	if not _NOME_FILE.match(nome) or ".." in nome:
		return None
	return base_url + urllib.parse.quote(nome)


def _intero(x):
	try:
		n = int(x)
	except (TypeError, ValueError):
		return None
	return n if n > 0 else None


def _hex(x):
	h = str(x or "").strip().lower()
	return h if _HEX.match(h) else None


def _file_info(d, base_url, consenti_http, obbligatorio_sha=True):
	"""{"file", "url", "dimensione", "sha256"} da un elemento del catalogo, o None se non valido."""
	if not isinstance(d, dict):
		return None
	url = risolvi(base_url, d.get("file"), consenti_http)
	dim = _intero(d.get("dimensione"))
	sha = _hex(d.get("sha256"))
	if not url or not dim or (obbligatorio_sha and not sha):
		return None
	return {"file": os.path.basename(urllib.parse.urlsplit(url).path), "url": url, "dimensione": dim, "sha256": sha}


def analizza_catalogo(dati, url_catalogo=URL_CATALOGO, consenti_http=False):
	"""Il catalogo voci.json (bytes o str) in forma comoda:
	{"versione", "tag", "base_url", "componente": {...} o None, "voci": OrderedDict id -> voce}.
	Le voci non valide si saltano; un catalogo di formato più nuovo dà un errore che invita ad aggiornare."""
	try:
		if isinstance(dati, bytes):
			dati = dati.decode("utf-8-sig")
		j = json.loads(dati)
	except (UnicodeDecodeError, ValueError) as e:
		raise ErroreAggiornamento("L'elenco delle voci pubblicato non è valido.") from e
	if not isinstance(j, dict) or not isinstance(j.get("voci"), list):
		raise ErroreAggiornamento("L'elenco delle voci pubblicato non è valido.")
	try:
		formato = int(j.get("formato") or 1)
	except (TypeError, ValueError):
		raise ErroreAggiornamento("L'elenco delle voci pubblicato non è valido.")
	if formato > FORMATO:
		raise ErroreAggiornamento("L'elenco delle voci richiede una versione più nuova di Okubai.One Neural Voices. "
			"Aggiorna il componente e riprova.")
	tag = str(j.get("tag") or "").strip()
	base_url = str(j.get("base_url") or "").strip()
	if not base_url and re.match(r"^[A-Za-z0-9._-]{1,64}$", tag):
		base_url = URL_DOWNLOAD + tag + "/"
	if not base_url:
		# come ultima possibilità, la cartella del catalogo stesso
		base_url = str(url_catalogo).rsplit("/", 1)[0] + "/"
	if not base_url.endswith("/"):
		base_url += "/"
	if not indirizzo_valido(base_url, consenti_http):
		raise ErroreAggiornamento("L'elenco delle voci pubblicato non è valido.")
	componente = None
	c = j.get("componente")
	if isinstance(c, dict):
		f = _file_info(c, base_url, consenti_http)
		versione = str(c.get("versione") or "").strip()
		if f and versione_in_numeri(versione) and str(c.get("id") or NOME_BASE) == NOME_BASE:
			componente = dict(f, versione=versione, nome=str(c.get("nome") or "Okubai.One Neural Voices"),
				novita=str(c.get("novita") or "").strip(), nvda_minima=str(c.get("nvda_minima") or ""))
	voci = OrderedDict()
	for v in j["voci"]:
		if not isinstance(v, dict):
			continue
		ident = str(v.get("id") or "").strip()
		if not _ID.match(ident) or ident in voci:
			continue
		voce = {
			"id": ident,
			"nome": str(v.get("nome") or ident.capitalize()).strip() or ident.capitalize(),
			"genere": str(v.get("genere") or "").strip(),
			"descrizione": str(v.get("descrizione") or "").strip(),
			"versione": str(v.get("versione") or "").strip(),
			"inclusa": bool(v.get("inclusa")),
			"file": None,
			"sha256_contenuto": _hex(v.get("sha256_contenuto")),
			"versione_minima": str(v.get("versione_minima_nvda_addon") or "").strip(),
			"anteprima": None,
		}
		if not voce["inclusa"]:
			f = _file_info(v, base_url, consenti_http)
			if f is None or not versione_in_numeri(voce["versione"]):
				continue  # voce scaricabile senza file valido: non si può proporre
			voce["file"] = dict(f, versione=voce["versione"], voce=ident, titolo=voce["nome"])
		a = v.get("anteprima")
		if isinstance(a, str):
			a = {"file": a}
		if isinstance(a, dict):
			url = risolvi(base_url, a.get("file"), consenti_http)
			if url:
				voce["anteprima"] = {"file": os.path.basename(urllib.parse.urlsplit(url).path), "url": url,
					"dimensione": _intero(a.get("dimensione")), "sha256": _hex(a.get("sha256"))}
		voci[ident] = voce
	return {"versione": str(j.get("versione") or ""), "tag": tag, "base_url": base_url,
		"componente": componente, "voci": voci}


def _apri(url, attesa, ripara_certificati=None):
	richiesta = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Cache-Control": "no-cache",
		"Accept": "application/octet-stream, application/json;q=0.9, */*;q=0.5"})
	try:
		return urllib.request.urlopen(richiesta, timeout=attesa)
	except OSError as e:
		motivo = getattr(e, "reason", None)
		if ripara_certificati is not None and "CERTIFICATE_VERIFY_FAILED" in str(motivo or e):
			# Windows scarica i certificati radice solo quando servono: come fa NVDA, si chiede
			# di aggiornarli e si riprova una volta.
			ripara_certificati()
			return urllib.request.urlopen(richiesta, timeout=attesa)
		raise


def leggi_catalogo(url=URL_CATALOGO, consenti_http=False, ripara_certificati=None):
	if not indirizzo_valido(url, consenti_http):
		raise ErroreAggiornamento("L'indirizzo dell'elenco delle voci non è valido.")
	try:
		with _apri(url, ATTESA_RETE, ripara_certificati) as r:
			dati = r.read(MASSIMO_CATALOGO + 1)
	except Exception as e:
		codice = getattr(e, "code", None)
		if codice == 404:
			raise ErroreAggiornamento("Non c'è ancora un elenco delle voci pubblicato.") from e
		if codice in (403, 429):
			raise ErroreAggiornamento("Il servizio delle voci è occupato. Riprova più tardi.") from e
		raise ErroreAggiornamento("Non riesco a leggere l'elenco delle voci. "
			"Controlla la connessione a internet e riprova più tardi.") from e
	if len(dati) > MASSIMO_CATALOGO:
		raise ErroreAggiornamento("L'elenco delle voci pubblicato non è valido.")
	return analizza_catalogo(dati, url, consenti_http)


# --------------------------------------------------------------------------- download
def controlla_pacchetto(percorso, componente):
	"""Il file è un componente aggiuntivo di NVDA (zip con manifest.ini) con il nome atteso."""
	try:
		with zipfile.ZipFile(percorso) as z:
			testo = z.read("manifest.ini").decode("utf-8-sig", "replace")
	except (OSError, KeyError, zipfile.BadZipFile):
		return False
	for riga in testo.splitlines():
		chiave, uguale, valore = riga.partition("=")
		if uguale and chiave.strip() == "name":
			return valore.strip().strip('"').strip() == componente
	return False


def sha256_file(percorso):
	h = hashlib.sha256()
	with open(percorso, "rb") as f:
		for b in iter(lambda: f.read(1 << 20), b""):
			h.update(b)
	return h.hexdigest()


def scarica(info, destinazione, avanzamento=None, annullato=None, ripara_certificati=None):
	"""Scarica info["url"] in destinazione (prima in destinazione.parziale) e controlla misura e
	SHA-256 (obbligatori) e, se c'è info["componente"], il nome nel manifest.
	avanzamento(letti, totale) durante il download; annullato() -> True interrompe."""
	if not info.get("sha256") or not info.get("dimensione"):
		raise ErroreAggiornamento("Mancano le informazioni per controllare il file: per sicurezza non verrà scaricato.")
	h = hashlib.sha256()
	letti = 0
	parziale = destinazione + ".parziale"
	try:
		with _apri(info["url"], ATTESA_DOWNLOAD, ripara_certificati) as r:
			totale = info["dimensione"]
			with open(parziale, "wb") as f:
				while True:
					if annullato is not None and annullato():
						raise Annullato()
					blocco = r.read(BLOCCO)
					if not blocco:
						break
					letti += len(blocco)
					if letti > totale:
						raise ErroreAggiornamento("Il file scaricato è più grande del previsto: per sicurezza non verrà installato.")
					f.write(blocco)
					h.update(blocco)
					if avanzamento is not None:
						avanzamento(letti, totale)
	except (Annullato, ErroreAggiornamento):
		_togli(parziale)
		raise
	except Exception as e:
		_togli(parziale)
		raise ErroreAggiornamento("Il download si è interrotto. Controlla la connessione e riprova.") from e
	if letti != info["dimensione"]:
		_togli(parziale)
		raise ErroreAggiornamento("Il file scaricato è incompleto. Riprova più tardi.")
	if h.hexdigest() != info["sha256"]:
		_togli(parziale)
		raise ErroreAggiornamento("Il file scaricato non corrisponde a quello pubblicato: per sicurezza non verrà installato.")
	if info.get("componente") and not controlla_pacchetto(parziale, info["componente"]):
		_togli(parziale)
		raise ErroreAggiornamento("Il file scaricato non è un componente di Okubai.One Neural Voices: "
			"per sicurezza non verrà installato.")
	os.replace(parziale, destinazione)
	return destinazione


def scarica_anteprima(info, cartella, ripara_certificati=None):
	"""Scarica (una volta sola) l'ascolto di prova di una voce e restituisce il percorso del file."""
	os.makedirs(cartella, exist_ok=True)
	nome = re.sub(r"[^A-Za-z0-9.-]", "_", info.get("file") or "anteprima.wav")
	percorso = os.path.join(cartella, "%s-%s" % ((info.get("sha256") or "x")[:12], nome))
	if os.path.isfile(percorso) and info.get("sha256") and sha256_file(percorso) == info["sha256"]:
		return percorso
	try:
		with _apri(info["url"], ATTESA_RETE, ripara_certificati) as r:
			dati = r.read(MASSIMO_ANTEPRIMA + 1)
	except Exception as e:
		raise ErroreAggiornamento("Non riesco a scaricare l'ascolto di prova. "
			"Controlla la connessione a internet e riprova.") from e
	if len(dati) > MASSIMO_ANTEPRIMA or not dati.startswith(b"RIFF") or (
			info.get("sha256") and hashlib.sha256(dati).hexdigest() != info["sha256"]):
		raise ErroreAggiornamento("L'ascolto di prova non è valido.")
	tmp = percorso + ".parziale"
	with open(tmp, "wb") as f:
		f.write(dati)
	os.replace(tmp, percorso)
	return percorso


# --------------------------------------------------------------------------- voci installate
def leggi_voce_json(cartella):
	try:
		with open(os.path.join(cartella, FILE_VOCE), encoding="utf-8-sig") as f:
			j = json.load(f)
	except (OSError, ValueError):
		return None
	if not isinstance(j, dict) or not _ID.match(str(j.get("id") or "")):
		return None
	return j


def _modello_presente(cartella, modello):
	b = os.path.join(cartella, modello)
	return os.path.isfile(b + ".onnx.json") and (os.path.isfile(b + ".onnx") or (
		os.path.isfile(b + ".enc.onnx") and os.path.isfile(b + ".dec.onnx")))


def voce_valida(cartella, ident):
	"""La cartella contiene la voce con questo id, completa (voce.json con quell'id e il modello)."""
	j = leggi_voce_json(cartella)
	if not j or j.get("id") != ident:
		return False
	modello = str(j.get("modello") or ident)
	if os.path.basename(modello) != modello or modello.startswith("."):
		return False
	return _modello_presente(cartella, modello)


def sha256_contenuto_cartella(cartella):
	"""Impronta del suono di una voce (CONTRATTO.md): tutti i file della cartella tranne voce.json,
	in ordine di nome; per ciascuno nome + byte zero + contenuto + byte zero. Vuota se non si legge."""
	try:
		nomi = sorted((n for n in os.listdir(cartella) if n != FILE_VOCE and os.path.isfile(os.path.join(cartella, n))),
			key=lambda n: n.encode("utf-8"))
	except OSError:
		return ""
	if not nomi:
		return ""
	h = hashlib.sha256()
	zero = bytes(1)
	try:
		for n in nomi:
			h.update(n.encode("utf-8"))
			h.update(zero)
			with open(os.path.join(cartella, n), "rb") as f:
				for b in iter(lambda: f.read(1 << 20), b""):
					h.update(b)
			h.update(zero)
	except OSError:
		return ""
	return h.hexdigest()


def voci_in_cartella(radice):
	"""{id: {"versione", "tipo", "cartella", "nome", "addon", "attesa"}} delle voci di una cartella."""
	out = {}
	if not radice:
		return out
	try:
		nomi = sorted(os.listdir(radice))
	except OSError:
		return out
	for n in nomi:
		p = os.path.join(radice, n)
		if "." in n or not os.path.isdir(p):
			continue
		j = leggi_voce_json(p)
		if j and j["id"] == n:
			out[n] = {"versione": str(j.get("versione") or "0"), "tipo": CARTELLA, "cartella": p,
				"nome": str(j.get("nome") or n.capitalize()), "addon": None, "attesa": False}
	return out


def voci_in_pacchetti(componenti):
	"""Le voci installate come pacchetti separati (componenti aggiuntivi okubaiOneNeuralVoicesVoce...)."""
	out = {}
	for a in componenti or ():
		nome = str(getattr(a, "name", "") or "")
		if not nome.startswith(PREFISSO_VOCE) or getattr(a, "isPendingRemove", False) or getattr(a, "isDisabled", False):
			continue
		radice = os.path.join(getattr(a, "path", "") or "", CARTELLA_PACCHETTO)
		for ident, v in voci_in_cartella(radice).items():
			if ident in out:
				continue
			out[ident] = dict(v, tipo=COMPONENTE, addon=a, attesa=bool(getattr(a, "isPendingInstall", False)))
	return out


def unisci_installate(in_cartella, in_pacchetti):
	"""Le voci della cartella hanno la precedenza: sono quelle che si gestiscono dall'elenco.
	Per una voce presente in tutti e due i posti si ricorda il pacchetto (da rimuovere)."""
	out = dict(in_pacchetti)
	for ident, v in in_cartella.items():
		p = in_pacchetti.get(ident)
		out[ident] = dict(v, pacchetto=p["addon"] if p else None)
	return out


def aggiornamento_voce(voce_cat, inst, impronta=sha256_contenuto_cartella):
	"""Vero se la voce del catalogo è più nuova di quella installata e il suono è cambiato."""
	if not voce_cat or not inst or not voce_cat.get("file") or inst.get("attesa"):
		return False
	if not e_piu_nuova(voce_cat["versione"], inst["versione"]):
		return False
	remota = voce_cat.get("sha256_contenuto")
	if remota and impronta is not None:
		locale = impronta(inst["cartella"])
		if locale and locale == remota:
			return False
	return True


def richiede_base(voce_cat, versione_base):
	"""La voce richiede un componente base più nuovo di quello installato."""
	m = (voce_cat or {}).get("versione_minima") or ""
	return bool(m) and e_piu_nuova(m, versione_base)


def da_aggiornare(catalogo, versione_base, installate, impronta=sha256_contenuto_cartella):
	"""Elementi da proporre negli aggiornamenti: il componente base (se più nuovo) e le voci installate
	con una versione più nuova. Le voci non installate non si propongono: si installano dall'elenco."""
	out = []
	c = (catalogo or {}).get("componente")
	if c and e_piu_nuova(c["versione"], versione_base):
		out.append(dict(c, tipo=COMPONENTE, componente=NOME_BASE, titolo="Okubai.One Neural Voices",
			installata=versione_base, voce=None))
	for ident, inst in sorted((installate or {}).items()):
		v = ((catalogo or {}).get("voci") or {}).get(ident)
		if v and aggiornamento_voce(v, inst, impronta) and not richiede_base(v, versione_base):
			out.append(dict(v["file"], tipo=CARTELLA, installata=inst["versione"], vecchio=inst))
	return out


# --------------------------------------------------------------------------- installazione
def _membri_voce(z, ident):
	"""I file di okubaiOneNeuralVoices_voci/ID/ dentro il pacchetto, con nomi sicuri. Un nome
	pericoloso (sottocartelle, due punti, percorsi assoluti, barre inverse) rende il pacchetto non valido."""
	prefisso = CARTELLA_PACCHETTO + "/" + ident + "/"
	out = []
	for i in z.infolist():
		grezzo = i.filename
		if SBARRA_INVERSA in grezzo or grezzo.startswith("/") or ":" in grezzo or ".." in grezzo.split("/"):
			raise ErroreAggiornamento("Il pacchetto della voce non è valido.")
		if grezzo.endswith("/"):
			continue
		if grezzo.startswith(CARTELLA_PACCHETTO + "/") and not grezzo.startswith(prefisso):
			raise ErroreAggiornamento("Il pacchetto non contiene la voce attesa.")
		if not grezzo.startswith(prefisso):
			continue  # manifest.ini e simili: non si estraggono
		resto = grezzo[len(prefisso):]
		if not resto or "/" in resto or resto.startswith(".") or not _NOME_FILE.match(resto):
			raise ErroreAggiornamento("Il pacchetto della voce non è valido.")
		out.append((i, resto))
	return out


def _cartella_nuova(radice, ident):
	if not _ID.match(str(ident)):
		raise ErroreAggiornamento("Il nome della voce non è valido.")
	os.makedirs(radice, exist_ok=True)
	nuova = os.path.join(radice, ident + ".nuova")
	shutil.rmtree(nuova, ignore_errors=True)
	return nuova


def _controlla_nuova(nuova, ident):
	if not voce_valida(nuova, ident):
		shutil.rmtree(nuova, ignore_errors=True)
		raise ErroreAggiornamento("Il pacchetto della voce non è valido.")
	return nuova


def prepara_in_cartella(pacchetto, radice, ident):
	"""Estrae la voce dal pacchetto .nvda-addon in radice/ID.nuova e la controlla.
	Restituisce la cartella preparata; sostituisci() la mette al suo posto."""
	nuova = _cartella_nuova(radice, ident)
	try:
		with zipfile.ZipFile(pacchetto) as z:
			membri = _membri_voce(z, ident)
			if not membri:
				raise ErroreAggiornamento("Il pacchetto non contiene la voce.")
			os.makedirs(nuova)
			for info, nome in membri:
				with z.open(info) as sorgente, open(os.path.join(nuova, nome), "wb") as dest:
					shutil.copyfileobj(sorgente, dest, BLOCCO)
	except ErroreAggiornamento:
		shutil.rmtree(nuova, ignore_errors=True)
		raise
	except Exception as e:
		shutil.rmtree(nuova, ignore_errors=True)
		raise ErroreAggiornamento("Non riesco a preparare la voce. Controlla lo spazio libero sul disco.") from e
	return _controlla_nuova(nuova, ident)


def prepara_da_cartella(sorgente, radice, ident):
	"""Copia una voce già presente sul computer (un pacchetto separato della 0.4.0) in radice/ID.nuova."""
	if not voce_valida(sorgente, ident):
		raise ErroreAggiornamento("La voce installata come pacchetto separato non è completa.")
	nuova = _cartella_nuova(radice, ident)
	try:
		os.makedirs(nuova)
		for n in sorted(os.listdir(sorgente)):
			p = os.path.join(sorgente, n)
			if os.path.isfile(p) and _NOME_FILE.match(n):
				shutil.copyfile(p, os.path.join(nuova, n))
	except Exception as e:
		shutil.rmtree(nuova, ignore_errors=True)
		raise ErroreAggiornamento("Non riesco a copiare la voce. Controlla lo spazio libero sul disco.") from e
	return _controlla_nuova(nuova, ident)


def _rinomina(da, a, tentativi=12, pausa=0.25):
	"""Rinomina, riprovando per qualche secondo: su Windows il motore può tenere ancora aperti i file."""
	for n in range(tentativi):
		try:
			os.rename(da, a)
			return True
		except OSError:
			if n == tentativi - 1:
				return False
			time.sleep(pausa)


def sostituisci(radice, ident):
	"""Mette radice/ID.nuova al posto di radice/ID con due rinomine: la voce vecchia resta intera
	finché la nuova non è al suo posto (se qualcosa va storto si rimette la vecchia)."""
	finale = os.path.join(radice, ident)
	nuova = finale + ".nuova"
	if not os.path.isdir(nuova):
		raise ErroreAggiornamento("Non riesco a installare la voce.")
	vecchia = None
	if os.path.exists(finale):
		vecchia = "%s.vecchia%d" % (finale, int(time.time() * 1000))
		if not _rinomina(finale, vecchia):
			shutil.rmtree(nuova, ignore_errors=True)
			raise ErroreAggiornamento("La voce è in uso e non si può sostituire adesso. Riavvia NVDA e riprova.")
	if not _rinomina(nuova, finale):
		if vecchia:
			_rinomina(vecchia, finale)
		shutil.rmtree(nuova, ignore_errors=True)
		raise ErroreAggiornamento("Non riesco a installare la voce.")
	if vecchia:
		shutil.rmtree(vecchia, ignore_errors=True)  # se è ancora in uso la toglie pulisci_avanzi() al prossimo avvio
	return finale


def rimuovi_da_cartella(radice, ident):
	finale = os.path.join(radice, ident)
	if not os.path.isdir(finale):
		return False
	tolta = "%s.rimossa%d" % (finale, int(time.time() * 1000))
	if not _rinomina(finale, tolta):
		raise ErroreAggiornamento("La voce è in uso e non si può togliere adesso. Riavvia NVDA e riprova.")
	shutil.rmtree(tolta, ignore_errors=True)
	return True


_AVANZO = re.compile(r"^[a-z][a-z0-9]{0,31}[.](nuova|vecchia[0-9]+|rimossa[0-9]+)$")


def pulisci_avanzi(radice):
	"""Toglie le copie lasciate a metà (.nuova, .vecchia..., .rimossa...) da un'operazione interrotta."""
	try:
		nomi = os.listdir(radice)
	except (OSError, TypeError):
		return 0
	n = 0
	for nome in nomi:
		if _AVANZO.match(nome):
			shutil.rmtree(os.path.join(radice, nome), ignore_errors=True)
			n += 1
	return n


def _togli(percorso):
	try:
		os.remove(percorso)
	except OSError:
		pass


# --------------------------------------------------------------------------- testi
def descrivi(voce, inst, versione_base="0", aggiornabile=False):
	"""La riga dell'elenco per una voce, da leggere con la sintesi.
	aggiornabile: risultato di aggiornamento_voce (calcolato prima, perché legge i file)."""
	testo = voce["nome"]
	if voce.get("genere"):
		testo += ", voce " + voce["genere"]
	if voce.get("inclusa"):
		return testo + ": inclusa in Okubai.One Neural Voices, voce predefinita"
	f = voce.get("file")
	if inst is None:
		stato = "non installata"
		if f and f.get("dimensione"):
			stato += ", circa %d megabyte" % megabyte(f["dimensione"])
		if richiede_base(voce, versione_base):
			stato += ", richiede l'aggiornamento di Okubai.One Neural Voices"
		return testo + ": " + stato
	if inst.get("attesa"):
		return testo + ": installata, attiva dopo il riavvio di NVDA"
	stato = "installata"
	if inst.get("tipo") == COMPONENTE:
		stato += " come pacchetto separato"
	stato += ", versione %s" % inst["versione"]
	if aggiornabile and f:
		stato += ", aggiornamento alla %s disponibile, circa %d megabyte" % (f["versione"], megabyte(f["dimensione"]))
	return testo + ": " + stato
