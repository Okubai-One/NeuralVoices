# Voci Okubai 0.8.8 - prova della normalizzazione (numeri, unità, abbreviazioni, simboli, indirizzi)
# Uso: python test_norm_088.py <cartella motore> [tsv]
import os, re, sys
sys.path.insert(0, sys.argv[1])
import pronuncia
tsv = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "casi_norm_088.tsv")
ok = no = 0
for riga in open(tsv, encoding="utf-8"):
	riga = riga.rstrip("\n")
	if not riga or riga.startswith("#"):
		continue
	p = riga.split("\t")
	n = pronuncia.normalizza(p[0])
	buono = re.search(p[1], n) is not None and not (len(p) > 2 and p[2] and re.search(p[2], n))
	if buono:
		ok += 1
	else:
		no += 1
		print("NO  %-35s -> %s" % (p[0], n))
print("RISULTATO: %d giusti, %d sbagliati su %d" % (ok, no, ok + no))
sys.exit(0 if no == 0 else 1)
