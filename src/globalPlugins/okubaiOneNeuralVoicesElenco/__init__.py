# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - elenco delle voci e aggiornamenti integrati in NVDA
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Elenco delle voci e aggiornamenti di Okubai.One Neural Voices, senza aprire pagine web
(come il vecchio Voci Okubai 0.8).

Menu Strumenti di NVDA:
- "Okubai One Neural Voices...": l'elenco di tutte le voci pubblicate, con quelle già installate.
  Per ogni voce si può ascoltare una prova, installarla, aggiornarla o rimuoverla.
  Le voci installate da qui sono subito disponibili, senza riavviare NVDA.
- "Controlla aggiornamenti di Okubai One Neural Voices...": cerca subito una versione nuova.

20 secondi dopo l'avvio di NVDA e poi ogni 6 ore (si può disattivare nelle Impostazioni di NVDA,
categoria "Okubai One Neural Voices") si controlla se c'è una versione nuova del componente e delle
voci installate. Non si installa mai nulla senza chiedere. Senza internet il controllo automatico
non dice nulla. Il componente principale si aggiorna con la procedura normale di NVDA (conferma e riavvio).
"""
import os
import tempfile
import threading
import time

import addonHandler
import config
import globalPluginHandler
import globalVars
import gui
import ui
import wx
from gui import guiHelper
from gui.settingsDialogs import NVDASettingsDialog, SettingsPanel
from logHandler import log

from . import logica

TITOLO = "Okubai One Neural Voices"
NOME = "Okubai.One Neural Voices"
NOME_DRIVER = "okubaiOneNeuralVoices"
CARTELLA_CONFIG = "okubaiOneNeuralVoices"  # come NOME_CARTELLA_CONFIG del driver
RITARDO_CONTROLLO_AVVIO = 20000  # millisecondi dopo l'avvio di NVDA
INTERVALLO_CONTROLLO = 6 * 3600  # secondi: mentre NVDA è aperto si ricontrolla ogni 6 ore
GIRO_CONTROLLO = 15 * 60 * 1000  # millisecondi: ogni quanto si guarda se è ora di ricontrollare
RIPROVA_DOPO = 3600  # secondi: dopo un controllo non riuscito (senza rete) si riprova dopo un'ora
ANNULLATO = "Download annullato."

config.conf.spec["okubaiOneNeuralVoicesElenco"] = {
	"controlloAutomatico": "boolean(default=True)",
	"ultimoControllo": "float(default=0.0)",
	"versioneSaltata": "string(default='')",
	"urlCatalogo": "string(default='')",
}


def _impostazioni():
	return config.conf["okubaiOneNeuralVoicesElenco"]


def _url():
	# un altro indirizzo si può indicare nella configurazione di NVDA (solo per le prove)
	return (_impostazioni()["urlCatalogo"] or "").strip() or logica.URL_CATALOGO


def _consenti_http():
	u = _url()
	return u.startswith("http://127.0.0.1") or u.startswith("http://localhost")


def _protetta():
	args = getattr(globalVars, "appArgs", None)
	return args is None or bool(getattr(args, "secure", False)) or not getattr(args, "configPath", None)


def versione_installata():
	try:
		return str(addonHandler.getCodeAddon().version)
	except Exception:
		return "0"


def radice_voci():
	"""Dove l'elenco installa le voci: la stessa cartella che legge il driver
	(<configurazione di NVDA>/okubaiOneNeuralVoices/voci). None nelle schermate protette."""
	if _protetta():
		return None
	return os.path.join(globalVars.appArgs.configPath, CARTELLA_CONFIG, "voci")


def _cartella_temp(nome):
	return os.path.join(tempfile.gettempdir(), "OkubaiOneNeuralVoices" + nome)


def _ripara_certificati():
	"""Su Windows fa scaricare i certificati radice mancanti, come fa NVDA per i propri aggiornamenti."""
	try:
		import updateCheck
		updateCheck._updateWindowsRootCertificates()
	except Exception:
		log.debugWarning("Okubai.One Neural Voices: certificati non aggiornati", exc_info=True)


def _messaggio(testo, stile=wx.OK | wx.ICON_INFORMATION, genitore=None):
	return gui.messageBox(testo, TITOLO, stile, genitore or gui.mainFrame)


def _errore(testo, genitore=None):
	return _messaggio(testo, wx.OK | wx.ICON_ERROR, genitore)


def _domanda(testo, genitore=None):
	return gui.messageBox(testo, TITOLO, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, genitore or gui.mainFrame) == wx.YES


def _driver():
	"""Il sintetizzatore Okubai.One Neural Voices, se è quello in uso."""
	try:
		import synthDriverHandler
		s = synthDriverHandler.getSynth()
	except Exception:
		return None
	return s if s is not None and getattr(s, "name", "") == NOME_DRIVER else None


def _ricarica_driver():
	d = _driver()
	if d is not None and hasattr(d, "ricarica_voci"):
		try:
			d.ricarica_voci()
		except Exception:
			log.error("Okubai.One Neural Voices: voci non ricaricate", exc_info=True)


def _lascia_voce(ident):
	"""Il motore chiude i file della voce (su Windows un file aperto non si può sostituire)."""
	d = _driver()
	if d is not None and hasattr(d, "lascia_voce"):
		try:
			d.lascia_voce(ident)
		except Exception:
			log.debugWarning("Okubai.One Neural Voices: lascia_voce", exc_info=True)


def _componenti():
	try:
		return list(addonHandler.getAvailableAddons())
	except Exception:
		return []


def voci_installate():
	"""{id: {...}} delle voci installate dall'elenco e come pacchetti separati (vedi logica)."""
	return logica.unisci_installate(logica.voci_in_cartella(radice_voci()), logica.voci_in_pacchetti(_componenti()))


def _rimuovi_pacchetto(addon):
	"""Segna per la rimozione un vecchio pacchetto voce separato (sparisce al prossimo riavvio di NVDA)."""
	if addon is None:
		return
	try:
		addon.requestRemove()
	except Exception:
		log.debugWarning("Okubai.One Neural Voices: pacchetto voce non segnato per la rimozione", exc_info=True)


def installa_in_cartella(pacchetto, ident, vecchio=None):
	"""Mette la voce scaricata nella cartella delle voci e la rende subito disponibile.
	vecchio: la voce installata prima (se era un pacchetto separato, lo si segna per la rimozione)."""
	radice = radice_voci()
	if not radice:
		raise logica.ErroreAggiornamento("In questa schermata non si possono installare voci.")
	try:
		logica.prepara_in_cartella(pacchetto, radice, ident)
		_metti_al_posto(radice, ident)
	finally:
		try:
			os.remove(pacchetto)
		except OSError:
			pass
	_dopo_installazione(vecchio)


def _metti_al_posto(radice, ident):
	if os.path.isdir(os.path.join(radice, ident)):
		_lascia_voce(ident)
	try:
		logica.sostituisci(radice, ident)
	finally:
		_ricarica_driver()


def _dopo_installazione(vecchio):
	if not vecchio:
		return
	if vecchio.get("tipo") == logica.COMPONENTE:
		_rimuovi_pacchetto(vecchio.get("addon"))
	elif vecchio.get("pacchetto") is not None:
		_rimuovi_pacchetto(vecchio.get("pacchetto"))
	_ricarica_driver()


def chiedi_riavvio():
	"""La richiesta di riavvio normale di NVDA."""
	try:
		from gui.addonGui import promptUserForRestart
	except ImportError:
		promptUserForRestart = None
	if promptUserForRestart is not None:
		promptUserForRestart()
		return
	if _domanda("Per completare l'operazione bisogna riavviare NVDA. Vuoi riavviare adesso?"):
		import core
		core.restart()


# --------------------------------------------------------------------------- download
class Download:
	"""Scarica uno o più file con una finestra di avanzamento annullabile; alla fine chiama
	fatto(percorsi, errore) nel thread dell'interfaccia (percorsi nello stesso ordine degli elementi)."""

	def __init__(self, elementi, fatto, genitore=None):
		self.elementi = elementi
		self.fatto = fatto
		self.genitore = genitore or gui.mainFrame
		self.annulla = False
		self.dialogo = None
		self._ultima = -1
		self.totale = sum(e.get("dimensione") or 0 for e in elementi)
		self.base = 0

	def avvia(self):
		titolo = "Download di " + NOME
		if len(self.elementi) == 1 and self.elementi[0].get("titolo"):
			titolo = "Download di %s" % self.elementi[0]["titolo"]
		self.dialogo = wx.ProgressDialog(
			titolo, "Collegamento in corso", maximum=100, parent=self.genitore,
			style=wx.PD_CAN_ABORT | wx.PD_APP_MODAL | wx.PD_ELAPSED_TIME | wx.PD_REMAINING_TIME | wx.PD_AUTO_HIDE,
		)
		self.dialogo.CentreOnScreen()
		self.dialogo.Raise()
		threading.Thread(target=self._lavoro, name="okubaiOneNeuralVoices.download", daemon=True).start()

	def _avanzamento(self, letti, totale):
		tot = self.totale or totale
		if not tot:
			return
		p = min(99, int((self.base + letti) * 100 / tot))
		if p != self._ultima:
			self._ultima = p
			wx.CallAfter(self._aggiorna, p)

	def _aggiorna(self, p):
		if self.dialogo is None:
			return
		continua, _ = self.dialogo.Update(p, "Download in corso, %d per cento" % p)
		if not continua:
			self.annulla = True

	def _lavoro(self):
		percorsi = []
		try:
			cartella = _cartella_temp("Download")
			os.makedirs(cartella, exist_ok=True)
			for e in self.elementi:
				p = os.path.join(cartella, e["file"])
				logica.scarica(e, p, self._avanzamento, lambda: self.annulla, _ripara_certificati)
				percorsi.append(p)
				self.base += e.get("dimensione") or 0
		except logica.Annullato:
			self._pulisci(percorsi)
			wx.CallAfter(self._finito, None, ANNULLATO)
			return
		except logica.ErroreAggiornamento as e:
			self._pulisci(percorsi)
			wx.CallAfter(self._finito, None, str(e))
			return
		except Exception:
			log.error("Okubai.One Neural Voices: errore nel download", exc_info=True)
			self._pulisci(percorsi)
			wx.CallAfter(self._finito, None, "Il download non è riuscito.")
			return
		wx.CallAfter(self._finito, percorsi, None)

	@staticmethod
	def _pulisci(percorsi):
		for p in percorsi:
			try:
				os.remove(p)
			except OSError:
				pass

	def _finito(self, percorsi, errore):
		if self.dialogo is not None:
			self.dialogo.Destroy()
			self.dialogo = None
		self.fatto(percorsi, errore)


def _mostra_errore_download(errore, genitore=None):
	if errore == ANNULLATO:
		ui.message(errore)
	else:
		_errore(errore, genitore)


# --------------------------------------------------------------------------- aggiornamenti
def nome_leggibile(e):
	if e.get("componente") == logica.NOME_BASE:
		return NOME
	return "voce " + (e.get("titolo") or str(e.get("voce") or "").capitalize())


class Controllo:
	"""Un solo controllo (o download) degli aggiornamenti alla volta."""

	occupato = False

	@classmethod
	def avvia(cls, manuale):
		if cls.occupato:
			if manuale:
				ui.message("Ricerca degli aggiornamenti già in corso")
			return
		if _protetta():
			return
		cls.occupato = True
		if manuale:
			ui.message("Ricerca degli aggiornamenti in corso")
		installate = voci_installate()
		threading.Thread(target=cls._lavoro, args=(manuale, _url(), installate, versione_installata()),
			name="okubaiOneNeuralVoices.aggiornamenti", daemon=True).start()

	@classmethod
	def _lavoro(cls, manuale, url, installate, versione):
		try:
			catalogo = logica.leggi_catalogo(url, _consenti_http(), _ripara_certificati)
		except logica.ErroreAggiornamento as e:
			log.info("Okubai.One Neural Voices: controllo aggiornamenti non riuscito: %s" % e)
			cls._fine(manuale and str(e))
			return
		except Exception:
			log.error("Okubai.One Neural Voices: errore nel controllo aggiornamenti", exc_info=True)
			cls._fine(manuale and "Il controllo degli aggiornamenti non è riuscito.")
			return
		wx.CallAfter(cls._segna_controllo)
		try:
			elementi = logica.da_aggiornare(catalogo, versione, installate)
		except Exception:
			log.error("Okubai.One Neural Voices: confronto delle versioni non riuscito", exc_info=True)
			elementi = []
		if not elementi:
			cls._fine(manuale and "%s e le voci installate sono già aggiornati (versione %s)." % (NOME, versione))
			return
		wx.CallAfter(cls._proponi, catalogo, elementi, manuale)

	@staticmethod
	def _segna_controllo():
		_impostazioni()["ultimoControllo"] = float(time.time())

	@classmethod
	def _fine(cls, messaggio=None):
		if messaggio:
			wx.CallAfter(_messaggio, messaggio)
		cls.occupato = False

	@classmethod
	def _proponi(cls, catalogo, elementi, manuale):
		chiave = (catalogo.get("tag") or "") + "|" + ",".join(
			"%s=%s" % (e.get("componente") or e.get("voce"), e["versione"]) for e in elementi)
		if not manuale and _impostazioni()["versioneSaltata"] == chiave:
			cls.occupato = False  # l'utente ha scelto di saltare questa versione
			return
		gui.mainFrame.prePopup()
		try:
			d = FinestraAggiornamento(gui.mainFrame, catalogo, elementi)
			scelta = d.ShowModal()
			d.Destroy()
		finally:
			gui.mainFrame.postPopup()
		if scelta == FinestraAggiornamento.SALTA:
			_impostazioni()["versioneSaltata"] = chiave
		if scelta != FinestraAggiornamento.INSTALLA:
			cls.occupato = False
			return
		Download(elementi, lambda percorsi, errore: cls._installa(elementi, percorsi, errore)).avvia()

	@classmethod
	def _installa(cls, elementi, percorsi, errore):
		try:
			if errore:
				_mostra_errore_download(errore)
				return
			installa_scaricati(elementi, percorsi)
		finally:
			cls.occupato = False


def installa_scaricati(elementi, percorsi):
	"""Le voci si installano subito nella cartella; il componente base con la procedura di NVDA
	(che chiede conferma e poi il riavvio)."""
	riavvio = False
	subito = []
	for e, p in zip(elementi, percorsi):
		try:
			if e.get("tipo") == logica.CARTELLA:
				installa_in_cartella(p, e["voce"], e.get("vecchio"))
				subito.append(e)
				continue
			from gui import addonGui
			gui.mainFrame.prePopup()
			try:
				if addonGui.installAddon(gui.mainFrame, p):
					riavvio = True
			finally:
				gui.mainFrame.postPopup()
		except logica.ErroreAggiornamento as err:
			_errore(str(err))
		except Exception:
			log.error("Okubai.One Neural Voices: installazione non riuscita", exc_info=True)
			_errore("L'installazione di %s non è riuscita." % nome_leggibile(e))
	if subito:
		ui.message("Voci aggiornate: %s." % ", ".join(nome_leggibile(e) for e in subito))
	if riavvio:
		chiedi_riavvio()


class FinestraAggiornamento(wx.Dialog):
	"""Le novità, cosa c'è da scaricare e i pulsanti Scarica e installa, Più tardi, Salta questa versione."""

	INSTALLA = wx.ID_OK
	SALTA = wx.ID_IGNORE

	@staticmethod
	def testi(catalogo, elementi):
		"""(frase iniziale, testo del campo Novità e dettagli): separati dall'interfaccia per poterli provare."""
		base = next((e for e in elementi if e.get("componente") == logica.NOME_BASE), None)
		if base is not None:
			apertura = "È disponibile %s %s. Vuoi scaricarlo e installarlo?" % (NOME, base["versione"])
		else:
			apertura = "Sono disponibili nuove versioni delle voci installate. Vuoi scaricarle e installarle?"
		righe = []
		novita = ((catalogo or {}).get("componente") or {}).get("novita") or ""
		if base is not None and novita:
			righe += ["Novità: " + novita, ""]
		righe.append("Da scaricare:")
		for e in elementi:
			r = "%s: dalla versione %s alla %s" % (nome_leggibile(e), e.get("installata") or "?", e["versione"])
			if e.get("dimensione"):
				r += ", circa %d megabyte" % logica.megabyte(e["dimensione"])
			righe.append(r + ".")
		if base is not None:
			righe += ["", "Il componente si installa con la procedura normale di NVDA, che poi chiede di riavviare."]
		return apertura, "\n".join(righe)

	def __init__(self, genitore, catalogo, elementi):
		super().__init__(genitore, title="Aggiornamento di %s disponibile" % TITOLO)
		principale = wx.BoxSizer(wx.VERTICAL)
		h = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		apertura, testo = self.testi(catalogo, elementi)
		h.addItem(wx.StaticText(self, label=apertura))
		self.dettagli = h.addLabeledControl(
			"&Novità e dettagli:", wx.TextCtrl, value=testo,
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2, size=(560, 200),
		)
		pulsanti = guiHelper.ButtonHelper(wx.HORIZONTAL)
		installa = pulsanti.addButton(self, id=self.INSTALLA, label="&Scarica e installa")
		pulsanti.addButton(self, id=wx.ID_CANCEL, label="&Più tardi")
		pulsanti.addButton(self, id=self.SALTA, label="Salta &questa versione")
		h.addDialogDismissButtons(pulsanti)
		installa.SetDefault()
		self.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(self.SALTA), id=self.SALTA)
		self.SetAffirmativeId(self.INSTALLA)
		self.SetEscapeId(wx.ID_CANCEL)
		principale.Add(h.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		principale.Fit(self)
		self.SetSizer(principale)
		self.CentreOnScreen()
		self.dettagli.SetInsertionPoint(0)
		self.dettagli.SetFocus()


# --------------------------------------------------------------------------- finestra delle voci
FRANCESCA = {"id": "francesca", "nome": "Francesca", "genere": "femminile", "inclusa": True, "file": None,
	"anteprima": None, "versione": "", "versione_minima": "",
	"descrizione": "Voce italiana femminile, la voce predefinita. È inclusa in Okubai.One Neural Voices e non va installata a parte."}


class FinestraVoci(wx.Dialog):
	"""Tutte le voci: ascolto di prova, installazione, aggiornamento, rimozione."""

	aperta = None

	@classmethod
	def mostra(cls):
		if _protetta():
			ui.message("In questa schermata non si possono gestire le voci.")
			return
		if cls.aperta is not None:
			cls.aperta.Raise()
			cls.aperta.elenco.SetFocus()
			return
		gui.mainFrame.prePopup()
		cls.aperta = cls(gui.mainFrame)
		cls.aperta.Show()
		gui.mainFrame.postPopup()

	def __init__(self, genitore):
		super().__init__(genitore, title=TITOLO)
		self.pubblicate = {}
		self.installate = {}
		self.aggiornabili = set()
		self.voci = {}
		self.ordine = []
		self.occupata = False
		self.migrazione_proposta = False
		self.versione_base = versione_installata()
		principale = wx.BoxSizer(wx.VERTICAL)
		h = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.stato = h.addItem(wx.StaticText(self, label="Lettura dell'elenco delle voci in corso."))
		self.elenco = h.addLabeledControl("&Voci:", wx.ListBox, size=(620, 260))
		self.elenco.Bind(wx.EVT_LISTBOX, lambda e: self._mostra_descrizione())
		self.descrizione = h.addLabeledControl(
			"&Descrizione:", wx.TextCtrl, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(620, 90))
		riga = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.b_ascolta = riga.addButton(self, label="&Ascolta una prova")
		self.b_installa = riga.addButton(self, label="&Installa o aggiorna")
		self.b_rimuovi = riga.addButton(self, label="&Rimuovi")
		self.b_elenco = riga.addButton(self, label="Aggiorna l'&elenco")
		h.addItem(riga)
		chiudi = guiHelper.ButtonHelper(wx.HORIZONTAL)
		chiudi.addButton(self, id=wx.ID_CLOSE, label="&Chiudi")
		h.addDialogDismissButtons(chiudi)
		self.b_ascolta.Bind(wx.EVT_BUTTON, self.ascolta)
		self.b_installa.Bind(wx.EVT_BUTTON, self.installa)
		self.b_rimuovi.Bind(wx.EVT_BUTTON, self.rimuovi)
		self.b_elenco.Bind(wx.EVT_BUTTON, lambda e: self.carica())
		self.Bind(wx.EVT_BUTTON, lambda e: self.Close(), id=wx.ID_CLOSE)
		self.Bind(wx.EVT_CLOSE, self._chiusura)
		self.SetEscapeId(wx.ID_CLOSE)
		principale.Add(h.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		principale.Fit(self)
		self.SetSizer(principale)
		self.CentreOnScreen()
		self._riempi()
		self.elenco.SetFocus()
		self.carica()

	def _chiusura(self, evento):
		if self.occupata:
			ui.message("Attendi la fine dell'operazione in corso.")
			if evento.CanVeto():
				evento.Veto()
				return
		FinestraVoci.aperta = None
		self._ferma_ascolto()
		self.Destroy()

	# --- elenco ---
	def carica(self):
		self.stato.SetLabel("Lettura dell'elenco delle voci in corso.")
		url = _url()
		installate = voci_installate()

		def lavoro():
			try:
				catalogo = logica.leggi_catalogo(url, _consenti_http(), _ripara_certificati)
				aggiornabili = {i for i, inst in installate.items()
					if logica.aggiornamento_voce(catalogo["voci"].get(i), inst)}
				wx.CallAfter(self._caricate, catalogo, aggiornabili, None)
			except logica.ErroreAggiornamento as e:
				wx.CallAfter(self._caricate, None, set(), str(e))
			except Exception:
				log.error("Okubai.One Neural Voices: elenco delle voci non letto", exc_info=True)
				wx.CallAfter(self._caricate, None, set(), "Non riesco a leggere l'elenco delle voci.")
		threading.Thread(target=lavoro, name="okubaiOneNeuralVoices.elenco", daemon=True).start()

	def _caricate(self, catalogo, aggiornabili, errore):
		if not self:
			return
		if errore:
			testo = errore + " Sono elencate solo le voci già installate."
			self.pubblicate = {}
			self.aggiornabili = set()
		else:
			self.pubblicate = catalogo["voci"]
			self.aggiornabili = aggiornabili
			scaricabili = sum(1 for v in self.pubblicate.values() if not v.get("inclusa"))
			testo = "Elenco aggiornato: %d voci da scaricare, più Francesca inclusa." % scaricabili
			if self.aggiornabili:
				testo += " Aggiornamenti disponibili: %d." % len(self.aggiornabili)
		self._riempi()
		self.stato.SetLabel(testo)
		ui.message(testo)
		wx.CallLater(400, self._proponi_migrazione)

	def _riempi(self):
		scelta = self._voce_scelta()
		self.installate = voci_installate()
		voci = {"francesca": dict(FRANCESCA)}
		for ident, v in self.installate.items():
			voci[ident] = {"id": ident, "nome": v.get("nome") or ident.capitalize(), "genere": "", "inclusa": False,
				"descrizione": "", "file": None, "anteprima": None, "versione": "", "versione_minima": ""}
		for ident, v in self.pubblicate.items():
			voci[ident] = dict(v)
		self.ordine = [i for i in self.pubblicate if i in voci]
		if "francesca" not in self.ordine:
			self.ordine.insert(0, "francesca")
		self.ordine += sorted((i for i in voci if i not in self.ordine), key=lambda i: voci[i]["nome"].lower())
		self.voci = voci
		self.elenco.Set([logica.descrivi(voci[i], self.installate.get(i), self.versione_base, i in self.aggiornabili)
			for i in self.ordine])
		if self.ordine:
			self.elenco.SetSelection(self.ordine.index(scelta) if scelta in self.ordine else 0)
		self._mostra_descrizione()

	def _voce_scelta(self):
		n = self.elenco.GetSelection() if self.ordine else -1
		return self.ordine[n] if 0 <= n < len(self.ordine) else None

	def _mostra_descrizione(self):
		ident = self._voce_scelta()
		v = self.voci.get(ident) if ident else None
		testo = (v or {}).get("descrizione") or ""
		inst = self.installate.get(ident) if ident else None
		if inst and inst.get("tipo") == logica.COMPONENTE:
			testo += (" Questa voce è installata come pacchetto separato: con Installa o aggiorna la sposti "
				"nell'elenco, senza scaricarla di nuovo se è già aggiornata.")
		self.descrizione.SetValue(testo.strip())

	# --- ascolto di prova ---
	def ascolta(self, evento):
		ident = self._voce_scelta()
		v = self.voci.get(ident) if ident else None
		if not v or not v.get("anteprima"):
			ui.message("Per questa voce non c'è una prova da ascoltare. Controlla la connessione e aggiorna l'elenco.")
			return
		ui.message("Scarico la prova di %s" % v["nome"])

		def lavoro():
			try:
				p = logica.scarica_anteprima(v["anteprima"], _cartella_temp("Anteprime"), _ripara_certificati)
				wx.CallAfter(self._suona, p)
			except logica.ErroreAggiornamento as e:
				wx.CallAfter(ui.message, str(e))
			except Exception:
				log.error("Okubai.One Neural Voices: prova non scaricata", exc_info=True)
				wx.CallAfter(ui.message, "Non riesco a scaricare la prova.")
		threading.Thread(target=lavoro, name="okubaiOneNeuralVoices.prova", daemon=True).start()

	def _suona(self, percorso):
		try:
			import speech
			import nvwave
			speech.cancelSpeech()
			nvwave.playWaveFile(percorso, asynchronous=True)
		except Exception:
			log.error("Okubai.One Neural Voices: prova non riprodotta", exc_info=True)
			ui.message("Non riesco a riprodurre la prova.")

	def _ferma_ascolto(self):
		try:
			import nvwave
			lettore = getattr(nvwave, "fileWavePlayer", None)
			if lettore is not None:
				lettore.stop()
		except Exception:
			pass

	# --- installazione e aggiornamento ---
	def installa(self, evento):
		ident = self._voce_scelta()
		if not ident:
			return
		v = self.voci[ident]
		inst = self.installate.get(ident)
		f = v.get("file")
		if v.get("inclusa"):
			ui.message("%s è inclusa in %s: si aggiorna insieme al componente." % (v["nome"], NOME))
			return
		if self.occupata:
			ui.message("Attendi la fine dell'operazione in corso.")
			return
		if radice_voci() is None:
			ui.message("In questa schermata non si possono installare voci.")
			return
		if inst is not None and inst.get("attesa"):
			ui.message("%s sarà attiva dopo il riavvio di NVDA." % v["nome"])
			return
		if inst is not None and inst.get("tipo") == logica.COMPONENTE and ident not in self.aggiornabili:
			self._migra([ident])
			return
		if f is None:
			_messaggio("Non ho le informazioni per scaricare %s. Controlla la connessione a internet e "
				"aggiorna l'elenco." % v["nome"], genitore=self)
			return
		if logica.richiede_base(v, self.versione_base):
			_messaggio("%s richiede una versione più nuova di %s. Usa \"Cerca aggiornamenti adesso\" nelle "
				"impostazioni e riprova." % (v["nome"], NOME), genitore=self)
			return
		if inst is not None and ident not in self.aggiornabili:
			ui.message("%s è già installata e aggiornata." % v["nome"])
			return
		if inst is None:
			domanda = "Vuoi scaricare e installare la voce %s? Sono circa %d megabyte." % (v["nome"], logica.megabyte(f["dimensione"]))
		else:
			domanda = "Vuoi aggiornare la voce %s alla versione %s? Sono circa %d megabyte." % (
				v["nome"], f["versione"], logica.megabyte(f["dimensione"]))
		if not _domanda(domanda, self):
			return
		self.occupata = True

		def fatto(percorsi, errore):
			try:
				if errore:
					_mostra_errore_download(errore, self)
					return
				try:
					installa_in_cartella(percorsi[0], ident, inst)
				except logica.ErroreAggiornamento as e:
					_errore(str(e), self)
					return
				self.aggiornabili.discard(ident)
				ui.message("%s installata. La trovi tra le voci di %s, senza riavviare NVDA." % (v["nome"], NOME))
			finally:
				self.occupata = False
				if self:
					self._riempi()
		Download([dict(f, tipo=logica.CARTELLA)], fatto, genitore=self).avvia()

	# --- voci installate come pacchetti separati (0.4.0) ---
	def _pacchetti_da_migrare(self):
		return [i for i, inst in sorted(self.installate.items())
			if inst.get("tipo") == logica.COMPONENTE and not inst.get("attesa")]

	def _proponi_migrazione(self):
		if not self or self.migrazione_proposta or self.occupata:
			return
		self.migrazione_proposta = True
		da_spostare = self._pacchetti_da_migrare()
		if not da_spostare:
			return
		nomi = ", ".join(self.voci.get(i, {}).get("nome") or i for i in da_spostare)
		if _domanda("Hai %d voci installate come pacchetti separati (%s). Vuoi spostarle nell'elenco delle voci? "
				"Vengono copiate dal computer, senza scaricarle di nuovo; i vecchi pacchetti saranno rimossi al "
				"prossimo riavvio di NVDA e da allora le voci si aggiornano da qui." % (len(da_spostare), nomi), self):
			self._migra(da_spostare)

	def _migra(self, idents):
		"""Copia le voci dei pacchetti separati nella cartella delle voci e segna i pacchetti per la rimozione."""
		radice = radice_voci()
		if radice is None or self.occupata:
			return
		self.occupata = True
		voci = [(i, self.installate[i]) for i in idents if i in self.installate]
		dialogo = wx.ProgressDialog("Spostamento delle voci", "Spostamento in corso", maximum=max(1, len(voci)),
			parent=self, style=wx.PD_APP_MODAL | wx.PD_AUTO_HIDE)

		def lavoro():
			fatte, errori = [], []
			for n, (ident, inst) in enumerate(voci):
				wx.CallAfter(dialogo.Update, n, "Copia di %s" % (inst.get("nome") or ident))
				try:
					logica.prepara_da_cartella(inst["cartella"], radice, ident)
					fatte.append((ident, inst))
				except logica.ErroreAggiornamento as e:
					errori.append("%s: %s" % (inst.get("nome") or ident, e))
				except Exception:
					log.error("Okubai.One Neural Voices: voce non copiata", exc_info=True)
					errori.append("%s: copia non riuscita." % (inst.get("nome") or ident))
			wx.CallAfter(fine, fatte, errori)

		def fine(fatte, errori):
			try:
				dialogo.Destroy()
				spostate = []
				for ident, inst in fatte:
					try:
						_metti_al_posto(radice, ident)
						_rimuovi_pacchetto(inst.get("addon"))
						spostate.append(inst.get("nome") or ident)
					except logica.ErroreAggiornamento as e:
						errori.append("%s: %s" % (inst.get("nome") or ident, e))
				_ricarica_driver()
				if spostate:
					ui.message("Voci spostate nell'elenco: %s. I vecchi pacchetti saranno rimossi al prossimo riavvio di NVDA."
						% ", ".join(spostate))
				if errori:
					_errore("Alcune voci non sono state spostate:\n" + "\n".join(errori), self)
			finally:
				self.occupata = False
				if self:
					self._riempi()
		threading.Thread(target=lavoro, name="okubaiOneNeuralVoices.migrazione", daemon=True).start()

	# --- rimozione ---
	def rimuovi(self, evento):
		ident = self._voce_scelta()
		if not ident:
			return
		v = self.voci[ident]
		inst = self.installate.get(ident)
		if v.get("inclusa"):
			ui.message("%s è inclusa in %s e non si può rimuovere." % (v["nome"], NOME))
			return
		if inst is None:
			ui.message("%s non è installata." % v["nome"])
			return
		if self.occupata:
			ui.message("Attendi la fine dell'operazione in corso.")
			return
		if not _domanda("Vuoi rimuovere la voce %s?" % v["nome"], self):
			return
		try:
			if inst["tipo"] == logica.CARTELLA:
				_lascia_voce(ident)
				try:
					logica.rimuovi_da_cartella(radice_voci(), ident)
				finally:
					_ricarica_driver()
				if inst.get("pacchetto") is not None:
					_rimuovi_pacchetto(inst["pacchetto"])
				ui.message("%s rimossa." % v["nome"])
			else:
				_rimuovi_pacchetto(inst.get("addon"))
				self._riempi()
				chiedi_riavvio()
				return
		except logica.ErroreAggiornamento as e:
			_errore(str(e), self)
		except Exception:
			log.error("Okubai.One Neural Voices: rimozione non riuscita", exc_info=True)
			_errore("Non riesco a rimuovere %s." % v["nome"], self)
		self._riempi()


# --------------------------------------------------------------------------- impostazioni
class PannelloOkubaiOneNeuralVoices(SettingsPanel):
	title = TITOLO

	def makeSettings(self, sizer):
		h = guiHelper.BoxSizerHelper(self, sizer=sizer)
		h.addItem(wx.StaticText(self, label="Versione installata: %s" % versione_installata()))
		self.automatico = h.addItem(wx.CheckBox(self, label="&Controlla gli aggiornamenti all'avvio di NVDA e poi ogni 6 ore"))
		self.automatico.SetValue(bool(_impostazioni()["controlloAutomatico"]))
		cerca = h.addItem(wx.Button(self, label="Cerca &aggiornamenti adesso"))
		cerca.Bind(wx.EVT_BUTTON, lambda e: Controllo.avvia(manuale=True))
		voci = h.addItem(wx.Button(self, label="Apri l'elenco delle &voci"))
		voci.Bind(wx.EVT_BUTTON, lambda e: FinestraVoci.mostra())

	def onSave(self):
		_impostazioni()["controlloAutomatico"] = self.automatico.IsChecked()


def controllo_dovuto(adesso=None):
	"""Vero se il controllo automatico è attivo e l'ultimo riuscito è di almeno 6 ore fa."""
	imp = _impostazioni()
	if not imp["controlloAutomatico"]:
		return False
	adesso = time.time() if adesso is None else adesso
	return adesso - float(imp["ultimoControllo"] or 0) >= INTERVALLO_CONTROLLO


# --------------------------------------------------------------------------- plugin
class GlobalPlugin(globalPluginHandler.GlobalPlugin):

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.voci_menu = []
		self._chiamata = None
		self._attivo = False
		self._tentativo = 0.0
		if _protetta():
			return  # schermate protette di Windows: niente menu, niente rete
		try:
			logica.pulisci_avanzi(radice_voci())
		except Exception:
			log.debugWarning("Okubai.One Neural Voices: pulizia delle cartelle", exc_info=True)
		NVDASettingsDialog.categoryClasses.append(PannelloOkubaiOneNeuralVoices)
		try:
			menu = gui.mainFrame.sysTrayIcon.toolsMenu
			v = menu.Append(wx.ID_ANY, "Okubai &One Neural Voices...",
				"Ascolta, installa, aggiorna o rimuovi le voci di Okubai.One Neural Voices")
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, lambda e: FinestraVoci.mostra(), v)
			a = menu.Append(wx.ID_ANY, "Controlla aggiornamenti di Okubai One Neural Voices...",
				"Cerca una versione nuova di Okubai.One Neural Voices e delle voci installate")
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, lambda e: Controllo.avvia(manuale=True), a)
			self.voci_menu = [v, a]
		except Exception:
			log.error("Okubai.One Neural Voices: menu Strumenti non disponibile", exc_info=True)
		self._attivo = True
		if _impostazioni()["controlloAutomatico"]:
			wx.CallLater(RITARDO_CONTROLLO_AVVIO, self._controllo_avvio)
		self._programma_giro()

	def _programma_giro(self):
		if self._attivo:
			self._chiamata = wx.CallLater(GIRO_CONTROLLO, self._giro)

	def _controllo_avvio(self):
		if self._attivo and _impostazioni()["controlloAutomatico"]:
			self._tentativo = time.time()
			Controllo.avvia(manuale=False)

	def _giro(self, adesso=None):
		if not self._attivo:
			return
		adesso = time.time() if adesso is None else adesso
		try:
			# senza rete il controllo non riesce e non si registra: si riprova dopo un'ora, in silenzio
			if controllo_dovuto(adesso) and abs(adesso - self._tentativo) >= RIPROVA_DOPO:
				self._tentativo = adesso
				Controllo.avvia(manuale=False)
		finally:
			self._programma_giro()

	def terminate(self):
		self._attivo = False
		ferma = getattr(self._chiamata, "Stop", None)
		if ferma:
			try:
				ferma()
			except Exception:
				pass
		try:
			NVDASettingsDialog.categoryClasses.remove(PannelloOkubaiOneNeuralVoices)
		except ValueError:
			pass
		for v in self.voci_menu:
			try:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(v)
			except Exception:
				pass
		self.voci_menu = []
		super().terminate()
