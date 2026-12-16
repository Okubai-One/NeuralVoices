# -*- coding: utf-8 -*-
# Okubai.One Neural Voices: ordinali romani al femminile, "1" + nome, apici e ^, rapporti 16:9,
# mesi abbreviati senza punto, finali c dolce/sc nel lessico, r francese e ü. Uso: python test_norm_0812.py <cartella motore>
import sys, os
M = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore")
sys.path.insert(0, M)
from espeak import ESpeak
from pronuncia import Fonemizzatore, normalizza
e = ESpeak("/tmp/fintoNVDA/synthDrivers/espeak.dll", "/tmp/fintoNVDA/synthDrivers")
fon = Fonemizzatore(e.trascrivi)
# (testo, parti che devono esserci nella normalizzazione, parti che NON devono esserci)
CASI = [
	("La regina Elisabetta II.", ["Elisabetta seconda"], ["secondo"]),
	("La II guerra mondiale.", ["seconda guerra"], ["secondo"]),
	("la II guerra mondiale", ["seconda guerra"], []),
	("Sezione III", ["terza"], []),
	("XIX legislatura e legislatura XIX", ["diciannovèsima legislatura", "legislatura diciannovèsima"], ["xix"]),
	("Parte II", ["Parte seconda"], []),
	("Classe IV A e classe V", ["quarta", "classe quinta"], []),
	("VI capitolo", ["sesto capitolo"], []),
	("La V è una lettera.", ["La V"], ["quinta"]),
	("Enrico VIII e Vittorio Emanuele III", ["ottavo", "terzo"], []),
	("Luca II e Carlo V", ["Luca secondo", "Carlo quinto"], []),
	("Papa Giovanni Paolo II", ["Paolo secondo"], []),
	("Hai 1 nuovo messaggio", ["un nuovo messaggio"], ["uno"]),
	("Hai 1 nuova notifica", ["una nuova notifica"], ["uno"]),
	("1 elemento selezionato", ["un elemento"], ["uno"]),
	("1 file, 1 risultato, 1 errore", ["un fàil", "un risultato", "un errore"], ["uno"]),
	("1 chiamata persa", ["una chiamata"], ["uno"]),
	("1 altra volta", ["un'altra"], ["uno"]),
	("ne voglio uno nuovo", ["uno nuovo"], []),
	("1 di 5", ["uno di cinque"], []),
	("Riga 1 colonna 2", ["Riga uno colonna"], ["una"]),
	("Pagina 1 riga 3", ["Pagina uno riga"], ["una"]),
	("Atto 1 scena 2", ["Atto uno scena"], ["una"]),
	("Elenco con 1 elemento", ["con un elemento"], []),
	("Pagina 1 di 3", ["uno di tre"], []),
	("x² + y² = r²", ["x al quadrato", "y al quadrato", "r al quadrato"], ["²"]),
	("5² = 25 e 2³ = 8", ["cinque al quadrato", "due al cubo"], []),
	("10 m² e 3 m³", ["metri quadrati", "metri cubi"], ["al quadrato"]),
	("10^3", ["dieci elevato a tre"], ["circonflesso"]),
	("Costa 1.200 €/m² e 3.000 euro al m²", ["al metro quadrato e tremila èuro al metro quadrato"], ["al quadrato", "²"]),
	("superficie in m² e 5 cm²", ["in metri quadrati", "centìmetri quadrati"], ["²"]),
	("E = mc²", ["emme ci al quadrato"], ["²"]),
	("Schermo 16:9", ["sédici a nove"], [":"]),
	("Finale 1:0", ["uno a zero"], [":"]),
	("Scala 1:100", ["uno a cento"], [":"]),
	("Ore 7:05 e 10:30", ["sette e cinque", "dieci e trenta"], [" a "]),
	("29 nov 2026", ["novembre"], [" nov "]),
	("3 dic e 5 Gen", ["dicembre", "gennaio"], []),
	("il 3 set 2026", ["settembre"], []),
	("vinto in 3 set", ["tre set"], ["settembre"]),
	("3 mar e 10 ago", ["mar", "ago"], ["marzo", "agosto"]),
	("A.S. Roma - S.S. Lazio", ["à èsse Roma"], ["San", "A."]),
	("A.C. Milan e F.C. Internazionale", ["à cì Milan", "èffe cì Internazionale"], ["avanti Cristo", "F."]),
	("S.S.C. Napoli e U.S. Lecce", ["èsse èsse cì Napoli", "ù èsse Lecce"], ["San"]),
	("Nel 44 a.C. Cesare", ["avanti Cristo"], []),
	("S. Pietro e S. Antonio", ["San Pietro", "Sant'Antonio"], []),
	("C.A. Mario Rossi e N.B. Ricorda", ["cortese attenzione", "nota bene"], []),
	("Codice fiscale RSSMRA85T10A562S", ["à otto cinque tì uno zero à cinque sei due èsse"], ["85T"]),
	("Sconto fino al 31/12", ["al trentuno dicembre"], ["barra"]),
	("Voto 4,5/5", ["su cinque"], ["barra"]),
	("7 gg su 7", ["sette giorni"], ["gg"]),
	("3/4 di torta e 24/7", ["tre quarti", "barra sette"], []),
	("Ore 18:00-20:00", ["dalle diciotto alle vénti"], [","]),
	("dalle 9:00-13:00", ["dalle nove alle trédici"], ["dalle dalle"]),
	("Lun-Ven e Lun.-Ven.", ["da lunedì a venerdì e da lunedì a venerdì"], ["Lun"]),
	("mar. 3 dicembre e Mar 3 dic 2026", ["martedì tre dicembre e martedì tre dicembre"], ["marzo"]),
	("3 mar. 2026 e il mar 3 volte", ["tre marzo", "il mar tre volte"], []),
	("Xbox Series X e Generazione X", ["X e Generazione X"], ["dècimo"]),
	("Pio X e Carlo V", ["Pio dècimo", "Carlo quinto"], []),
	("1080p e 720p", ["milleottanta pi", "settecentoventi pi"], ["ottantap"]),
	("9.99 € e 2.50€", ["nove èuro e novantanove", "due èuro e cinquanta"], ["punto"]),
	("10 °F", ["gradi fàrenait"], []),
]
FONEMI = [
	("barbecue", "barbekˈu"), ("Bordeaux", "bɔrdˈo"),
	("Nintendo Switch", "swˈitʃ"), ("Twitch", "twˈitʃ"), ("smartwatch", "zmˈartwɔtʃ"), ("Google Search", "sˈɛrtʃ"),
	("trash", "trˈɛʃ"), ("homepage", "ˈɔmpejdʒ"), ("Satispay", "satispˈɛj"), ("DAZN", "dadzˈɔn"),
	# pronunce fisse di Samuel: non devono cambiare
	("Samuel", "sˈamʊel"), ("Okubai", "okubˈai"), ("Adams", "ˈadams"), ("Jared", "dʒˈared"),
	("One", "wˈan"), ("Elena", "ˈɛlena"), ("Beatrice", "bˌeˈatrˈitʃe"),
]
ok = no = 0
for t, si, nonsi in CASI:
	n = normalizza(t)
	f = fon.fonemi(t)
	errori = [s for s in si if s not in n] + ["NON " + s for s in nonsi if s in n]
	if errori:
		no += 1; print("  NO  %r -> %r (%s)" % (t, n, ", ".join(errori)))
	else:
		ok += 1; print("  OK  %r -> %r" % (t, n))
for t, atteso in FONEMI:
	f = fon.fonemi(t)
	if atteso in f:
		ok += 1; print("  OK  %r -> %s" % (t, f))
	else:
		no += 1; print("  NO  %r -> %s (atteso %s)" % (t, f, atteso))
print("RISULTATO: %d giusti, %d sbagliati su %d" % (ok, no, ok + no))
sys.exit(1 if no else 0)
