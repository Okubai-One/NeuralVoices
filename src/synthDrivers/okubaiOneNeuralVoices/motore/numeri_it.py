# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - numeri scritti in parole italiane
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Numeri, prezzi, percentuali, ordinali e numeri di telefono scritti in parole.

Così la lettura non dipende dalla versione di eSpeak NG e ogni voce dice i numeri
allo stesso modo in cui li ha sentiti quando è stata preparata."""
import re

_UNITA = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove",
	"dieci", "undici", "dódici", "trédici", "quattórdici", "quìndici", "sédici",
	"diciassette", "diciotto", "diciannove"]
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta",
	"ottanta", "novanta"]
_CIFRE = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove"]
_ORDINALI = ["zeresimo", "primo", "secondo", "terzo", "quarto", "quinto", "sesto", "settimo",
	"ottavo", "nono", "dècimo"]


def _fino_a_cento(n):
	if n < 20:
		return _UNITA[n]
	d, u = divmod(n, 10)
	base = _DECINE[d]
	if u in (1, 8):
		base = base[:-1]  # ventuno, ventotto
	if u == 0:
		return base
	if u == 3:
		return base + "tré"
	return base + _UNITA[u]


def _fino_a_mille(n):
	c, r = divmod(n, 100)
	if c == 0:
		return _fino_a_cento(r)
	testa = "cento" if c == 1 else _UNITA[c] + "cento"
	if r == 0:
		return testa
	if r // 10 == 8:  # centottanta
		testa = testa[:-1]
	return testa + _fino_a_cento(r)


def cardinale(n):
	"""Numero intero in parole: 1234 -> milleduecentotrentaquattro."""
	if n < 0:
		return "meno " + cardinale(-n)
	if n < 1000:
		return _fino_a_mille(n)
	parti = []
	for valore, uno, molti in ((10 ** 9, "un miliardo", "miliardi"), (10 ** 6, "un milione", "milioni")):
		if n >= valore:
			q, n = divmod(n, valore)
			parti.append(uno if q == 1 else "%s %s" % (cardinale(q), molti))
	if n >= 1000:
		q, n = divmod(n, 1000)
		migliaia = _fino_a_mille(q)
		if migliaia.endswith("tuno"):
			migliaia = migliaia[:-1]  # ventunmila
		parti.append("mille" if q == 1 else migliaia + "mila")
	if n:
		parti.append(_fino_a_mille(n))
	# sopra il milione le parti si staccano ("un milione duecentomila"), sotto si uniscono
	if len(parti) > 1 and parti[-2].endswith(("mille", "mila")) and not any(" " in p for p in parti[-2:]):
		parti[-2:] = [parti[-2] + parti[-1]]
	return re.sub(r"tré(?=\w)", "tre", " ".join(parti))  # l'accento resta solo in fondo alla parola


_SENZA_ACCENTI = str.maketrans("àèéìíòóùú", "aeeiioouu")


def ordinale(n, femminile=False):
	if n <= 10:
		p = _ORDINALI[n]
	else:
		# senza gli accenti di pronuncia del cardinale (dódici -> dodicèsimo): l'accento è su -èsimo
		c = cardinale(n).translate(_SENZA_ACCENTI)
		if c.endswith("tre") or c.endswith("sei"):
			p = c + "èsimo"            # ventitreesimo, trentaseiesimo
		else:
			p = c[:-1] + "èsimo"       # undicesimo, centesimo, millesimo
	return p[:-1] + "a" if femminile else p


def cifre(s):
	return " ".join(_CIFRE[int(c)] for c in s if c.isdigit())


def _intero(s):
	"""Intero eventualmente con i punti delle migliaia: 1.250.000."""
	return int(s.replace(".", "").replace("\u202f", "").replace("'", ""))


def decimale(intera, dec):
	t = cardinale(_intero(intera)) + " virgola "
	if dec.startswith("0") or len(dec) > 3:
		return t + cifre(dec)
	return t + cardinale(int(dec))


def _euro(intera, cent, segno=None):
	e = _intero(intera)
	t = ("un èuro" if e == 1 else cardinale(e) + " èuro")
	if segno:
		t = "meno " + t  # 1 dic 2026: saldo -120,50 € (prima il meno spariva)
	if cent and int(cent):
		t += " e " + cardinale(int(cent.ljust(2, "0")[:2]))
	return t


_N = r"\d{1,3}(?:\.\d{3})+|\d+"
_RE_EURO_DOPO = re.compile(r"(?<![\w.,])(-(?=\d))?(" + _N + r")(?:,(\d{1,2}))?\s*(?:€|euro\b|èuro\b|eur\b)", re.I)
_RE_EURO_PRIMA = re.compile(r"(?:(?<![\w.,])(-)\s?)?€\s*(-(?=\d))?(" + _N + r")(?:,(\d{1,2}))?")
# 1 dic 2026: migliaia separate da spazi (1 000 000, 1 200 €; anche spazio fisso); non i telefoni
_RE_MIGLIAIA_SPAZI = re.compile(r"(?<![\d+.,])(?<!\d )([1-9]\d{0,2})((?: \d{3})+)(?!\d)(?! \d)(?!\.\d)")
# 0.8.8: il segno meno davanti a percentuali e decimali ("-10%", "-2,5") si legge "meno"
_RE_PERCENTO = re.compile(r"(?<![\w.,])(-(?=\d))?(" + _N + r")(?:,(\d+))?\s*%")
_RE_ORDINALE = re.compile(r"(?<![\w.,])(\d+)\s*([ºª°])(?=\W|$)")
# 2 dic 2026: anche con la virgola dopo ("Tel. 02 1234567, cell. 333 1234567, grazie": prima "un milione..."); non 02 123,45
_RE_TELEFONO = re.compile(r"(?:\+\d{2,3}[\s.]?)?(?<![\w.,])0\d{1,4}(?:[\s./-]?\d{2,8}){1,3}(?!\w|,\d)|\+\d{2,3}[\s.]?\d{2,4}(?:[\s./-]?\d{2,8}){1,3}|(?<![\w.,])3\d{2}[\s./-]?\d{6,7}(?!\w|,\d|\.\d)|(?<![\w.,])3\d{2}[\s.-]\d{3}[\s.-]?\d{3,4}(?!\w|,\d|\.\d)")
_RE_TELEFONO_INT = re.compile(r"\+\d{2,3}[\s.]?\d{2,4}(?:[\s./-]?\d{2,8}){1,3}|(?<![\w.,])(?:800|803|199|892|899|840|848)[\s.]?\d{3}[\s.]?\d{3,4}(?!\w|,\d)")
_RE_DECIMALE = re.compile(r"(?<![\w.,])(-(?=\d))?(" + _N + r"),(\d+)(?![\w,])")
_RE_MIGLIAIA = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+)(?!\w)(?![.,]\d)")  # 1 dic 2026: non 45.4642 (prima "quarantacinquemila...2")
_RE_INTERO = re.compile(r"(?<![\w,])-?\d+(?!\d|,\d)")


_RE_PRIMO_DEL_MESE = re.compile(r"(?<![\w,.])1\s+(?=(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b)", re.I)


def _telefono(m):
	s = m.group(0)
	testa = ""
	if s.startswith("+"):
		pref = re.match(r"\+(\d{2,3})", s)
		testa = "più " + cifre(pref.group(1)) + ", "
		s = s[pref.end():]
	gruppi = [g for g in re.split(r"[\s./-]+", s.strip()) if g]
	return " " + testa + ", ".join(cifre(g) for g in gruppi) + " "


def _migliaia_spazi(m):
	gruppi = m.group(2).split()
	if m.group(1).startswith("3") and len(m.group(1)) == 3 and len(gruppi) == 2:
		return m.group(0)  # 333 123 456: cellulare a nove cifre
	return m.group(1) + "." + ".".join(gruppi)


def _intero_m(m):
	s = m.group(0)
	neg = s.startswith("-")
	cif = s.lstrip("-")
	if len(cif) > 1 and cif.startswith("0") or len(cif) > 12:
		testo = cifre(cif)
	else:
		testo = cardinale(int(cif))
	if neg:
		# "-5" isolato = meno cinque; "3-4" resta un intervallo
		inizio = m.start()
		prima = m.string[inizio - 1] if inizio > 0 else " "
		if prima.isalnum():
			return " " + testo
		return "meno " + testo
	return testo


def espandi(t):
	"""Scrive in parole i numeri che restano nel testo."""
	if not any(c.isdigit() for c in t):
		return t
	t = _RE_PRIMO_DEL_MESE.sub("primo ", t)
	t = _RE_MIGLIAIA_SPAZI.sub(_migliaia_spazi, t)
	t = _RE_TELEFONO.sub(_telefono, t)
	t = _RE_TELEFONO_INT.sub(_telefono, t)
	t = re.sub(r"(?<=\d)/(?=[A-Za-z0-9])", " barra ", t)  # civico 12/A
	t = _RE_EURO_DOPO.sub(lambda m: _euro(m.group(2), m.group(3), m.group(1)), t)
	t = _RE_EURO_PRIMA.sub(lambda m: _euro(m.group(3), m.group(4), m.group(1) or m.group(2)), t)
	t = _RE_PERCENTO.sub(lambda m: ("meno " if m.group(1) else "") + (decimale(m.group(2), m.group(3)) if m.group(3) else cardinale(_intero(m.group(2)))) + " per cento", t)
	t = _RE_ORDINALE.sub(lambda m: ordinale(int(m.group(1)), m.group(2) == "ª") if m.group(2) != "°" else m.group(0), t)
	t = _RE_DECIMALE.sub(lambda m: ("meno " if m.group(1) else "") + decimale(m.group(2), m.group(3)), t)
	t = _RE_MIGLIAIA.sub(lambda m: cardinale(_intero(m.group(1))), t)
	t = _RE_INTERO.sub(_intero_m, t)
	return re.sub(r"\s+", " ", t).strip()
