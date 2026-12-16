# -*- coding: utf-8 -*-
# Okubai.One Neural Voices 0.5.0 - prova dell'interfaccia dell'elenco delle voci con un NVDA e un wx finti.
# 1) controllo statico: ogni nome wx.*, gui.*, guiHelper.*, addonGui.* ... usato dal codice deve esistere in
#    NVDA 2026.3.1 (sorgenti in /workspace/nvda-src/r2631) o essere già usato dal vecchio Voci Okubai 0.8.13,
#    che funzionava in NVDA vero;
# 2) giro completo con i pulsanti: finestra delle voci, installazione da un server locale, rimozione,
#    spostamento di un pacchetto separato, controllo aggiornamenti del componente base, impostazioni, plugin.
# Uso: python3 tests/test_elenco_gui.py <cartella con voci.json e i file della release>
import ast, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time, types, unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(QUI, "..", "src", "globalPlugins", "okubaiOneNeuralVoicesElenco")
RELEASE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(QUI, "..", "release", "0.5.0")
sys.argv = sys.argv[:1]
NVDA = "/workspace/nvda-src/r2631/source"
VECCHIO = "/workspace/analisi-vecchio-nvda/voci-okubai/nvda/base/globalPlugins/vociOkubaiAggiornamenti/__init__.py"


# ------------------------------------------------------------------ 1) controllo statico
def nomi_usati(percorso, radici):
	albero = ast.parse(open(percorso, encoding="utf-8").read())
	out = set()
	for n in ast.walk(albero):
		if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in radici:
			out.add((n.value.id, n.attr))
	return out


class Statico(unittest.TestCase):
	def test_nomi_esistono(self):
		radici = {"wx", "gui", "guiHelper", "addonHandler", "nvwave", "speech", "config", "ui", "globalVars",
			"updateCheck", "addonGui", "core", "synthDriverHandler", "globalPluginHandler", "NVDASettingsDialog", "log"}
		usati = nomi_usati(os.path.join(PLUGIN, "__init__.py"), radici)
		vecchi = nomi_usati(VECCHIO, radici)
		testo_nvda = subprocess.run(["grep", "-rhoE", r"(wx|gui|guiHelper|addonGui|nvwave|speech|ui|updateCheck|core|addonHandler|synthDriverHandler|globalPluginHandler)\.[A-Za-z_]+|def [A-Za-z_]+|^[A-Za-z_]+ *=|class [A-Za-z_]+", NVDA, "--include=*.py"],
			capture_output=True, text=True).stdout
		mancanti = []
		for radice, nome in sorted(usati):
			if (radice, nome) in vecchi:
				continue
			if radice == "wx" and ("wx." + nome) in testo_nvda:
				continue
			if radice != "wx" and (("%s.%s" % (radice, nome)) in testo_nvda or ("def " + nome) in testo_nvda
					or ("class " + nome) in testo_nvda or re.search(r"(?m)^%s *=" % re.escape(nome), testo_nvda)):
				continue
			if radice == "config" and nome in ("conf",):
				continue
			if radice == "globalVars" and nome == "appArgs":
				continue
			mancanti.append("%s.%s" % (radice, nome))
		print("nomi controllati:", len(usati))
		self.assertEqual(mancanti, [], "nomi non trovati in NVDA 2026.3.1 né nel vecchio componente")

	def test_metodi_nvda(self):
		gh = open(os.path.join(NVDA, "gui", "guiHelper.py"), encoding="utf-8").read()
		for m in ("def addLabeledControl", "def addItem", "def addDialogDismissButtons", "def addButton", "class BoxSizerHelper", "BORDER_FOR_DIALOGS"):
			self.assertIn(m, gh)
		ag = open(os.path.join(NVDA, "gui", "addonGui.py"), encoding="utf-8").read()
		self.assertIn("def installAddon(parentWindow: wx.Window, addonPath: str) -> bool", ag)
		self.assertIn("def promptUserForRestart", ag)
		sd = open(os.path.join(NVDA, "gui", "settingsDialogs.py"), encoding="utf-8").read()
		self.assertIn("categoryClasses", sd)
		self.assertIn("def requestRemove", open(os.path.join(NVDA, "addonHandler", "__init__.py"), encoding="utf-8").read())


# ------------------------------------------------------------------ 2) NVDA e wx finti
class Contatore:
	n = 1000


def _costante(nome):
	Contatore.n += 1
	return Contatore.n


wx = types.ModuleType("wx")
_valori = {"YES": 5103, "NO": 5104, "OK": 4, "ID_OK": 5100, "ID_CANCEL": 5101, "ID_IGNORE": 5113, "ID_CLOSE": 5108, "ID_ANY": -1}
wx.__dict__.update(_valori)
wx.__getattr__ = lambda nome: _valori.setdefault(nome, _costante(nome)) if nome.isupper() or nome.startswith(("ID_", "EVT_", "PD_", "TE_")) else mock.MagicMock(name="wx." + nome)
chiamate_dopo = []
wx.CallAfter = lambda f, *a, **k: f(*a, **k)
wx.CallLater = lambda ms, f, *a, **k: chiamate_dopo.append((ms, f)) or mock.MagicMock()


class Finestra:
	risposta_modale = 5100

	def __init__(self, *a, **k):
		self.titolo = k.get("title")
		self.distrutta = False

	def __bool__(self):
		return not self.distrutta

	def __getattr__(self, nome):
		if nome.startswith("__"):
			raise AttributeError(nome)
		m = mock.MagicMock(name=nome)
		object.__setattr__(self, nome, m)
		return m

	def ShowModal(self):
		return Finestra.risposta_modale

	def Destroy(self):
		self.distrutta = True


wx.Dialog = Finestra
wx.Window = Finestra


class Elenco:
	def __init__(self):
		self.voci, self.sel = [], -1

	def Set(self, voci):
		self.voci = list(voci)

	def SetSelection(self, n):
		self.sel = n

	def GetSelection(self):
		return self.sel

	def __getattr__(self, nome):
		return mock.MagicMock(name=nome)


class Testo:
	def __init__(self):
		self.valore = ""

	def SetValue(self, v):
		self.valore = v

	def SetLabel(self, v):
		self.valore = v

	def __getattr__(self, nome):
		return mock.MagicMock(name=nome)


wx.ListBox = type("ListBox", (), {})
wx.TextCtrl = type("TextCtrl", (), {})
wx.StaticText = lambda *a, **k: Testo()
wx.ProgressDialog = lambda *a, **k: mock.MagicMock(**{"Update.return_value": (True, False)})


class BoxSizerHelper:
	def __init__(self, *a, **k):
		self.sizer = mock.MagicMock()

	def addItem(self, x, **k):
		return x

	def addLabeledControl(self, etichetta, classe, **k):
		return Elenco() if classe is wx.ListBox else Testo()

	def addDialogDismissButtons(self, *a, **k):
		pass


class ButtonHelper:
	def __init__(self, *a):
		pass

	def addButton(self, *a, **k):
		return mock.MagicMock(name=k.get("label"))


guiHelper = types.ModuleType("gui.guiHelper")
guiHelper.BoxSizerHelper = BoxSizerHelper
guiHelper.ButtonHelper = ButtonHelper
guiHelper.BORDER_FOR_DIALOGS = 10
risposte = []
messaggi_box = []


def messageBox(testo, titolo, stile, genitore=None):
	messaggi_box.append(testo)
	return risposte.pop(0) if risposte else wx.NO


gui = types.ModuleType("gui")
gui.guiHelper = guiHelper
gui.messageBox = messageBox
gui.mainFrame = mock.MagicMock()
addonGui = types.ModuleType("gui.addonGui")
installati_addon = []
addonGui.installAddon = lambda genitore, p: installati_addon.append((p, open(p, "rb").read(4))) or True
addonGui.promptUserForRestart = mock.MagicMock()
gui.addonGui = addonGui
settingsDialogs = types.ModuleType("gui.settingsDialogs")
settingsDialogs.NVDASettingsDialog = types.SimpleNamespace(categoryClasses=[])
settingsDialogs.SettingsPanel = type("SettingsPanel", (Finestra,), {})
gui.settingsDialogs = settingsDialogs


class Conf(dict):
	spec = {}

	def __missing__(self, chiave):
		sez = {}
		for k, v in self.spec[chiave].items():
			m = re.search(r"default=(.*)\)", v)
			grezzo = m.group(1)
			sez[k] = {"True": True, "False": False}.get(grezzo, None)
			if sez[k] is None:
				sez[k] = float(grezzo) if grezzo[0].isdigit() else grezzo.strip("'")
		self[chiave] = sez
		return sez


config = types.ModuleType("config")
config.conf = Conf()
CONFIG = tempfile.mkdtemp(prefix="okubai_conf_")
globalVars = types.ModuleType("globalVars")
globalVars.appArgs = types.SimpleNamespace(secure=False, configPath=CONFIG)
ui = types.ModuleType("ui")
detti = []
ui.message = lambda t: detti.append(t)
log_mod = types.ModuleType("logHandler")
log_mod.log = mock.MagicMock()
gph = types.ModuleType("globalPluginHandler")
gph.GlobalPlugin = type("GlobalPlugin", (), {"__init__": lambda self, *a, **k: None, "terminate": lambda self: None})
addonHandler = types.ModuleType("addonHandler")
addonHandler.versione = "0.5.0"
addonHandler.componenti = []
addonHandler.getCodeAddon = lambda: types.SimpleNamespace(version=addonHandler.versione)
addonHandler.getAvailableAddons = lambda: iter(addonHandler.componenti)


class Driver:
	name = "okubaiOneNeuralVoices"

	def __init__(self):
		self.fatti = []

	def lascia_voce(self, i):
		self.fatti.append(("lascia", i))

	def ricarica_voci(self):
		self.fatti.append(("ricarica",))


DRIVER = Driver()
sdh = types.ModuleType("synthDriverHandler")
sdh.getSynth = lambda: DRIVER
for nome, m in {"wx": wx, "gui": gui, "gui.guiHelper": guiHelper, "gui.addonGui": addonGui, "gui.settingsDialogs": settingsDialogs,
		"config": config, "globalVars": globalVars, "ui": ui, "logHandler": log_mod, "globalPluginHandler": gph,
		"addonHandler": addonHandler, "synthDriverHandler": sdh}.items():
	sys.modules[nome] = m
sys.path.insert(0, os.path.join(QUI, "..", "src", "globalPlugins"))
import okubaiOneNeuralVoicesElenco as P  # noqa: E402
L = P.logica


class Server:
	def __init__(self, cartella):
		http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
		self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=cartella, **k))
		threading.Thread(target=self.s.serve_forever, daemon=True).start()
		self.url = "http://127.0.0.1:%d/" % self.s.server_address[1]


def aspetta(condizione, secondi=120):
	t = time.time()
	while time.time() - t < secondi:
		if condizione():
			return True
		time.sleep(0.05)
	return False


class Giro(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.srv = Server(RELEASE)
		cat = json.load(open(os.path.join(RELEASE, "voci.json"), encoding="utf-8"))
		cat["base_url"] = cls.srv.url
		cls.cartella_cat = tempfile.mkdtemp()
		json.dump(cat, open(os.path.join(cls.cartella_cat, "voci.json"), "w", encoding="utf-8"))
		cls.srv_cat = Server(cls.cartella_cat)
		config.conf["okubaiOneNeuralVoicesElenco"]["urlCatalogo"] = cls.srv_cat.url + "voci.json"
		cls.radice = P.radice_voci()

	def setUp(self):
		del risposte[:]
		del detti[:]
		del messaggi_box[:]
		P.FinestraVoci.aperta = None

	def apri(self):
		P.FinestraVoci.mostra()
		f = P.FinestraVoci.aperta
		self.assertTrue(aspetta(lambda: "Elenco aggiornato" in f.stato.valore or "Sono elencate" in f.stato.valore), f.stato.valore)
		return f

	def scegli(self, f, ident):
		f.elenco.SetSelection(f.ordine.index(ident))
		f._mostra_descrizione()

	def test_1_finestra_installa_rimuovi(self):
		f = self.apri()
		self.assertIn("Elenco aggiornato: 11 voci da scaricare", f.stato.valore)
		self.assertEqual(len(f.elenco.voci), 12)
		self.assertEqual(f.elenco.voci[0], "Francesca, voce femminile: inclusa in Okubai.One Neural Voices, voce predefinita")
		print("  righe:", f.elenco.voci[0], "|", f.elenco.voci[4])
		self.assertTrue(all("non installata, circa 64 megabyte" in r for r in f.elenco.voci[1:]))
		self.scegli(f, "claudia")
		self.assertIn("Voce italiana femminile", f.descrizione.valore)
		# Installa: conferma "no" -> niente
		f.installa(None)
		self.assertIn("Vuoi scaricare e installare la voce Claudia? Sono circa 64 megabyte.", messaggi_box[-1])
		self.assertFalse(os.path.exists(os.path.join(self.radice, "claudia")))
		# Installa: conferma "sì"
		risposte.append(wx.YES)
		f.installa(None)
		self.assertTrue(aspetta(lambda: not f.occupata))
		self.assertTrue(L.voce_valida(os.path.join(self.radice, "claudia"), "claudia"), detti + messaggi_box)
		self.assertIn("Claudia installata. La trovi tra le voci di Okubai.One Neural Voices, senza riavviare NVDA.", detti)
		self.assertIn(("ricarica",), DRIVER.fatti)
		riga = f.elenco.voci[f.ordine.index("claudia")]
		self.assertEqual(riga, "Claudia, voce femminile: installata, versione 0.4.0")
		# già aggiornata
		f.installa(None)
		self.assertIn("Claudia è già installata e aggiornata.", detti)
		# Francesca non si rimuove
		self.scegli(f, "francesca")
		f.rimuovi(None)
		self.assertIn("non si può rimuovere", detti[-1])
		# Rimuovi Claudia
		self.scegli(f, "claudia")
		DRIVER.fatti.clear()
		risposte.append(wx.YES)
		f.rimuovi(None)
		self.assertFalse(os.path.exists(os.path.join(self.radice, "claudia")))
		self.assertEqual(DRIVER.fatti, [("lascia", "claudia"), ("ricarica",)])
		self.assertIn("Claudia rimossa.", detti)
		# Ascolta una prova
		self.scegli(f, "marta")
		with mock.patch.dict(sys.modules, {"nvwave": mock.MagicMock(), "speech": mock.MagicMock()}):
			f.ascolta(None)
			self.assertTrue(aspetta(lambda: sys.modules["nvwave"].playWaveFile.called))
			wav = sys.modules["nvwave"].playWaveFile.call_args[0][0]
		self.assertTrue(open(wav, "rb").read(4) == b"RIFF")
		f._chiusura(mock.MagicMock())
		self.assertIsNone(P.FinestraVoci.aperta)

	def test_2_annulla_download(self):
		f = self.apri()
		self.scegli(f, "viola")
		risposte.append(wx.YES)
		vecchio = wx.ProgressDialog
		wx.ProgressDialog = lambda *a, **k: mock.MagicMock(**{"Update.return_value": (False, False)})
		try:
			f.installa(None)
			self.assertTrue(aspetta(lambda: not f.occupata))
		finally:
			wx.ProgressDialog = vecchio
		self.assertIn("Download annullato.", detti)
		self.assertFalse(os.path.exists(os.path.join(self.radice, "viola")))
		f._chiusura(mock.MagicMock())

	def test_3_migrazione_pacchetti(self):
		addons = tempfile.mkdtemp()
		pacchetto = os.path.join(addons, "okubaiOneNeuralVoicesVoceDavide")
		shutil.copytree(os.path.join(QUI, "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "voci", "davide"),
			os.path.join(pacchetto, L.CARTELLA_PACCHETTO, "davide"))
		rimossi = []
		a = types.SimpleNamespace(name="okubaiOneNeuralVoicesVoceDavide", path=pacchetto, isDisabled=False,
			isPendingRemove=False, isPendingInstall=False, requestRemove=lambda: rimossi.append(1) or setattr(a, "isPendingRemove", True))
		addonHandler.componenti = [a]
		try:
			f = self.apri()
			riga = f.elenco.voci[f.ordine.index("davide")]
			self.assertEqual(riga, "Davide, voce maschile: installata come pacchetto separato, versione 0.4.0")
			del chiamate_dopo[:]
			risposte.append(wx.YES)
			f.migrazione_proposta = False
			f._proponi_migrazione()
			self.assertIn("Hai 1 voci installate come pacchetti separati (Davide)", messaggi_box[-1])
			self.assertTrue(aspetta(lambda: not f.occupata))
			self.assertTrue(L.voce_valida(os.path.join(self.radice, "davide"), "davide"))
			self.assertEqual(rimossi, [1])
			self.assertTrue(any("Voci spostate nell'elenco: Davide" in d for d in detti), detti)
			self.assertEqual(f.elenco.voci[f.ordine.index("davide")], "Davide, voce maschile: installata, versione 0.4.0")
			f._chiusura(mock.MagicMock())
		finally:
			addonHandler.componenti = []

	def test_4_aggiornamento_base(self):
		addonHandler.versione = "0.4.0"
		try:
			del installati_addon[:]
			Finestra.risposta_modale = P.FinestraAggiornamento.INSTALLA
			P.Controllo.avvia(manuale=True)
			self.assertTrue(aspetta(lambda: not P.Controllo.occupato, 300))
			self.assertEqual(len(installati_addon), 1, messaggi_box)
			self.assertTrue(installati_addon[0][0].endswith("Okubai.One-Neural-Voices-0.5.0.nvda-addon"))
			self.assertTrue(addonGui.promptUserForRestart.called)
			self.assertGreater(config.conf["okubaiOneNeuralVoicesElenco"]["ultimoControllo"], 0)
			apertura, testo = P.FinestraAggiornamento.testi({"componente": {"novita": "Prova"}},
				[{"componente": "okubaiOneNeuralVoices", "versione": "0.5.0", "installata": "0.4.0", "dimensione": 102677646}])
			self.assertEqual(apertura, "È disponibile Okubai.One Neural Voices 0.5.0. Vuoi scaricarlo e installarlo?")
			self.assertIn("Okubai.One Neural Voices: dalla versione 0.4.0 alla 0.5.0, circa 103 megabyte.", testo)
			# "Salta questa versione": il controllo automatico non la ripropone
			Finestra.risposta_modale = P.FinestraAggiornamento.SALTA
			P.Controllo.avvia(manuale=False)
			self.assertTrue(aspetta(lambda: not P.Controllo.occupato, 60))
			self.assertTrue(config.conf["okubaiOneNeuralVoicesElenco"]["versioneSaltata"].startswith("v0.5.0|"))
			del installati_addon[:]
			Finestra.risposta_modale = P.FinestraAggiornamento.INSTALLA
			P.Controllo.avvia(manuale=False)
			self.assertTrue(aspetta(lambda: not P.Controllo.occupato, 60))
			self.assertEqual(installati_addon, [])
		finally:
			addonHandler.versione = "0.5.0"
		# già aggiornato
		del messaggi_box[:]
		P.Controllo.avvia(manuale=True)
		self.assertTrue(aspetta(lambda: not P.Controllo.occupato, 60))
		self.assertTrue(any("già aggiornati (versione 0.5.0)" in m for m in messaggi_box), messaggi_box)

	def test_5_impostazioni_e_plugin(self):
		p = P.PannelloOkubaiOneNeuralVoices()
		p.makeSettings(mock.MagicMock())
		p.automatico.IsChecked.return_value = False
		p.onSave()
		self.assertFalse(config.conf["okubaiOneNeuralVoicesElenco"]["controlloAutomatico"])
		self.assertFalse(P.controllo_dovuto())
		config.conf["okubaiOneNeuralVoicesElenco"]["controlloAutomatico"] = True
		config.conf["okubaiOneNeuralVoicesElenco"]["ultimoControllo"] = time.time() - 7 * 3600
		self.assertTrue(P.controllo_dovuto())
		del chiamate_dopo[:]
		g = P.GlobalPlugin()
		self.assertIn(P.PannelloOkubaiOneNeuralVoices, settingsDialogs.NVDASettingsDialog.categoryClasses)
		self.assertEqual([ms for ms, f in chiamate_dopo], [20000, 15 * 60 * 1000])
		etichette = [c[0][1] for c in gui.mainFrame.sysTrayIcon.toolsMenu.Append.call_args_list]
		self.assertEqual(etichette[-2:], ["Okubai &One Neural Voices...", "Controlla aggiornamenti di Okubai One Neural Voices..."])
		g.terminate()
		self.assertNotIn(P.PannelloOkubaiOneNeuralVoices, settingsDialogs.NVDASettingsDialog.categoryClasses)
		# schermata protetta: niente menu e niente rete
		globalVars.appArgs.secure = True
		try:
			n = len(settingsDialogs.NVDASettingsDialog.categoryClasses)
			P.GlobalPlugin()
			self.assertEqual(len(settingsDialogs.NVDASettingsDialog.categoryClasses), n)
			self.assertIsNone(P.radice_voci())
		finally:
			globalVars.appArgs.secure = False


if __name__ == "__main__":
	unittest.main(verbosity=2)
