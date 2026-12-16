# NVDA finto: addonHandler minimo per le prove.
# FINTO_ADDONS=<cartella>: ogni sottocartella con manifest.ini è un componente installato;
# FINTO_ADDONS_DISATTIVATI=nome1,nome2: componenti disattivati. Senza FINTO_ADDONS: nessun componente.
import os


class Addon:
	def __init__(self, path, disattivato=False):
		self.path = path
		self.name = os.path.basename(path)
		self.isDisabled = disattivato
		self.isPendingRemove = False
		self.isPendingInstall = path.endswith(".pendingInstall")


def getAvailableAddons(refresh=False, filterFunc=None):
	cartella = os.environ.get("FINTO_ADDONS")
	if not cartella or not os.path.isdir(cartella):
		return iter(())
	spenti = set(x for x in os.environ.get("FINTO_ADDONS_DISATTIVATI", "").split(",") if x)
	out = []
	for n in sorted(os.listdir(cartella)):
		p = os.path.join(cartella, n)
		if os.path.isfile(os.path.join(p, "manifest.ini")):
			a = Addon(p, n in spenti)
			if filterFunc is None or filterFunc(a):
				out.append(a)
	return iter(out)


def getRunningAddons():
	return iter(a for a in getAvailableAddons() if not a.isDisabled)
