# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - accento tonico delle parole italiane che si scrivono allo stesso modo
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Omografi: parole scritte allo stesso modo ma con accento diverso.

eSpeak NG legge ogni parola sempre allo stesso modo ("leggere" sempre come
"lèggere"). Qui si guarda la parola prima e quella dopo e, quando il contesto è
chiaro, si scrive l'accento sulla vocale giusta ("più leggère"): eSpeak NG
rispetta sempre una vocale accentata. Se il contesto non basta resta la lettura
più comune.

Ogni regola riceve (p1, p2, s1, s2): le due parole prima e le due dopo, in
minuscolo (None oltre un segno di punteggiatura o all'inizio/fine del testo;
le parole elise conservano l'apostrofo, per esempio "l'") e restituisce la
parola da leggere oppure None per lasciarla com'è.
"""
import re

# ---------------------------------------------------------------- insiemi di parole

AVERE = set("""ho hai ha abbiamo avete hanno avevo avevi aveva avevamo avevate avevano
avrò avrai avrà avremo avrete avranno avrei avresti avrebbe avremmo avreste avrebbero
abbia abbiano abbiate avessi avesse avessimo aveste avessero ebbi ebbe ebbero aver avere
avendo""".split())
AVVERBI = set("""già anche mai sempre spesso ormai purtroppo pure inoltre infatti più appena
davvero certamente probabilmente forse recentemente solo soltanto persino perfino
ingiustamente ripetutamente evidentemente sicuramente finora tutti tutte""".split())
CLITICI = set("mi ti ci vi gli le si ne lo la li".split())
ARTICOLI_M = set("""il un del al dal nel col sul lo quel quello questo suo mio tuo nostro vostro
loro""".split())
ELISI = set("l' un' dell' all' nell' sull' dall' coll' quest' quell' d'".split())
DETERMINANTI = set("""il lo la i gli le un uno una un' l' questo questa questi queste quel quello
quella quei quegli quelle tutto tutti tutte tutta ogni qualche qualcosa ciascun ciascuna
alcuni alcune molti molte pochi poche diversi diverse vari varie""".split())
INTENSIVI = set("""più meno molto troppo poco così tanto assai abbastanza piuttosto
estremamente particolarmente decisamente davvero relativamente leggermente""".split())
COPULE = set("""sono siano erano fossero saranno sarebbero sembrano sembravano appaiono
restano rimangono rimanevano diventano diventavano risultano paiono rese rendono
rendere""".split())
MODALI = set("""può puoi posso possono possiamo potete potrà potrai potrei potresti potrebbe
potremmo potrebbero potere poter deve devi devo dobbiamo dovete devono dovrà dovrei
dovresti dovrebbe dovrebbero dovere dover vuole vuoi voglio vogliamo volete vogliono
vorrei vorresti vorrebbe vorremmo vorrebbero volere voler sa sai so sappiamo sanno sapere
saper riesce riesci riesco riusciamo riuscite riescono preferisce preferisci preferisco
piace piacciono piacerebbe conviene occorre serve bisogna lascia lascio lasciami fammi
fa fai facci faccio fanno""".split())

# Desinenze del participio passato (maschile singolare): "ha subito detto" = sùbito.
_RE_PARTICIPIO = re.compile(r"(?:at|ut|it|tt|st|ss|rt|lt|nt|s)o$")
_RE_PARTICIPIO_ACCORDATO = re.compile(r"(?:at|ut|it|tt|st|ss|rt|lt|nt|s)[oaie]$")
NON_PARTICIPI = set("""questo quello tutto molto tanto troppo poco tanto resto testo posto
conto punto canto vento tempo stato secondo mondo modo motto lotto letto petto tetto
gatto atto piatto rapporto conto costo gusto giusto""".split())


def _avere_prima(p1, p2):
	"""Vero se c'è una forma di "avere" subito prima (anche con un avverbio in mezzo)."""
	return p1 in AVERE or (p1 in AVVERBI and p2 in AVERE)


# ---------------------------------------------------------------- regole

def _leggere(p1, p2, s1, s2):
	if p1 in ("più", "meno") and (p2 in MODALI or p2 in ("non", "ha", "hanno")):
		return None  # "non può più leggere": verbo (lèggere)
	if p1 in INTENSIVI or p1 in COPULE:
		return "leggère"  # "più leggere", "sono leggere": aggettivo
	# "leggere il libro", "leggere e scrivere": verbo
	if s1 in DETERMINANTI or s1 in ("ad", "attentamente", "bene", "male", "velocemente",
			"ancora", "sempre", "spesso", "anche", "tra", "fra", "ogni"):
		return None
	if s1 == "e" and s2 in ("scrivere", "comprendere", "capire", "ascoltare", "parlare",
			"contare", "studiare", "rileggere", "commentare"):
		return None
	if p1 in ("le", "delle", "alle", "nelle", "sulle", "dalle", "queste", "quelle", "tante",
			"molte", "poche", "alcune", "certe", "tue", "mie", "sue", "nostre", "vostre"):
		return "leggère"  # "le leggere brezze"
	if p1 is None or p1 in MODALI or p1 in CLITICI:
		return None
	if p1.endswith(("ebbe", "ebbero", "isce", "iscono", "mente", "re", "ete", "esse", "ste")):
		return None  # "vorrebbe leggere", "sapete leggere", "dovesse leggere"
	# dopo un nome femminile plurale: "scarpe leggere", "nuvole leggere"
	if len(p1) >= 4 and p1.endswith("e") and p1 not in FUNZIONALI_E:
		return "leggère"
	return None


FUNZIONALI_E = set("""come dove mentre bene male anche oppure sempre perché poiché finché
affinché nemmeno neanche neppure invece insieme inoltre forse chiunque qualunque ovunque
quale quante tante molte poche alcune queste quelle siete fosse sarebbe essere deve vuole
sapere potere volere dovere ricordate provate imparate continuate preferite sente vede
sentite vedete lasciate fate ecco""".split())


def _ancora(p1, p2, s1, s2):
	# "l'ancora", "un'ancora", "gettare l'ancora": nome (àncora); altrimenti avverbio
	if p1 in ELISI and p1 != "d'":
		return "àncora"
	if s1 == "di" and s2 == "salvezza":
		return "àncora"  # "la sua ultima ancora di salvezza"
	return None


_NOBILI = set("""azzurri azzurro ereditari reali consorti elettori vescovi arabi sauditi
regnanti""".split())


def _principi(p1, p2, s1, s2):
	# di solito sono i "princìpi" (fondamentali, di base...); "prìncipi" solo per i nobili
	if s1 in _NOBILI:
		return None
	if s1 == "e" and s2 in ("principesse", "re", "regine", "duchi", "conti", "cavalieri",
			"nobili", "re"):
		return None
	if p1 in ("re", "principesse", "regine") and p2 in ("e", "i"):
		return None
	return "princìpi"


_SEGNALI_SUBIRE = set("""un uno una un' danni danno gravi pesanti forti diversi diverse molte
molti numerosi numerose varie vari ulteriori nuovi nuove""".split())


def _subito(p1, p2, s1, s2):
	if not _avere_prima(p1, p2):
		return None
	# "ha subito detto", "hanno subito capito": avverbio (sùbito)
	if s1 is not None and len(s1) >= 4 and _RE_PARTICIPIO.search(s1) and s1 not in NON_PARTICIPI:
		return None
	# "li avrebbe subito rovesciati": con il pronome prima il participio si accorda
	if p2 in ("li", "le", "la", "lo", "l'", "ne", "gli") and s1 is not None and len(s1) >= 4 and _RE_PARTICIPIO_ACCORDATO.search(s1):
		return None
	if s1 in ("dopo", "prima", "lì", "qui"):
		return None
	return "subìto"


def _intuito(p1, p2, s1, s2):
	return "intuìto" if _avere_prima(p1, p2) else "intùito"


_CAPITARE_DOPO = set("""spesso sempre raramente ogni anche solo soltanto proprio tutte tutti
mai ancora sovente così qui lì là quando se tra più molto troppo purtroppo
talvolta continuamente""".split())


def _capitano(p1, p2, s1, s2):
	if p1 in ARTICOLI_M or p1 in ("bravo", "grande", "vecchio", "nuovo", "giovane", "ex",
			"vice", "primo", "caro", "mio", "o", "oh"):
		return None
	if p1 in CLITICI or p1 in ("che", "cose", "non", "sempre", "spesso", "ormai", "dove") or s1 in _CAPITARE_DOPO:
		return "càpitano"
	# "questi errori capitano": dopo un nome plurale
	if p1 is not None and len(p1) >= 4 and p1[-1] in "ie" and p1 not in _SALUTI:
		return "càpitano"
	return None


_SALUTI = set("ciao salve grazie arrivederci signore signori comandante come dove quale".split())


_PLURALI_M = set("""i dei ai coi nei sui dai miei tuoi suoi nostri vostri loro questi quei
quegli tanti molti pochi grandi piccoli veri propri altrui due tre ultimi primi segreti
tutti vostri ultimi semplici""".split())


def _desideri(p1, p2, s1, s2):
	# "i tuoi desideri": nome (desidèri); "desideri continuare?": verbo (desìderi)
	if p1 in _PLURALI_M:
		return "desidèri"
	return None


def _seguito(p1, p2, s1, s2):
	# "in seguito", "di seguito", "il seguito": nome (sèguito); "ha seguito": seguìto
	if p1 in ("in", "di", "al", "a", "il", "un", "del", "nel", "col", "con", "dal", "grande",
			"largo", "ampio", "numeroso", "suo", "proprio", "mio", "tuo", "nostro", "vostro",
			"senza", "buon", "ottimo", "nessun", "vasto", "enorme"):
		return "sèguito"
	return None


_PERDERE_DOPO = set("""tempo il la lo i gli le un una uno l' peso valore colpi quota soldi
terreno sangue acqua spesso sempre molto troppo punti posti posizioni la tutto tutti
facilmente subito qualità dati""".split())


def _perdono(p1, p2, s1, s2):
	# "chiedo perdono", "il perdono", "ti perdono": perdóno; "si perdono", "perdono tempo": pèrdono
	if p1 in ("il", "un", "del", "al", "nel", "dal", "per", "senza", "suo", "tuo", "mio", "di",
			"concedere", "concede", "ottenere", "ti", "vi", "la", "lo", "le", "li", "gli", "mi", "io") or (
			p1 is not None and p1.startswith(("chied", "chies", "domand", "implor", "supplic"))):
		return None
	if p1 in ("si", "ci", "ne", "che", "non", "se", "quando", "molti", "tutti", "spesso",
			"sempre", "loro", "facilmente") or s1 in _PERDERE_DOPO:
		return "pèrdono"
	return None


def _impari(p1, p2, s1, s2):
	# "se impari", "impari l'italiano": verbo (ìmpari); "lotta impari": aggettivo (impàri)
	if p1 in ("tu", "se", "che", "non", "quando", "così", "mentre", "lo", "la", "li", "le",
			"ne", "ci", "ti", "mi", "dove", "come", "cosa", "perché", "finché", "appena", "ora",
			"presto", "subito"):
		return "ìmpari"
	if s1 in DETERMINANTI or s1 in ("a", "ad", "molto", "qualcosa", "presto", "subito", "sempre",
			"da", "l'", "bene", "in", "velocemente"):
		return "ìmpari"
	return None


def _viola(p1, p2, s1, s2):
	# "viola la legge", "chi viola": verbo (vìola); "il colore viola": viòla
	if p1 in ("che", "chi", "non", "si") or s1 in ("la", "il", "lo", "le", "i", "gli", "l'", "un",
			"una", "ogni", "questa", "questo", "ripetutamente", "apertamente", "gravemente",
			"chiaramente", "palesemente", "sistematicamente"):
		return "vìola"
	return None


def _decade(p1, p2, s1, s2):
	if p1 in ("la", "una", "della", "alla", "nella", "ogni", "prima", "seconda", "terza",
			"ultima", "quella", "questa", "dalla", "sulla", "intera", "mezza"):
		return "dècade"
	return None


def _decadi(p1, p2, s1, s2):
	if p1 in ("le", "delle", "alle", "nelle", "dalle", "sulle", "due", "tre", "quattro", "cinque",
			"poche", "ultime", "prime", "diverse", "alcune", "varie", "molte", "queste", "quelle") or (
			p1 is not None and p1.isdigit()):
		return "dècadi"
	return None


def _pagano(p1, p2, s1, s2):
	if p1 in ("un", "il", "del", "al", "dal", "nel", "sul", "col", "quel", "rito", "culto",
			"dio", "tempio", "mondo", "popolo", "mito", "simbolo", "idolo", "mondo", "calendario"):
		return "pagàno"
	return None


def _balia(p1, p2, s1, s2):
	return "balìa" if p1 == "in" else None


_REGIO = set("""marina aeronautica accademia università guardia corte camera casa
prefettura zecca dogana procura questura cappella galleria villa nave scuola""".split())


def _regia(p1, p2, s1, s2):
	return "règia" if s1 in _REGIO else None


_VENTO = set("""forti freddi caldi deboli moderati impetuosi contrari favorevoli
settentrionali meridionali occidentali orientali sostenuti tesi umidi secchi gelidi
intensi sciroccali solari tempestosi""".split())
_DOPO_I_VENTI = set("""che e di da del della dello dei delle dal dalla sono soffiano hanno si
a fino oltre in ma sulla sul soffiavano""".split())


def _venti(p1, p2, s1, s2):
	# il numero (vénti) è molto più frequente dei venti che soffiano (vènti)
	if s1 in _VENTO:
		return "vènti"
	if p1 in ("i", "dei", "ai", "nei", "dai", "sui", "coi", "forti", "gelidi", "caldi", "freddi") and (
			s1 is None or s1 in _DOPO_I_VENTI):
		return "vènti"
	return "vénti"


def _esca(p1, p2, s1, s2):
	# "l'esca", "come esca": nome (ésca); "che esca", "esca dal programma": verbo (èsca)
	if p1 in ELISI or p1 in ("come", "da", "per", "con", "la", "una", "della", "alla", "sulla",
			"nella", "buona", "ottima", "viva", "maggior"):
		return "ésca"
	return "èsca"


_PESCA_DOPO = set("""sportiva subacquea d' alla al ai all' a con ittica professionale illegale
intensiva artigianale miracolosa abusiva eccessiva costiera notturna""".split())


def _pesca(p1, p2, s1, s2):
	# "la pesca sportiva", "canna da pesca": pésca; il frutto resta pèsca
	if s1 in _PESCA_DOPO or p1 in ("si", "non", "chi", "che", "ne", "da"):
		return "pésca"
	return None


def _tendine(p1, p2, s1, s2):
	# "un tendine infiammato": tèndine; "le tendine della finestra": tendìne
	if p1 in ("il", "un", "del", "al", "dal", "nel", "sul", "quel", "questo", "suo", "mio", "tuo",
			"ogni", "nessun") or s1 in ("infiammato", "rotto", "lesionato", "d'", "rotuleo"):
		return "tèndine"
	if s1 == "di" and s2 == "achille":
		return "tèndine"
	return "tendìne"


def _ambito(p1, p2, s1, s2):
	if s1 in ("premio", "riconoscimento", "traguardo", "titolo", "trofeo", "posto", "ruolo",
			"obiettivo"):
		return "ambìto"
	return None


def _nocciolo(p1, p2, s1, s2):
	if p1 == "di" and p2 in ("albero", "legno", "bastone", "foglie", "rami", "ramo",
			"piantagione", "coltivazione", "siepe"):
		return "nocciòlo"
	return "nòcciolo"  # "il nocciolo della questione"


def _agito(p1, p2, s1, s2):
	# "ha agito": agìto (molto più comune); "mi agito", "io agito": àgito
	if p1 in ("io", "lo", "la", "li", "le", "mi", "non"):
		return None
	return "agìto"


def _accetta(p1, p2, s1, s2):
	# "colpi d'accetta", "un'accetta": l'arnese (accétta); altrimenti il verbo (accètta)
	if p1 in ("d'", "un'", "dell'", "coll'", "all'", "un", "dell", "sull'"):
		return "accétta"
	return "accètta"



_ARTICOLI_F = set("""la una della alla nella sulla dalla questa quella ogni sua mia tua nostra vostra
loro qualsiasi nessuna altra stessa propria""".split())
_VALUTA_DOPO = set("""estera straniera locale corrente nazionale unica europea forte debole digitale
virtuale americana""".split())


def _valuta(p1, p2, s1, s2):
	# "la valuta estera": valùta (la moneta); "si valuta", "valuta il rischio": vàluta (il verbo)
	if p1 in _ARTICOLI_F or s1 in _VALUTA_DOPO or p1 in ("in", "di", "cambio"):
		return "valùta"
	return "vàluta"


_SOGGETTI_VERBO = set("mi ti ci vi si lo li gli ne non".split())
_DOPO_VERBO_COLLEGARE = set("""a al alla allo ai alle agli all' il la lo i le gli un una uno
con tramite automaticamente direttamente subito facilmente via""".split())


def _collega(p1, p2, s1, s2):
	# "il collega", "una collega": collèga; "si collega a", "collega il cavo": colléga (io collégo; 4 dic 2026: prima "còllega", accento sbagliato)
	if p1 in DETERMINANTI or p1 in ARTICOLI_M or p1 in _ARTICOLI_F or p1 in ELISI:
		return "collèga"
	if p1 in _SOGGETTI_VERBO or (p1 is None and s1 in _DOPO_VERBO_COLLEGARE) or s1 in ("il", "lo", "i", "gli"):
		return "colléga"
	return "collèga"


def _indice(p1, p2, s1, s2):
	# "l'indice", "un indice": ìndice; "il comune indice un concorso": indìce
	if p1 in DETERMINANTI or p1 in ARTICOLI_M or p1 in ELISI:
		return "ìndice"
	if s1 in ("un", "una", "nuove", "nuovi", "le", "elezioni", "il", "lo", "gli", "uno"):
		return "indìce"
	return "ìndice"


def _compito(p1, p2, s1, s2):
	# "ha compito il suo dovere": compìto; "il compito": cómpito
	if _avere_prima(p1, p2):
		return "compìto"
	return "cómpito"


def _intima(p1, p2, s1, s2):
	# "gli intima di fermarsi": intìma; "una persona intima": ìntima
	if p1 in ("gli", "mi", "ti", "ci", "vi", "si", "ne", "lo", "li") or s1 in ("di", "l'alt", "l'"):
		return "intìma"
	return "ìntima"


def _volano(p1, p2, s1, s2):
	# "gli uccelli volano": vólano; "il volano del motore": volàno
	if p1 in ARTICOLI_M or p1 in ("un", "il", "del", "da", "come", "di", "fare", "funge", "fa"):
		return "volàno"
	return "vólano"


def _capita(p1, p2, s1, s2):
	# "mi capita spesso": càpita; "una frase ben capita": capìta
	if p1 in ("ben", "mal", "male", "bene", "stata", "è", "era", "sarà", "viene", "venne", "fu"):
		return "capìta"
	return "càpita"

REGOLE = {
	"accetta": _accetta,
	"leggere": _leggere,
	"ancora": _ancora,
	"principi": _principi,
	"subito": _subito,
	"intuito": _intuito,
	"capitano": _capitano,
	"desideri": _desideri,
	"seguito": _seguito,
	"perdono": _perdono,
	"impari": _impari,
	"viola": _viola,
	"decade": _decade,
	"decadi": _decadi,
	"pagano": _pagano,
	"balia": _balia,
	"regia": _regia,
	"venti": _venti,
	"esca": _esca,
	"pesca": _pesca,
	"tendine": _tendine,
	"ambito": _ambito,
	"nocciolo": _nocciolo,
	"agito": _agito,
	"valuta": _valuta,
	"collega": _collega,
	"indice": _indice,
	"compito": _compito,
	"intima": _intima,
	"volano": _volano,
	"capita": _capita,
}

# Lettura scritta per esteso quando la regola non cambia la parola: così vale sempre la
# lettura scelta qui e non quella che eSpeak NG ricava da sé dal contesto (per esempio
# "ho subito capito" verrebbe letto "subìto").
PREDEFINITE = {
	"leggere": "lèggere", "ancora": "ancóra", "subito": "sùbito", "capitano": "capitàno",
	"desideri": "desìderi", "seguito": "seguìto", "perdono": "perdóno", "impari": "impàri",
	"viola": "viòla", "decade": "decàde", "decadi": "decàdi", "pagano": "pàgano", "balia": "bàlia",
	"regia": "regìa", "pesca": "pèsca", "ambito": "àmbito", "principi": "prìncipi", "agito": "àgito",
}

# Parole che eSpeak NG accentua o apre male anche senza ambiguità: si correggono sempre.
ECCEZIONI = {
	"accetti": "accètti",
	"accettano": "accèttano",
	"accettino": "accèttino",
	"condomino": "condòmino",
}

# Altre parole lette male (accento o vocale aperta/chiusa) sono nel lessico condiviso
# accenti_it.tsv, caricato da pronuncia.py insieme a lessico_it.tsv.

# ---------------------------------------------------------------- applicazione

_RE_PAROLA = re.compile(r"[^\W\d_]+'?|\d+")
_SEPARA = re.compile(r"[.,;:!?…()\[\]{}\"«»“”—–]")


def _con_maiuscole(nuova, originale):
	if len(originale) > 1 and originale.isupper():
		return nuova.upper()
	if originale[:1].isupper():
		return nuova[:1].upper() + nuova[1:]
	return nuova


def correggi(testo):
	"""Scrive l'accento sulle parole ambigue, guardando le parole vicine."""
	token = [(m.start(), m.end(), m.group(0)) for m in _RE_PAROLA.finditer(testo)]
	if not token:
		return testo
	da_cambiare = [i for i, t in enumerate(token) if t[2].lower() in REGOLE or t[2].lower() in ECCEZIONI]
	if not da_cambiare:
		return testo

	def vicino(i, passo):
		"""La parola alla posizione i+passo, se non c'è punteggiatura in mezzo."""
		j = i + passo
		if j < 0 or j >= len(token):
			return None
		a, b = (token[j][1], token[i][0]) if passo < 0 else (token[i][1], token[j][0])
		if _SEPARA.search(testo, a, b):
			return None
		return token[j][2]

	def basso(w):
		return w.lower() if w is not None else None

	cambi = []
	for i in da_cambiare:
		a, b, w = token[i]
		chiave = w.lower()
		if chiave in ECCEZIONI:
			nuova = ECCEZIONI[chiave]
		else:
			p1 = vicino(i, -1)
			p2 = vicino(i - 1, -1) if p1 is not None else None
			s1 = vicino(i, 1)
			s2 = vicino(i + 1, 1) if s1 is not None else None
			if chiave == "principi" and basso(s1) == "di" and s2 is not None and s2[:1].isupper():
				nuova = None  # "principi di Galles": i nobili
			else:
				nuova = REGOLE[chiave](basso(p1), basso(p2), basso(s1), basso(s2))
			if nuova is None:
				nuova = PREDEFINITE.get(chiave)
		if nuova and nuova != chiave:
			cambi.append((a, b, _con_maiuscole(nuova, w)))
	for a, b, nuova in reversed(cambi):
		testo = testo[:a] + nuova + testo[b:]
	return testo
