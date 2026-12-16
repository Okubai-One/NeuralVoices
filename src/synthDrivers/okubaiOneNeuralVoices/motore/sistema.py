# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - impostazioni del processo di sintesi per il computer in uso
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Numero di thread adatto al processore e, su Windows, niente risparmio energetico
forzato sul processo di sintesi (altrimenti Windows 11 può spostarlo sui core lenti)."""
import os
import sys

MAX_THREAD = 8


def _core_windows():
	"""Restituisce (core fisici, core ad alte prestazioni) leggendo
	GetLogicalProcessorInformationEx; None se non disponibile."""
	import ctypes
	from ctypes import wintypes
	k32 = ctypes.WinDLL("kernel32", use_last_error=True)
	f = k32.GetLogicalProcessorInformationEx
	f.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
	f.restype = wintypes.BOOL
	n = wintypes.DWORD(0)
	f(0, None, ctypes.byref(n))  # RelationProcessorCore = 0
	if not n.value:
		return None
	buf = (ctypes.c_ubyte * n.value)()
	if not f(0, buf, ctypes.byref(n)):
		return None
	dati = bytes(buf)
	pos = 0
	classi = []
	while pos + 10 <= len(dati):
		dim = int.from_bytes(dati[pos + 4:pos + 8], "little")
		if dim <= 0:
			break
		# PROCESSOR_RELATIONSHIP: Flags (byte 8), EfficiencyClass (byte 9)
		classi.append(dati[pos + 9])
		pos += dim
	if not classi:
		return None
	massima = max(classi)
	return len(classi), sum(1 for c in classi if c == massima)


def thread_consigliati():
	scelta = os.environ.get("OKUBAIONENEURALVOICES_THREAD", "")
	if scelta.isdigit() and int(scelta) > 0:
		return min(64, int(scelta))
	try:
		if sys.platform == "win32":
			core = _core_windows()
			if core:
				fisici, veloci = core
				# sui processori ibridi (core P + core E) si usano solo i core veloci
				n = veloci if veloci < fisici else fisici
				return max(2, min(MAX_THREAD, n))
	except Exception:
		pass
	logici = os.cpu_count() or 2
	return max(2, min(MAX_THREAD, logici // 2))


def prepara_processo():
	"""Su Windows chiede di non limitare la velocità del processo (EcoQoS)."""
	info = {}
	if sys.platform != "win32":
		return info
	try:
		import ctypes
		from ctypes import wintypes

		class STATO(ctypes.Structure):
			_fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

		k32 = ctypes.WinDLL("kernel32", use_last_error=True)
		k32.GetCurrentProcess.restype = wintypes.HANDLE
		k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
		k32.SetProcessInformation.restype = wintypes.BOOL
		s = STATO(1, 1, 0)  # PROCESS_POWER_THROTTLING_EXECUTION_SPEED, disattivato
		ok = k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(s), ctypes.sizeof(s))
		info["eco"] = "disattivato" if ok else "errore %d" % ctypes.get_last_error()
		core = _core_windows()
		if core:
			info["core"] = "%d fisici, %d veloci" % core
	except Exception as e:
		info["eco"] = "non disponibile: %s" % e
	return info
