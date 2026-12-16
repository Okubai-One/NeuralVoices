# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - costruisce il pacchetto .nvda-addon
# 1) copia src/ in una cartella di lavoro (build-stage/addon), senza __pycache__;
# 2) aggiunge il Python incluso per Windows (python.org "embeddable" 3.13.17), NumPy 2.5.5, ONNX Runtime 1.32.0
#    e le librerie Visual C++ (runtime/: scaricati da python.org e PyPI, impronte in runtime/SHA256SUMS.txt);
# 3) crea release/Okubai.One-Neural-Voices-<versione>.nvda-addon (uno zip con manifest.ini in radice).
# Uso: python3 tools/costruisci.py
import hashlib, os, re, shutil, sys, zipfile

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.normpath(os.path.join(QUI, ".."))
SRC = os.path.join(RADICE, "src")
RUNTIME = os.path.join(RADICE, "runtime")
STAGE = os.path.join(RADICE, "build-stage", "addon")
RELEASE = os.path.join(RADICE, "release")
DRV = os.path.join("synthDrivers", "okubaiOneNeuralVoices")
PY_EMBED = os.path.join(RUNTIME, "python-3.13.17-embed-amd64.zip")
WHEELS = os.path.join(RUNTIME, "wheels")
ESCLUDI_DIR = {"__pycache__", "tests", "include"}  # dentro NumPy e ONNX Runtime: prove e intestazioni C
ESCLUDI_EST = {".pyc", ".pyo", ".tmp"}
VIETATI_EST = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".opus", ".ckpt", ".pt", ".npy", ".tar"}
# strumenti di ONNX Runtime che il motore non usa (conversione, quantizzazione, esempi): tolti per tenere corti i percorsi
SALTA_ORT = ("onnxruntime/tools/", "onnxruntime/quantization/", "onnxruntime/transformers/", "onnxruntime/datasets/")
DLL_MSVC = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll")


def sha256(p):
	h = hashlib.sha256()
	with open(p, "rb") as f:
		for b in iter(lambda: f.read(1 << 20), b""):
			h.update(b)
	return h.hexdigest()


def estrai_wheel(whl, dest, saltare=()):
	with zipfile.ZipFile(whl) as z:
		for i in z.infolist():
			parti = i.filename.split("/")
			if i.is_dir() or any(p in ESCLUDI_DIR for p in parti[:-1]) or parti[0].endswith(".data"):
				continue
			if os.path.splitext(i.filename)[1].lower() in ESCLUDI_EST:
				continue
			if any(i.filename.startswith(s) for s in saltare):
				continue
			z.extract(i, dest)


def main(voci_incluse=None, cartella_uscita=None, manifest_base=None):
	"""voci_incluse: id delle voci da lasciare in synthDrivers/.../voci (None = tutte);
	manifest_base: testo del manifest.ini da usare al posto di quello di src (componente base)."""
	manifest = manifest_base or open(os.path.join(SRC, "manifest.ini"), encoding="utf-8").read()
	versione = re.search(r"^version\s*=\s*(\S+)", manifest, re.M).group(1)
	if os.path.isdir(os.path.dirname(STAGE)):
		shutil.rmtree(os.path.dirname(STAGE))
	voci_src = os.path.join(SRC, DRV, "voci")

	def ignora(cartella, nomi):
		fuori = set(shutil.ignore_patterns("__pycache__", "*.pyc")(cartella, nomi))
		if voci_incluse is not None and os.path.normpath(cartella) == os.path.normpath(voci_src):
			fuori |= {n for n in nomi if n not in voci_incluse}
		return fuori
	shutil.copytree(SRC, STAGE, ignore=ignora)
	if manifest_base:
		with open(os.path.join(STAGE, "manifest.ini"), "w", encoding="utf-8") as f:
			f.write(manifest_base)
	py = os.path.join(STAGE, DRV, "python")
	os.makedirs(py, exist_ok=True)
	with zipfile.ZipFile(PY_EMBED) as z:
		z.extractall(py)
	# percorsi del Python incluso (come nell'altro componente: CRLF, niente "import site")
	with open(os.path.join(py, "python313._pth"), "w", newline="") as f:
		f.write("python313.zip\r\n.\r\nLib\\site-packages\r\n")
	sp = os.path.join(py, "Lib", "site-packages")
	os.makedirs(sp, exist_ok=True)
	for nome in sorted(os.listdir(WHEELS)):
		if nome.startswith(("numpy-", "onnxruntime-")):
			estrai_wheel(os.path.join(WHEELS, nome), sp, SALTA_ORT if nome.startswith("onnxruntime-") else ())
	msvc = [n for n in os.listdir(WHEELS) if n.startswith("msvc_runtime")][0]
	with zipfile.ZipFile(os.path.join(WHEELS, msvc)) as z:
		for d in DLL_MSVC:
			dati = z.read("msvc_runtime-14.51.36231.data/data/" + d)
			with open(os.path.join(py, d), "wb") as f:
				f.write(dati)
	shutil.copy2(os.path.join(RUNTIME, "LICENSE-msvc-runtime.txt"), os.path.join(py, "LICENSE-msvc-runtime.txt"))
	# controlli sul contenuto
	for radice, _, file in os.walk(STAGE):
		for n in file:
			if os.path.splitext(n)[1].lower() in VIETATI_EST:
				raise SystemExit("file non ammesso: " + os.path.join(radice, n))
	uscita_dir = cartella_uscita or RELEASE
	os.makedirs(uscita_dir, exist_ok=True)
	uscita = os.path.join(uscita_dir, "Okubai.One-Neural-Voices-%s.nvda-addon" % versione)
	if os.path.exists(uscita):
		os.remove(uscita)
	n = 0
	with zipfile.ZipFile(uscita, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
		z.write(os.path.join(STAGE, "manifest.ini"), "manifest.ini")
		for radice, cartelle, file in os.walk(STAGE):
			cartelle[:] = sorted(cartelle)
			for nome in sorted(file):
				p = os.path.join(radice, nome)
				arc = os.path.relpath(p, STAGE).replace(os.sep, "/")
				if arc == "manifest.ini":
					continue
				z.write(p, arc, compress_type=zipfile.ZIP_STORED if nome.endswith(".onnx") else zipfile.ZIP_DEFLATED)
				n += 1
	print(uscita, n + 1, "file", os.path.getsize(uscita), "byte")
	print("sha256", sha256(uscita))
	return uscita


if __name__ == "__main__":
	main()
