# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - dalla 0.4.0: componente BASE (motore + Francesca) e un PACCHETTO VOCE
# per ciascuna altra voce, in release/<versione>/, con SHA256SUMS.
# Un pacchetto voce e' un componente aggiuntivo di NVDA senza codice: manifest.ini e la cartella
# okubaiOneNeuralVoices_voci/<id>/ (voce.json, modello, banca, livelli). Il driver del componente base
# lo trova con addonHandler (vedi voci.radici_pacchetti); senza il base il pacchetto non fa nulla.
# Uso: python3 tools/costruisci_pacchetti.py [id ...]   (senza id: base + tutte le voci tranne Francesca)
import json, os, re, shutil, sys, zipfile
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import costruisci as C  # noqa: E402

BASE_VOCI = ("francesca",)
CARTELLA_PACCHETTO = "okubaiOneNeuralVoices_voci"  # come voci.CARTELLA_PACCHETTO


def leggi_manifest():
	return open(os.path.join(C.SRC, "manifest.ini"), encoding="utf-8").read()


def versione_di(manifest):
	return re.search(r"^version\s*=\s*(\S+)", manifest, re.M).group(1)


def valore(manifest, chiave):
	return re.search(r"^%s\s*=\s*(\S+)" % chiave, manifest, re.M).group(1)


def manifest_base(manifest, nomi_pacchetti):
	"""Dalla 0.5.0 la descrizione di src/manifest.ini parla già dell'elenco delle voci: si usa così."""
	return manifest


def manifest_base_040(manifest, nomi_pacchetti):
	descr = ('"""Voci neurali italiane naturali per NVDA, che funzionano offline sul tuo computer. Questo componente '
		'contiene il motore e la voce Francesca (femminile, predefinita). Le altre voci (%s) si installano come '
		'pacchetti voce separati, "Okubai.One Neural Voices - Voce ...": compaiono dopo il riavvio di NVDA. '
		'È un componente indipendente: si può installare insieme ad altri sintetizzatori senza conflitti."""') % ", ".join(nomi_pacchetti)
	return re.sub(r'^description = """.*?"""', lambda m: "description = " + descr, manifest, count=1, flags=re.M | re.S)


def manifest_pacchetto(info, versione, manifest):
	nome = info["nome"]
	genere = info.get("genere") or ""
	return "\n".join([
		"name = okubaiOneNeuralVoicesVoce%s" % nome,
		'summary = "Okubai.One Neural Voices – Voce %s"' % nome,
		'description = """Voce italiana %s%s per il sintetizzatore Okubai.One Neural Voices. Richiede il componente '
		'Okubai.One Neural Voices %s o successivo. Consigliato: installa la voce dal menu Strumenti di NVDA, Okubai One Neural Voices, '
		'senza riavviare. Installato a mano come componente, la voce compare dopo il riavvio di NVDA. '
		'Senza il componente base questo pacchetto non fa nulla."""' % (nome, (" (%s)" % genere) if genere else "", versione),
		'author = "Okubai.One"',
		"version = %s" % versione,
		"minimumNVDAVersion = %s" % valore(manifest, "minimumNVDAVersion"),
		"lastTestedNVDAVersion = %s" % valore(manifest, "lastTestedNVDAVersion"),
		"",
	])


def costruisci_pacchetto(ident, versione, manifest, uscita_dir):
	cart = os.path.join(C.SRC, C.DRV, "voci", ident)
	info = json.load(open(os.path.join(cart, "voce.json"), encoding="utf-8-sig"))
	uscita = os.path.join(uscita_dir, "Okubai.One-Neural-Voices-Voce-%s-%s.nvda-addon" % (info["nome"], versione))
	if os.path.exists(uscita):
		os.remove(uscita)
	with zipfile.ZipFile(uscita, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
		z.writestr("manifest.ini", manifest_pacchetto(info, versione, manifest).encode("utf-8"))
		for nome in sorted(os.listdir(cart)):
			p = os.path.join(cart, nome)
			if not os.path.isfile(p) or nome.endswith((".pyc", ".tmp")) or os.path.splitext(nome)[1].lower() in C.VIETATI_EST:
				continue
			z.write(p, "%s/%s/%s" % (CARTELLA_PACCHETTO, ident, nome),
				compress_type=zipfile.ZIP_STORED if nome.endswith(".onnx") else zipfile.ZIP_DEFLATED)
	print(uscita, os.path.getsize(uscita), "byte")
	return uscita


def main(scelte):
	manifest = leggi_manifest()
	versione = versione_di(manifest)
	uscita_dir = os.path.join(C.RELEASE, versione)
	os.makedirs(uscita_dir, exist_ok=True)
	voci_dir = os.path.join(C.SRC, C.DRV, "voci")
	tutte = sorted(n for n in os.listdir(voci_dir) if os.path.isfile(os.path.join(voci_dir, n, "voce.json")))
	pacchetti = [v for v in tutte if v not in BASE_VOCI and (not scelte or v in scelte)]
	nomi = [json.load(open(os.path.join(voci_dir, v, "voce.json"), encoding="utf-8-sig"))["nome"] for v in tutte if v not in BASE_VOCI]
	fatti = []
	if not scelte or "base" in scelte:
		fatti.append(C.main(voci_incluse=BASE_VOCI, cartella_uscita=uscita_dir, manifest_base=manifest_base(manifest, nomi)))
		shutil.rmtree(os.path.dirname(C.STAGE), ignore_errors=True)  # 0,8 GB di copia di lavoro: si rifà ogni volta
	for v in pacchetti:
		fatti.append(costruisci_pacchetto(v, versione, manifest, uscita_dir))
	# SHA256SUMS di tutto quello che c'e' in release/<versione>
	righe = []
	for n in sorted(os.listdir(uscita_dir)):
		if n.endswith(".nvda-addon"):
			righe.append("%s  %s" % (C.sha256(os.path.join(uscita_dir, n)), n))
	with open(os.path.join(uscita_dir, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(righe) + "\n")
	print("SHA256SUMS:", len(righe), "file")


if __name__ == "__main__":
	main(sys.argv[1:])
