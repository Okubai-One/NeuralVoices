# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - crea voci.json (formato 1, vedi /workspace/neuralvoices-catalogo/CONTRATTO.md)
# e SHA256SUMS per la release, da release/<versione>/ (pacchetti) e dalle anteprime già create.
# Uso: python3 tools/crea_catalogo.py <versione> [tag]
import datetime, hashlib, json, os, re, sys, zipfile
QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.normpath(os.path.join(QUI, ".."))
sys.path.insert(0, os.path.join(RADICE, "src", "globalPlugins", "okubaiOneNeuralVoicesElenco"))
import logica as L  # noqa: E402

REPO = "Okubai-One/NeuralVoices"
ORDINE = ["francesca", "bianca", "carlo", "claudia", "davide", "elena", "emanuela", "giulio", "leonardo", "marta", "samantha", "viola"]
DESCR = ("Voce italiana %s. Funziona offline sul tuo computer e usa lo stesso dizionario di pronuncia delle altre voci. "
	"Dopo l'installazione è subito disponibile, senza riavviare NVDA.")
DESCR_FRANCESCA = ("Voce italiana femminile, la voce predefinita. È inclusa in Okubai.One Neural Voices "
	"e non va installata a parte.")


def sha(p):
	return L.sha256_file(p)


def contenuto_zip(z, ident):
	"""sha256_contenuto calcolato direttamente dallo zip (stesso algoritmo di logica.sha256_contenuto_cartella)."""
	pref = L.CARTELLA_PACCHETTO + "/" + ident + "/"
	nomi = sorted((i.filename[len(pref):] for i in z.infolist() if i.filename.startswith(pref) and not i.filename.endswith("/")),
		key=lambda n: n.encode("utf-8"))
	h = hashlib.sha256()
	for n in nomi:
		if n == L.FILE_VOCE:
			continue
		h.update(n.encode("utf-8")); h.update(bytes(1))
		with z.open(pref + n) as f:
			for b in iter(lambda: f.read(1 << 20), b""):
				h.update(b)
		h.update(bytes(1))
	return h.hexdigest()


def main(versione, tag=None):
	tag = tag or ("v" + versione)
	cart = os.path.join(RADICE, "release", versione)
	base_url = "https://github.com/%s/releases/download/%s/" % (REPO, tag)
	base = "Okubai.One-Neural-Voices-%s.nvda-addon" % versione
	pb = os.path.join(cart, base)
	voci = []
	francesca = json.load(open(os.path.join(RADICE, "src", "synthDrivers", "okubaiOneNeuralVoices", "voci", "francesca", "voce.json"), encoding="utf-8-sig"))
	for ident in ORDINE:
		ant = "Okubai.One-Neural-Voices-anteprima-%s.wav" % ident
		pa = os.path.join(cart, ant)
		anteprima = {"file": ant, "dimensione": os.path.getsize(pa), "sha256": sha(pa)}
		if ident == "francesca":
			voci.append({"id": "francesca", "nome": "Francesca", "genere": "femminile", "descrizione": DESCR_FRANCESCA,
				"versione": str(francesca.get("versione") or versione), "inclusa": True, "anteprima": anteprima})
			continue
		nomi = [n for n in os.listdir(cart) if re.match(r"^Okubai[.]One-Neural-Voices-Voce-[A-Za-z]+-%s[.]nvda-addon$" % re.escape(versione), n)]
		trovato = None
		for n in nomi:
			with zipfile.ZipFile(os.path.join(cart, n)) as z:
				pref = L.CARTELLA_PACCHETTO + "/" + ident + "/" + L.FILE_VOCE
				if pref in z.namelist():
					trovato = n
					info = json.loads(z.read(pref).decode("utf-8-sig"))
					hc = contenuto_zip(z, ident)
		if not trovato:
			raise SystemExit("pacchetto mancante per " + ident)
		pf = os.path.join(cart, trovato)
		voci.append({"id": ident, "nome": info["nome"], "genere": info.get("genere") or "", "descrizione": DESCR % (info.get("genere") or ""),
			"versione": str(info.get("versione")), "inclusa": False, "file": trovato, "dimensione": os.path.getsize(pf),
			"sha256": sha(pf), "sha256_contenuto": hc, "versione_minima_nvda_addon": "0.5.0", "versione_minima_android": "0.5.0",
			"anteprima": anteprima})
	cat = {
		"formato": 1, "versione": versione, "tag": tag, "base_url": base_url,
		"pubblicato": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
		"componente": {"id": "okubaiOneNeuralVoices", "nome": "Okubai.One Neural Voices", "versione": versione, "file": base,
			"dimensione": os.path.getsize(pb), "sha256": sha(pb), "nvda_minima": "2026.1",
			"novita": "Elenco delle voci integrato in NVDA: dal menu Strumenti, Okubai One Neural Voices, si ascolta una prova e si installano, aggiornano o rimuovono le voci senza riavviare; controllo automatico degli aggiornamenti."},
		"voci": voci,
	}
	with open(os.path.join(cart, "voci.json"), "w", encoding="utf-8", newline="\n") as f:
		json.dump(cat, f, ensure_ascii=False, indent=1)
		f.write("\n")
	# controllo: il catalogo si rilegge con la stessa logica del componente
	c = L.analizza_catalogo(open(os.path.join(cart, "voci.json"), "rb").read())
	assert c["componente"] and len(c["voci"]) == len(ORDINE), "catalogo non valido"
	righe = []
	for n in sorted(os.listdir(cart)):
		if n.endswith((".nvda-addon", ".wav")):
			righe.append("%s  %s" % (sha(os.path.join(cart, n)), n))
	with open(os.path.join(cart, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(righe) + "\n")
	print("voci.json:", len(voci), "voci; SHA256SUMS:", len(righe), "file")


if __name__ == "__main__":
	main(*sys.argv[1:])
