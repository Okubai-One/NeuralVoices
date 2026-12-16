# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - verifica del file .nvda-addon finito (senza NVDA e senza Windows).
# Uso: python3 tools/verifica_pacchetto.py <file .nvda-addon> [cartella di estrazione]
#      python3 tools/verifica_pacchetto.py release/0.4.0 [cartella di estrazione]
#        (dalla 0.4.0: componente base con Francesca + pacchetti voce "Okubai.One-Neural-Voices-Voce-<Nome>",
#         controlla anche i pacchetti voce e SHA256SUMS)
import ast, hashlib, io, json, os, py_compile, re, shutil, sys, tempfile, zipfile
from html.parser import HTMLParser
sys.path.insert(0, os.environ.get("CALPKGS", "/tmp/calpkgs"))
from configobj import ConfigObj
from configobj.validate import Validator, ValidateError

ARG = sys.argv[1]
CARTELLA_PACCHETTO = "okubaiOneNeuralVoices_voci"
# voci attese nei pacchetti voce (dalla 0.4.0); Francesca è sempre nel componente base
VOCI_PACCHETTI = {"carlo": "Carlo", "elena": "Elena", "bianca": "Bianca", "viola": "Viola", "marta": "Marta", "davide": "Davide",
	"leonardo": "Leonardo", "giulio": "Giulio", "claudia": "Claudia", "emanuela": "Emanuela", "samantha": "Samantha"}
if os.path.isdir(ARG):
	DIVISO = True
	_tutti = sorted(n for n in os.listdir(ARG) if n.endswith(".nvda-addon"))
	_base = [n for n in _tutti if not n.startswith("Okubai.One-Neural-Voices-Voce-")]
	if len(_base) != 1:
		raise SystemExit("nella cartella serve un solo componente base, trovati: %s" % _base)
	PACCHETTO = os.path.join(ARG, _base[0])
	PACCHETTI_VOCE = [os.path.join(ARG, n) for n in _tutti if n.startswith("Okubai.One-Neural-Voices-Voce-")]
else:
	DIVISO = False
	PACCHETTO = ARG
	PACCHETTI_VOCE = []
EST = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="okubai_pkg_")
DRV = "synthDrivers/okubaiOneNeuralVoices"
RIF_SHA = "/workspace/voci/francesca-v1/estratti/uscita/SHA256SUMS"
# Carlo 0.2.0 = checkpoint "ore2.25" (vedi /workspace/voci/carlo-v1/voce_carlo/carlo/CHECKPOINT.txt)
CARLO_SHA = {"it_IT-carlo-medium.onnx": "b7a67b27a67e8bb98de2aa244a1ad918ffc6054c38605b125dbfc4a4bb827012"}
errori = []


def ok(c, t):
	print("  %s  %s" % ("OK" if c else "NO", t))
	if not c:
		errori.append(t)


z = zipfile.ZipFile(PACCHETTO)
nomi = z.namelist()
_zp = {}
for _p in PACCHETTI_VOCE:
	_zz = zipfile.ZipFile(_p)
	for _n in _zz.namelist():
		_parti = _n.split("/")
		if len(_parti) == 3 and _parti[0] == CARTELLA_PACCHETTO:
			_zp[_parti[1]] = _zz


def leggi_voce(ident, f):
	"""Un file della voce: nel componente base (voci/<id>) o nel suo pacchetto voce."""
	n = DRV + "/voci/%s/%s" % (ident, f)
	if n in nomi:
		return z.read(n)
	return _zp[ident].read("%s/%s/%s" % (CARTELLA_PACCHETTO, ident, f))
print("componente base:", os.path.basename(PACCHETTO), "| pacchetti voce:", len(PACCHETTI_VOCE))
print("== archivio")
ok(z.testzip() is None, "zip integro (CRC di tutti i file)")
ok(nomi[0] == "manifest.ini", "manifest.ini è il primo file, in radice")
ok(len(nomi) == len(set(nomi)), "nessun nome duplicato (%d file)" % len(nomi))
ok(not any(n.startswith("/") or ".." in n.split("/") or "\\" in n for n in nomi), "percorsi relativi, con barre normali")
dim = os.path.getsize(PACCHETTO)
print("   dimensione: %d byte = %.1f MB (%.1f MiB)" % (dim, dim / 1e6, dim / 1048576))

print("== manifest (con la specifica vera di NVDA 2026)")
raw = z.read("manifest.ini")
raw.decode("utf-8")  # solleva se non è UTF-8
ok(not raw.startswith(b"\xef\xbb\xbf"), "UTF-8 valido, senza BOM")
spec = open("/workspace/nvda-src/r2631/source/addonHandler/__init__.py", encoding="utf-8").read()
spec = spec[spec.index('configspec = ConfigObj(\n\t\tStringIO(\n\t\t\t"""') + len('configspec = ConfigObj(\n\t\tStringIO(\n\t\t\t"""'):]
spec = spec[:spec.index('"""')]


def api_version(v, *a, **k):
	if not re.fullmatch(r"(0\.0\.0|\d{4}\.\d+(\.\d+)?)", str(v)):
		raise ValidateError("apiVersion non valida: %r" % v)
	return v


man = ConfigObj(io.BytesIO(raw), configspec=ConfigObj(io.StringIO(spec)), encoding="utf-8", default_encoding="utf-8")
res = man.validate(Validator({"apiVersion": api_version}), copy=True, preserve_errors=True)
ok(res is True, "il manifest rispetta la specifica di NVDA (%s)" % ("" if res is True else res))
for k, v in (("name", "okubaiOneNeuralVoices"), ("summary", "Okubai.One Neural Voices"), ("author", "Okubai.One"),
		("version", "0.4.0"), ("docFileName", "readme.html"), ("minimumNVDAVersion", "2026.1"), ("lastTestedNVDAVersion", "2026.4")):
	ok(man.get(k) == v, "%s = %s" % (k, man.get(k)))
ok("okubaiOneNeuralVoices" in man["symbolDictionaries"], "dizionario dei simboli okubaiOneNeuralVoices")
ok("locale/it/symbols-okubaiOneNeuralVoices.dic" in nomi, "file del dizionario dei simboli presente (locale/it/symbols-okubaiOneNeuralVoices.dic)")
print("   description:", man["description"][:90], "...")

print("== documentazione")
for lingua in ("it", "en"):
	p = "doc/%s/%s" % (lingua, man["docFileName"])
	ok(p in nomi, p + " presente")
	h = z.read(p).decode("utf-8")
	class P(HTMLParser):
		def __init__(s): super().__init__(); s.pila = []; s.err = []
		def handle_starttag(s, t, a):
			if t not in ("meta", "br", "hr", "img", "link"): s.pila.append(t)
		def handle_endtag(s, t):
			if not s.pila or s.pila.pop() != t: s.err.append(t)
	pp = P(); pp.feed(h)
	ok(not pp.err and not pp.pila and "<h1>" in h and 'lang="%s"' % lingua in h, "doc/%s: HTML ben formato, con titolo e lingua" % lingua)
ok("COPYING.txt" in nomi and "LICENZE.txt" in nomi, "COPYING.txt e LICENZE.txt presenti")

print("== file indispensabili ai percorsi attesi")
P0 = DRV + "/"
RICHIESTI = [
	P0 + "__init__.py", P0 + "voci.py", P0 + "italiano.py",
	P0 + "motore/servizio.py", P0 + "motore/sintesi.py", P0 + "motore/pronuncia.py", P0 + "motore/numeri_it.py", P0 + "motore/omografi.py",
	P0 + "motore/espeak.py", P0 + "motore/audio.py", P0 + "motore/cache.py", P0 + "motore/banca.py", P0 + "motore/protocollo.py",
	P0 + "motore/sistema.py", P0 + "motore/tono.py", P0 + "motore/lessico_it.tsv", P0 + "motore/accenti_it.tsv",
	P0 + "motore/inglese_it.tsv", P0 + "motore/caratteri_it.tsv", P0 + "motore/parole_ui.txt", P0 + "motore/parole_frequenti.txt",
	P0 + "voci/francesca/voce.json", P0 + "voci/francesca/it_IT-francesca-medium.onnx", P0 + "voci/francesca/it_IT-francesca-medium.onnx.json",
	P0 + "voci/francesca/livelli.json", P0 + "voci/francesca/francesca.bin",
	P0 + "motore/lessico_android.tsv",
	# Python incluso per Windows
	P0 + "python/python.exe", P0 + "python/python313.dll", P0 + "python/python3.dll", P0 + "python/python313.zip", P0 + "python/python313._pth",
	P0 + "python/vcruntime140.dll", P0 + "python/vcruntime140_1.dll", P0 + "python/msvcp140.dll", P0 + "python/msvcp140_1.dll",
	P0 + "python/_ctypes.pyd", P0 + "python/libffi-8.dll", P0 + "python/_queue.pyd", P0 + "python/LICENSE.txt",
	P0 + "python/Lib/site-packages/numpy/__init__.py", P0 + "python/Lib/site-packages/numpy/_core/_multiarray_umath.cp313-win_amd64.pyd",
	P0 + "python/Lib/site-packages/numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll",
	P0 + "python/Lib/site-packages/onnxruntime/__init__.py", P0 + "python/Lib/site-packages/onnxruntime/capi/onnxruntime.dll",
	P0 + "python/Lib/site-packages/onnxruntime/capi/onnxruntime_pybind11_state.pyd",
	P0 + "python/Lib/site-packages/onnxruntime/capi/onnxruntime_providers_shared.dll",
]
if not DIVISO:
	for ident in ("carlo", "elena"):
		RICHIESTI += [P0 + "voci/%s/%s" % (ident, f) for f in ("voce.json", "it_IT-%s-medium.onnx" % ident,
			"it_IT-%s-medium.onnx.json" % ident, "livelli.json", ident + ".bin")]
else:
	voci_base = sorted({n.split("/")[3] for n in nomi if n.startswith(P0 + "voci/") and len(n.split("/")) > 4})
	ok(voci_base == ["francesca"], "componente base: solo la voce Francesca (%s)" % voci_base)
for p in RICHIESTI:
	if p not in nomi:
		ok(False, "MANCA " + p)
ok(all(p in nomi for p in RICHIESTI), "tutti i %d file indispensabili sono nel pacchetto" % len(RICHIESTI))
pth = z.read(P0 + "python/python313._pth").decode()
ok("Lib\\site-packages" in pth and "python313.zip" in pth, "python313._pth: " + pth.replace("\r\n", " | "))
ok(not any(n.startswith(P0 + "python/Lib/site-packages/") and re.search(r"/tests?/", n) for n in nomi), "senza cartelle di prova di NumPy/ONNX Runtime")
ok(not any(n.lower().endswith((".wav", ".mp3", ".ckpt", ".pt", ".npy", ".flac")) for n in nomi), "nessun audio o file di addestramento nel pacchetto")
zi = z.getinfo(P0 + "python/python.exe")
ok(z.read(P0 + "python/python.exe")[:2] == b"MZ" and z.read(P0 + "python/python313.dll")[:2] == b"MZ", "python.exe e python313.dll sono eseguibili Windows (MZ)")

print("== modello Francesca")
atteso = dict(r.split()[::-1] for r in open(RIF_SHA) if r.strip())
for f in ("it_IT-francesca-medium.onnx", "it_IT-francesca-medium.onnx.json"):
	h = hashlib.sha256(z.read(P0 + "voci/francesca/" + f)).hexdigest()
	ok(h == atteso[f], "%s identico al modello finale (SHA-256 %s...)" % (f, h[:12]))
cfg = json.loads(z.read(P0 + "voci/francesca/it_IT-francesca-medium.onnx.json"))
ok(cfg["audio"]["sample_rate"] == 22050 and cfg["phoneme_type"] == "espeak" and cfg["espeak"]["voice"] == "it" and cfg["num_speakers"] == 1, "config: 22050 Hz, fonemi eSpeak 'it', 1 voce")
liv = json.loads(z.read(P0 + "voci/francesca/livelli.json"))
ok(3 < liv["voci"]["francesca"]["guadagno_db"] < 15, "livelli.json: guadagno %.2f dB (%.2f LUFS)" % (liv["voci"]["francesca"]["guadagno_db"], liv["voci"]["francesca"]["lufs"]))

print("== modello Carlo")
for f, h0 in CARLO_SHA.items():
	h = hashlib.sha256(leggi_voce("carlo", f)).hexdigest()
	ok(h == h0, "%s identico al checkpoint scelto (SHA-256 %s...)" % (f, h[:12]))
cfg = json.loads(leggi_voce("carlo", "it_IT-carlo-medium.onnx.json"))
ok(cfg["audio"]["sample_rate"] == 22050 and cfg["phoneme_type"] == "espeak" and cfg["espeak"]["voice"] == "it" and cfg["num_speakers"] == 1, "config Carlo: 22050 Hz, fonemi eSpeak 'it', 1 voce")
liv = json.loads(leggi_voce("carlo", "livelli.json"))
ok(3 < liv["voci"]["carlo"]["guadagno_db"] < 15, "livelli.json Carlo: guadagno %.2f dB (%.2f LUFS)" % (liv["voci"]["carlo"]["guadagno_db"], liv["voci"]["carlo"]["lufs"]))
vj = json.loads(leggi_voce("carlo", "voce.json"))
ok(vj["id"] == "carlo" and vj["nome"] == "Carlo" and vj["genere"] == "maschile", "voce.json Carlo: id, nome e genere")

print("== modello Elena")
# Elena 0.3.0 = N3, checkpoint "ore0.75" (epoca 273), scelto il 15/12/2026
ELENA_SHA = "c77aad8ba39ca5401ff6adcf228f8dc9dbde98c8590d84564fe86140394a1ecf"
h = hashlib.sha256(leggi_voce("elena", "it_IT-elena-medium.onnx")).hexdigest()
ok(h == ELENA_SHA, "it_IT-elena-medium.onnx identico al checkpoint ore0.75 (SHA-256 %s...)" % h[:12])
cfg = json.loads(leggi_voce("elena", "it_IT-elena-medium.onnx.json"))
ok(cfg["audio"]["sample_rate"] == 22050 and cfg["phoneme_type"] == "espeak" and cfg["espeak"]["voice"] == "it" and cfg["num_speakers"] == 1, "config Elena: 22050 Hz, fonemi eSpeak 'it', 1 voce")
liv = json.loads(leggi_voce("elena", "livelli.json"))
ok(3 < liv["voci"]["elena"]["guadagno_db"] < 15, "livelli.json Elena: guadagno %.2f dB (%.2f LUFS)" % (liv["voci"]["elena"]["guadagno_db"], liv["voci"]["elena"]["lufs"]))
vj = json.loads(leggi_voce("elena", "voce.json"))
ok(vj["id"] == "elena" and vj["nome"] == "Elena" and vj["genere"] == "femminile", "voce.json Elena: id, nome e genere")
ok(hashlib.sha256(leggi_voce("carlo", "carlo.bin")).hexdigest() == "256613654842b87bf73b743fc5508bdc10752b8cb5cb65591f469fced9d39293", "carlo.bin con la nuova lettera u")
tono = z.read(P0 + "motore/tono.py").decode("utf-8")
ok("SOGLIA_SONORO = 0.35" in tono, "correzione maiuscole: soglia 0,35 in tono.py")

print("== estrazione e compilazione Python")
shutil.rmtree(EST, ignore_errors=True)
z.extractall(EST)
mie = []
for radice, _, file in os.walk(EST):
	if os.sep + "python" + os.sep in radice + os.sep and "site-packages" in radice:
		continue
	for f in file:
		if f.endswith(".py") and "site-packages" not in radice:
			mie.append(os.path.join(radice, f))
bad = []
for p in mie:
	try:
		py_compile.compile(p, cfile=os.path.join(tempfile.gettempdir(), 'okubai_pyc_test.pyc'), doraise=True)
	except py_compile.PyCompileError as e:
		bad.append(str(e))
ok(len(mie) >= 16 and not bad, "py_compile su %d file Python del componente (%s)" % (len(mie), "nessun errore" if not bad else bad[:2]))

print("== importazioni")
STD = set(sys.stdlib_module_names)
NVDA = {"config", "globalVars", "nvwave", "logHandler", "speech", "synthDriverHandler", "addonHandler", "languageHandler"}
zip_std = zipfile.ZipFile(os.path.join(EST, DRV, "python", "python313.zip"))
std_incluso = {n.split("/")[0].replace(".pyc", "") for n in zip_std.namelist()}
pyd = {os.path.basename(n).split(".")[0] for n in nomi if n.startswith(P0 + "python/") and n.endswith(".pyd") and "site-packages" not in n}
moduli_motore = {os.path.basename(p)[:-3] for p in mie if "/motore/" in p.replace(os.sep, "/")}
senza = {}
for p in mie:
	rel = os.path.relpath(p, EST).replace(os.sep, "/")
	tree = ast.parse(open(p, encoding="utf-8").read())
	motore = "/motore/" in "/" + rel
	for n in ast.walk(tree):
		mods = []
		if isinstance(n, ast.Import):
			mods = [a.name.split(".")[0] for a in n.names]
		elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
			mods = [n.module.split(".")[0]]
		for mname in mods:
			if mname in ("numpy", "onnxruntime"):
				continue
			if motore:  # gira nel Python incluso: stdlib dell'archivio python313.zip o moduli .pyd, oppure fratelli
				if mname in moduli_motore or mname in std_incluso or mname in pyd or mname in sys.builtin_module_names or mname in ("sys", "time", "_thread", "builtins"):
					continue
				if mname in STD:  # in stdlib ma non nell'archivio incluso
					senza.setdefault(rel, set()).add(mname)
				else:
					senza.setdefault(rel, set()).add(mname)
			else:  # gira dentro NVDA
				if mname in STD or mname in NVDA or mname == "okubaiOneNeuralVoices":
					continue
				senza.setdefault(rel, set()).add(mname)
ok(not senza, "ogni modulo importato è della libreria standard inclusa, locale, di NVDA o incluso nel pacchetto %s" % (senza or ""))
ok(os.path.isfile(os.path.join(EST, DRV, "python", "Lib", "site-packages", "numpy", "__init__.py")), "numpy e onnxruntime inclusi (gli unici moduli esterni)")

print("== nessun riferimento a Voci Okubai")
vietati = re.compile(r"voci ?okubai|vociokubai|VOKC|voce ?uno|voce1\b|vociOkubaiVoce|vociOkubaiAggiornamenti", re.I)
trovati = []
for radice, _, file in os.walk(EST):
	rel_r = os.path.relpath(radice, EST).replace(os.sep, "/")
	if "/python" in "/" + rel_r:
		if not rel_r.endswith("python"):
			continue
		continue  # il Python incluso, NumPy e ONNX Runtime sono di terzi
	for f in file:
		p = os.path.join(radice, f)
		if f.endswith((".onnx", ".bin", ".pyc")):
			continue
		try:
			t = open(p, encoding="utf-8").read()
		except UnicodeDecodeError:
			continue
		for i, riga in enumerate(t.splitlines(), 1):
			if vietati.search(riga):
				trovati.append("%s:%d: %s" % (os.path.relpath(p, EST), i, riga.strip()[:100]))
ok(not trovati, "nessun 'Voci Okubai', 'vociOkubai', 'voce1', 'Voce uno' nei file del componente %s" % (trovati[:5] or ""))

print("== isolamento da Voci Okubai (nomi diversi)")
VO = {"addon": "vociOkubai", "synth": "vociOkubai", "cartella_config": "vociOkubai", "log": "vociOkubai.log", "magia": b"VOKC2\n", "dizionario": "symbols-vociOkubai.dic",
	"prefisso_voci": "vociOkubaiVoce", "globalPlugin": "vociOkubaiAggiornamenti", "env": "VOCIOKUBAI_THREAD"}
init = z.read(P0 + "__init__.py").decode("utf-8")
cache = z.read(P0 + "motore/cache.py").decode("utf-8")
ok(man["name"] != VO["addon"], "nome del componente: %s (Voci Okubai: %s)" % (man["name"], VO["addon"]))
ok('name = "okubaiOneNeuralVoices"' in init, "nome del sintetizzatore NVDA: okubaiOneNeuralVoices")
ok('NOME_CARTELLA_CONFIG = "okubaiOneNeuralVoices"' in init, "cartella di configurazione: okubaiOneNeuralVoices (non vociOkubai)")
ok('"okubaiOneNeuralVoices.log"' in init, "registro: okubaiOneNeuralVoices.log")
ok('MAGIA = b"OONV2\\n"' in cache, "firma dei file di memoria: OONV2 (non VOKC2)")
ok(not any("globalPlugins" in n for n in nomi), "nessun plugin globale (niente conflitti di menu o di aggiornamento)")
ok(not any(n.startswith("synthDrivers/vociOkubai") for n in nomi), "nessuna cartella synthDrivers/vociOkubai")
ok("OKUBAIONENEURALVOICES_THREAD" in z.read(P0 + "motore/sistema.py").decode(), "variabile d'ambiente propria")

print("== lunghezza massima dei percorsi su Windows")
prefisso = r"C:\Users\NomeUtenteMoltoLungo123\AppData\Roaming\nvda\addons\okubaiOneNeuralVoices.pendingInstall"
lung = max(len(prefisso) + 1 + len(n) for n in nomi)
ok(lung < 255, "percorso più lungo con una cartella utente da 22 caratteri: %d caratteri (limite 260)" % lung)

if DIVISO:
	print("== pacchetti voce (componenti separati, senza codice)")
	CODICE = (".py", ".pyc", ".pyd", ".dll", ".exe", ".so", ".js", ".bat", ".cmd", ".ps1")
	visti = {}
	for pv in PACCHETTI_VOCE:
		n0 = os.path.basename(pv)
		zv = zipfile.ZipFile(pv)
		nv = zv.namelist()
		e0 = len(errori)
		ok(zv.testzip() is None and nv[0] == "manifest.ini" and len(nv) == len(set(nv)), n0 + ": zip integro, manifest.ini primo")
		mv = ConfigObj(io.BytesIO(zv.read("manifest.ini")), configspec=ConfigObj(io.StringIO(spec)), encoding="utf-8", default_encoding="utf-8")
		rv = mv.validate(Validator({"apiVersion": api_version}), copy=True, preserve_errors=True)
		ok(rv is True, n0 + ": manifest secondo la specifica di NVDA")
		cartelle = {x.split("/")[1] for x in nv if x.startswith(CARTELLA_PACCHETTO + "/") and len(x.split("/")) == 3}
		ok(len(cartelle) == 1, n0 + ": una sola voce (%s)" % sorted(cartelle))
		ident = next(iter(cartelle)) if cartelle else "?"
		nome = VOCI_PACCHETTI.get(ident)
		ok(nome is not None, n0 + ": voce attesa (%s)" % ident)
		ok(mv.get("name") == "okubaiOneNeuralVoicesVoce%s" % nome and mv.get("summary") == "Okubai.One Neural Voices \u2013 Voce %s" % nome, n0 + ": name e summary (%s)" % mv.get("name"))
		for k in ("version", "author", "minimumNVDAVersion", "lastTestedNVDAVersion"):
			ok(mv.get(k) == man.get(k), n0 + ": %s uguale al componente base (%s)" % (k, mv.get(k)))
		ok("Okubai.One Neural Voices %s" % man["version"] in mv.get("description", ""), n0 + ": la descrizione dice che serve il componente base")
		ok(n0 == "Okubai.One-Neural-Voices-Voce-%s-%s.nvda-addon" % (nome, man["version"]), n0 + ": nome del file")
		ok(all(x == "manifest.ini" or (x.startswith("%s/%s/" % (CARTELLA_PACCHETTO, ident)) and len(x.split("/")) == 3) for x in nv), n0 + ": solo manifest.ini e %s/%s/" % (CARTELLA_PACCHETTO, ident))
		ok(not any(x.lower().endswith(CODICE) for x in nv) and not any(x.split("/")[0] in ("synthDrivers", "globalPlugins", "appModules", "brailleDisplayDrivers", "installTasks.py") for x in nv), n0 + ": nessun codice (il pacchetto da solo non fa nulla)")
		ok(not any(x.lower().endswith((".wav", ".mp3", ".ckpt", ".pt", ".npy", ".flac", ".tar")) for x in nv), n0 + ": nessun audio o file di addestramento")
		vj = json.loads(zv.read("%s/%s/voce.json" % (CARTELLA_PACCHETTO, ident)))
		f_ok = isinstance(vj.get("fattore_velocita", 1.0), (int, float)) and 0.5 <= vj.get("fattore_velocita", 1.0) <= 2.0
		ok(vj.get("id") == ident and vj.get("nome") == nome and int(vj.get("formato", 1)) == 1 and vj.get("versione") and f_ok, n0 + ": voce.json (id, nome, formato 1, fattore_velocita %s)" % vj.get("fattore_velocita"))
		mod = vj.get("modello")
		base_v = "%s/%s/%s" % (CARTELLA_PACCHETTO, ident, mod)
		ok(base_v + ".onnx" in nv and base_v + ".onnx.json" in nv and "%s/%s/livelli.json" % (CARTELLA_PACCHETTO, ident) in nv and "%s/%s/%s" % (CARTELLA_PACCHETTO, ident, vj.get("banca")) in nv, n0 + ": modello, configurazione, livelli e banca presenti")
		ok(zv.getinfo(base_v + ".onnx").compress_type == zipfile.ZIP_STORED, n0 + ": modello non compresso (si legge subito)")
		cv = json.loads(zv.read(base_v + ".onnx.json"))
		ok(cv["audio"]["sample_rate"] == 22050 and cv["phoneme_type"] == "espeak" and cv["num_speakers"] == 1, n0 + ": config 22050 Hz, eSpeak, 1 voce")
		lv = json.loads(zv.read("%s/%s/livelli.json" % (CARTELLA_PACCHETTO, ident)))
		ok(ident in lv.get("voci", {}), n0 + ": livelli.json con la chiave della voce")
		prefv = r"C:\Users\NomeUtenteMoltoLungo123\AppData\Roaming\nvda\addons\okubaiOneNeuralVoicesVoce%s.pendingInstall" % nome
		ok(max(len(prefv) + 1 + len(x) for x in nv) < 255, n0 + ": percorsi brevi")
		ok(ident not in visti, n0 + ": voce non ripetuta in altri pacchetti")
		visti[ident] = n0
		print("   %s: %.1f MB, %s" % (n0, os.path.getsize(pv) / 1e6, "ok" if len(errori) == e0 else "PROBLEMI"))
	ok(set(visti) == set(VOCI_PACCHETTI), "tutte le %d voci attese hanno il loro pacchetto (mancano: %s)" % (len(VOCI_PACCHETTI), sorted(set(VOCI_PACCHETTI) - set(visti))))
	print("== SHA256SUMS")
	ps = os.path.join(ARG, "SHA256SUMS")
	ok(os.path.isfile(ps), "SHA256SUMS presente")
	righe = dict(r.split()[::-1] for r in open(ps, encoding="utf-8") if r.strip()) if os.path.isfile(ps) else {}
	tutti = [PACCHETTO] + PACCHETTI_VOCE
	ok(set(righe) == {os.path.basename(p) for p in tutti}, "SHA256SUMS elenca esattamente i %d file .nvda-addon" % len(tutti))
	diversi = []
	for p_ in tutti:
		h = hashlib.sha256()
		with open(p_, "rb") as f_:
			for b in iter(lambda: f_.read(1 << 20), b""):
				h.update(b)
		if righe.get(os.path.basename(p_)) != h.hexdigest():
			diversi.append(os.path.basename(p_))
	ok(not diversi, "impronte SHA-256 uguali ai file (%s)" % (diversi or "tutte"))

print("estratto in", EST)
print("RISULTATO: %d problemi" % len(errori))
sys.exit(1 if errori else 0)
