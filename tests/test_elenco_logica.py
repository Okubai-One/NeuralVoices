# -*- coding: utf-8 -*-
# Okubai.One Neural Voices 0.5.0 - prove della logica dell'elenco delle voci (senza NVDA, senza rete):
# catalogo, SHA-256 sbagliato, misura sbagliata, zip-slip, sostituzione atomica, migrazione dei pacchetti
# separati, confronto delle versioni, testi delle righe dell'elenco.
# Uso: python3 tests/test_elenco_logica.py
import hashlib, http.server, json, os, shutil, sys, tempfile, threading, unittest, zipfile
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "src", "globalPlugins", "okubaiOneNeuralVoicesElenco"))
import logica as L  # noqa: E402

H = "a" * 64


def catalogo(**sopra):
	c = {"formato": 1, "versione": "0.5.0", "tag": "v0.5.0",
		"base_url": "https://github.com/Okubai-One/NeuralVoices/releases/download/v0.5.0/",
		"componente": {"id": "okubaiOneNeuralVoices", "versione": "0.5.0", "file": "Okubai.One-Neural-Voices-0.5.0.nvda-addon",
			"dimensione": 100, "sha256": H},
		"voci": [
			{"id": "francesca", "nome": "Francesca", "genere": "femminile", "inclusa": True, "versione": "0.1.0",
				"anteprima": {"file": "Okubai.One-Neural-Voices-anteprima-francesca.wav", "dimensione": 10, "sha256": H}},
			{"id": "claudia", "nome": "Claudia", "genere": "femminile", "versione": "0.5.0", "inclusa": False,
				"file": "Okubai.One-Neural-Voices-Voce-Claudia-0.5.0.nvda-addon", "dimensione": 64, "sha256": H,
				"sha256_contenuto": "b" * 64, "versione_minima_nvda_addon": "0.5.0",
				"anteprima": {"file": "Okubai.One-Neural-Voices-anteprima-claudia.wav", "dimensione": 10, "sha256": H}},
		]}
	c.update(sopra)
	return json.dumps(c).encode("utf-8")


def file_voce(cartella, ident, versione="0.5.0", extra=b""):
	os.makedirs(cartella, exist_ok=True)
	json.dump({"formato": 1, "id": ident, "nome": ident.capitalize(), "genere": "femminile", "modello": "it_IT-%s-medium" % ident,
		"banca": ident + ".bin", "versione": versione}, open(os.path.join(cartella, "voce.json"), "w"))
	for n, d in (("it_IT-%s-medium.onnx" % ident, b"onnx" + extra), ("it_IT-%s-medium.onnx.json" % ident, b"{}"),
			("livelli.json", b"{}"), (ident + ".bin", b"banca")):
		open(os.path.join(cartella, n), "wb").write(d)


def pacchetto(percorso, ident, membri_extra=(), versione="0.5.0"):
	tmp = tempfile.mkdtemp()
	file_voce(tmp, ident, versione)
	with zipfile.ZipFile(percorso, "w") as z:
		z.writestr("manifest.ini", "name = okubaiOneNeuralVoicesVoce%s\nversion = %s\n" % (ident.capitalize(), versione))
		for n in sorted(os.listdir(tmp)):
			z.write(os.path.join(tmp, n), "%s/%s/%s" % (L.CARTELLA_PACCHETTO, ident, n))
		for nome, dati in membri_extra:
			z.writestr(nome, dati)
	shutil.rmtree(tmp)
	return percorso


class Server:
	"""Server HTTP locale (127.0.0.1) per provare il download senza internet."""

	def __init__(self, cartella):
		gestore = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=cartella, **k)
		http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
		self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestore)
		threading.Thread(target=self.s.serve_forever, daemon=True).start()
		self.url = "http://127.0.0.1:%d/" % self.s.server_address[1]

	def chiudi(self):
		self.s.shutdown()


class Catalogo(unittest.TestCase):
	def test_valido(self):
		c = L.analizza_catalogo(catalogo())
		self.assertEqual(list(c["voci"]), ["francesca", "claudia"])
		self.assertTrue(c["voci"]["francesca"]["inclusa"])
		self.assertIsNone(c["voci"]["francesca"]["file"])
		f = c["voci"]["claudia"]["file"]
		self.assertEqual(f["url"], "https://github.com/Okubai-One/NeuralVoices/releases/download/v0.5.0/Okubai.One-Neural-Voices-Voce-Claudia-0.5.0.nvda-addon")
		self.assertEqual((f["dimensione"], f["sha256"], f["voce"]), (64, H, "claudia"))
		self.assertEqual(c["componente"]["versione"], "0.5.0")
		self.assertTrue(c["voci"]["claudia"]["anteprima"]["url"].endswith("anteprima-claudia.wav"))

	def test_base_url_dal_tag(self):
		j = json.loads(catalogo()); del j["base_url"]
		c = L.analizza_catalogo(json.dumps(j))
		self.assertTrue(c["voci"]["claudia"]["file"]["url"].startswith(L.URL_DOWNLOAD + "v0.5.0/"))

	def test_formato_nuovo(self):
		with self.assertRaises(L.ErroreAggiornamento):
			L.analizza_catalogo(catalogo(formato=2))

	def test_non_json(self):
		for dati in (b"<html>", b"[]", b'{"voci": 3}', b"\xff\xfe"):
			with self.assertRaises(L.ErroreAggiornamento):
				L.analizza_catalogo(dati)

	def test_voci_non_valide_saltate(self):
		j = json.loads(catalogo())
		j["voci"] += [{"id": "../x", "file": "a", "dimensione": 1, "sha256": H, "versione": "1"},
			{"id": "senzasha", "file": "a.nvda-addon", "dimensione": 1, "versione": "1"},
			{"id": "percorso", "file": "../../etc/passwd", "dimensione": 1, "sha256": H, "versione": "1"},
			{"id": "http", "file": "http://esempio.it/x", "dimensione": 1, "sha256": H, "versione": "1"},
			{"id": "claudia", "file": "doppia.nvda-addon", "dimensione": 1, "sha256": H, "versione": "9"}]
		c = L.analizza_catalogo(json.dumps(j))
		self.assertEqual(list(c["voci"]), ["francesca", "claudia"])
		self.assertEqual(c["voci"]["claudia"]["versione"], "0.5.0")

	def test_base_url_http_rifiutato(self):
		with self.assertRaises(L.ErroreAggiornamento):
			L.analizza_catalogo(catalogo(base_url="http://esempio.it/"))


class Versioni(unittest.TestCase):
	def test_confronto(self):
		self.assertTrue(L.e_piu_nuova("0.5.0", "0.4.0"))
		self.assertFalse(L.e_piu_nuova("0.5", "0.5.0"))
		self.assertTrue(L.e_piu_nuova("0.10.0", "0.9.9"))
		self.assertFalse(L.e_piu_nuova("v0.4.0", "0.4.0"))

	def test_da_aggiornare(self):
		c = L.analizza_catalogo(catalogo())
		inst = {"claudia": {"versione": "0.4.0", "tipo": L.CARTELLA, "cartella": "/x", "attesa": False}}
		el = L.da_aggiornare(c, "0.4.0", inst, impronta=lambda p: "c" * 64)
		self.assertEqual([e.get("componente") or e.get("voce") for e in el], ["okubaiOneNeuralVoices"])  # claudia richiede la 0.5.0
		el = L.da_aggiornare(c, "0.5.0", inst, impronta=lambda p: "c" * 64)
		self.assertEqual([e.get("voce") for e in el], ["claudia"])
		# stesso suono (sha256_contenuto uguale): niente download
		self.assertEqual(L.da_aggiornare(c, "0.5.0", inst, impronta=lambda p: "b" * 64), [])
		# voce già alla versione del catalogo
		inst["claudia"]["versione"] = "0.5.0"
		self.assertEqual(L.da_aggiornare(c, "0.5.0", inst, impronta=lambda p: "c" * 64), [])

	def test_righe(self):
		c = L.analizza_catalogo(catalogo())
		cl = c["voci"]["claudia"]
		self.assertEqual(L.descrivi(cl, None, "0.5.0"), "Claudia, voce femminile: non installata, circa 1 megabyte")
		self.assertIn("inclusa", L.descrivi(c["voci"]["francesca"], None))
		r = L.descrivi(cl, {"versione": "0.4.0", "tipo": L.COMPONENTE}, "0.5.0", True)
		self.assertEqual(r, "Claudia, voce femminile: installata come pacchetto separato, versione 0.4.0, aggiornamento alla 0.5.0 disponibile, circa 1 megabyte")


class Download(unittest.TestCase):
	def setUp(self):
		self.d = tempfile.mkdtemp()
		self.srv = Server(self.d)
		self.p = pacchetto(os.path.join(self.d, "voce.nvda-addon"), "claudia")
		self.info = {"url": self.srv.url + "voce.nvda-addon", "file": "voce.nvda-addon",
			"dimensione": os.path.getsize(self.p), "sha256": L.sha256_file(self.p)}
		self.dest = os.path.join(self.d, "scaricato.nvda-addon")

	def tearDown(self):
		self.srv.chiudi()
		shutil.rmtree(self.d)

	def test_buono(self):
		avanz = []
		L.scarica(self.info, self.dest, lambda a, b: avanz.append(a))
		self.assertEqual(L.sha256_file(self.dest), self.info["sha256"])
		self.assertEqual(avanz[-1], self.info["dimensione"])
		self.assertFalse(os.path.exists(self.dest + ".parziale"))

	def test_sha256_sbagliato(self):
		with self.assertRaises(L.ErroreAggiornamento) as e:
			L.scarica(dict(self.info, sha256="0" * 64), self.dest)
		self.assertIn("non corrisponde", str(e.exception))
		self.assertFalse(os.path.exists(self.dest) or os.path.exists(self.dest + ".parziale"))

	def test_misura_sbagliata(self):
		for dim in (self.info["dimensione"] - 1, self.info["dimensione"] + 1):
			with self.assertRaises(L.ErroreAggiornamento):
				L.scarica(dict(self.info, dimensione=dim), self.dest)
			self.assertFalse(os.path.exists(self.dest))

	def test_senza_sha(self):
		with self.assertRaises(L.ErroreAggiornamento):
			L.scarica(dict(self.info, sha256=None), self.dest)

	def test_annullato(self):
		with self.assertRaises(L.Annullato):
			L.scarica(self.info, self.dest, annullato=lambda: True)
		self.assertFalse(os.path.exists(self.dest + ".parziale"))

	def test_nome_componente(self):
		L.scarica(dict(self.info, componente="okubaiOneNeuralVoicesVoceClaudia"), self.dest)
		with self.assertRaises(L.ErroreAggiornamento):
			L.scarica(dict(self.info, componente="okubaiOneNeuralVoices"), self.dest + "2")

	def test_catalogo_da_server(self):
		open(os.path.join(self.d, "voci.json"), "wb").write(catalogo(base_url=self.srv.url))
		c = L.leggi_catalogo(self.srv.url + "voci.json", consenti_http=True)
		self.assertTrue(c["voci"]["claudia"]["file"]["url"].startswith(self.srv.url))
		with self.assertRaises(L.ErroreAggiornamento):
			L.leggi_catalogo(self.srv.url + "voci.json")  # http senza permesso
		with self.assertRaises(L.ErroreAggiornamento) as e:
			L.leggi_catalogo(self.srv.url + "manca.json", consenti_http=True)
		self.assertIn("Non c'è ancora", str(e.exception))

	def test_anteprima(self):
		wav = b"RIFF" + b"0" * 100
		open(os.path.join(self.d, "a.wav"), "wb").write(wav)
		info = {"url": self.srv.url + "a.wav", "file": "a.wav", "sha256": hashlib.sha256(wav).hexdigest(), "dimensione": len(wav)}
		p = L.scarica_anteprima(info, os.path.join(self.d, "ant"))
		self.assertEqual(open(p, "rb").read(), wav)
		with self.assertRaises(L.ErroreAggiornamento):
			L.scarica_anteprima(dict(info, sha256="1" * 64), os.path.join(self.d, "ant2"))


class Installazione(unittest.TestCase):
	def setUp(self):
		self.d = tempfile.mkdtemp()
		self.radice = os.path.join(self.d, "config", "okubaiOneNeuralVoices", "voci")

	def tearDown(self):
		shutil.rmtree(self.d)

	def test_estrai_e_sostituisci(self):
		p = pacchetto(os.path.join(self.d, "c.nvda-addon"), "claudia")
		L.prepara_in_cartella(p, self.radice, "claudia")
		L.sostituisci(self.radice, "claudia")
		finale = os.path.join(self.radice, "claudia")
		self.assertTrue(L.voce_valida(finale, "claudia"))
		self.assertEqual(sorted(os.listdir(self.radice)), ["claudia"])
		self.assertNotIn("manifest.ini", os.listdir(finale))
		# aggiornamento: la nuova prende il posto della vecchia, senza avanzi
		p2 = pacchetto(os.path.join(self.d, "c2.nvda-addon"), "claudia", versione="0.6.0")
		L.prepara_in_cartella(p2, self.radice, "claudia")
		L.sostituisci(self.radice, "claudia")
		self.assertEqual(L.leggi_voce_json(finale)["versione"], "0.6.0")
		self.assertEqual(sorted(os.listdir(self.radice)), ["claudia"])
		self.assertEqual(list(L.voci_in_cartella(self.radice)), ["claudia"])

	def test_zip_slip(self):
		cattivi = [
			("okubaiOneNeuralVoices_voci/claudia/../../../fuori.txt", b"x"),
			("../fuori.txt", b"x"),
			("/assoluto.txt", b"x"),
			("okubaiOneNeuralVoices_voci/claudia/sotto/cartella.txt", b"x"),
			("okubaiOneNeuralVoices_voci/claudia/C:fuori.txt", b"x"),
			("okubaiOneNeuralVoices_voci/claudia/" + chr(92) + "fuori.txt", b"x"),
			("okubaiOneNeuralVoices_voci/altra/voce.json", b"{}"),
		]
		for i, membro in enumerate(cattivi):
			p = pacchetto(os.path.join(self.d, "cattivo%d.nvda-addon" % i), "claudia", [membro])
			with self.assertRaises(L.ErroreAggiornamento, msg=membro[0]):
				L.prepara_in_cartella(p, self.radice, "claudia")
			self.assertFalse(os.path.exists(os.path.join(self.d, "fuori.txt")))
			self.assertFalse(os.path.exists(os.path.join(self.radice, "claudia.nuova")))
			self.assertFalse(os.path.exists(os.path.join(self.radice, "claudia")))

	def test_voce_sbagliata(self):
		p = pacchetto(os.path.join(self.d, "c.nvda-addon"), "claudia")
		with self.assertRaises(L.ErroreAggiornamento):
			L.prepara_in_cartella(p, self.radice, "marta")  # il pacchetto non contiene marta
		with self.assertRaises(L.ErroreAggiornamento):
			L.prepara_in_cartella(p, self.radice, "../x")
		with open(os.path.join(self.d, "rotto.nvda-addon"), "wb") as f:
			f.write(b"non zip")
		with self.assertRaises(L.ErroreAggiornamento):
			L.prepara_in_cartella(os.path.join(self.d, "rotto.nvda-addon"), self.radice, "claudia")

	def test_sostituzione_che_fallisce_rimette_la_vecchia(self):
		file_voce(os.path.join(self.radice, "claudia"), "claudia", "0.4.0")
		p = pacchetto(os.path.join(self.d, "c.nvda-addon"), "claudia")
		L.prepara_in_cartella(p, self.radice, "claudia")
		vero = os.rename
		chiamate = []

		def finta(da, a):
			chiamate.append((da, a))
			if da.endswith(".nuova"):
				raise OSError("in uso")
			return vero(da, a)
		L.os.rename = finta
		try:
			with self.assertRaises(L.ErroreAggiornamento):
				L.sostituisci(self.radice, "claudia")
		finally:
			L.os.rename = vero
		self.assertEqual(L.leggi_voce_json(os.path.join(self.radice, "claudia"))["versione"], "0.4.0")
		self.assertEqual(sorted(os.listdir(self.radice)), ["claudia"])

	def test_voce_in_uso(self):
		file_voce(os.path.join(self.radice, "claudia"), "claudia", "0.4.0")
		vero = os.rename
		L.os.rename = lambda da, a: (_ for _ in ()).throw(OSError("in uso"))
		try:
			with self.assertRaises(L.ErroreAggiornamento):
				L._rinomina.__defaults__  # noqa
				L.rimuovi_da_cartella(self.radice, "claudia")
		finally:
			L.os.rename = vero
		self.assertTrue(os.path.isdir(os.path.join(self.radice, "claudia")))
		self.assertTrue(L.rimuovi_da_cartella(self.radice, "claudia"))
		self.assertEqual(os.listdir(self.radice), [])

	def test_pulisci_avanzi(self):
		for n in ("claudia.nuova", "claudia.vecchia123", "marta.rimossa9", "marta", "non.toccare.x"):
			os.makedirs(os.path.join(self.radice, n))
		self.assertEqual(L.pulisci_avanzi(self.radice), 3)
		self.assertEqual(sorted(os.listdir(self.radice)), ["marta", "non.toccare.x"])
		self.assertEqual(L.pulisci_avanzi(None), 0)

	def test_contenuto(self):
		a, b = os.path.join(self.d, "a"), os.path.join(self.d, "b")
		file_voce(a, "claudia", "0.4.0")
		file_voce(b, "claudia", "0.5.0")
		self.assertEqual(L.sha256_contenuto_cartella(a), L.sha256_contenuto_cartella(b))  # voce.json non conta
		file_voce(b, "claudia", "0.5.0", extra=b"!")
		self.assertNotEqual(L.sha256_contenuto_cartella(a), L.sha256_contenuto_cartella(b))
		self.assertEqual(L.sha256_contenuto_cartella(os.path.join(self.d, "manca")), "")


class Migrazione(unittest.TestCase):
	"""Voci installate come pacchetti separati della 0.4.0 (componenti aggiuntivi okubaiOneNeuralVoicesVoce...)."""

	class Addon:
		def __init__(self, path, name, **k):
			self.path, self.name = path, name
			self.isDisabled = k.get("disattivato", False)
			self.isPendingRemove = k.get("rimozione", False)
			self.isPendingInstall = k.get("installazione", False)
			self.rimosso = False

		def requestRemove(self):
			self.rimosso = True
			self.isPendingRemove = True

	def setUp(self):
		self.d = tempfile.mkdtemp()
		self.addons = os.path.join(self.d, "addons")
		self.radice = os.path.join(self.d, "config", "okubaiOneNeuralVoices", "voci")
		self.componenti = []
		for ident, k in (("claudia", {}), ("marta", {"disattivato": True}), ("viola", {"installazione": True})):
			nome = "okubaiOneNeuralVoicesVoce" + ident.capitalize()
			file_voce(os.path.join(self.addons, nome, L.CARTELLA_PACCHETTO, ident), ident, "0.4.0")
			self.componenti.append(self.Addon(os.path.join(self.addons, nome), nome, **k))
		os.makedirs(os.path.join(self.addons, "altroComponente"))
		self.componenti.append(self.Addon(os.path.join(self.addons, "altroComponente"), "altroComponente"))

	def tearDown(self):
		shutil.rmtree(self.d)

	def test_trova_pacchetti(self):
		p = L.voci_in_pacchetti(self.componenti)
		self.assertEqual(sorted(p), ["claudia", "viola"])  # marta è disattivata
		self.assertEqual(p["claudia"]["tipo"], L.COMPONENTE)
		self.assertTrue(p["viola"]["attesa"])
		self.assertEqual(p["claudia"]["versione"], "0.4.0")

	def test_sposta_nell_elenco(self):
		inst = L.unisci_installate(L.voci_in_cartella(self.radice), L.voci_in_pacchetti(self.componenti))
		cl = inst["claudia"]
		L.prepara_da_cartella(cl["cartella"], self.radice, "claudia")
		L.sostituisci(self.radice, "claudia")
		cl["addon"].requestRemove()
		self.assertTrue(self.componenti[0].rimosso)
		self.assertTrue(L.voce_valida(os.path.join(self.radice, "claudia"), "claudia"))
		self.assertEqual(L.sha256_contenuto_cartella(os.path.join(self.radice, "claudia")), L.sha256_contenuto_cartella(cl["cartella"]))
		inst = L.unisci_installate(L.voci_in_cartella(self.radice), L.voci_in_pacchetti(self.componenti))
		self.assertEqual(inst["claudia"]["tipo"], L.CARTELLA)
		self.assertIsNone(inst["claudia"]["pacchetto"])  # il pacchetto è in attesa di rimozione

	def test_cartella_ha_la_precedenza(self):
		file_voce(os.path.join(self.radice, "claudia"), "claudia", "0.5.0")
		inst = L.unisci_installate(L.voci_in_cartella(self.radice), L.voci_in_pacchetti(self.componenti))
		self.assertEqual(inst["claudia"]["tipo"], L.CARTELLA)
		self.assertIs(inst["claudia"]["pacchetto"], self.componenti[0])

	def test_pacchetto_incompleto(self):
		cart = os.path.join(self.addons, "okubaiOneNeuralVoicesVoceClaudia", L.CARTELLA_PACCHETTO, "claudia")
		os.remove(os.path.join(cart, "it_IT-claudia-medium.onnx"))
		with self.assertRaises(L.ErroreAggiornamento):
			L.prepara_da_cartella(cart, self.radice, "claudia")
		self.assertFalse(os.path.exists(os.path.join(self.radice, "claudia.nuova")))


if __name__ == "__main__":
	unittest.main(verbosity=1)
