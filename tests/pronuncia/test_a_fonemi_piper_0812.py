#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prova di a_fonemi_piper() (passaggio dai fonemi di eSpeak NG 1.52+ / NVDA 2026.3 a quelli di addestramento Piper, eSpeak di Piper 724808c).
La funzione di sintesi.py deve dare i fonemi di addestramento.
Casi misurati il 12/12/2026 su eSpeak 1.52.0 (grezzo) contro il commit 724808c (addestramento): prima della correzione 2 frasi e 17 parole su 2681 erano diverse.
Non richiede NVDA, numpy né onnxruntime. Uso: python3 test_a_fonemi_piper_0812.py"""
import ast, os, re, sys, unicodedata, unittest
QUI = os.path.dirname(os.path.abspath(__file__))
SORGENTI = {
    "nvda": os.path.join(QUI, "..", "..", "src", "synthDrivers", "okubaiOneNeuralVoices", "motore", "sintesi.py"),
}


def carica(percorso):
    src = open(percorso, encoding="utf-8").read()
    pezzi = []
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("_VOCALI", "_RE_GLIDE") for t in n.targets):
            pezzi.append(ast.get_source_segment(src, n))
        if isinstance(n, ast.FunctionDef) and n.name == "a_fonemi_piper":
            pezzi.append(ast.get_source_segment(src, n))
            corpo = n.body[1:] if isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant) else n.body
            fonte = ast.dump(ast.Module(body=corpo, type_ignores=[]))  # senza docstring, per confrontare le due copie
    ns = {"re": re, "unicodedata": unicodedata}
    exec("\n".join(pezzi), ns)
    return ns["a_fonemi_piper"], fonte


# (fonemi grezzi eSpeak 1.52.0, fonemi di addestramento attesi)
CASI = [
    ("bˈar", "bˈaɾ"), ("fˈar", "fˈaɾ"), ("pˈer", "pˈeɾ"),                      # r a fine testo: battito, non vibrante
    ("aˈɛːreo", "aˈɛːreo"), ("modalitˈa aˈɛːreo atːivˈata", "modalitˈa aˈɛːreo atːivˈata"),  # r tra vocali dopo vocale lunga: vibrante
    ("impossˈibile konnˈɛtːersɪ al sˈɛrver", "impossˈibile konnˈɛtːeɾsɪ al sˈɛɾveɾ"),
    ("statsiˈone", "statsiʲˈone"),                                               # glide dopo i
    ("mˈarko", "mˈaɾko"), ("kˈara", "kˈara"), ("tˈɛrɾa", "tˈɛrɾa"), ("arɾivˈɔ", "arɾivˈɔ"),            # controlli: invariati
]


class ProvaAFonemiPiper(unittest.TestCase):
    def test_casi(self):
        for nome, p in SORGENTI.items():
            f, _ = carica(p)
            for grezzo, atteso in CASI:
                with self.subTest(copia=nome, grezzo=grezzo):
                    self.assertEqual(f(grezzo), atteso)


if __name__ == "__main__":
    unittest.main(verbosity=2)
