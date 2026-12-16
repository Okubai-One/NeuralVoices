# -*- coding: utf-8 -*-
# Okubai.One Neural Voices: dopo un nome in fonemi lo spazio dopo il punto resta, così c'è la pausa.
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
import os, sys
MOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
	"..", "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore")
sys.path.insert(0, MOT)
from espeak import ESpeak
import pronuncia as P

esiti = []
def verifica(c, t):
	esiti.append(bool(c)); print("  %s  %s" % ("OK" if c else "NO", t))

e = ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
f = P.Fonemizzatore(e.trascrivi)
casi = [
	("La voce di Okubai. Come stai?", "okubˈai. kˌome"),
	("Samuel. Ciao.", "sˈamʊel. tʃˈao"),
	("Ho visto Adams. Poi Jared.", "ˈadams. pˈɔi"),
	("Apri TalkBack. Poi Bluetooth… dopo esci.", "bˈɛk. pˈɔi"),
]
for testo, atteso in casi:
	got = f.fonemi(testo)
	verifica(atteso in got, "%s -> %s" % (testo, got))
	# il difetto era il punto attaccato al fonema successivo, senza spazio
	verifica(". k" in got or ". p" in got or ". t" in got or "… " in got or ". tʃ" in got,
		"c'è lo spazio dopo il punto: %s" % got)

# i nomi restano quelli fissi
for t, atteso in (("Samuel Okubai", "sˈamʊel okubˈai"), ("Adams", "ˈadams"), ("Jared", "dʒˈared")):
	verifica(atteso in f.fonemi(t), "%s: %s" % (t, f.fonemi(t)))
print("controlli: %d, falliti: %d" % (len(esiti), esiti.count(False)))
sys.exit(0 if all(esiti) else 1)
