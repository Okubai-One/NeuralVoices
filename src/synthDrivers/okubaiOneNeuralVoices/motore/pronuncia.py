# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - pronuncia italiana per la sintesi
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Normalizzazione del testo e trascrizione in fonemi, sempre in italiano.

Tutto il testo passa da qui prima della sintesi:
1. le parole straniere frequenti (Windows, programmi, siti) sono sostituite dalla
   pronuncia italiana scritta nel lessico;
2. orari, date, sigle, nomi di file, indirizzi e simboli diventano parole italiane;
3. le parole scritte allo stesso modo ma con accento diverso ("lèggere" e
   "leggère") ricevono l'accento giusto secondo le parole vicine (omografi.py);
4. il testo risultante è trascritto da eSpeak NG con la sola lingua italiana;
   se eSpeak prova comunque a cambiare lingua, i fonemi stranieri vengono
   ricondotti ai suoni italiani più vicini.
"""
import os
import re
import unicodedata

try:
	from . import omografi as _omografi
	from . import numeri_it as _numeri
except ImportError:
	import omografi as _omografi
	import numeri_it as _numeri

_CARTELLA = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- lessico

def carica_lessico(percorso=None):
	lessico = {}
	percorso = percorso or os.path.join(_CARTELLA, "lessico_it.tsv")
	with open(percorso, encoding="utf-8") as f:
		for riga in f:
			riga = riga.rstrip("\n")
			if not riga.strip() or riga.lstrip().startswith("#") or "\t" not in riga:
				continue
			parola, pron = riga.split("\t", 1)
			lessico[parola.strip().lower()] = pron.strip()
	return lessico

LESSICO = carica_lessico()
# lessico condiviso degli accenti (parole italiane che eSpeak NG accentua male)
if os.path.exists(os.path.join(_CARTELLA, "accenti_it.tsv")):
	LESSICO.update(carica_lessico(os.path.join(_CARTELLA, "accenti_it.tsv")))

# parole e nomi inglesi letti con i suoni italiani (il lessico ha la precedenza)
def _carica_inglese():
	inglese = {}
	percorso = os.path.join(_CARTELLA, "inglese_it.tsv")
	if not os.path.exists(percorso):
		return inglese
	with open(percorso, encoding="utf-8") as f:
		for riga in f:
			if riga.startswith("#") or "\t" not in riga:
				continue
			parola, pron = riga.rstrip("\n").split("\t", 1)
			inglese[parola] = "/%s/" % pron
	return inglese

INGLESE = _carica_inglese()
# articoli e preposizioni con apostrofo davanti a una parola inglese: l'app, dell'iPhone
_ELISIONI = {"l": "l", "dell": "del", "nell": "nel", "all": "al", "dall": "dal", "sull": "sul",
	"coll": "kol", "un": "un", "quest": "kwest", "quell": "kwel", "d": "d", "c": "tʃ"}

# ---------------------------------------------------------------- nomi italiani

LETTERE = {
	"a": "a", "b": "bi", "c": "ci", "d": "di", "e": "e", "f": "èffe", "g": "gi",
	"h": "àcca", "i": "i", "j": "i lunga", "k": "càppa", "l": "èlle", "m": "èmme",
	"n": "ènne", "o": "o", "p": "pi", "q": "cu", "r": "èrre", "s": "èsse", "t": "ti",
	"u": "u", "v": "vu", "w": "dòppia vu", "x": "ìcs", "y": "ìpsilon", "z": "zèta",
	"à": "a accentata", "è": "e accentata grave", "é": "e accentata acuta",
	"ì": "i accentata", "í": "i accentata", "ò": "o accentata", "ó": "o accentata",
	"ù": "u accentata", "ú": "u accentata", "ç": "ci cedìglia", "ñ": "ènne con tìlde",
	"á": "a con accento acuto", "â": "a con accento circonflesso", "ä": "a con dieresi",
	"ã": "a con tìlde", "å": "a con cerchietto", "æ": "a e legate", "ê": "e con accento circonflesso",
	"ë": "e con dieresi", "î": "i con accento circonflesso", "ï": "i con dieresi",
	"ô": "o con accento circonflesso", "ö": "o con dieresi", "õ": "o con tìlde", "ø": "o barrata",
	"œ": "o e legate", "û": "u con accento circonflesso", "ü": "u con dieresi", "ÿ": "ìpsilon con dieresi",
	"ß": "esse tedesca", "ğ": "gi con breve", "ş": "esse con cedìglia", "ı": "i senza punto",
	"ł": "elle barrata", "ð": "eth", "þ": "thorn",
}
# Nelle sigle le vocali si leggono con l'accento, perché la lettera conti come sillaba.
LETTERE_SIGLA = dict(LETTERE, a="à", e="è", i="ì", o="ò", u="ù", b="bì", c="cì", d="dì",
	g="gì", p="pì", q="cù", t="tì", v="vù")

CIFRE = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove"]

SIMBOLI = {
	" ": "spàzio", "\t": "tabulazione", "\n": "a capo", ".": "punto", ",": "vìrgola",
	";": "punto e vìrgola", ":": "due punti", "!": "punto esclamativo",
	"?": "punto interrogativo", "'": "apòstrofo", "’": "apòstrofo", "\"": "virgolette",
	"“": "virgolette aperte", "”": "virgolette chiuse", "«": "virgolette aperte",
	"»": "virgolette chiuse", "(": "parèntesi aperta", ")": "parèntesi chiusa",
	"[": "parèntesi quadra aperta", "]": "parèntesi quadra chiusa",
	"{": "parèntesi graffa aperta", "}": "parèntesi graffa chiusa", "-": "trattino",
	"–": "trattino", "—": "lineetta", "_": "sottolineato", "@": "chiòcciola",
	"#": "cancelletto", "%": "percento", "&": "e commerciale", "*": "asterisco",
	"+": "più", "=": "uguale", "/": "barra", "\\": "barra rovescia", "|": "barra verticale",
	"<": "minore", ">": "maggiore", "~": "tilde", "^": "accento circonflesso",
	"`": "accento grave", "$": "dòllaro", "€": "èuro", "£": "sterlina", "§": "paràgrafo",
	"°": "gradi", "©": "copyright", "®": "marchio registrato", "™": "marchio",
	"…": "puntini di sospensione", "•": "punto elenco", "¶": "fine paràgrafo",
	"±": "più o meno", "×": "per", "÷": "diviso", "µ": "micro", "¿": "punto interrogativo rovesciato",
	"¡": "punto esclamativo rovesciato", "¬": "negazione", "¨": "dieresi", "´": "accento acuto",
	"¤": "segno di valuta", "¥": "ièn", "¢": "centèsimi", "·": "punto medio", "º": "ordinale maschile",
	"ª": "ordinale femminile", "¦": "barra interrotta", "‰": "per mille", "†": "croce",
	"′": "primo", "″": "secondi", "„": "virgolette basse", "‚": "virgoletta bassa",
	"‘": "apòstrofo aperto", "\u00ad": "trattino facoltativo",
	"🆓": "pulsante gratis", "🆕": "pulsante nuovo", "🆙": "pulsante su", "🛜": "rete senza fili",
	"🆗": "pulsante ok", "🆒": "pulsante cool", "\u00a0": "spàzio", "\u200b": "spàzio vuoto",
}

# Altri simboli ed emoji: tabella generata da build/genera_caratteri.py (nomi dei simboli di
# NVDA in italiano e nomi italiani delle emoji dai dati Unicode CLDR).
def _carica_caratteri():
	tab = {}
	try:
		with open(os.path.join(_CARTELLA, "caratteri_it.tsv"), encoding="utf-8") as f:
			for riga in f:
				if riga.startswith("#") or "\t" not in riga:
					continue
				k, nome = riga.rstrip("\n").split("\t", 1)
				if k and nome:
					tab[k] = nome
	except OSError:
		pass
	return tab

CARATTERI = _carica_caratteri()
_MAX_SEQUENZA = max((len(k) for k in CARATTERI), default=1)
_VS16 = "\ufe0f"
_DIACRITICI = {"\u0300": "accento grave", "\u0301": "accento acuto", "\u0302": "accento circonflesso",
	"\u0303": "tìlde", "\u0308": "dieresi", "\u030a": "cerchietto", "\u0327": "cedìglia",
	"\u030c": "pipa", "\u0306": "breve", "\u0304": "màcron", "\u0328": "codina", "\u0307": "punto"}


def _e_emoji(c):
	o = ord(c)
	return (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF
		or 0x1F1E6 <= o <= 0x1F1FF or o in (0x2122, 0x2139, 0x231A, 0x231B, 0x2328, 0x23CF, 0x3030, 0x303D, 0x3297, 0x3299)
		or 0x23E9 <= o <= 0x23FA)


def nome_sequenza(t, i):
	"""(nome, lunghezza) della sequenza emoji o del simbolo che inizia in t[i], oppure (None, 0)."""
	for n in range(min(_MAX_SEQUENZA + 4, len(t) - i), 0, -1):
		pezzo = t[i:i + n]
		chiave = pezzo.replace(_VS16, "")
		if chiave in CARATTERI:
			return CARATTERI[chiave], n
	return None, 0


def sostituisci_emoji(t):
	"""Le emoji nel testo diventano il loro nome italiano ("Ciao 😀" -> "Ciao, faccina con un gran sorriso")."""
	if t.isascii():
		return t
	out = []
	i = 0
	ultimo_emoji = False
	while i < len(t):
		c = t[i]
		if _e_emoji(c):
			nome, n = nome_sequenza(t, i)
			if nome:
				out.append((", " if ultimo_emoji else " ") + nome + " ")
				i += n
				ultimo_emoji = True
				continue
			# ™ e altri simboli classificati come emoji ma presenti in SIMBOLI: non scartarli
			if c in SIMBOLI:
				out.append((", " if ultimo_emoji else " ") + SIMBOLI[c] + " ")
				i += 1
				ultimo_emoji = True
				continue
			if c != _VS16 and not (0x1F3FB <= ord(c) <= 0x1F3FF):
				out.append(" ")
			i += 1
			continue
		if c in (_VS16, "\u200d"):
			i += 1
			continue
		if not c.isspace():
			ultimo_emoji = False
		out.append(c)
		i += 1
	return "".join(out)

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
	"agosto", "settembre", "ottobre", "novembre", "dicembre"]

# Estensioni dei file lette dopo la parola "punto".
ESTENSIONI = {"docx", "doc", "xlsx", "xls", "pptx", "ppt", "pdf", "txt", "rtf", "odt",
	"jpg", "jpeg", "png", "gif", "bmp", "svg", "mp3", "mp4", "wav", "avi", "mkv", "zip",
	"rar", "7z", "exe", "msi", "dll", "ini", "log", "html", "htm", "css", "js", "py",
	"json", "xml", "csv", "iso", "epub", "md", "lnk", "bat", "nvda-addon",
	# 0.8.11: file di programmazione e di Linux/Android (script.sh, app.apk)
	"sh", "apk", "java", "kt", "cpp", "tsv", "yml", "yaml", "conf", "gz", "tar", "deb"}

# ---------------------------------------------------------------- funzioni di servizio

def compita(sigla):
	"""Legge una sigla lettera per lettera, con i nomi italiani."""
	parti = []
	for c in sigla.lower():
		if c.isdigit():
			parti.append(CIFRE[int(c)])
		else:
			parti.append(LETTERE_SIGLA.get(c, c))
	return " ".join(parti)

def _cifre_a_gruppi(cifre, con_virgole=True):
	"""Cifre una per una (PIN, codice di verifica, CAP), a gruppi di tre per i codici lunghi."""
	nomi = [CIFRE[int(c)] for c in cifre]
	if len(nomi) <= 4 or not con_virgole:
		return " ".join(nomi)
	g = 4 if len(nomi) in (8,) else 3
	return ", ".join(" ".join(nomi[i:i + g]) for i in range(0, len(nomi), g))

def nome_carattere(c):
	"""Nome italiano di un singolo carattere, per l'eco della tastiera e la lettura per caratteri."""
	if not c:
		return ""
	b = c.lower()
	if b in LETTERE:
		return LETTERE[b]
	if c in "0123456789":
		return CIFRE[int(c)]
	if c in SIMBOLI:
		return SIMBOLI[c]
	nome, n = nome_sequenza(c, 0)
	if nome and n == len(c):
		return nome
	# lettera con segni (per esempio ŵ): lettera di base e nomi dei segni
	scomposto = unicodedata.normalize("NFD", c)
	if len(scomposto) > 1 and scomposto[0].lower() in LETTERE:
		segni = [_DIACRITICI.get(x) for x in scomposto[1:]]
		if all(segni):
			return LETTERE[scomposto[0].lower()] + " con " + " e ".join(segni)
	return c

_VOCALI = set("aeiouàèéìíòóùú")

# Parole italiane brevi che in un testo tutto maiuscolo non vanno compitate.
_PAROLE_BREVI = {"di", "da", "in", "il", "lo", "la", "le", "li", "gli", "un", "no", "si",
	"se", "ma", "ho", "ha", "hai", "al", "ed", "ad", "od", "or", "ne", "ci", "vi", "mi",
	"ti", "tu", "io", "re", "fa", "va", "sa", "su", "tra", "fra", "per", "con", "non",
	"che", "chi", "del", "dal", "nel", "sul", "col", "una", "uno", "due", "tre", "sei",
	"po", "oh", "eh", "ah", "uh", "be", "to", "su", "me", "te", "ce", "ve", "do", "sto", "qui",
	"qua", "ora", "voi", "noi", "lui", "lei", "suo", "tuo", "mio", "via", "dai", "dei", "nei",
	"sui", "coi", "agli", "alle", "allo", "che", "poi", "mai", "sì", "là", "già", "più", "può"}

ABBREVIAZIONI = {"n.b.": "nota bene", "ecc.": "eccetera", "es.": "esempio", "pag.": "pàgina",
	"pagg.": "pàgine", "tel.": "telèfono", "cell.": "cellulare", "sig.": "signor",
	"sig.ra": "signora", "dott.": "dottór", "dott.ssa": "dottoressa", "prof.": "professor",
	"prof.ssa": "professoressa", "ing.": "ingegner", "avv.": "avvocato", "art.": "artìcolo",
	"cap.": "capìtolo", "fig.": "figura", "vol.": "volume", "n.": "nùmero", "p.es.": "per esempio",
	"ca.": "circa", "max.": "màssimo", "min.": "mìnimo", "tab.": "tabella", "rif.": "riferimento",
	"c.a.": "cortese attenzione", "s.p.a.": "esse pi a", "s.r.l.": "esse erre elle", "p.s.": "pi esse",
	"c.so": "corso", "p.zza": "piazza", "p.za": "piazza", "v.le": "viale", "int.": "interno",
	"loc.": "località", "fraz.": "frazione", "prov.": "provìncia", "c/o": "presso",
	"sig.na": "signorina", "egr.": "egrègio", "gent.": "gentile", "gent.ma": "gentilìssima",
	"gent.mo": "gentilìssimo", "ill.mo": "illustrìssimo", "spett.le": "spettàbile",
	"tot.": "totale", "q.tà": "quantità", "pz.": "pezzi", "cad.": "cadauno", "prot.": "protocollo", "c/c": "conto corrente",  # 3 dic 2026
	 "nr.": "nùmero", "n°": "nùmero", "nº": "nùmero",
	# 0.7.1: giorni, abbreviazioni comuni, latino e inglese di uso comune
	"lun.": "lunedì", "merc.": "mercoledì", "giov.": "giovedì", "ven.": "venerdì", "sab.": "sàbato", "dom.": "doménica",
	"etc.": "eccetera", "pp.": "pàgine", "artt.": "artìcoli", "lett.": "lèttera", "arch.": "architetto",
	"a.c.": "avanti Cristo", "d.c.": "dopo Cristo", "q.b.": "quanto basta", "mr.": "mìster", "mrs.": "mìssis", "dr.": "dottór",
	"a/r": "andata e ritorno", "srl": "esse erre elle", "c.d.": "cosiddetto", "u.e.": "u e",
	"c.c.": "ci ci", "s.s.": "esse esse", "f.lli": "fratelli", "sec.": "sècolo", "nov.": "novembre", "dic.": "dicembre",
	"genn.": "gennaio", "febbr.": "febbraio", "sett.": "settembre", "ott.": "ottobre", "apr.": "aprile", "giu.": "giugno",
	"lug.": "luglio", "feb.": "febbraio", "ag.": "agosto",
	# 0.8.8: rimandi, titoli, documenti e leggi (prima si compitavano o si leggevano come parole)
	"segg.": "seguenti", "seg.": "seguente", "cfr.": "confronta", "ved.": "vedi", "all.": "allegato",
	"sigg.": "signori", "dr.ssa": "dottoressa", "sen.": "senatore", "on.": "onorévole", "mons.": "monsignor",
	"geom.": "geòmetra", "rag.": "ragionier", "d.lgs.": "decreto legislativo", "d.l.": "decreto legge",
	"d.p.r.": "dì pì èrre", "trad.": "traduzione", "ecc.ma": "eccellentìssima", "ecc.mo": "eccellentìssimo",
	"p.iva": "partita iva", "c.f.": "còdice fiscale", "cod.": "còdice", "fisc.": "fiscale",
	# 0.8.12 (30 nov, ripresa)
	"cass.": "cassazione", "civ.": "civile",
	# 4 dic 2026
	"sez.": "sezione", "n.d.": "non disponìbile", "s.n.c.": "esse enne ci", "s.a.s.": "esse a esse", "p.v.": "pròssimo venturo"}
# abbreviazioni che sono anche parole o che cambiano col contesto: solo prima o dopo un numero
_ABBR_NUMERO = {"mar.": ("marzo", "martedì"), "mag.": ("maggio", None), "ago.": ("agosto", None), "set.": ("settembre", None), "gen.": ("gennaio", None)}

def _e_sigla(parola):
	"""Vero se una parola in maiuscolo va letta lettera per lettera."""
	if not (2 <= len(parola) <= 6) or not parola.isupper() or not parola.isalpha():
		return False
	p = parola.lower()
	if not any(c in _VOCALI for c in p):
		return True
	# tre consonanti di fila non italiane, oppure due lettere sole: si compita
	if p in _PAROLE_BREVI:
		return False
	if len(p) == 2:
		return True
	gruppi = re.findall(r"[^aeiouàèéìíòóù]{3,}", p)  # 4 dic 2026: anche le vocali accentate sono vocali (PERCHÉ)
	if not gruppi or re.search(r"(str|scr|spr|spl)", p):
		return False
	# 4 dic 2026: gruppi di tre consonanti normali in italiano (ANCHE, ENTRA, SEMPRE, CONTRO, ALTRO, PERCHÉ, OCCHI,
	# OFFRE, SCHEDA): parola, non sigla (prima si compitava: "à ènne cì àcca è")
	return not all(_RE_GRUPPO_IT.fullmatch(g) for g in gruppi)

_RE_GRUPPO_IT = re.compile(r"(?:[lmnrs]|([bcdfgptv])(?=\1))?(?:[bcdfgptv][rl]|[cg]h)")

def _numero_in_parole(n):
	return str(n)  # i numeri interi li legge già bene eSpeak in italiano

# ---------------------------------------------------------------- normalizzazione

_TRATTINI = "\u2010\u2011\u2012\u2212\u00ad"
_RE_URL = re.compile(r"\b(?:https?://|www\.)[^\s]+", re.I)
_RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_RE_ORA = re.compile(r"\b([01]?\d|2[0-3]|24(?=:00)):([0-5]\d)\b(?![.,:]\d)")  # 2 dic 2026: anche 24:00
_RE_ORA_PUNTO = re.compile(r"\b((?:ore|alle|dalle|entro le|verso le|le)\s+)([01]?\d|2[0-3]|24(?=\.00))\.([0-5]\d)\b", re.I)
_RE_ABBR = re.compile(r"(?<![\w.])(" + "|".join(re.escape(a) for a in sorted(ABBREVIAZIONI, key=len, reverse=True)) + r")(?=[\s,;:!?)\]]|$|\.(?=\s|$))", re.I)  # 3 dic 2026: anche "a/r." a fine frase
_RE_DATA = re.compile(r"\b(0?[1-9]|[12]\d|3[01])[/.-](0?[1-9]|1[0-2])[/.-](\d{4}|\d{2})\b")
_RE_FILE = re.compile(r"\b([\w-]+)\.(" + "|".join(sorted((re.escape(e) for e in ESTENSIONI), key=len, reverse=True)) + r")\b", re.I)
_RE_PAROLA = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿ]+)*")
_RE_CAMEL = re.compile(r"(?<=[a-zà-ÿ])(?=[A-Z])")
_RE_LETTERA_NUMERO = re.compile(r"\b([A-Za-z])(\d+)\b")

def _leggi_url(m):
	testo = m.group(0)
	coda = ""
	while testo and testo[-1] in ".,;:!?)]}\"'":
		coda = testo[-1] + coda
		testo = testo[:-1]
	testo = re.sub(r"^https?://", lambda x: compita(x.group(0)[:-3]) + " due punti barra barra ", testo, flags=re.I)
	pezzi = re.split(r"([./:?=&_-])", testo)
	out = []
	nomi = {".": "punto", "/": "barra", ":": "due punti", "?": "punto interrogativo",
		"=": "uguale", "&": "e commerciale", "_": "sottolineato", "-": "trattino"}
	for p in pezzi:
		if not p:
			continue
		if p in nomi:
			out.append(nomi[p])
		elif p.lower() == "www":
			out.append(LESSICO["www"])
		else:
			out.append(p)
	return " " + " ".join(out) + coda + " "

# 0.8.11: percorso che comincia con / ~/ ./ ../ oppure con almeno due barre fra nomi (Documenti/Scuola/compito.pdf)
_RE_PERCORSO = re.compile(r"(?<![\w/~.])(?:~|\.\.?)?/[\w.~-]*(?:/[\w.~-]*)*|(?<![\w/])[\w.~-]+(?:/[\w.~-]+){2,}/?")

def _leggi_percorso(m):
	out = []
	for i, p in enumerate(re.split(r"(/)", m.group(0))):
		if p == "/":
			out.append("barra")
		elif p == "~":
			out.append("tilde")
		elif p in (".", ".."):
			out.append(" ".join(["punto"] * len(p)))
		elif p.startswith(".") and len(p) > 1:
			out.append("punto " + p[1:])  # cartelle nascoste: .config
		elif p:
			out.append(p)
	return " " + " ".join(out) + " "

def _leggi_email(m):
	utente, dominio = m.group(0).split("@", 1)
	dominio = " punto ".join(dominio.split("."))
	utente = " punto ".join(utente.split("."))
	return " %s chiòcciola %s " % (utente, dominio)

def _leggi_ora_hm(h, mi):
	if h == 0 and mi == 0:
		return " mezzanotte "
	return " %d " % h if mi == 0 else " %d e %d " % (h, mi)

def _leggi_durata(m):
	pre, h, mi, se = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
	if pre or len(m.group(2)) == 2:  # ore 07:05:30: ora del giorno, come prima
		return " %s%d e %d minuti e %d secondi " % (pre or "", h, mi, se)
	# 1:23:45 = durata (lettore multimediale): un'ora, ventitré minuti e quarantacinque secondi
	parti = []
	if h: parti.append("un'ora" if h == 1 else "%d ore" % h)
	if mi or h: parti.append("un minuto" if mi == 1 else "%d minuti" % mi)
	parti.append("un secondo" if se == 1 else "%d secondi" % se)
	return " " + ", ".join(parti[:-1]) + (" e " if len(parti) > 1 else "") + parti[-1] + " "

def _leggi_ora(m):
	return _leggi_ora_hm(int(m.group(1)), int(m.group(2)))

def _leggi_data(m):
	g, me, a = int(m.group(1)), int(m.group(2)), m.group(3)
	giorno = "primo" if g == 1 else str(g)
	return " %s %s %s " % (giorno, MESI[me - 1], a)

def _leggi_file(m):
	nome, est = m.group(1), m.group(2).lower()
	pron = LESSICO.get(est) or (est if len(est) > 3 and any(c in _VOCALI for c in est) else compita(est))
	return "%s punto %s" % (nome, pron)

_MAIUSCOLO = [False]

# Sigle che coincidono con parole italiane: si leggono come sigla solo se scritte in maiuscolo.
SOLO_MAIUSCOLE = {"AI": "a ì", "IA": "i à", "NO": "no", "SI": "si", "IT": "i tì", "PA": "pi à",
	"CAP": "cap"}

# Sigle scritte in maiuscolo: quelle che in italiano si dicono come parola e quelle che si
# compitano anche se contengono vocali (le altre seguono _e_sigla).
SIGLE_PAROLA = {"CEO": "sì ì ò", "JSON": "gèison", "WOW": "uàu", "NATO": "nato", "ONU": "onu", "USA": "usa",
	"IVA": "iva", "RAI": "rai", "ANSA": "ansa", "ISTAT": "istat", "FIAT": "fiat", "IBAN": "iban",
	"PUK": "puk", "TAR": "tar", "INAIL": "inail", "ANAS": "anas", "UNESCO": "unesco",
	"UNICEF": "unicef", "AIDS": "aids", "SPID": "spid", "ISEE": "isee", "IMU": "imu",
	"IRPEF": "irpef", "LED": "led", "SIM": "sim", "UFO": "ufo", "DOC": "doc", "ATAC": "atac",
	"FAQ": "fak", "RAM": "ràm", "ROM": "ròm", "LAN": "lan", "ASCII": "aschi", "ISO": "iso",
	"CUP": "cup", "TAC": "tac", "COVID": "còvid", "OK": "okèi", "CAPS": "caps", "LOCK": "lòk"}
SIGLE_COMPITATE = {"ASL", "FBI", "SOS", "CGIL", "CISL", "UIL", "ATM", "BCE", "OMS", "HIV",
	"UK", "BBC", "CNN", "CIE", "GPS", "OCR", "USB", "CD", "DVD", "TV", "PC", "UE", "UA",
	"IA", "AI", "API", "URL", "PEC", "INPS", "IRES", "ATA", "ASI", "ESA", "ONG", "OGM", "OSS",
	"CIA", "IOS", "IP", "IT", "UI", "ID", "USD", "GBP", "CHF"}


def _maiuscola(w):
	"""Lettura di una parola tutta maiuscola (o con iniziale e resto maiuscolo): sigla compitata,
	sigla detta come parola, oppure parola normale in minuscolo (niente lettere staccate,
	niente enfasi del maiuscolo)."""
	if w in SIGLE_PAROLA:
		return SIGLE_PAROLA[w]
	if w in SIGLE_COMPITATE and not _MAIUSCOLO[0]:
		return compita(w)
	low = w.lower()
	if low in _PAROLE_BREVI:
		return low
	if low in LESSICO:
		return LESSICO[low]
	if _MAIUSCOLO[0] and len(low) > 3 and low in INGLESE:  # testo tutto maiuscolo: parole, non sigle
		return INGLESE[low]
	if _e_sigla(w) and not (_MAIUSCOLO[0] and (len(w) > 3 or low in _PAROLE_BREVI) and any(c in _VOCALI for c in low)):
		return compita(w)
	return low


def _parola(m):
	w = m.group(0)
	chiave = w.lower().replace("’", "'")
	if w in SOLO_MAIUSCOLE:
		return SOLO_MAIUSCOLE[w]
	if len(w) >= 2 and w.isupper() and w.isalpha():
		return _maiuscola(w)
	if chiave in LESSICO:
		return LESSICO[chiave]
	# articolo o preposizione con apostrofo: l'account, dell'app, un'email
	if "'" in chiave:
		prima, _, dopo = chiave.partition("'")
		originale = w.replace("’", "'").partition("'")[2]
		if originale in SOLO_MAIUSCOLE:
			return w[:len(prima) + 1].replace("’", "'") + SOLO_MAIUSCOLE[originale]
		if dopo in LESSICO:
			return w[:len(prima) + 1].replace("’", "'") + LESSICO[dopo]
		if dopo in INGLESE and prima in _ELISIONI:
			return "/" + _ELISIONI[prima] + INGLESE[dopo][1:]
		if len(originale) >= 2 and originale.isupper() and originale.isalpha():
			return w[:len(prima) + 1].replace("’", "'").lower() + _maiuscola(originale)  # l'INPS, dell'ASL
	# parole composte con trattino: ognuna per conto suo
	if "-" in w:
		return " ".join(_parola(_RE_PAROLA.match(p)) if _RE_PAROLA.match(p) else p for p in w.split("-"))
	# plurale inglese di una parola nota: links, browsers
	if chiave.endswith("s") and chiave[:-1] in LESSICO and len(chiave) > 3:
		return LESSICO[chiave[:-1]]
	if chiave in INGLESE:
		return INGLESE[chiave]
	if _e_sigla(w) and not (_MAIUSCOLO[0] and len(w) > 3 and any(c in _VOCALI for c in chiave)):
		return compita(w)
	if _MAIUSCOLO[0] and w.isupper():
		return w.lower()
	# nomi scritti attaccati: MyFolder -> My Folder
	parti = _RE_CAMEL.split(w)
	if len(parti) > 1:
		return " ".join(_parola(_RE_PAROLA.match(p)) for p in parti if p)
	return w

def _simbolo_isolato(m):
	return " %s " % SIMBOLI[m.group(0)]

# NVDA, prima di passare il testo alla sintesi, applica i suoi dizionari e i simboli di
# punteggiatura (livello predefinito "alcuni"): "17/11/2026" arriva come "17 barra 11 barra 2026",
# "il 3°" come "il 3 gradi". Qui si ricompongono le forme che altrimenti si leggerebbero male.
_RE_NVDA_DATA = re.compile(r"\b(\d{1,2}) barra (\d{1,2}) barra (\d{2,4})\b")
_RE_NVDA_ORDINALE = re.compile(r"\b(il|al|del|nel|dal|sul|lo|allo|dello|nello|la|alla|della|nella|dalla|sulla)\s+(\d{1,2}) gradi\s+(?!(?:sotto|sopra|di|e|ed|o|a|in|circa|centigradi|celsius|fahrenheit)\b)(?=[a-zà-ù])", re.I)
_NOMI_ORDINALE_M = ("piano|posto|anno|grado|classificato|giorno|turno|livello|capitolo|round|compleanno|anniversario|episodio|tempo|gradino|trimestre|semestre|quadrimestre|"
	"appuntamento|tentativo|step|binario|atto|paragrafo|lotto|municipio|premio|scaglione|nella|nello|nel|in classifica|su")
_RE_NVDA_ORD2 = re.compile(r"\b(\d{1,2}) gradi\s+(?=(?:" + _NOMI_ORDINALE_M + r")\b)", re.I)
_RE_NVDA_SIGLA = re.compile(r"\b([A-Z]) punto ([A-Za-z])(?: punto ([A-Za-z]))?(?: punto ([A-Za-z]))?\b")


_UNITA_BASE = {"m": "metri", "km": "chilòmetri", "cm": "centìmetri", "mm": "millìmetri", "dm": "decìmetri"}
_RE_NVDA_UNITA = re.compile(r"(?<=\d)\s*(km|cm|mm|dm|m)\s*(?:apice\s*([23])|([²³]))(?![\w])|(?<=\d)\s*(km|m)\s*(?:barra|/)\s*(h|s)\b")


def _unita_nvda(m):
	if m.group(4):
		return " chilòmetri orari" if (m.group(4), m.group(5)) == ("km", "h") else (
			" metri al secondo" if (m.group(4), m.group(5)) == ("m", "s") else m.group(0))
	esp = m.group(2) or ("2" if m.group(3) == "²" else "3")
	return " %s %s" % (_UNITA_BASE[m.group(1)], "quadrati" if esp == "2" else "cubi")


_FRAZ_DEN = {2: ("mezzo", "mezzi"), 3: ("terzo", "terzi"), 4: ("quarto", "quarti"), 5: ("quinto", "quinti"),
	6: ("sesto", "sesti"), 8: ("ottavo", "ottavi"), 10: ("decimo", "decimi")}
_NUM_PICCOLI = ["", "un", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove"]
_RE_FRAZIONE = re.compile(r"(?<![\d/.,])(\d)\s*(?:/|\bbarra\b)\s*(\d{1,2})(?![\d/]|\s*(?:/|barra)\s*\d)")


def _frazione(m):
	n, d = int(m.group(1)), int(m.group(2))
	if not (0 < n < d) or d not in _FRAZ_DEN:
		return m.group(0)
	prima = m.string[max(0, m.start() - 12):m.start()].lower()
	if re.search(r"(pagina|pag\.?|pagine|pp\.?|numero|n\.|art\.?|articolo|capitolo|cap\.?|interno|int\.?|scala)\s*$", prima):
		return m.group(0)
	if n == 1 and d == 2:
		# "1/2" da solo è "un mezzo"; dopo un numero ("2 e 1/2", "ore 3 1/2") resta "mezzo"
		return "mezzo" if re.search(r"\d\s*(?:e\s*)?$", prima) else "un mezzo"
	return "%s %s" % (_NUM_PICCOLI[n], _FRAZ_DEN[d][0 if n == 1 else 1])


_ROMANI = {"I": 1, "V": 5, "X": 10, "L": 50}
_PRIMA_ROMANO = r"(?:secolo|sec\.|papa|re|regina|capitolo|cap\.|atto|parte|libro|tomo|volume|vol\.|canto|scena|legislatura|municipio)"
_RE_ROMANO_DOPO_NOME = re.compile(r"\b([A-ZÀ-Ù][a-zà-ù]+|" + _PRIMA_ROMANO + r")\s+([IVXL]{2,7}|[VX])\b(?!['’])", re.I)
_RE_ROMANO_PAROLA = re.compile(r"\b(" + _PRIMA_ROMANO + r")\s+(I)\b(?!['’])", re.I)
_RE_ROMANO_SECOLO = re.compile(r"\b([IVXL]{1,7})\s+(?=secolo|sec\.)")
# 0.8.12: genere dell'ordinale (regina Elisabetta II = seconda, classe V = quinta) e numero romano
# prima del nome (II guerra mondiale, XIX legislatura, VI capitolo)
_ROMANO_FEMMINILE = {"regina", "parte", "scena", "legislatura", "classe", "sezione", "edizione", "stagione",
	"puntata", "giornata", "tappa", "lezione", "fase", "divisione", "legione", "appendice", "tavola", "repubblica",
	"crociata", "guerra", "dinastia", "circoscrizione", "commissione", "sinfonia", "zona", "imperatrice", "principessa",
	"la", "una", "della", "alla", "nella", "dalla", "sulla"}
_ROMANO_MASCHILE_IN_A = {"luca", "andrea", "nicola", "mattia", "elia", "enea", "tobia", "geremia", "isaia", "zaccaria",
	"battista", "giona", "osea", "papa", "duca", "monarca", "patriarca", "poeta", "costa", "garcia", "sala", "silva"}
_ARTICOLI_F = {"la", "una", "della", "alla", "nella", "dalla", "sulla"}
_PRIMA_ROMANO_EXTRA = r"(?:classe|sezione|edizione|stagione|puntata|giornata|tappa|lezione|fase|divisione|legione|appendice|tavola)"
_RE_ROMANO_EXTRA = re.compile(r"\b(" + _PRIMA_ROMANO_EXTRA + r")\s+([IVXL]{1,7})\b(?!['’])")
_NOMI_DOPO_ROMANO_F = r"guerra|legislatura|edizione|giornata|stagione|puntata|tappa|lezione|classe|sezione|repubblica|crociata|circoscrizione|commissione|sinfonia|dinastia|fase"
_NOMI_DOPO_ROMANO_M = r"capitolo|canto|atto|libro|municipio|congresso|concilio|millennio|reggimento|corpo|governo|torneo|campionato|festival|centenario|anniversario|livello|grado|piano|volume|tomo"
_RE_ROMANO_PRIMA = re.compile(r"(?<![\w'’.-])([IVXL]{2,7})\s+(?=(?:(" + _NOMI_DOPO_ROMANO_F + r")|(?:" + _NOMI_DOPO_ROMANO_M + r"))\b)")


_NON_ROMANO_DOPO = {"generazione", "raggi", "fattore", "ora", "giorno", "punto", "asse", "mister", "model", "modello",
	"tipo", "formato", "taglia", "space", "series", "vitamina", "classe_", "versione", "piano_", "gruppo", "lettera", "serie"}


def _romano_femminile(parola):
	p = parola.lower()
	if p in _ROMANO_FEMMINILE:
		return True
	return parola[:1].isupper() and p.endswith("a") and len(p) > 2 and p not in _ROMANO_MASCHILE_IN_A


def _romano(r):
	"""Valore di un numero romano scritto bene (fino a 89), altrimenti None."""
	if not r or any(c not in _ROMANI for c in r):
		return None
	v = 0
	for i, c in enumerate(r):
		n = _ROMANI[c]
		v += -n if i + 1 < len(r) and _ROMANI[r[i + 1]] > n else n
	ok = None
	for k in range(1, 90):
		if _scrivi_romano(k) == r:
			ok = k
	return ok


def _scrivi_romano(n):
	out = ""
	for v, c in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
		while n >= v:
			out += c; n -= v
	return out


_RE_DOPO_MESE = re.compile(r"\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b", re.I)


def _romani(t):
	def dopo(m):
		if not m.group(2).isupper() or m.group(2) in ("XL", "XXL", "XXXL", "XS", "XXS") or re.match(r"(?i)tagli|misur|size", m.group(1)):
			return m.group(0)
		if m.group(1).lower() in _ARTICOLI_F and len(m.group(2)) == 1:
			return m.group(0)  # "La V è una lettera": lettera, non numero
		if len(m.group(2)) == 1 and (m.group(1).lower() in INGLESE or m.group(1).lower() in _NON_ROMANO_DOPO):
			return m.group(0)  # Xbox Series X, generazione X, asse X, vitamina X: lettera
		n = _romano(m.group(2))
		if n is not None and n <= 31 and _RE_DOPO_MESE.match(m.string, m.end()):
			# 2 dic 2026: Via XX Settembre, Piazza IV Novembre = venti settembre, quattro novembre (data, non ordinale)
			return "%s %s" % (m.group(1), "primo" if n == 1 else _numeri.cardinale(n))
		return m.group(0) if n is None else "%s %s" % (m.group(1), _numeri.ordinale(n, _romano_femminile(m.group(1))))
	t = _RE_ROMANO_PRIMA.sub(lambda m: (_numeri.ordinale(_romano(m.group(1)), bool(m.group(2))) + " ") if _romano(m.group(1)) else m.group(0), t)
	t = _RE_ROMANO_DOPO_NOME.sub(dopo, t)
	t = _RE_ROMANO_PAROLA.sub(dopo, t)
	t = _RE_ROMANO_EXTRA.sub(dopo, t)
	t = _RE_ROMANO_SECOLO.sub(lambda m: (_numeri.ordinale(_romano(m.group(1))) + " ") if _romano(m.group(1)) else m.group(0), t)
	return t


def _da_nvda(t):
	t = _RE_NVDA_DATA.sub(r"\1/\2/\3", t)
	t = _RE_NVDA_ORDINALE.sub(lambda m: "%s %sº " % (m.group(1), m.group(2)), t)
	t = re.sub(r"\b([Ss])ig punto (ra|na)\b", lambda m: m.group(1) + "ig." + m.group(2), t)
	t = re.sub(r"(?<=\d)\s+gradi\s+C\b", " gradi", t)
	t = re.sub(r"(?<=\d)\s+gradi\s+F\b", " gradi Fahrenheit", t)
	# unità con esponente o barra come le manda NVDA: "m apice 2", "km barra h"
	t = _RE_NVDA_UNITA.sub(_unita_nvda, t)
	t = _RE_FRAZIONE.sub(_frazione, t)
	t = _RE_NVDA_SIGLA.sub(lambda m: ".".join(x for x in m.groups() if x), t)
	# 0.8.5: segni che NVDA ha già trasformato in parole a livello "alcuni"
	# "N°3" -> "N gradi 3": è il numero, non una temperatura
	t = re.sub(r"\b[Nn] gradi\s+(?=\d)", "nùmero ", t)
	t = _RE_NVDA_ORD2.sub(lambda m: "%sº " % m.group(1), t)
	# "1° maggio" -> "1 gradi maggio": primo maggio
	t = re.sub(r"\b1 gradi\s+(?=(?:" + "|".join(MESI) + r")\b)", "primo ", t, flags=re.I)
	# abbreviazioni con il punto interno: "P punto zza" (P.zza), "v punto le" (v.le), "c barra o" (c/o)
	t = re.sub(r"\b([A-Za-z]{1,4}) (punto|barra) ([A-Za-z]{1,4})\b(\s*punto\b)?",
		lambda m: _abbr_da_nvda(m), t)
	return t


def _abbr_da_nvda(m):
	segno = "." if m.group(2) == "punto" else "/"
	chiave = (m.group(1) + segno + m.group(3)).lower()
	if m.group(4) and chiave + "." in ABBREVIAZIONI:
		return ABBREVIAZIONI[chiave + "."]
	if chiave in ABBREVIAZIONI:
		return ABBREVIAZIONI[chiave] + (m.group(4) or "")
	return m.group(0)


def _valuta(m):
	n = m.group(1) or m.group(4)
	v = m.group(2) or m.group(3)
	uno = n in ("1", "1,00", "1.00")
	nome = {"$": ("dòllaro", "dòllari"), "£": ("sterlina", "sterline")}[v][0 if uno else 1]
	# 0.8.5: 9.99 $ o 9,99 $: "nove dòllari e novantanove"
	d = re.fullmatch(r"(\d+)[.,](\d{2})", n)
	if d and not uno:
		intero = d.group(1)
		nome = {"$": ("dòllaro", "dòllari"), "£": ("sterlina", "sterline")}[v][0 if intero == "1" else 1]
		return "%s %s e %s" % ("un" if intero == "1" else intero, nome, d.group(2).lstrip("0") or "zero")
	return "%s %s" % ("un" if uno else n, nome)


def _valuta_centesimi(m):
	v = m.group(1) or m.group(6)
	intero = m.group(2) or m.group(4)
	cent = (m.group(3) or m.group(5)).lstrip("0") or "zero"
	nome = {"$": ("dòllaro", "dòllari"), "£": ("sterlina", "sterline")}[v][0 if intero == "1" else 1]
	return " %s %s e %s " % ("un" if intero == "1" else intero, nome, cent)


def _abbr_numero(m):
	"""mar. mag. ago. set.: mese se c'è un numero vicino (3 mar. 2025), "mar." da solo = martedì."""
	chiave = m.group(0).lower()
	mese, altro = _ABBR_NUMERO[chiave]
	prima, dopo = m.string[max(0, m.start() - 4):m.start()], m.string[m.end():m.end() + 5]
	if re.search(r"\d\s*$", prima) or re.match(r"\s*\d", dopo):
		return mese
	return altro if altro else m.group(0)

_FEMMINILI_SANTI = {"maria", "anna", "lucia", "chiara", "rita", "teresa", "caterina", "agata", "rosalia", "cecilia", "croce", "barbara", "elena", "sofia", "marta", "monica"}

_GIORNI_ABBR = {"lun": "lunedì", "mar": "martedì", "mer": "mercoledì", "gio": "giovedì", "ven": "venerdì", "sab": "sàbato", "dom": "doménica"}
_RE_SIGLA_PUNTI = re.compile(r"(?<![\w.])((?:[A-Z]\.){2,5})(?=\s+[A-Za-zÀ-ÖØ-öø-ÿ])")


def _sigla_punti(m):
	s = m.group(1)
	low = s.lower()
	if low in ABBREVIAZIONI and low not in ("a.c.", "d.c."):
		return s  # N.B., C.A., P.S., S.P.A.: restano abbreviazioni
	if low in ("a.c.", "d.c."):
		dopo = m.string[m.end():].lstrip()
		prima = m.string[:m.start()].rstrip()
		if not dopo[:1].isupper() or (prima and prima[-1].isdigit()):
			return s  # 44 a.C.: avanti Cristo
	return compita(s.replace(".", "")) + " "


def _santo(m):
	n = m.group(1)
	if n[0].lower() in "aeiou":
		return "Sant'" + n
	if n.lower() in _FEMMINILI_SANTI:
		return "Santa " + n
	if re.match(r"(?i)s[bcdfgklmnpqrstvz]|z|gn|ps|x", n):
		return "Santo " + n
	return "San " + n

_EMOTICON = [(":-)", "faccina sorridente"), (":)", "faccina sorridente"), (":-(", "faccina triste"), (":(", "faccina triste"),
	(";-)", "occhiolino"), (";)", "occhiolino"), (":-D", "risata"), (":D", "risata"), (":-P", "linguaccia"), (":P", "linguaccia"),
	(":-*", "bacio"), (":*", "bacio"), ("<3", "cuore"), (":'(", "faccina che piange"), ("xD", "risata"), ("XD", "risata"), (":-/", "faccina perplessa")]
_RE_EMOTICON = re.compile(r"(?:(?<=\s)|^)(" + "|".join(re.escape(a) for a, b in _EMOTICON) + r")(?=\s|$|[,.!?])")
_DIZ_EMOTICON = dict(_EMOTICON)

def _sostituisci_emoticon(t):
	return _RE_EMOTICON.sub(lambda m: " " + _DIZ_EMOTICON[m.group(1)] + " ", t)

def _data_iso(m):
	a, me, g = m.group(1), int(m.group(2)), int(m.group(3))
	return " %s %s %s " % ("primo" if g == 1 else str(g), MESI[me - 1], a)

_SIMBOLI_TESTO = {"≠": " diverso da ", "≤": " minore o uguale a ", "≥": " maggiore o uguale a ", "≈": " circa uguale a ",
	"∞": " infinito ", "√": " ràdice quadrata di ", "∑": " sommatoria ", "π": " pi greco ", "∆": " delta ", "Δ": " delta ",
	"←": " freccia a sinistra ", "→": " freccia a destra ", "↑": " freccia su ", "↓": " freccia giù ", "✓": " segno di spunta ",
	"✔": " segno di spunta ", "✗": " croce ", "✘": " croce ", "★": " stella ", "☆": " stella ", "♥": " cuore ", "❤": " cuore "}

# 0.8.8: prezzo per unità ("12 €/kg" = dodici euro al chilo), anche come lo manda NVDA ("€ barra kg")
_PER_UNITA = {"kg": "al chilo", "hg": "all'etto", "g": "al grammo", "l": "al litro", "lt": "al litro",
	"litro": "al litro", "m": "al metro", "mq": "al metro quadrato", "m²": "al metro quadrato", "km": "al chilòmetro",
	"h": "all'ora", "ora": "all'ora", "mese": "al mése", "anno": "all'anno", "giorno": "al giorno", "gg": "al giorno",
	"notte": "a notte", "persona": "a persona", "pax": "a persona", "pz": "al pezzo", "pezzo": "al pezzo",
	"kwh": "al chilowattora", "min": "al minuto", "settimana": "a settimana"}
_RE_PREZZO_UNITA = re.compile(r"(€|\$|£|\b(?:euro|èuro|dollari|dollaro|sterline|sterlina)\b)\s*(?:/|\bbarra\b)\s*(" +
	"|".join(sorted((re.escape(k) for k in _PER_UNITA), key=len, reverse=True)) + r")(?![\w²])", re.I)


def _prezzo_unita(m):
	return "%s %s" % (m.group(1), _PER_UNITA[m.group(2).lower()])


# 0.8.8: indirizzi senza http e senza www (github.com/Okubai-One, comune.roma.it)
_RE_DOMINIO = re.compile(r"(?<![\w@./])(?:[a-z0-9][a-z0-9-]*\.)+(?:com|it|org|net|eu|io|info|gov|edu|app|dev|tv|ch)(?:/[^\s]*)?(?![\w@-])", re.I)
_RE_DOMINIO_TLD = re.compile(r"\.(com|it|org|net|eu|io|info|gov|edu|app|dev|tv|ch)(?:/|$)")


# 0.8.8: dopo "uno" (scritto 1) l'unità e alcuni nomi vanno al singolare con "un"/"una"
_SINGOLARE = {"chilòmetri": "un chilòmetro", "chilogrammi": "un chilogrammo", "centìmetri": "un centìmetro",
	"millìmetri": "un millìmetro", "decìmetri": "un decìmetro", "metri": "un metro", "litri": "un litro",
	"grammi": "un grammo", "centilitri": "un centilitro", "decilitri": "un decilitro", "etti": "un etto", "vòlt": "un vòlt", "uàtt": "un uàtt", "decibèl": "un decibèl", "atmosfere": "un'atmosfera", "calorie": "una caloria", "chilocalorie": "una chilocaloria",
	"secondi": "un secondo", "minuti": "un minuto", "ore": "un'ora", "gradi": "un grado",
	"milioni": "un milione", "miliardi": "un miliardo", "chilowatt": "un chilowatt", "chilowattora": "un chilowattora",
	"gìga": "un gìga", "mèga": "un mèga", "chìlo": "un chìlo", "tèra": "un tèra", "chilo": "un chilo",
	"anno": "un anno", "anni": "un anno", "mese": "un mése", "mési": "un mése", "mesi": "un mése", "giorno": "un giorno", "giorni": "un giorno",
	"settimana": "una settimana", "settimane": "una settimana", "ora": "un'ora", "minuto": "un minuto",
	"secondo": "un secondo", "volta": "una volta", "volte": "una volta", "persona": "una persona",
	"persone": "una persona", "litro": "un litro", "metro": "un metro", "pezzo": "un pezzo", "pezzi": "un pezzo",
	"notte": "una notte", "notti": "una notte", "biglietto": "un biglietto", "messaggio": "un messaggio",
	"messaggi": "un messaggio", "bambino": "un bambino", "figlio": "un figlio", "figlia": "una figlia",
	"giocatore": "un giocatore", "stella": "una stella", "stelle": "una stella", "punto percentuale": "un punto percentuale",
	"punti percentuali": "un punto percentuale"}
# 0.8.12: "1 elemento selezionato", "Hai 1 nuova notifica": l'articolo giusto al posto di "uno". Solo con la cifra 1
# all'inizio, dopo la punteggiatura o dopo parole come "hai", "con", "solo": "Riga 1 colonna 2" e "Pagina 1 riga 3"
# restano "uno".
_NOMI_CONTATI = {"elemento": 0, "risultato": 0, "commento": 0, "errore": 0, "aggiornamento": 0, "contatto": 0,
	"avviso": 0, "utente": 0, "membro": 0, "partecipante": 0, "dispositivo": 0, "oggetto": 0, "documento": 0,
	"allegato": 0, "evento": 0, "iscritto": 0, "file": 0, "video": 0, "brano": 0, "messaggio": 0, "minuto": 0,
	"giorno": 0, "mese": 0, "anno": 0, "secondo": 0, "notifica": 1, "chiamata": 1, "richiesta": 1, "risposta": 1,
	"foto": 1, "email": 1, "e-mail": 1, "mail": 1, "app": 1, "immagine": 1, "canzone": 1, "settimana": 1, "ora": 1,
	"persona": 1, "volta": 1, "attività": 1, "visualizzazione": 1,
	# 3 dic 2026: ricette e farmaci (1 cucchiaio, 1 compressa)
	"cucchiaio": 0, "cucchiaino": 0, "bicchiere": 0, "pizzico": 0, "spicchio": 0, "uovo": 0, "tuorlo": 0,
	"tazza": 1, "tazzina": 1, "bustina": 1, "fetta": 1, "compressa": 1, "capsula": 1, "goccia": 1, "cipolla": 1, "carota": 1,
	# 4 dic 2026: quantità (1 milione, 1 centesimo, 1 paio, 1 decina)
	"milione": 0, "miliardo": 0, "centesimo": 0, "centinaio": 0, "migliaio": 0, "paio": 0, "etto": 0, "terzo": 0,
	"decina": 1, "dozzina": 1, "ventina": 1, "trentina": 1, "quarantina": 1, "cinquantina": 1, "quindicina": 1}
_AGGETTIVI_CONTATI = {"nuovo": 0, "nuova": 1, "altro": 0, "altra": 1, "solo": 0, "sola": 1, "ultimo": 0, "ultima": 1,
	"piccolo": 0, "piccola": 1, "vecchio": 0, "vecchia": 1}
_PRIMA_DI_UNO = {"hai", "ho", "ha", "abbiamo", "avete", "hanno", "c'è", "con", "e", "ed", "di", "da", "per", "solo",
	"soltanto", "ancora", "almeno", "circa", "più", "meno", "su", "tra", "fra", "contiene", "trovato", "trovati",
	"ricevuto", "selezionato", "aggiunto", "eliminato", "scaricato", "rimane", "manca", "resta", "dopo", "fra", "entro",
	# 3 dic 2026: ricette e farmaci (Aggiungere 1 cucchiaio, Prendere 1 compressa)
	"aggiungi", "aggiungere", "unisci", "unire", "versa", "versare", "prendi", "prendere", "assumere", "sciogliere", "sciogli"}
_RE_UNO_NOME = re.compile(r"(?<![\w.,:/'’+-])1\s+(?=(" + "|".join(sorted((re.escape(k) for k in list(_NOMI_CONTATI) + list(_AGGETTIVI_CONTATI)), key=len, reverse=True)) + r")\b(?![-'’]))", re.I)


def _uno_nome(m):
	prima = m.string[:m.start()].rstrip()
	if prima and prima[-1].isalnum():
		parola = re.findall(r"[\w'’]+$", prima)[0].lower().replace("’", "'")
		if parola not in _PRIMA_DI_UNO:
			return m.group(0)
	w = m.group(1).lower()
	f = _NOMI_CONTATI.get(w, _AGGETTIVI_CONTATI.get(w))
	if f:
		return "un'" if w[0] in "aeiouàèéìòù" else "una "
	return "uno " if re.match(r"(?:s[^aeiouàèéìòù]|z|gn|ps|x|y|i[aeiou])", w) else "un "

_RE_UNO_UNITA = re.compile(r"(?<![\w'’])(?<!virgola )([Uu])no (" + "|".join(sorted((re.escape(k) for k in _SINGOLARE), key=len, reverse=True)) +
	r")\b(?:( quadrati| cubi| orari)\b)?")
_AGGETTIVI_SING = {" quadrati": " quadrato", " cubi": " cubo", " orari": " orario"}


def _uno_unita(m):
	t = _SINGOLARE[m.group(2)]
	if m.group(1) == "U":
		t = t[0].upper() + t[1:]
	return t + (_AGGETTIVI_SING[m.group(3)] if m.group(3) else "")


# 0.8.12 (30 nov, ripresa): tasti scritti in due parole, come già nel lessico (pgup, capslock)
_TASTI_COMPOSTI = {
	# valori = chiavi già presenti (o aggiunte) nel lessico, così _parola non riapplica l'inglese
	"page up": "pgup", "page down": "pgdn",
	"num lock": "numlock", "caps lock": "capslock",
	"print screen": "printscreen", "scroll lock": "scrolllock",
}
_RE_TASTI_COMPOSTI = re.compile(r"\b(" + "|".join(re.escape(k) for k in _TASTI_COMPOSTI) + r")\b", re.I)


# 1 dic 2026: operazioni con il risultato (10 - 3 = 7, 8 / 2 = 4, 6 : 3 = 2), anche come le manda NVDA ("uguale", "barra"):
# il meno non sparisce più e la barra e i due punti si leggono "diviso". Solo se c'è "=" o "uguale" dopo l'operazione.
_NUM_CONTO = r"-?\d+(?:[.,]\d+)?"
_OP_CONTO = r"(?:[-+*/:×÷x]|\b(?:meno|barra|diviso|per|più|due punti)\b)"
_RE_CONTO = re.compile(r"(?<![\w.,/:-])" + _NUM_CONTO + r"(?:\s*" + _OP_CONTO + r"\s*" + _NUM_CONTO + r")+(?=\s*(?:=|\buguale\b)\s*-?\d)")
_OPERATORI = {"-": " meno ", "/": " diviso ", ":": " diviso ", "*": " per ", "÷": " diviso ", "barra": " diviso ", "due punti": " diviso "}

def _conto(m):
	return re.sub(r"(?<=\d)\s*([-/:*÷]|\bbarra\b|\bdue punti\b)\s*(?=-?\d)", lambda o: _OPERATORI[o.group(1)], m.group(0))

# 1 dic 2026: "10k follower", "1,5k" = diecimila, millecinquecento (prima "diecik"); 4k/8k video restano
_RE_MIGLIAIA_K = re.compile(r"(?<![\w.,])(\d{1,3})(?:[.,](\d))?k\b(?!['’-])")
_DOPO_K = r"\s+(?:follower|followers|iscritti|abbonati|visualizzazioni|views|like|mi piace|utenti|persone|passi|euro|èuro|€|dollari|copie|download|messaggi|commenti)\b"

def _migliaia_k(m):
	n = int(m.group(1)) * 1000 + int(m.group(2) or 0) * 100
	if n < 10000 and not re.match(_DOPO_K, m.string[m.end():], re.I):
		return m.group(1) + "K" if not m.group(2) and m.group(1) in ("2", "4", "5", "8") else m.group(0)  # video in 4k = quattro cappa
	return str(n)

# 1 dic 2026: codici di valuta (EUR 15,00, USD 20, 50 GBP, CHF 30): prima "eur quindici virgola zero zero", "ù èsse dì vénti"
# 1 dic 2026: indirizzi IP (192.168.1.1) con "punto", non con le pause da fine frase
_OTT = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
_RE_IP = re.compile(r"(?<![\d.,])(" + _OTT + r"(?:\." + _OTT + r"){3})(?!\d|[.,]\d)")

_SIMBOLO_CODICE = {"EUR": "€", "USD": "$", "GBP": "£"}
def _codice_valuta(m):
	cod = m.group(1) or m.group(4)
	n = m.group(2) or m.group(3)
	if cod == "CHF":
		return "%s franchi svìzzeri" % n
	return ("%s %s" % (n, _SIMBOLO_CODICE[cod])) if cod == "EUR" else (_SIMBOLO_CODICE[cod] + n)
_N_VALUTA = r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"
_RE_CODICE_VALUTA = re.compile(r"\b(EUR|USD|GBP|CHF)\s?(" + _N_VALUTA + r")(?![\d,.]\d)|(?<![\w.,])(" + _N_VALUTA + r")\s?(EUR|USD|GBP|CHF)\b")

# 2 dic 2026: unità di misura dopo un numero (sensibili alle maiuscole: V e W solo maiuscole, mai A, t, q, ha, N)
_UNITA_2DIC = [("mAh", "milliampèr ora"), ("mA", "milliampèr"), ("kV", "chilovòlt"), ("mV", "millivòlt"), ("V", "vòlt"),
	("MW", "megauàtt"), ("W", "uàtt"), ("kΩ", "chiloòm"), ("MΩ", "megaòm"), ("Ω", "òm"), ("dB", "decibèl"),
	("kHz", "chiloèrz"), ("Hz", "èrz"), ("kcal", "chilocalorie"), ("cal", "calorie"), ("hPa", "ettopascal"), ("atm", "atmosfere"),
	("µm", "micròmetri"), ("μm", "micròmetri"), ("nm", "nanòmetri"), ("cl", "centilitri"), ("dl", "decilitri"),
	("gr", "grammi"), ("hg", "etti"), ("mcg", "microgrammi"), ("µg", "microgrammi"), ("mph", "miglia orarie")]


def _pollici(t):
	"""2 dic 2026: 6,1" e 55" dopo un numero = pollici; le virgolette che chiudono una citazione ("ciao 5") restano."""
	out, aperte, i = [], False, 0
	for m in re.finditer(r'"|″', t):
		dopo = t[m.end():m.end() + 1]
		pollice = (m.group(0) == "″" or not aperte) and re.search(r"\d\s?$", t[:m.start()]) and (dopo == "" or dopo in " ,.;:!?)")
		out.append(t[i:m.start()]); i = m.end()
		if pollice:
			out.append(" pollici")
		else:
			out.append(m.group(0))
			if m.group(0) == '"':
				aperte = not aperte
	out.append(t[i:])
	return "".join(out)


# 3 dic 2026: apostrofo usato al posto dell'accento finale (tastiere senza accenti, SMS, vecchi sistemi):
# "perche'", "citta'", "E' tardi", "lunedi'". Prima eSpeak sbagliava l'accento (pˈɛrke, tʃˈitːa, lʊnˈedɪ)
# e "E'" diventava la congiunzione "e". Non tocca le virgolette semplici ('ciao') né l'elisione (l'albero).
_RE_APO_ACCENTO = re.compile(r"(?<=[A-Za-zÀ-ÿ])([aeiouAEIOU])'(?![A-Za-zÀ-ÿ0-9])")
_RE_APO_APERTO = re.compile(r"(?:(?<=[\s(\[«“\":])|^)'(?=[A-Za-zÀ-ÿ])")
_APO_NON = {"de", "co", "pe", "po", "mo"}  # de' Medici, co' (coi), pe' (per): elisioni; po' e mo' restano come prima (eSpeak già con l'accento, frasi frequenti)
_APO_ACUTO = {"ne", "se"}  # né, sé
# parole brevi (fino a 3 lettere): solo queste hanno l'accento; le altre sono elisioni (mi' = mio, su' = suo, ca' = casa)
_APO_BREVI = {"e", "si", "la", "li", "ne", "se", "te", "da", "di", "fa", "va", "sta", "piu", "puo", "giu", "gia", "cio", "blu"}
_RE_APO_E_SOLA = re.compile(r"(?<![A-Za-zÀ-ÿ'])([eE])'(?![A-Za-zÀ-ÿ0-9])")


def _apostrofo_accento(t):
	# per ogni virgoletta semplice aperta ('ciao), la chiusura è l'ultimo apostrofo non di elisione prima
	# della virgoletta aperta seguente (o della fine della riga): "'non e' vero'" = è vero, chiusa dopo vero
	aperti = [m.start() for m in _RE_APO_APERTO.finditer(t)]
	chiusure = set()
	for k, a in enumerate(aperti):
		fine = aperti[k + 1] if k + 1 < len(aperti) else len(t)
		nl = t.find("\n", a)
		if 0 <= nl < fine:
			fine = nl
		cand = [m.start() for m in re.finditer("'", t[a + 1:fine]) if not (m.start() > 0 and t[a + m.start()].isalpha() and a + m.start() + 2 < len(t) and t[a + m.start() + 2].isalpha())]
		if cand:
			chiusure.add(a + 1 + cand[-1])
	def chiude(i):
		return i in chiusure
	def sost(m):
		i = m.start(1)
		inizio = i
		while inizio > 0 and t[inizio - 1].isalpha():
			inizio -= 1
		base = t[inizio:i + 1].lower()
		if base in _APO_NON or (len(base) <= 3 and base not in _APO_BREVI) or chiude(i + 1):
			return m.group(0)
		v = m.group(1)
		if v.lower() == "e":
			acc = "é" if base.endswith("che") or base in _APO_ACUTO else "è"
		else:
			acc = {"a": "à", "i": "ì", "o": "ò", "u": "ù"}[v.lower()]
		return acc.upper() if v.isupper() else acc
	t = _RE_APO_ACCENTO.sub(sost, t)
	# "E' tardi", "e' vero": la e da sola con l'apostrofo è il verbo
	return _RE_APO_E_SOLA.sub(lambda m: m.group(0) if chiude(m.start() + 1) else ("È" if m.group(1) == "E" else "è"), t)


def normalizza(testo, omografi=True):
	"""Trasforma il testo in italiano leggibile da eSpeak NG senza cambi di lingua.
	Con omografi=True scrive anche l'accento sulle parole ambigue (vedi omografi.py)."""
	t = unicodedata.normalize("NFC", testo)
	if t.strip() == "and":
		# "&" letto da solo: la tabella italiana di NVDA lo chiama "and"
		return "e commerciale"
	for c in _TRATTINI:
		t = t.replace(c, "-")
	t = t.replace("’", "'").replace("‘", "'").replace("\u00a0", " ").replace("\u202f", " ")
	t = re.sub(r"(?:(?<=\s)|^)'(?=\d{2}\b)", "", t)  # 0.8.12 ripresa: Anni '80, nel '68 (l'apostrofo restava)
	if "'" in t:
		t = _apostrofo_accento(t)  # 3 dic 2026: perche', citta', e' (apostrofo al posto dell'accento)
	# 4 dic 2026: accento grave al posto dell'acuto (perchè, poichè, ventitrè, nè, sè stesso): in italiano è sempre é
	t = re.sub(r"(?<=\w)(ch|tr|CH|TR)([èÈ])(?![\w'])", lambda m: m.group(1) + ("é" if m.group(2) == "è" else "É"), t)
	t = re.sub(r"(?<![\w'])([nNsS])è(?![\w'])", lambda m: m.group(1) + "é", t)
	t = _RE_TASTI_COMPOSTI.sub(lambda m: _TASTI_COMPOSTI[m.group(0).lower()], t)
	t = sostituisci_emoji(t)
	t = re.sub(r"\bOkubai\.One\b", "Okubai One", t, flags=re.I)
	t = _da_nvda(t)
	t = _romani(t)
	lettere = [c for c in t if c.isalpha()]
	_MAIUSCOLO[0] = len(lettere) > 12 and sum(c.isupper() for c in lettere) > 0.7 * len(lettere)
	t = _RE_CONTO.sub(_conto, t)
	t = _RE_IP.sub(lambda m: " punto ".join(m.group(1).split(".")), t)
	t = re.sub(r"\b([01]?\d|2[0-3])h([0-5]\d)\b", lambda m: _leggi_ora_hm(int(m.group(1)), int(m.group(2))).strip(), t)  # 1 dic 2026: 18h30
	# 3 dic 2026: minuti con l'apostrofo (al 45' = al quarantacinquèsimo minuto, 90'+3, cuocere per 25' = venticinque minuti)
	t = re.sub(r"\b(al|del|dal|nel|sul)(\s+)(\d{1,3})'(?:\s?\+\s?(\d{1,2})'?)?(?![\w'])", lambda m: "%s%s%sº minuto%s" % (m.group(1), m.group(2), m.group(3), " più " + m.group(4) if m.group(4) else ""), t, flags=re.I)
	t = re.sub(r"\b(per|dopo|in|circa|altri|ultimi|primi|ogni|da|tra|fra)(\s+)(\d{1,3})'(?![\w'])", lambda m: "%s%s%s min" % m.groups(), t, flags=re.I)
	# 3 dic 2026: spedizione in 24/48h = ventiquattro o quarantotto ore (prima "barra")
	t = re.sub(r"(?<![\d/])(24|48|72)/(48|72|96)\s?(h|ore)\b(?!')", r"\1 o \2 ore", t)
	# 3 dic 2026: gradi e primi (45°30' = quarantacinque gradi e trenta primi; prima "gradi30'")
	t = re.sub(r"(?<![\d.,])(\d{1,3})\s?°\s?([0-5]?\d)\s?'(?:\s?([0-5]?\d(?:[.,]\d+)?)\s?(?:\"|''|″))?(?:\s?([NSEOW])\b(?!['’]))?", lambda m: "%s gradi e %s primi%s%s" % (m.group(1), m.group(2), " e %s secondi" % m.group(3) if m.group(3) else "", " " + {"N": "nord", "S": "sud", "E": "est", "O": "ovest", "W": "ovest"}[m.group(4)] if m.group(4) else ""), t)
	# 3 dic 2026: glicemia 95 mg/dl = milligrammi per decilitro (prima "milligrammi dl")
	t = re.sub(r"(?<=\d)\s?mg\s?/\s?dl\b", " milligrammi per decilitro", t, flags=re.I)
	# 3 dic 2026: IVA incl./escl. = inclusa/esclusa (prima "/ˈiŋkil/")
	t = re.sub(r"\b(iva|tasse|spese)(\s+)(incl|escl)\.", lambda m: m.group(1) + m.group(2) + ("inclus" if m.group(3).lower() == "incl" else "esclus") + ("a" if m.group(1).lower() == "iva" else "e"), t, flags=re.I)
	# 3 dic 2026: durate "1h 30m", "2h45m", "1 h 5 min" (prima "un'ora trenta metri") e "h. 15" = ore 15
	t = re.sub(r"\b(\d{1,3})\s?h\s?([0-5]?\d)\s?m(?:in)?\b\.?", lambda m: "%s h e %s min" % (m.group(1), m.group(2)), t)
	t = re.sub(r"(?:(?<=\s)|^)[hH]\.\s?(?=(?:[01]?\d|2[0-3])(?:[:.,][0-5]\d)?\b)", "ore ", t)
	# 3 dic 2026: "la 3a classe", "il 2o piano", "alla 1a fila" = ordinali (prima "trea", "duea")
	t = re.sub(r"\b(la|alla|della|nella|dalla|sulla|una|il|al|del|nel|dal|sul|lo|un)(\s+)(\d{1,2})([ao])(?=\s+[a-zà-ù])", lambda m: m.group(1) + m.group(2) + m.group(3) + ("ª" if m.group(4) == "a" else "º"), t, flags=re.I)
	t = _RE_MIGLIAIA_K.sub(_migliaia_k, t)
	# 2 dic 2026: casi della vita di tutti i giorni rimasti scoperti
	# aperto 24/7 = ventiquattro su sette, solo dopo parole come aperto, assistenza, disponibile (il 24/7, decreto 24/7 restano come prima)
	t = re.sub(r"\b(aperto|aperta|aperti|aperte|apertura|attivo|attiva|attivi|disponibile|disponibili|assistenza|servizio|supporto|operativo|operativa|operativi|reperibile|reperibili|online|consegne|consegna)(\s+)(24/7|7/7|24/24)(?![\w/]|[.,]\d)",
		lambda m: m.group(1) + m.group(2) + m.group(3).replace("/", " su "), t, flags=re.I)
	if '"' in t or "″" in t:
		t = _pollici(t)  # schermo da 6,1"
	t = re.sub(r"(?<![\w&])#(?=\d)", "nùmero ", t)  # il #1 in classifica
	t = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", lambda m: _numeri.ordinale(int(m.group(1))) if int(m.group(1)) > 0 else m.group(0), t)  # 1st, 2nd, 4th
	t = re.sub(r"\b(Via|Viale|Piazza|Piazzale|Corso|Largo|Vicolo|Strada)\s+I(?=\s+(?:" + "|".join(MESI) + r")\b)", r"\1 primo", t, flags=re.I)  # Piazza I Maggio
	t = re.sub(r"(?:(?<=\s)|^)x(?=\s+(?:te|me|lui|lei|noi|voi|loro|tutto|tutti|tutte|favore|sempre|piacere|caso|fortuna|domani|oggi|stasera)\b)", "per", t)  # chat: grazie x tutto
	t = re.sub(r"\b[Xx]\s?(?:ké|kè|ché|chè)\b", lambda m: "Perché" if m.group(0)[0] == "X" else "perché", t)  # xké
	# unità brevi dopo un numero: 50 min, 2 h, 1,68 m
	t = re.sub(r"\b1\s?(?:min\b\.?|h\b)", lambda m: "un minuto" if "m" in m.group(0) else "un'ora", t)
	t = re.sub(r"(?<=\d)\s?min\b\.?", " minuti", t)
	t = re.sub(r"(?<=\d)\s?h\b(?!')", " ore", t)
	t = re.sub(r"(?<=\d)\s?(?:l|lt)\b\.?(?!')", " litri", t)
	# 3 dic 2026: "1,5L", "2 L" = litri (prima "èlle"); classe 5 L, la 3 L restano lettere; "km 0" = chilòmetro zero
	t = re.sub(r"(?<=\d)\s?L\b(?![\w'²³])", lambda m: m.group(0) if re.search(r"\b(?:classe|classi|sezione|sezioni|aula|la|alla|della|nella|dalla|sulla|una|in|taglia)\s+\d+\s?$", m.string[:m.end() - 1], re.I) else " litri", t)
	t = re.sub(r"\b(?:km|chilometro|chilometri)\s?(?:0|zero)\b(?![.,]\d)", "chilòmetro zero", t, flags=re.I)
	t = re.sub(r"(?<=\d)\s?g\b(?!')", " grammi", t)
	t = re.sub(r"(?<=\d)\s?kW\b", " chilowatt", t)
	t = re.sub(r"(?<=\d)\s?kWh\b", " chilowattora", t)
	t = re.sub(r"(?<=\d)\s?ml\b", " millilitri", t)
	t = re.sub(r"(?<=\d)\s?mg\b", " milligrammi", t)
	# 2 dic 2026: altre unità dopo un numero (prima compitate: "m Ah", "d B", "gi erre", "acca gi", "microm", "omega")
	for _u, _p in _UNITA_2DIC:
		if _u in ("V", "W"):
			# classi di scuola (classe 5 V, la 4 W, in 3 V) restano lettere
			t = re.sub(r"(?<=\d)\s?" + _u + r"(?![\w²³'])", lambda m, _p=_p: m.group(0) if re.search(r"\b(?:classe|classi|sezione|sezioni|aula|la|alla|della|nella|dalla|sulla|una|in)\s+\d+\s?$", m.string[:m.end() - 1], re.I) else " " + _p, t)
		else:
			t = re.sub(r"(?<=\d)\s?" + _u + r"(?![\w²³'])", " " + _p, t)
	t = re.sub(r"(?<!\w)(?:[Uu]n|[Uu]no|1)\s?([¼½¾])", lambda m: (lambda x: x[0].upper() + x[1:] if m.group(0)[0] == "U" else x)({"¼": "un quarto", "½": "un mezzo", "¾": "tre quarti"}[m.group(1)]), t)  # "Un ¼" (prima "un un quarto")
	t = re.sub(r"(?<!\w)½\s?(?=ora\b)", "mezz'", t)  # ½ ora = mezz'ora
	t = re.sub(r"(?<!\w)½\s?(?=[a-zà-ù])", "mezzo ", t)  # ½ chilo, ½ litro
	t = re.sub(r"(?<=\d)\s?½", " e mezzo", t)  # 2½ = due e mezzo
	t = re.sub(r"\b1 (litri|grammi|millilitri|milligrammi)\b", lambda m: "un " + {"litri": "litro", "grammi": "grammo", "millilitri": "millilitro", "milligrammi": "milligrammo"}[m.group(1)], t)
	t = t.replace("cm³", " centimetri cubi").replace("m³", " metri cubi")
	t = re.sub(r"\bH2O\b", "acca due o", t)
	# 0.8.12: mesi abbreviati senza punto dopo il giorno (29 nov 2026, 3 dic); set, mar e ago solo con l'anno
	t = re.sub(r"\b([1-9]|[12]\d|3[01])\s+(gen|feb|apr|mag|giu|lug|ott|nov|dic|set|mar|ago)\b(?![.'’])(?=(\s+\d{4}\b)?)",
		lambda m: m.group(0) if (m.group(2).lower() in ("set", "mar", "ago") and not m.group(3)) or not (m.group(2).islower() or m.group(2).istitle()) else
		"%s %s" % (m.group(1), MESI[["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"].index(m.group(2).lower())]), t, flags=re.I)
	# 0.8.12 (30 nov): codici e sigle di Windows e dell'uso quotidiano
	t = re.sub(r"\bUS\s?\$", "$", t)
	t = _RE_CODICE_VALUTA.sub(_codice_valuta, t)
	t = re.sub(r"\b0x([0-9A-Fa-f]{1,16})\b", lambda m: "zero ics " + compita(m.group(1)), t)  # errore 0x80070005
	t = re.sub(r"\bKB(\d{6,8})\b", lambda m: "càppa bì " + compita(m.group(1)), t)  # KB5034441
	t = re.sub(r"\b([A-Z]{2}\d{2}[A-Z0-9]{11,30})\b(?<=[0-9])", lambda m: " " + ", ".join(compita(m.group(1)[i:i + 4]) for i in range(0, len(m.group(1)), 4)) + " ", t)  # IBAN a gruppi di quattro
	t = re.sub(r"\b(PIN|OTP|CVV|CVC|codice(?: di (?:verifica|sicurezza|conferma|accesso))?|password monouso)\b(\s*(?:è|:|-)?\s*)(\d{4,8})\b(?![.,]\d)",
		lambda m: m.group(1) + m.group(2) + _cifre_a_gruppi(m.group(3)), t, flags=re.I)
	t = re.sub(r"(?<=[A-Za-zà-ù]{2})\s>\s(?=[A-Za-zà-ù]{2})", ", ", t)  # Impostazioni > Accessibilità > Voce
	t = re.sub(r"(?<!iPhone \d)(?<!iphone \d)(?<=\d)s\b(?![\w'])", " secondi", t)
	t = re.sub(r"(?<=\d)\s?ms\b", " millisecondi", t)
	t = re.sub(r"\b(CVV|CVC)(\s*(?:è|:|-)?\s*)(\d{3,4})\b(?![.,]\d)", lambda m: m.group(1) + m.group(2) + _cifre_a_gruppi(m.group(3)), t, flags=re.I)
	t = re.sub(r"\b(da|dal|di|del|nel|entro|fino a|fino al|al|scade|scadenza|in)\s+(0?[1-9]|1[0-2])/((?:19|20)\d{2})\b(?![/.,]\d)",
		lambda m: "%s %s %s" % (m.group(1), MESI[int(m.group(2)) - 1], m.group(3)), t, flags=re.I)  # scade 12/2026
	t = _RE_UNO_NOME.sub(_uno_nome, t)
	for k, v in _SIMBOLI_TESTO.items():
		if k in t: t = t.replace(k, v)
	t = re.sub(r"(?<=\d)\s?m\b(?!')(?=\s*[,.;:!?]|\s+(?:e|di|da|per|in|a)\b|\s*$)", " metri", t)
	# 0.8.8: miliardi e milioni abbreviati, partita IVA, prezzo per unità, "~ 30" = circa 30
	t = re.sub(r"(?<=\d)\s?(mld|mln)\b\.?", lambda m: " miliardi" if m.group(1).lower() == "mld" else " milioni", t, flags=re.I)
	t = re.sub(r"\bP\.\s?IVA\b", "partita iva", t, flags=re.I)
	# 2 dic 2026: importo e unità (€ 1.500/mese, 800 €/mese con lo spazio, 30 €/notte): "al mese", non "barra mese"
	t = re.sub(r"((?:€|\$|£)\s*\d[\d.]*(?:,\d+)?|\d[\d.]*(?:,\d+)?\s*(?:€|\$|£|euro\b))\s*/\s*(" + "|".join(sorted((re.escape(k) for k in _PER_UNITA), key=len, reverse=True)) + r")\b(?![\w²])",
		lambda m: m.group(1) + " " + _PER_UNITA[m.group(2).lower()], t, flags=re.I)
	t = _RE_PREZZO_UNITA.sub(_prezzo_unita, t)
	# 0.8.12: potenze scritte con l'apice o con ^ dopo una cifra o una lettera sola (x², 5³, E = mc², 10^3);
	# m² e cm² senza numero davanti: metro quadrato (al m²) o metri quadrati
	t = re.sub(r"(?<![\w])(\w+\s)?(km|cm|mm|dm|m)\s?([²³])(?!\w)", lambda m: (m.group(1) or "") +
		(_UNITA_BASE[m.group(2)][:-1] + "o" if (m.group(1) or "").strip().lower() in ("al", "il", "un", "per", "ogni", "a") else _UNITA_BASE[m.group(2)]) +
		(" quadrat" if m.group(3) == "²" else " cub") + ("o" if (m.group(1) or "").strip().lower() in ("al", "il", "un", "per", "ogni", "a") else "i"), t)
	t = re.sub(r"\bmc([²³])", lambda m: "emme ci " + ("al quadrato" if m.group(1) == "²" else "al cubo"), t)
	t = re.sub(r"(?<![\w])([A-Za-z]|\d+(?:[.,]\d+)?|\))\s?([²³])", lambda m: m.group(1) + (" al quadrato" if m.group(2) == "²" else " al cubo"), t)
	t = re.sub(r"(?<=[A-Za-z0-9)])\s?\^\s?(?=[A-Za-z0-9(-])", " elevato a ", t)
	t = re.sub(r"\b(al|il|per|a|ogni|un|mezzo)\s+kg\b", r"\1 chilo", t, flags=re.I)
	t = re.sub(r"(?:(?<=\s)|^)~\s?(?=\d)", "circa ", t)
	# 0.8.12: giorni abbreviati in un intervallo (Lun-Ven = da lunedì a venerdì)
	t = re.sub(r"\b(Lun|Mar|Mer|Gio|Ven|Sab|Dom)\.?\s?[-–]\s?(Lun|Mar|Mer|Gio|Ven|Sab|Dom)\b\.?",
		lambda m: "da %s a %s" % tuple(_GIORNI_ABBR[x.lower()] for x in m.groups()), t, flags=re.I)
	# 0.8.12: giorno della settimana abbreviato davanti a una data (mar 3 dic, mar. 3 dicembre = martedì, non marzo o "mar")
	t = re.sub(r"\b(lun|mar|mer|gio|ven|sab|dom)\.?(?=\s+(?:[1-9]|[12]\d|3[01])\s+(?:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\b)",
		lambda m: _GIORNI_ABBR[m.group(1).lower()] if m.group(1).islower() or m.group(1).istitle() else m.group(0), t, flags=re.I)
	# 0.8.12: sigle maiuscole con i punti davanti a un nome (A.S. Roma, A.C. Milan, S.S.C. Napoli, U.S. Lecce, F.C.):
	# lettera per lettera, senza i punti (che facevano pause da fine frase) e senza "avanti Cristo" o "San"
	t = _RE_SIGLA_PUNTI.sub(_sigla_punti, t)
	t = _RE_ABBR.sub(lambda m: ABBREVIAZIONI[m.group(0).lower()], t)
	t = re.sub(r"\bver\.\s*(?=\d)", "versione ", t, flags=re.I)  # ver. 1.2, non "ver." a fine frase
	# 0.8.12 ripresa: "Art. 3, c. 2" = comma (c. da solo resta c., è ambiguo)
	t = re.sub(r"\b(artìcolo|articolo)\s+([^\s,]+),?\s+c\.\s*(?=\d)", r"\1 \2, comma ", t, flags=re.I)
	t = re.sub(r"\b(\d{2})H(\d)\b", r"\1 acca \2", t)  # Windows 11 24H2
	# 0.8.12 (30 nov): numero/anno di leggi e atti (Legge 104/1992 = centoquattro del millenovecentonovantadue), Mod. 730, pressione 120/80
	t = re.sub(r"\b(dì pì èrre|D\.P\.R\.|DPR|DPCM|D\.P\.C\.M\.|D\.M\.|DM|D\.L\.|DL|legge|decreto(?: legislativo| legge| ministeriale)?|nùmero|sentenza|ordinanza|circolare|delibera|direttiva|regolamento)(\s+)(\d{1,4})/((?:19|20)\d{2})\b(?![/.,]\d)",
		lambda m: "%s%s%s del %s" % (m.group(1), m.group(2), m.group(3), m.group(4)), t, flags=re.I)
	t = re.sub(r"\bMod\.\s?(?=\d)", "modello ", t)
	t = re.sub(r"\b(pressione|PA)(\s+)(\d{2,3})/(\d{2,3})\b(?![/.,]\d)", lambda m: "%s%s%s su %s" % m.groups(), t, flags=re.I)
	t = re.sub(r"(?<![\w.])(mar|mag|ago|set|gen)\.(?=[\s,;:)]|$)", _abbr_numero, t, flags=re.I)
	# S. Pietro, S. Maria, S. Antonio
	t = re.sub(r"(?<![A-Za-z]\.)\bS\.\s?(?=[A-Z])([A-Za-zà-ù]+)", _santo, t)
	t = _sostituisci_emoticon(t)
	t = re.sub(r"(?<=\s)vs\.?(?=\s)", "contro", t)
	t = re.sub(r"\b([A-Za-z]):(?=[\\/])", lambda m: m.group(1).upper() + " due punti ", t)
	t = _RE_URL.sub(_leggi_url, t)
	t = _RE_EMAIL.sub(_leggi_email, t)
	t = _RE_DOMINIO.sub(_leggi_url, t)  # 0.8.8: github.com/Okubai-One, esempio.it
	# 4 dic 2026: intervallo di orari col punto (Aperto 9.30-13.00, 8.30 - 12.30); prima "nove punto trenta" o "dicembre"
	t = re.sub(r"(?<![\w:.,])((?:dalle|ore|orario|orari)\s+)?([01]?\d|2[0-3])\.([0-5]\d)\s?[-–]\s?([01]?\d|2[0-3]|24(?=\.00))\.([0-5]\d)\b(?![.,:]\d)(?!\s*(?:€|euro|èuro|%|per cento|km|kg|m\b|cm|mm|g\b|l\b))",
		lambda m: (m.group(1) if m.group(1) and m.group(1).strip().lower() != "dalle" else (m.group(1) or "")) + ("" if (m.group(1) or "").strip().lower() == "dalle" else "dalle ") +
		_leggi_ora_hm(int(m.group(2)), int(m.group(3))).strip() + " alle " + _leggi_ora_hm(int(m.group(4)), int(m.group(5))).strip(), t, flags=re.I)
	t = _RE_DATA.sub(_leggi_data, t)
	# 0.8.12: data senza anno dopo "il", "al", "fino al"... (entro il 31/12 = trentuno dicembre, non "barra")
	t = re.sub(r"\b(il|al|dal|del|nel|sul|entro il|fino al|a partire dal|lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|sàbato|doménica|oggi|domani|ieri)\s+(0?[1-9]|[12]\d|3[01])/(0?[1-9]|1[0-2])\b(?![/.,]?\d)",
		lambda m: "%s %s %s" % (m.group(1), "primo" if int(m.group(2)) == 1 else str(int(m.group(2))), MESI[int(m.group(3)) - 1]), t, flags=re.I)
	# 0.8.12: codice fiscale (RSSMRA85T10A562S) lettera per lettera e cifra per cifra
	t = re.sub(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", lambda m: " " + compita(m.group(0)) + " ", t)
	# 0.8.12: voto con i decimali (4,5/5 = quattro virgola cinque su cinque) e giorni abbreviati (30 gg)
	t = re.sub(r"(?<![\d.,])(\d+,\d+)\s?/\s?(5|10|100)\b(?![/.,]?\d)", r"\1 su \2", t)
	t = re.sub(r"(?<=\d)\s?gg\b\.?", " giorni", t)
	t = re.sub(r"\b(144|240|360|480|576|720|1080|1440|2160|4320)p\b", r"\1 pi", t)
	t = re.sub(r"(?<![\d.,])(\d+)\.(\d{2})\s?€", r"\1,\2 €", t)
	t = re.sub(r"(?<=\d)\s*°\s*F\b", " gradi fàrenait", t)
	t = re.sub(r"\b(\d{4})-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b", _data_iso, t)
	# 0.8.5: orari con i secondi (07:05:30) e "N°3", "1° maggio" scritti nel testo
	t = re.sub(r"(?<![\w:])((?:ore|alle|dalle|le)\s+)?([01]?\d|2[0-3]):([0-5]\d):([0-5]\d)\b(?![.,]?\d)", _leggi_durata, t, flags=re.I)
	t = re.sub(r"\b[Nn][°º]\s*(?=\d)", "nùmero ", t)
	# 0.8.12: "2° piano", "arrivato 2° nella gara" (senza articolo) = secondo, non "due gradi"
	t = re.sub(r"\b(\d{1,2})\s*°(?=\s+(?:" + _NOMI_ORDINALE_M + r")\b)", r"\1º", t, flags=re.I)
	# 2 dic 2026: "1° e 2° grado", "3°, 4° e 5° posto": tutti ordinali (prima "uno grado e due gradi grado")
	t = re.sub(r"\b(\d{1,2})\s*°(?=(?:\s*(?:,|e|o)\s*\d{1,2}\s*[°º])+\s+(?:" + _NOMI_ORDINALE_M + r")\b)", r"\1º", t, flags=re.I)
	t = re.sub(r"\b1\s*[°º]\s*(?=(?:" + "|".join(MESI) + r")\b)", "primo ", t, flags=re.I)
	# 0.8.12: intervallo di orari (18:00-20:00 = dalle diciotto alle venti, prima "diciotto, venti")
	t = re.sub(r"(?<![\w:.,])((?:dalle|ore|orario|orari)\s+)?([01]?\d|2[0-3]):([0-5]\d)\s?[-–]\s?([01]?\d|2[0-3]|24(?=:00)):([0-5]\d)\b(?![.,:]\d)",
		lambda m: (m.group(1) if m.group(1) and m.group(1).strip().lower() != "dalle" else (m.group(1) or "")) + ("" if (m.group(1) or "").strip().lower() == "dalle" else "dalle ") +
		_leggi_ora_hm(int(m.group(2)), int(m.group(3))).strip() + " alle " + _leggi_ora_hm(int(m.group(4)), int(m.group(5))).strip(), t, flags=re.I)
	t = _RE_ORA.sub(_leggi_ora, t)
	t = re.sub(r"\b(alle|dalle|entro le|verso le|le)\s+mezzanotte\b", lambda m: {"alle": "a", "dalle": "da", "entro le": "entro", "verso le": "verso", "le": "la"}[m.group(1).lower()] + " mezzanotte", t, flags=re.I)
	t = _RE_ORA_PUNTO.sub(lambda m: m.group(1) + _leggi_ora_hm(int(m.group(2)), int(m.group(3))), t)
	# 3 dic 2026: "ore 15,30", "alle 9,45" con la virgola (prima "quìndici virgola trenta"); non prima di €, euro, %
	t = re.sub(r"\b((?:ore|alle|dalle|entro le|verso le)\s+)([01]?\d|2[0-3]),([0-5]\d)\b(?![.,]?\d)(?!\s*(?:€|euro|èuro|%|per cento))",
		lambda m: m.group(1) + _leggi_ora_hm(int(m.group(2)), int(m.group(3))), t, flags=re.I)
	# 0.8.12: rapporti e risultati rimasti (16:9, 1:0, 4:3, scala 1:100): "a", non una pausa
	t = re.sub(r"(?<![\w:.,])(\d{1,3}):(\d{1,3})(?![\w:]|[.,]\d)", r"\1 a \2", t)
	# 0.8.5: prezzi in dollari e sterline con i centesimi ($ 9.99, 9,99 £), prima dei numeri di versione
	t = re.sub(r"([$£])\s*(\d+)[.,](\d{2})(?![\d.,])|(?<![\d.,])(\d+)[.,](\d{2})\s*([$£])", _valuta_centesimi, t)
	# 1 dic 2026: decimali col punto e quattro o più cifre (coordinate 45.4642): "punto" e le cifre una a una
	t = re.sub(r"(?<![\d.,])(-?\d+)\.(\d{4,})(?![\d]|[.,]\d)", lambda m: "%s punto %s" % (m.group(1), _numeri.cifre(m.group(2))), t)
	# versioni con tre parti: 2026.3.1
	t = re.sub(r"(?<![\d.,])(\d+)\.(\d{1,2})\.(\d{1,3})(?![\d]|[.,]\d)", r"\1 punto \2 punto \3", t)
	# numeri di versione: 2.1, 2026.3 (non le migliaia, che hanno tre cifre dopo il punto)
	t = re.sub(r"(?<![\d.,])(\d+)\.(\d{1,2})(?!\d|[.,]\d)", r"\1 punto \2", t)
	# ordinali dopo l'articolo: il 1° posto
	t = re.sub(r"\b(il|al|del|nel|dal|sul|la|alla|della|nella|dalla|sulla)\s+(\d+)\s*[°º]", r"\1 \2º", t, flags=re.I)
	t = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", " più ", t)
	t = _numeri._RE_TELEFONO_INT.sub(_numeri._telefono, t)
	t = re.sub(r"\+(?=\d)", "più ", t)
	t = _RE_FILE.sub(_leggi_file, _RE_FILE.sub(_leggi_file, t))  # due volte: archivio.tar.gz
	# F5, i7, x86: lettera e numero
	t = _RE_LETTERA_NUMERO.sub(lambda m: "%s %s" % (LETTERE_SIGLA.get(m.group(1).lower(), m.group(1)), m.group(2)), t)
	# percorsi e combinazioni di tasti
	t = re.sub(r"(?<=\w)\\(?=\w)", " barra rovescia ", t)
	t = re.sub(r"(?<=[A-Za-zÀ-ù])\s*\+\s*(?=[A-Za-zÀ-ù0-9])", " più ", t)  # 0.8.12: Alt+F4 e Ctrl + Shift + P
	# 0.8.11: percorsi con la barra (/home/samuel/documenti, ~/Scaricati, ./script.sh, a/b/c): ogni barra
	# è "barra". Senza questo la barra cruda (punteggiatura "nessuna" in NVDA, app Android) si confondeva
	# con le pronunce in fonemi /.../ del lessico e i nomi venivano compitati simbolo per simbolo.
	t = _RE_PERCORSO.sub(_leggi_percorso, t)
	t = re.sub(r"(?<=[A-Za-zà-ù])/(?=[A-Za-zà-ù])", " ", t)  # e/o
	t = re.sub(r"(?<=\d)\s*°\s*C\b", " gradi", t)
	t = re.sub(r"(?<=\d)\s*°", " gradi", t)
	t = re.sub(r"\b1 gradi\b", "1 grado", t)
	# sigle con numero: TG1, A4
	t = re.sub(r"\b([A-Z]{2,3})(\d{1,2})\b", r"\1 \2", t)
	# 5 x 3, 1920x1080: "per"
	t = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " per ", t)
	# dollari e sterline dopo o prima del numero (al plurale tranne 1)
	t = re.sub(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)\s*([$£])|([$£])\s*(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)", _valuta, t)
	t = re.sub(r"(?<=\d)\s*€", " èuro", t)
	t = re.sub(r"€\s*(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)", r"\1 €", t)
	t = re.sub(r"(?<=\d)\s?(GB|MB|KB|TB|GHz|MHz|Mbps|Gbps)\b", lambda m: " " + LESSICO[m.group(1).lower()], t)
	# 0.8.12 ripresa: consumo 5 l/100 km (dopo "l" -> "litri", prima che 100 diventi "cento")
	t = re.sub(r"\blitri\s*/\s*100\s*km\b", "litri per 100 km", t, flags=re.I)
	# numeri, prezzi, percentuali, ordinali e telefoni in parole (numeri_it.py)
	t = _numeri.espandi(t)
	# 0.8.11: le barre rimaste sono testo, non pronunce in fonemi (quelle le mette solo il lessico, qui sotto)
	t = re.sub(r"\s*/\s*", " barra ", t)
	# lineette tra spazi: pausa breve
	t = re.sub(r"\s[-–—]\s", ", ", t)
	t = _RE_PAROLA.sub(_parola, t)
	# simboli rimasti isolati
	t = re.sub(r"[@#&*=\\|<>~^_$£§©®™•±×÷¥¢‰¶†¬¤]", _simbolo_isolato, t)
	# 0.8.12 ripresa: % e € solo se isolati (non %s, %TEMP%, %.2f)
	t = re.sub(r"(?:(?<=\s)|(?<=^))[%€](?=\s|$)", _simbolo_isolato, t)
	t = re.sub(r"(?<![\w])µ(?=\w)", "micro", t)
	t = re.sub(r"µ", " micro ", t)
	t = _RE_UNO_UNITA.sub(_uno_unita, t)  # 0.8.8: 1 km = un chilòmetro, non "uno chilòmetri"
	t = re.sub(r"\s+", " ", t).strip()
	if omografi:
		t = _omografi.correggi(t)
	return t

# ---------------------------------------------------------------- fonemi

# Suoni che non esistono in italiano, ricondotti al suono italiano più vicino.
_FONEMI_STRANIERI = [
	("oʊ", "o"), ("əʊ", "o"), ("eɪ", "ej"), ("aɪ", "aj"), ("aʊ", "au"), ("ɔɪ", "oj"),
	("ɜː", "ɛr"), ("ɑː", "a"), ("ɔː", "ɔ"), ("iː", "i"), ("uː", "u"), ("ɚ", "er"),
	("ɹ", "r"), ("æ", "ɛ"), ("ʌ", "a"), ("ɑ", "a"), ("ɒ", "ɔ"), ("ə", "e"), ("ɜ", "ɛ"),
	("ɪ", "i"), ("ʊ", "u"), ("θ", "t"), ("ð", "d"), ("ᵻ", "i"), ("ɐ", "a"), ("ʔ", ""),
	("ɫ", "l"), ("h", ""), ("ː", ""),
]
# Questi non compaiono mai nell'italiano di eSpeak: si correggono ovunque.
_FONEMI_SEMPRE = [("ɹ", "r"), ("æ", "ɛ"), ("ʌ", "a"), ("ɒ", "ɔ"), ("ə", "e"), ("ɜ", "ɛ"),
	("ɚ", "er"), ("θ", "t"), ("ð", "d"), ("ᵻ", "i"), ("ɐ", "a"), ("ʔ", ""), ("ɫ", "l"), ("h", ""),
	# 0.8.12: r francese e ü (barbecue, Bordeaux) mai sentite in addestramento: Whisper 1/12 -> 11/12
	("ʁ", "r"), ("y", "u")]

_RE_CAMBIO = re.compile(r"\(([a-z-]+)\)(.*?)\((?:it)\)|\(([a-z-]+)\)(.*)$", re.S)

def _italianizza(f):
	for a, b in _FONEMI_STRANIERI:
		f = f.replace(a, b)
	return f

def ripulisci_fonemi(f):
	"""Toglie i marcatori di cambio lingua di eSpeak e italianizza i suoni stranieri."""
	def sost(m):
		return _italianizza(m.group(2) if m.group(2) is not None else m.group(4))
	f = _RE_CAMBIO.sub(sost, f)
	for a, b in _FONEMI_SEMPRE:
		f = f.replace(a, b)
	return f

# articoli, preposizioni e congiunzioni che da soli non hanno accento
_ATONE = {"e", "ed", "o", "od", "a", "ad", "i", "il", "lo", "la", "le", "gli", "un", "uno", "una", "di", "da",
	"in", "con", "su", "per", "tra", "fra", "che", "ma", "se", "del", "della", "dei", "degli", "delle", "al",
	"alla", "ai", "agli", "alle", "dal", "dalla", "nel", "nella", "sul", "sulla", "mi", "ti", "ci", "vi", "si", "ne"}


def _senza_accento(f):
	return f.replace("ˈ", "").replace("ˌ", "").replace("ː", "")


class Fonemizzatore:
	"""Trascrizione in fonemi con eSpeak NG, lingua italiana fissa."""

	def __init__(self, trascrivi):
		# trascrivi(testo) -> stringa di fonemi IPA di eSpeak NG con voce "it"
		self._trascrivi = trascrivi

	def fonemi(self, testo, normalizzato=False):
		t = testo if normalizzato else normalizza(testo)
		pezzi = re.split(r"(/[^/\s][^/]*/)", t)  # pronunce scritte direttamente in fonemi
		out = []
		for p in pezzi:
			if not p.strip():
				continue
			if len(p) > 2 and p[0] == "/" and p[-1] == "/":
				out.append(p[1:-1])
			else:
				f = ripulisci_fonemi(self._trascrivi(p))
				# dopo una pronuncia in fonemi ("Okubai. Come stai?") eSpeak NG toglie lo spazio dopo il
				# punto all'inizio del pezzo (".kˌome"): senza spazio la frase non si divide e la pausa
				# dopo il punto non c'è. Per , ; : ! ? lo spazio lo rimette già la regola qui sotto.
				if re.match(r"\s*[.…]\s", p) and re.match(r"[.…][^\s.…]", f):
					f = f[0] + " " + f[1:]
				if len(pezzi) > 1:
					# accanto a una pronuncia in fonemi eSpeak NG vede la parolina ai bordi del pezzo
					# come se fosse da sola e la accentua ("Kevin e Jennifer", "di Samuel"): si toglie
					parole, toks = p.split(), f.split(" ")
					if parole and toks:
						if parole[-1].lower() in _ATONE:
							toks[-1] = _senza_accento(toks[-1])
						if parole[0].lower() in _ATONE:
							toks[0] = _senza_accento(toks[0])
						f = " ".join(toks)
				out.append(f)
		f = re.sub(r"\s+", " ", " ".join(out)).strip()
		# la punteggiatura resta attaccata alla parola prima, come nella trascrizione intera
		f = re.sub(r"\s+([,.;:!?…)\]])", r"\1", f)
		f = re.sub(r"([,;:!?)\]])(?=[^\s,.;:!?…)\]\"»”])", r"\1 ", f)
		return re.sub(r"([(\[])\s+", r"\1", f)

	def fonemi_carattere(self, c):
		return self.fonemi(nome_carattere(c), normalizzato=True)
