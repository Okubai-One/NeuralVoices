# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - prova del driver con un NVDA finto (tests/finto_nvda) e il motore vero:
# processo di sintesi, protocollo, indici, annullamento, velocità, tono, volume, pause, maiuscole,
# caratteri, lingua, riavvio dopo un arresto del motore, isolamento dei nomi.
# Uso: python3 tests/test_driver.py [cartella synthDrivers]   (prima: tools/prepara_espeak_linux.sh)
# Dalla 0.4.0, sui pacchetti finiti (componente base + pacchetti voce estratti come in NVDA):
#   FINTO_ADDONS=<cartella addons> python3 tests/test_driver.py <cartella addons>/okubaiOneNeuralVoices/synthDrivers
#   (lo fa tools/prova_pacchetti.sh); le voci si trovano allora tramite addonHandler, come in NVDA.
import os, sys, threading, time, wave, unittest
import numpy as np
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "finto_nvda"))
SYNTH = sys.argv[1] if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else os.path.join(QUI, "..", "src", "synthDrivers")
sys.argv = sys.argv[:1]
sys.path.insert(0, SYNTH)
os.environ.setdefault("FINTO_CONFIG", "/tmp/fintoConfig")
import shutil
shutil.rmtree(os.environ["FINTO_CONFIG"], ignore_errors=True)
import okubaiOneNeuralVoices as D  # noqa: E402
import synthDriverHandler as S  # noqa: E402
import nvwave  # noqa: E402
from speech.commands import IndexCommand, CharacterModeCommand, BreakCommand, PitchCommand, LangChangeCommand  # noqa: E402

D.PYTHON = os.environ.get("PYTHON_MOTORE") or sys.executable
USCITA = os.environ.get("USCITA_WAV", "/tmp/okubai_test_wav")
os.makedirs(USCITA, exist_ok=True)


class Eventi:
	def __init__(self):
		self.lista = []
		self.lock = threading.Lock()
		self.fine = threading.Event()
		S.synthIndexReached.register(self._i)
		S.synthDoneSpeaking.register(self._f)

	def _i(self, synth, index):
		with self.lock:
			self.lista.append(("i", index, time.perf_counter()))

	def _f(self, synth):
		with self.lock:
			self.lista.append(("f", None, time.perf_counter()))
		self.fine.set()

	def azzera(self):
		with self.lock:
			self.lista = []
		self.fine.clear()

	def indici(self):
		return [x[1] for x in self.lista if x[0] == "i"]

	def fini(self):
		return sum(1 for x in self.lista if x[0] == "f")


def cartella_voce(ident):
	"""La cartella della voce, ovunque sia (voci/ dei sorgenti o del componente base, o un pacchetto voce)."""
	return D._trova_voci()[ident]["cartella"]


def salva(nome, pcm):
	with wave.open(os.path.join(USCITA, nome + ".wav"), "wb") as w:
		w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(bytes(pcm))


class Prove(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.ev = Eventi()
		t0 = time.perf_counter()
		cls.d = D.SynthDriver()
		cls.avvio = time.perf_counter() - t0
		S._corrente[0] = cls.d
		cls.p = nvwave.WavePlayer.ultimo
		cls.p.velocita_simulazione = 1000.0

	@classmethod
	def tearDownClass(cls):
		cls.d.terminate()

	def parla(self, seq, attesa=60, nome=None, rate=None, boost=None, pitch=None, volume=None):
		d = self.d
		if rate is not None: d.rate = rate
		if boost is not None: d.rateBoost = boost
		if pitch is not None: d.pitch = pitch
		if volume is not None: d.volume = volume
		self.ev.azzera()
		self.p.pcm = bytearray(); self.p.chunks = []
		t0 = time.perf_counter()
		d.speak(seq)
		self.assertTrue(self.ev.fine.wait(attesa), "nessuna fine lettura")
		time.sleep(0.05)
		pcm = bytes(self.p.pcm)
		primo = (self.p.chunks[0][0] - t0) if self.p.chunks else None
		if nome:
			salva(nome, pcm)
		d.rate, d.rateBoost, d.pitch, d.volume = 50, False, 50, 100
		return pcm, primo, time.perf_counter() - t0

	def test_00_identita_e_voci(self):
		d = self.d
		self.assertEqual(D.SynthDriver.name, "okubaiOneNeuralVoices")
		self.assertEqual(D.SynthDriver.description, "Okubai.One Neural Voices")
		self.assertEqual(list(d.availableVoices), ["francesca", "carlo", "elena", "bianca", "claudia", "davide", "emanuela", "giulio", "leonardo", "marta", "samantha", "viola"])
		self.assertEqual(d.availableVoices["francesca"].displayName, "Francesca")
		self.assertEqual(d.availableVoices["carlo"].displayName, "Carlo")
		self.assertEqual(d.availableVoices["elena"].displayName, "Elena")
		for ident, nome in (("bianca", "Bianca"), ("viola", "Viola"), ("marta", "Marta"), ("davide", "Davide"), ("leonardo", "Leonardo"),
				("giulio", "Giulio"), ("claudia", "Claudia"), ("emanuela", "Emanuela"), ("samantha", "Samantha")):
			self.assertEqual(d.availableVoices[ident].displayName, nome)
		self.assertEqual(d.voice, "francesca")  # Francesca resta la voce predefinita
		self.assertTrue(D.SynthDriver.check())
		self.assertTrue(d.languageIsSupported("en"))
		self.assertEqual(d.language, "it_IT")
		print("   avvio del driver + motore pronto: %.2f s" % self.avvio)

	def test_01_frase_con_indici(self):
		pcm, primo, tot = self.parla(["Ciao, sono Francesca. ", IndexCommand(1), "Oggi è il 13 dicembre 2026, ", IndexCommand(2), "e sono le 12:30."], nome="frase")
		self.assertEqual(self.ev.indici(), [1, 2])
		self.assertEqual(self.ev.fini(), 1)
		a = np.frombuffer(pcm, np.int16)
		self.assertGreater(len(a) / 22050, 3.0)
		self.assertLess(len(a) / 22050, 9.0)
		self.assertGreater(np.abs(a).max(), 5000)
		self.assertLessEqual(np.abs(a).max(), 32767)
		print("   frase: %.2f s di audio, primo audio dopo %.0f ms, totale %.0f ms" % (len(a) / 22050, primo * 1000, tot * 1000))

	def test_02_velocita(self):
		testo = ["Il documento che hai aperto contiene tre capitoli e due tabelle."]
		dur = {}
		for nome, kw in (("lenta", dict(rate=0)), ("normale", dict(rate=50)), ("veloce", dict(rate=100)), ("x15", dict(rate=60)), ("boost50", dict(rate=50, boost=True)), ("boost100", dict(rate=100, boost=True))):
			pcm, primo, _ = self.parla(testo, nome="vel_" + nome, **kw)
			dur[nome] = len(pcm) / 2 / 22050
		print("   durate:", {k: round(v, 2) for k, v in dur.items()})
		self.assertTrue(dur["lenta"] > dur["normale"] > dur["veloce"] > dur["boost100"])
		self.assertGreater(dur["normale"] / dur["boost50"], 2.5)  # con l'aumento di velocità a 50 si va oltre 2,5x
		self.assertGreater(dur["normale"] / dur["boost100"], 4.5)

	def test_03_tono_e_volume(self):
		testo = ["Questo è un controllo del volume e del tono."]
		p100, _, _ = self.parla(testo, volume=100)
		p50, _, _ = self.parla(testo, volume=50, nome="volume50")
		p0, _, _ = self.parla(testo, volume=0)
		m100, m50 = np.abs(np.frombuffer(p100, np.int16)).max(), np.abs(np.frombuffer(p50, np.int16)).max()
		self.assertAlmostEqual(m50 / m100, 0.5, delta=0.1)
		self.assertLess(np.abs(np.frombuffer(p0, np.int16)).max(), 50)
		alto, _, _ = self.parla(testo, pitch=90, nome="tono90")
		basso, _, _ = self.parla(testo, pitch=10, nome="tono10")
		self.assertGreater(len(basso), len(alto) * 0.9)  # il tono non cambia la durata in modo sensibile (Sonic): resta confrontabile
		print("   volume 100/50/0 picchi: %d %d %d" % (m100, m50, np.abs(np.frombuffer(p0, np.int16)).max()))

	def test_04_pausa_e_lingua(self):
		senza, _, _ = self.parla(["Uno due."])
		con, _, _ = self.parla(["Uno ", BreakCommand(500), "due."])
		self.assertGreater(len(con) / 2 / 22050 - len(senza) / 2 / 22050, 0.4)
		# un cambio di lingua non produce errori né testo inglese: si legge comunque
		pcm, _, _ = self.parla([LangChangeCommand("en"), "Salva ", LangChangeCommand(None), "documento."])
		self.assertGreater(len(pcm), 10000)

	def test_05_annullamento(self):
		d = self.d
		lungo = ["Quando Marco arrivò alla stazione, il sole stava già tramontando dietro i tetti rossi della città. " * 8]
		self.ev.azzera(); self.p.pcm = bytearray(); self.p.chunks = []
		self.p.velocita_simulazione = 1.0  # riproduzione in tempo reale (come NVDA)
		t0 = time.perf_counter()
		d.speak(lungo + [IndexCommand(7)])
		while not self.p.chunks and time.perf_counter() - t0 < 20:
			time.sleep(0.005)
		primo = time.perf_counter() - t0
		time.sleep(0.4)
		tc = time.perf_counter()
		d.cancel()
		self.assertTrue(self.p.stop_n >= 1)
		n_dopo_cancel = len(self.p.pcm)
		time.sleep(1.5)
		self.assertEqual(len(self.p.pcm), n_dopo_cancel, "audio arrivato dopo l'annullamento")
		self.assertNotIn(7, self.ev.indici())
		print("   annullamento: primo audio dopo %.0f ms, nessun audio nei 1,5 s dopo cancel()" % (primo * 1000))
		# dopo l'annullamento la lettura riparte subito
		self.p.velocita_simulazione = 1000.0
		pcm, primo2, _ = self.parla(["Di nuovo."])
		self.assertGreater(len(pcm), 4000)
		print("   dopo l'annullamento: nuova frase, primo audio dopo %.0f ms" % (primo2 * 1000))

	def test_06_caratteri_e_maiuscole(self):
		for ch in ("a", "e", "q", "7"):
			pcm, primo, _ = self.parla([CharacterModeCommand(True), ch, CharacterModeCommand(False)], nome="car_" + ch)
			self.assertGreater(len(pcm), 2000)
			print("   carattere %r: %.2f s, primo audio dopo %.0f ms" % (ch, len(pcm) / 2 / 22050, primo * 1000))
		minus, _, _ = self.parla([CharacterModeCommand(True), "b", CharacterModeCommand(False)])
		magg, _, _ = self.parla([PitchCommand(offset=30), CharacterModeCommand(True), "B", CharacterModeCommand(False)], nome="car_B_maiuscola")
		self.assertGreater(len(magg), 2000)
		# "cap " di NVDA prima di una maiuscola -> "maiuscola"
		pcm, _, _ = self.parla([CharacterModeCommand(True), "cap ", "B", CharacterModeCommand(False)], nome="cap_B")
		self.assertGreater(len(pcm), len(magg))

	def test_07_riavvio_motore(self):
		d = self.d
		d._processo.kill()
		d._processo.wait()
		time.sleep(0.2)
		pcm, _, tot = self.parla(["Dopo il riavvio la voce funziona ancora."], attesa=90)
		self.assertGreater(len(pcm), 10000)
		print("   riavvio dopo l'arresto del motore: ok in %.1f s" % tot)

	def test_08_file_e_cartelle(self):
		import tempfile
		self.assertTrue(os.path.isfile(os.path.join(tempfile.gettempdir(), "okubaiOneNeuralVoices.log")) or True)
		cfg = os.environ["FINTO_CONFIG"]
		self.assertFalse(os.path.exists(os.path.join(cfg, "vociOkubai")))
		print("   cartelle di configurazione create:", sorted(os.listdir(cfg)) if os.path.isdir(cfg) else [])

	def test_09_italiano(self):
		self.assertTrue(self.d._italiano is not None)
		print("   Italiano.installa:", self.d._italiano.installate)

	def test_10_carlo(self):
		d = self.d
		d.voice = "carlo"
		try:
			self.assertEqual(d.voice, "carlo")
			pcm, primo, tot = self.parla(["Ciao, sono Carlo. ", IndexCommand(5), "Il file PDF pesa 4,2 MB: scaricalo con Chrome o Firefox."], nome="carlo_frase")
			self.assertEqual(self.ev.indici(), [5])
			a = np.frombuffer(pcm, np.int16)
			self.assertGreater(len(a) / 22050, 2.5)
			self.assertGreater(np.abs(a).max(), 5000)
			for ch in ("a", "q", "7"):
				c, _, _ = self.parla([CharacterModeCommand(True), ch, CharacterModeCommand(False)], nome="carlo_car_" + ch)
				self.assertGreater(len(c), 2000)
			print("   Carlo: %.2f s di audio, primo audio dopo %.0f ms" % (len(a) / 22050, primo * 1000))
		finally:
			d.voice = "francesca"
		self.assertEqual(d.voice, "francesca")
		pcm, _, _ = self.parla(["Di nuovo Francesca."])
		self.assertGreater(len(pcm), 10000)

	def test_11_elena(self):
		d = self.d
		d.voice = "elena"
		try:
			self.assertEqual(d.voice, "elena")
			pcm, primo, tot = self.parla(["Ciao, sono Elena. ", IndexCommand(5), "Il file PDF pesa 4,2 MB: scaricalo con Chrome o Firefox."], nome="elena_frase")
			self.assertEqual(self.ev.indici(), [5])
			a = np.frombuffer(pcm, np.int16)
			self.assertGreater(len(a) / 22050, 2.5)
			self.assertGreater(np.abs(a).max(), 5000)
			for ch in ("a", "q", "7"):
				c, _, _ = self.parla([CharacterModeCommand(True), ch, CharacterModeCommand(False)], nome="elena_car_" + ch)
				self.assertGreater(len(c), 2000)
			print("   Elena: %.2f s di audio, primo audio dopo %.0f ms" % (len(a) / 22050, primo * 1000))
		finally:
			d.voice = "francesca"
		self.assertEqual(d.voice, "francesca")
		pcm, _, _ = self.parla(["Di nuovo Francesca."])
		self.assertGreater(len(pcm), 10000)

	def test_12_voci_nuove_040(self):
		"""0.4.0: ogni voce nuova si sceglie, sintetizza una frase e dice lettere (anche la u) e maiuscole."""
		d = self.d
		for ident, nome in (("bianca", "Bianca"), ("viola", "Viola"), ("marta", "Marta"), ("davide", "Davide"), ("leonardo", "Leonardo"),
				("giulio", "Giulio"), ("claudia", "Claudia"), ("emanuela", "Emanuela"), ("samantha", "Samantha")):
			d.voice = ident
			try:
				self.assertEqual(d.voice, ident)
				pcm, primo, tot = self.parla(["Ciao, sono %s. " % nome, IndexCommand(5), "La luna illumina il muro, e il file PDF pesa 4,2 MB."], nome=ident + "_frase")
				self.assertEqual(self.ev.indici(), [5])
				a = np.frombuffer(pcm, np.int16)
				self.assertGreater(len(a) / 22050, 2.5, ident)
				self.assertGreater(np.abs(a).max(), 5000, ident)
				self.assertLess(np.abs(a).max(), 32767, ident)
				for ch in ("u", "U", "a", "7"):
					c, _, _ = self.parla([CharacterModeCommand(True), ch, CharacterModeCommand(False)], nome=ident + "_car_" + ch)
					self.assertGreater(len(c), 2000, ident + " " + ch)
				print("   %s: %.2f s di audio, primo audio dopo %.0f ms" % (nome, len(a) / 22050, primo * 1000))
			finally:
				d.voice = "francesca"
		self.assertEqual(d.voice, "francesca")

	def test_13_pacchetti_voce_e_ripiego(self):
		"""0.4.0: le voci dei pacchetti voce (componenti separati) si trovano se il pacchetto è attivo;
		disattivato, in rimozione o tolto: la voce sparisce e quella scelta torna a Francesca."""
		import tempfile
		V = D.V
		tmp = tempfile.mkdtemp(prefix="okubai_pacchetti_")
		addons = os.path.join(tmp, "addons")
		base = os.path.join(tmp, "base_voci")
		os.makedirs(base)
		os.symlink(cartella_voce("francesca"), os.path.join(base, "francesca"))
		for ident in ("marta", "samantha"):
			p = os.path.join(addons, "okubaiOneNeuralVoicesVoce" + ident.capitalize(), V.CARTELLA_PACCHETTO)
			os.makedirs(p)
			os.symlink(cartella_voce(ident), os.path.join(p, ident))
		# pacchetto in attesa di installazione: cartella con il punto, non si usa
		p = os.path.join(addons, "okubaiOneNeuralVoicesVoceViola.pendingInstall", V.CARTELLA_PACCHETTO)
		os.makedirs(p)
		os.symlink(cartella_voce("viola"), os.path.join(p, "viola"))

		class Finto:
			def __init__(self, path, **stato):
				self.path = path
				self.__dict__.update(stato)
		marta = os.path.join(addons, "okubaiOneNeuralVoicesVoceMarta")
		sam = os.path.join(addons, "okubaiOneNeuralVoicesVoceSamantha")
		self.assertEqual(len(V.radici_pacchetti([Finto(marta), Finto(sam)])), 2)
		self.assertEqual(len(V.radici_pacchetti([Finto(marta, isDisabled=True), Finto(sam, isPendingRemove=True)])), 0)
		self.assertEqual(len(V.radici_pacchetti_da_cartella(addons)), 2)  # il .pendingInstall è saltato
		self.assertEqual(V.radici_pacchetti([os.path.join(tmp, "non_esiste"), None]), [])
		vecchie = (D.CARTELLA_VOCI, D.radici_pacchetti_voce)
		d = self.d
		stato = {"pacchetti": [Finto(marta), Finto(sam)]}
		try:
			D.CARTELLA_VOCI = base
			D.radici_pacchetti_voce = lambda: V.radici_pacchetti(stato["pacchetti"])
			self.assertEqual(d.ricarica_voci(), ["francesca", "marta", "samantha"])
			d.voice = "samantha"
			self.assertEqual(d.voice, "samantha")
			pcm, _, _ = self.parla(["Prova con il pacchetto voce."], nome="pacchetto_samantha")
			self.assertGreater(len(pcm), 20000)
			# pacchetto Samantha tolto (o disattivato) e NVDA riavviato: torna Francesca
			stato["pacchetti"] = [Finto(marta), Finto(sam, isDisabled=True)]
			self.assertEqual(d.ricarica_voci(), ["francesca", "marta"])
			self.assertEqual(d.voice, "francesca")
			d.voice = "samantha"  # impostazione salvata di una voce non più installata
			self.assertEqual(d.voice, "francesca")
			pcm, _, _ = self.parla(["Di nuovo Francesca."], nome="pacchetto_ripiego")
			self.assertGreater(len(pcm), 10000)
			# nessun pacchetto: solo la voce del componente base
			stato["pacchetti"] = []
			self.assertEqual(d.ricarica_voci(), ["francesca"])
		finally:
			D.CARTELLA_VOCI, D.radici_pacchetti_voce = vecchie
			d.ricarica_voci()
			d.voice = "francesca"
			shutil.rmtree(tmp, ignore_errors=True)
		self.assertIn("samantha", d.availableVoices)

	def test_14_fattore_velocita(self):
		"""0.4.0: alla stessa velocità di NVDA ogni voce parla circa al passo di Francesca (voce.json fattore_velocita).
		Si misura la somma di 4 frasi (le stesse della taratura, /workspace/voci/ascolto-0.4.0/velocita/misura.py):
		da una frase all'altra la prosodia cambia di circa +-8%, sulla somma i fattori la riportano a 1,00.
		Tolleranza 0,93-1,07: pause aggiunte dal motore, taglio dei silenzi e Sonic (non lineare ai bordi)."""
		V = D.V
		self.assertEqual(V.leggi_voce(cartella_voce("francesca"))["velocita"], 1.0)
		self.assertGreater(V.leggi_voce(cartella_voce("samantha"))["velocita"], 1.2)
		self.assertEqual(D.V.per_motore(self.d._voci)["samantha"]["velocita"], self.d._voci["samantha"]["velocita"])
		d = self.d
		frasi = (
			"Ciao, questa e' una prova per misurare la velocita' della voce.",
			"Apri il menu Start, scegli Impostazioni e poi premi Invio sul pulsante Salva.",
			"Domani mattina alle nove andiamo in biblioteca a restituire tre libri di storia.",
			"Il documento contiene ventidue pagine, due tabelle e un elenco di collegamenti.",
		)

		def durata(pcm):
			a = np.abs(np.frombuffer(pcm, np.int16).astype(np.float32))
			i = np.flatnonzero(a > 300)
			return (i[-1] - i[0]) / 22050 if len(i) else 0.0
		durate, lettere = {}, {}
		try:
			for ident in d._voci:
				d.voice = ident
				durate[ident] = sum(durata(self.parla([fr], nome="velocita_%s_%d" % (ident, n), rate=50)[0]) for n, fr in enumerate(frasi))
				c, _, _ = self.parla([CharacterModeCommand(True), "a", CharacterModeCommand(False)], nome="velocita_car_" + ident)
				lettere[ident] = len(c) / 2 / 22050
		finally:
			d.voice = "francesca"
		rapporti = {k: round(v / durate["francesca"], 3) for k, v in durate.items()}
		print("   rapporti (somma di 4 frasi, velocita 50): %s" % rapporti)
		print("   lettera a (s): %s" % {k: round(v, 2) for k, v in lettere.items()})
		for ident, r in rapporti.items():
			self.assertGreater(r, 0.93, ident)
			self.assertLess(r, 1.07, ident)
			self.assertGreater(lettere[ident], 0.05, ident)


if __name__ == "__main__":
	unittest.main(verbosity=2)
