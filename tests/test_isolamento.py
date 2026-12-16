# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - prova di convivenza con un altro componente di sintesi nello stesso NVDA:
# i due pacchetti Python si importano insieme senza toccarsi, nomi diversi, e la preparazione "sempre in
# italiano" (italiano.py) di due sintetizzatori attivi uno dopo l'altro si innesta e si ripristina bene.
# Se in questa macchina c'è anche il codice di Voci Okubai (/workspace/voci-okubai) lo importa davvero, altrimenti
# usa una copia finta con gli stessi nomi.
import importlib, os, sys, types, unittest
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "finto_nvda"))
NOSTRO = os.path.join(QUI, "..", "src", "synthDrivers")
VECCHIO = "/workspace/voci-okubai/nvda/base/synthDrivers"
sys.path.insert(0, NOSTRO)
if os.path.isdir(VECCHIO):
	sys.path.append(VECCHIO)
import okubaiOneNeuralVoices as N  # noqa: E402
import synthDriverHandler as S  # noqa: E402
from okubaiOneNeuralVoices.italiano import Italiano  # noqa: E402


class Prove(unittest.TestCase):
	def test_pacchetti_distinti(self):
		self.assertEqual(N.SynthDriver.name, "okubaiOneNeuralVoices")
		if os.path.isdir(VECCHIO):
			V = importlib.import_module("vociOkubai")
			self.assertEqual(V.SynthDriver.name, "vociOkubai")
			self.assertNotEqual(N.SynthDriver.name, V.SynthDriver.name)
			self.assertNotEqual(N.SynthDriver.description, V.SynthDriver.description)
			self.assertNotEqual(N.__file__, V.__file__)
			# nessun modulo condiviso: sottomoduli con percorsi diversi
			sys.modules.pop("vociOkubai.motore", None)
			a = importlib.import_module("okubaiOneNeuralVoices.motore.protocollo")
			b = importlib.import_module("vociOkubai.motore.protocollo")
			self.assertIsNot(a, b)
			self.assertNotEqual(N._cartella_config(), os.path.join(os.environ.get("FINTO_CONFIG", "/tmp/fintoConfig"), "vociOkubai"))
			print("   importati insieme: %s e %s" % (N.SynthDriver.name, V.SynthDriver.name))
		else:
			print("   (codice di Voci Okubai non presente: controllato solo il nostro)")

	def test_cartelle_e_file_diversi(self):
		cfg = N._cartella_config()
		self.assertTrue(cfg.endswith("okubaiOneNeuralVoices"))
		self.assertTrue(N._cartella_cache().endswith(os.path.join("okubaiOneNeuralVoices", "cache")))
		self.assertTrue(N.cartella_voci_utente().endswith(os.path.join("okubaiOneNeuralVoices", "voci")))

	def test_italiano_due_sintetizzatori(self):
		import speech.speech as sp
		import speech.languageHandling as lh
		from speech.extensions import filter_speechSequence
		orig_lang, orig_should = sp.getCurrentLanguage, lh.shouldMakeLangChangeCommand
		a, b = types.SimpleNamespace(), types.SimpleNamespace()
		ia, ib = Italiano(a), Italiano(b)
		ia.installa(); ib.installa()
		try:
			S._corrente[0] = None
			self.assertEqual(sp.getCurrentLanguage(), "en_US")  # nessuno dei due attivo: NVDA come prima
			self.assertTrue(lh.shouldMakeLangChangeCommand())
			S._corrente[0] = a
			self.assertEqual(sp.getCurrentLanguage(), "it_IT")
			self.assertFalse(lh.shouldMakeLangChangeCommand())
			S._corrente[0] = b
			self.assertEqual(sp.getCurrentLanguage(), "it_IT")
			from speech.commands import LangChangeCommand
			out = filter_speechSequence.apply(["x", LangChangeCommand("en"), "y"])
			self.assertIsNone(out[1].lang)
		finally:
			S._corrente[0] = None
			ib.chiudi(); ia.chiudi()
		self.assertIs(sp.getCurrentLanguage, orig_lang)
		self.assertIs(lh.shouldMakeLangChangeCommand, orig_should)
		self.assertEqual(filter_speechSequence.h, [])
		print("   Italiano: innesto e ripristino corretti con due sintetizzatori")


if __name__ == "__main__":
	unittest.main(verbosity=2)
