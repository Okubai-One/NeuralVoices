# -*- coding: utf-8 -*-
# Okubai.One Neural Voices - cambio di tono che conserva il timbro (per le lettere maiuscole)
# Copyright (C) 2026 Okubai.One
# Distribuito secondo i termini della GNU General Public License, versione 2 o successiva.
"""Alza o abbassa il tono di un pezzo di audio breve senza cambiarne la durata e senza
spostare le formanti (TD-PSOLA): la voce resta la stessa persona, solo con la voce più alta.
Il cambio di tono di Sonic invece ricampiona l'audio e sposta anche le formanti: per pochi
semitoni la voce diventa subito da bambina."""
import numpy as np

FREQUENZA = 22050
# periodicita' minima per considerare sonoro un fotogramma. Era 0,55: le vocali un po' soffiate di Carlo
# (a, e, o dette da sole) restavano sotto e la maiuscola non si alzava (14/12/2026: 8 lettere su 26 di Carlo).
SOGLIA_SONORO = 0.35
# passaggi per lo zero per campione sotto cui un fotogramma poco periodico conta come vocale (vedi _periodi)
ZCR_MAX_RIEMPI = 0.12


def _periodi(x, sr, fmin=60.0, fmax=450.0, passo=110, finestra=882):
	"""Periodo (in campioni) per ogni fotogramma di 5 ms, 0 se non sonoro (autocorrelazione normalizzata)."""
	lmin = int(sr / fmax)
	lmax = int(sr / fmin)
	n = max(1, (len(x) - finestra - lmax) // passo + 1) if len(x) > finestra + lmax else 0
	per = np.zeros(max(n, 1), np.float64)
	if n == 0:
		return per, passo
	energia_max = 0.0
	en = np.zeros(n)
	for i in range(n):
		s = i * passo
		en[i] = float(np.dot(x[s:s + finestra], x[s:s + finestra]))
	energia_max = en.max() if n else 0.0
	for i in range(n):
		if en[i] < energia_max * 1e-3:
			continue
		s = i * passo
		a = x[s:s + finestra]
		seg = x[s:s + finestra + lmax]
		# correlazione con i ritardi lmin..lmax (via FFT)
		m = 1 << int(np.ceil(np.log2(len(seg) + finestra)))
		c = np.fft.irfft(np.fft.rfft(seg, m) * np.conj(np.fft.rfft(a, m)), m)[:lmax + 1]
		e2 = np.sqrt(np.convolve(seg * seg, np.ones(finestra), "valid")[:lmax + 1] * en[i]) + 1e-12
		r = c / e2
		k = lmin + int(np.argmax(r[lmin:lmax + 1]))
		# preferenza per il primo massimo forte (evita gli errori d'ottava)
		buoni = np.flatnonzero(r[lmin:lmax + 1] > 0.9 * r[k]) + lmin
		if len(buoni):
			k = int(buoni[0])
			while k + 1 <= lmax and r[k + 1] > r[k]:
				k += 1
		if r[k] > SOGLIA_SONORO:
			per[i] = k
	# 14/12/2026: fotogrammi forti ma poco periodici (fine "scricchiolata" delle vocali dette da sole,
	# tipica di Carlo) dopo una zona sonora: si tiene l'ultimo periodo buono, se il suono non e' una
	# fricativa (pochi passaggi per lo zero). Cosi' sale di tono tutta la vocale, non solo l'inizio.
	ultimo = 0.0
	for i in range(n):
		if per[i]:
			ultimo = per[i]
			continue
		if not ultimo or en[i] < energia_max * 0.01:
			continue
		s = i * passo
		a = x[s:s + finestra]
		if np.count_nonzero(np.diff(np.signbit(a))) / len(a) < ZCR_MAX_RIEMPI:
			per[i] = ultimo
	# riempie buchi di un fotogramma e toglie isolati
	for i in range(1, n - 1):
		if per[i] == 0 and per[i - 1] and per[i + 1]:
			per[i] = (per[i - 1] + per[i + 1]) / 2
		elif per[i] and not per[i - 1] and not per[i + 1]:
			per[i] = 0
	return per, passo


def _marche(x, per, passo, finestra=882):
	"""Marche di analisi: una per periodo nelle zone sonore (sui picchi), passo fisso altrove."""
	n = len(x)
	centro = finestra // 2
	def p_al(t):
		i = int((t - centro) // passo)
		i = min(max(i, 0), len(per) - 1)
		return per[i]
	marche, sonore = [], []
	t = 0
	ultimo_sonoro = False
	while t < n:
		p = p_al(t)
		if p > 0:
			if not ultimo_sonoro:
				# primo periodo: picco nel primo periodo
				a, b = int(t), int(min(n, t + p))
				if b > a:
					t = a + int(np.argmax(np.abs(x[a:b])))
			marche.append(int(t)); sonore.append(True)
			q = t + p
			a, b = int(q - p * 0.25), int(min(n, q + p * 0.25))
			if b > a + 1:
				q = a + int(np.argmax(np.abs(x[a:b])))
			t = max(int(q), int(t) + int(p * 0.6))
			ultimo_sonoro = True
		else:
			marche.append(int(t)); sonore.append(False)
			t += 110
			ultimo_sonoro = False
	return np.array(marche), np.array(sonore), p_al


def cambia_tono(x, semitoni, sr=FREQUENZA):
	"""TD-PSOLA: tono x 2**(semitoni/12), durata e formanti invariate."""
	x = np.asarray(x, np.float32)
	if abs(semitoni) < 0.05 or len(x) < 2048:
		return x
	alfa = 2.0 ** (semitoni / 12.0)
	per, passo = _periodi(x.astype(np.float64), sr)
	if not np.any(per):
		return x
	marche, sonore, p_al = _marche(x, per, passo)
	out = np.zeros(len(x) + 2048, np.float64)
	norma = np.zeros_like(out)
	# marche di sintesi: nelle zone sonore il periodo si accorcia di alfa
	t = float(marche[0])
	j = 0
	while t < len(x):
		# marca di analisi più vicina a t
		while j + 1 < len(marche) and abs(marche[j + 1] - t) <= abs(marche[j] - t):
			j += 1
		m = marche[j]
		if sonore[j]:
			p = p_al(m)
			p = p if p > 0 else 110
			meta = int(p)
			passo_out = p / alfa
		else:
			meta = 110
			passo_out = 110.0
		a, b = m - meta, m + meta
		w = np.hanning(2 * meta + 1)[:-1]
		seg = np.zeros(2 * meta)
		aa, bb = max(a, 0), min(b, len(x))
		seg[aa - a:bb - a] = x[aa:bb]
		o = int(round(t)) - meta
		oa, ob = max(o, 0), min(o + 2 * meta, len(out))
		if ob > oa:
			out[oa:ob] += (seg * w)[oa - o:ob - o]
			norma[oa:ob] += w[oa - o:ob - o]
		t += passo_out
	# normalizzazione morbida: nelle zone con poca sovrapposizione non si amplifica troppo
	y = out[:len(x)] / np.maximum(norma[:len(x)], 0.5) * np.minimum(1.0, norma[:len(x)] / 0.5)
	# stesso volume di prima (la somma delle finestre perde un po' di energia: le maiuscole erano 2-3 dB più basse)
	rx = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
	ry = float(np.sqrt(np.mean(np.square(y))))
	if ry > 1e-9 and rx > 1e-9:
		g = rx / ry
		px = max(float(np.max(np.abs(x))), 0.98)
		picco = float(np.max(np.abs(y))) * g
		if picco > px:
			g *= px / picco
		y = y * g
	return y.astype(np.float32)
