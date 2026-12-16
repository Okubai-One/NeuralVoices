# -*- coding: utf-8 -*-
# Voci Okubai 0.8.11 - percorsi con la barra e accento dei nomi del blocco 0.8.11 del lessico.
# uso: python test_barra_nomi_0811.py <cartella motore>
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
import json, os, re, sys
MOT = sys.argv[1]
sys.path.insert(0, MOT)
import espeak as E, pronuncia as P  # noqa: E402
e = E.ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
fon = P.Fonemizzatore(e.trascrivi)
esiti = []
def verifica(c, t):
	esiti.append(bool(c)); print("  %s  %s" % ("OK" if c else "NO", t))
# simboli che il modello ha visto in addestramento (eSpeak NG italiano sulle 4159 frasi dei dati) + punteggiatura
INV = set(json.load(open(os.path.join(MOT, "..", "voci", "francesca", "it_IT-francesca-medium.onnx.json"), encoding="utf-8"))["phoneme_id_map"])  # i simboli che il modello di Francesca conosce
print("== percorsi con la barra")
CASI = [
	("Apri /home/samuel/documenti/lettera.txt", ["bˈarɾa ˈɔm bˈarɾa sˈamʊel bˈarɾa dokʊmˈentɪ bˈarɾa lˈetːera pˈunto"]),
	("Il file è in /tmp/fintoNVDA/synthDrivers/espeak.dll", ["bˈarɾa", "drˈaɪver bˈarɾa"]),
	("la cartella /etc/", ["bˈarɾa ˈetk bˈarɾa"]),
	("Vai in ~/Scaricati/VociOkubai", ["tˈilde bˈarɾa skarikˈatɪ bˈarɾa vˈotʃɪ okubˈai"]),
	("cd /usr/local/bin", ["bˈarɾa ˈuzr bˈarɾa lˈɔkal bˈarɾa bˈin"]),
	("Salva in C:/Users/Samuel/Desktop/relazione.docx", ["dˈue pˈuntɪ bˈarɾa", "bˈarɾa sˈamʊel bˈarɾa dˈɛsktop bˈarɾa"]),
	("Il percorso è /var/log/syslog.", ["bˈarɾa vˈar bˈarɾa lˈɔɡ bˈarɾa"]),
	("Copia ./script.sh in /opt/", ["pˈunto bˈarɾa skrˈipt pˈunto ˈɛsse ˈakːa", "bˈarɾa ˈɔpt bˈarɾa"]),
	("Documenti/Scuola/Informatica/compito.pdf", ["dokʊmˈentɪ bˈarɾa skʊˈɔla bˈarɾa informˈatika bˈarɾa"]),
	("Okubai/Samuel/", ["okubˈai", "sˈamʊel"]),
	("/", ["bˈarɾa"]),
]
for testo, attesi in CASI:
	f = fon.fonemi(testo)
	fuori = sorted({c for c in f if c not in INV})
	verifica(not fuori and "primˈario" not in f and all(a in f for a in attesi), "%s -> %s%s" % (testo, f, (" FUORI %s" % fuori) if fuori else ""))
print("== barre che restano come prima")
for testo, atteso in (("lui/lei", "lˌʊi lˈɛi"), ("e/o", "e ˈɔː"), ("24/7", "ventikwˈatːro bˈarɾa sˈɛtːe"), ("1/2", "ʊn mˈɛdzːo"),
		("50 km/h", "tʃinkwˈanta kilˈɔmetrɪ orˈarɪ"), ("12 €/kg", "dˈoditʃɪ ˈɛʊro al kˈilo"), ("17/11/2026", "ditʃassˈɛtːe novˈɛmbre dʊemilaventɪsˈɛj"),
		("c/o", "prˈɛsso"), ("civico 12/A", "tʃˈiviko dˈoditʃɪ bˈarɾa ˈaː"),
		("github.com/Okubai-One/VociOkubai", "ɡˈitab pˈunto kˈom bˈarɾa okubˈai tratːˈino wˈan bˈarɾa vˈotʃɪ okubˈai"),
		("https://github.com/Okubai-One", "ˈakːa tˈi tˈi pˈi ˈɛsse dˈue pˈuntɪ bˈarɾa bˈarɾa ɡˈitab pˈunto kˈom bˈarɾa okubˈai tratːˈino wˈan")):
	f = fon.fonemi(testo)
	verifica(f == atteso, "%s -> %s" % (testo, f))
print("== estensioni nuove")
for testo, atteso in (("app-release.apk", "pˈunto ˈa pˈi kˈapːa"), ("Main.java", "pˈunto dʒˈava"), ("archivio.tar.gz", "arkˈivio pˈunto tˈar pˈunto dʒˈi dzˈɛta"),
		("dati.tsv", "pˈunto tˈi ˈɛsse vˈu"), ("config.yml", "pˈunto ˈipsilon ˈɛmme ˈɛlle")):
	f = fon.fonemi(testo)
	verifica(atteso in f and "." not in f, "%s -> %s" % (testo, f))
print("== nomi del blocco 0.8.11: accento sulla vocale della forma scritta nel lessico")
QUALITA = {"à": "a", "è": "ɛ", "é": "e", "ì": "i", "ò": "ɔ", "ó": "o", "ù": "u"}
LESSICO_0811 = os.path.join(MOT, "lessico_it.tsv")
blocco = open(LESSICO_0811, encoding="utf-8").read().split("# --- 0.8.11", 1)[1].split("\n# --- ", 1)[0].splitlines()[1:]  # solo il blocco 0.8.11 (dopo vengono i blocchi nuovi)
nomi = [r.split("\t") for r in blocco if "\t" in r]
giusti = 0
for w, pron in nomi:
	f = fon.fonemi(w.capitalize())
	acc = [c for c in pron if c in QUALITA]
	dopo = f.split("ˈ", 1)[1] if f.count("ˈ") == 1 else ""
	m = re.search("[aeiouɛɔ]", dopo)
	# una sola sillaba accentata, con la vocale (anche aperta/chiusa) della grafia del lessico
	ok = len(acc) == 1 and m is not None and m.group(0) == QUALITA[acc[0]] and dopo.count("ˈ") == 0
	# e la stessa posizione: tante vocali prima dell'accento quante nella forma scritta con l'accento
	ok = ok and f == fon.fonemi(pron)
	giusti += ok
	if not ok:
		print("    accento?", w, pron, f)
verifica(len(nomi) == 48 and giusti == len(nomi), "accento giusto su %d/%d nomi" % (giusti, len(nomi)))
print("== nomi fissati da Samuel invariati")
for t, atteso in (("Samuel", "sˈamʊel"), ("Okubai", "okubˈai"), ("Adams", "ˈadams"), ("Jared", "dʒˈared"), ("One", "wˈan"),
		("Elena", "ˈɛlena"), ("Beatrice", "bˌeˈatrˈitʃe")):
	verifica(fon.fonemi(t) == atteso, "%s: %s" % (t, fon.fonemi(t)))
print("controlli: %d, falliti: %d" % (len(esiti), esiti.count(False)))
sys.exit(0 if all(esiti) else 1)
