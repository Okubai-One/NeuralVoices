# -*- coding: utf-8 -*-
# Okubai.One Neural Voices 0.5.0 - prova completa sulla release VERA pubblicata su GitHub (serve internet):
# catalogo da releases/latest/download/voci.json -> download del pacchetto voce e dell'anteprima -> controllo
# misura e SHA-256 -> estrazione sicura nella cartella di configurazione -> il driver del componente base
# (estratto dal .nvda-addon pubblicato) trova la voce con ricarica_voci() SENZA riavvio e la usa per parlare ->
# rimozione. Controlla anche il download del componente base (nome nel manifest e SHA-256).
# Uso: python3 tests/test_elenco_e2e.py [voce]    (prima: tools/prepara_espeak_linux.sh)
import os, shutil, sys, tempfile, threading, time, zipfile
QUI = os.path.dirname(os.path.abspath(__file__))
VOCE = sys.argv[1] if len(sys.argv) > 1 else "claudia"
LAVORO = tempfile.mkdtemp(prefix="okubai_e2e_")
CONFIG = os.path.join(LAVORO, "config")
ADDONS = os.path.join(CONFIG, "addons")
os.environ["FINTO_CONFIG"] = CONFIG
os.environ["FINTO_ADDONS"] = ADDONS
sys.path.insert(0, os.path.join(QUI, "finto_nvda"))
sys.path.insert(0, os.path.join(QUI, "..", "src", "globalPlugins", "okubaiOneNeuralVoicesElenco"))
import logica as L  # noqa: E402

errori = []


def verifica(c, t):
	print("  %s  %s" % ("OK" if c else "NO", t))
	if not c:
		errori.append(t)


t0 = time.time()
print("== catalogo:", L.URL_CATALOGO)
cat = L.leggi_catalogo()
verifica(cat["tag"] == "v0.5.0" and cat["componente"]["versione"] == "0.5.0", "catalogo v0.5.0 con il componente base 0.5.0")
verifica(list(cat["voci"])[0] == "francesca" and cat["voci"]["francesca"]["inclusa"], "Francesca inclusa e prima")
verifica(len([v for v in cat["voci"].values() if v["file"]]) == 11, "11 voci scaricabili")

print("== componente base")
base = cat["componente"]
pb = os.path.join(LAVORO, base["file"])
L.scarica(dict(base, componente=L.NOME_BASE), pb)
verifica(L.sha256_file(pb) == base["sha256"], "componente base scaricato, SHA-256 giusto, nome okubaiOneNeuralVoices")
destb = os.path.join(ADDONS, "okubaiOneNeuralVoices")
with zipfile.ZipFile(pb) as z:
	z.extractall(destb)
verifica(os.path.isfile(os.path.join(destb, "globalPlugins", "okubaiOneNeuralVoicesElenco", "logica.py")), "il componente contiene l'elenco delle voci")
verifica(sorted(os.listdir(os.path.join(destb, "synthDrivers", "okubaiOneNeuralVoices", "voci"))) == ["francesca"], "nel componente c'è solo Francesca")

print("== voce", VOCE)
v = cat["voci"][VOCE]
f = v["file"]
pv = os.path.join(LAVORO, f["file"])
avanz = []
L.scarica(f, pv, lambda a, b: avanz.append(a))
verifica(avanz and avanz[-1] == f["dimensione"], "download completo (%d byte)" % f["dimensione"])
p_ant = L.scarica_anteprima(v["anteprima"], os.path.join(LAVORO, "anteprime"))
verifica(open(p_ant, "rb").read(4) == b"RIFF", "anteprima WAV scaricata e verificata")
radice = os.path.join(CONFIG, "okubaiOneNeuralVoices", "voci")
L.prepara_in_cartella(pv, radice, VOCE)
L.sostituisci(radice, VOCE)
cart = os.path.join(radice, VOCE)
verifica(L.voce_valida(cart, VOCE), "voce estratta in <config>/okubaiOneNeuralVoices/voci/" + VOCE)
verifica(L.sha256_contenuto_cartella(cart) == v["sha256_contenuto"], "sha256_contenuto della cartella = catalogo")

print("== driver del componente pubblicato")
sys.path.insert(0, os.path.join(destb, "synthDrivers"))
# il driver deve partire con la voce già installata? No: la si toglie e la si rimette mentre gira.
shutil.move(cart, cart + ".fuori")
import okubaiOneNeuralVoices as D  # noqa: E402
import synthDriverHandler as S  # noqa: E402
import nvwave  # noqa: E402
D.PYTHON = os.environ.get("PYTHON_MOTORE") or sys.executable
fine = threading.Event()
S.synthDoneSpeaking.register(lambda synth=None, **k: fine.set())
d = D.SynthDriver()
S._corrente[0] = d
p = nvwave.WavePlayer.ultimo
p.velocita_simulazione = 1000.0
verifica(list(d.availableVoices) == ["francesca"], "all'avvio: solo Francesca")
shutil.move(cart + ".fuori", cart)
d.lascia_voce(VOCE)
voci = d.ricarica_voci()
verifica(VOCE in voci and VOCE in d.availableVoices, "dopo ricarica_voci(): %s disponibile senza riavvio (%s)" % (VOCE, ", ".join(voci)))


def parla(testo):
	fine.clear()
	p.pcm = bytearray()
	d.speak([testo])
	ok = fine.wait(120)
	time.sleep(0.1)
	return ok, len(p.pcm)


d.voice = VOCE
ok, n = parla("Prova della voce scaricata dall'elenco.")
verifica(ok and n > 22050, "%s parla (%.1f secondi di audio)" % (VOCE, n / 44100.0))
# sostituzione mentre è la voce in uso (aggiornamento): lascia_voce, rinomina, ricarica
L.prepara_in_cartella(pv, radice, VOCE)
d.lascia_voce(VOCE)
L.sostituisci(radice, VOCE)
d.ricarica_voci()
verifica(d.voice == VOCE, "dopo la sostituzione resta scelta " + VOCE)
ok, n = parla("Seconda prova dopo l'aggiornamento.")
verifica(ok and n > 22050, "%s parla dopo la sostituzione" % VOCE)
# rimozione mentre è in uso: si torna a Francesca
d.lascia_voce(VOCE)
L.rimuovi_da_cartella(radice, VOCE)
d.ricarica_voci()
verifica(list(d.availableVoices) == ["francesca"] and d.voice == "francesca", "dopo la rimozione: solo Francesca, voce in uso Francesca")
ok, n = parla("Francesca dopo la rimozione.")
verifica(ok and n > 22050, "Francesca parla")
d.terminate()
verifica(os.listdir(radice) == [], "nessun avanzo nella cartella delle voci")
shutil.rmtree(LAVORO, ignore_errors=True)
print("tempo: %.0f s" % (time.time() - t0))
print("RISULTATO:", "tutto OK" if not errori else "ERRORI: %s" % errori)
sys.exit(1 if errori else 0)
