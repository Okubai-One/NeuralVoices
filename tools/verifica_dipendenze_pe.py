# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - controlla che ogni DLL importata dai file .dll/.pyd/.exe del pacchetto
# sia inclusa nel pacchetto, sia una DLL di sistema di Windows (kernel32, api-ms-win-*, ucrt...), oppure
# sia una libreria del Visual C++ da avere (e in tal caso la segnala).
# Uso: python verifica_dipendenze_pe.py <file .nvda-addon>
import io, os, sys, zipfile
sys.path.insert(0, os.environ.get("CALPKGS", "/tmp/calpkgs"))
import pefile

SISTEMA = {
	"kernel32.dll", "user32.dll", "advapi32.dll", "shell32.dll", "ole32.dll", "oleaut32.dll", "ws2_32.dll", "gdi32.dll",
	"ntdll.dll", "bcrypt.dll", "crypt32.dll", "shlwapi.dll", "version.dll", "iphlpapi.dll", "rpcrt4.dll", "setupapi.dll",
	"cfgmgr32.dll", "powrprof.dll", "psapi.dll", "dbghelp.dll", "winmm.dll", "comctl32.dll", "comdlg32.dll", "imm32.dll",
	"mswsock.dll", "secur32.dll", "wldap32.dll", "userenv.dll", "netapi32.dll", "shcore.dll", "ncrypt.dll", "mpr.dll",
	"d3d12.dll", "dxgi.dll", "dxcore.dll", "dwmapi.dll", "wintrust.dll", "msvcrt.dll", "normaliz.dll", "winhttp.dll",
	"wevtapi.dll", "pdh.dll", "cabinet.dll", "windowsapp.dll", "bcryptprimitives.dll", "ntmarta.dll", "ucrtbase.dll", "propsys.dll",
}


def main():
	z = zipfile.ZipFile(sys.argv[1])
	nomi = {os.path.basename(n).lower() for n in z.namelist()}
	per_cartella = {}
	for n in z.namelist():
		per_cartella.setdefault(os.path.dirname(n), set()).add(os.path.basename(n).lower())
	mancanti, visti = {}, 0
	for n in z.namelist():
		if not n.lower().endswith((".dll", ".pyd", ".exe")):
			continue
		pe = pefile.PE(data=z.read(n), fast_load=True)
		pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"], pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
		visti += 1
		macchina = pe.FILE_HEADER.Machine
		if macchina != 0x8664:
			print("ATTENZIONE non x64:", n, hex(macchina))
		for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
			for imp in getattr(pe, attr, []):
				d = imp.dll.decode().lower()
				if d.startswith(("api-ms-win-", "ext-ms-win-")) or d in SISTEMA or d in per_cartella.get(os.path.dirname(n), set()):
					continue
				# nella cartella di python.exe, oppure in una cartella "<pacchetto>.libs" di site-packages (delvewheel)
				if d in per_cartella.get("synthDrivers/okubaiOneNeuralVoices/python", set()):
					continue
				if any(c.endswith(".libs") and "site-packages" in c and d in nn for c, nn in per_cartella.items()):
					continue
				mancanti.setdefault(d, set()).add(n)
	print("file PE controllati:", visti)
	if mancanti:
		for d, quali in sorted(mancanti.items()):
			print("MANCA", d, "<-", sorted(quali)[:3])
		sys.exit(1)
	print("tutte le dipendenze sono nel pacchetto o sono DLL di sistema di Windows")


main()
