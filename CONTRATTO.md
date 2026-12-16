# Contratto del catalogo Okubai.One Neural Voices (voci.json) — formato 1

Stabile da 0.5.0 (16 dicembre 2026). Chi lo legge: componente NVDA (lo pubblica) e app Android (lo legge).
Proprietario di voci.json e della release: lavoro NVDA. android.json e gli APK sono dell'app Android: chi
pubblica voci.json non li tocca (e chi pubblica android.json non tocca voci.json).

## URL
- Repository pubblico: https://github.com/Okubai-One/NeuralVoices
- Catalogo (sempre l'ultima release; risponde con redirect 302 verso objects.githubusercontent.com: seguire i redirect):
  https://github.com/Okubai-One/NeuralVoices/releases/latest/download/voci.json
- NON usare api.github.com (limite 60 richieste/ora).
- I campi "file" e "anteprima.file" sono nomi di asset della stessa release. URL completo =
  campo "base_url" + nome file, cioè https://github.com/Okubai-One/NeuralVoices/releases/download/<tag>/<file>
  (base_url ha la barra finale). Se un campo "file" inizia con https:// è già un URL assoluto (oggi non succede).
- Asset della release v0.5.0:
  - voci.json, SHA256SUMS
  - Okubai.One-Neural-Voices-0.5.0.nvda-addon (componente base NVDA, include Francesca)
  - Okubai.One-Neural-Voices-Voce-<Nome>-0.5.0.nvda-addon (11 pacchetti: Bianca, Carlo, Claudia, Davide,
    Elena, Emanuela, Giulio, Leonardo, Marta, Samantha, Viola)
  - Okubai.One-Neural-Voices-anteprima-<id>.wav (12 anteprime, anche francesca; WAV PCM 16 bit mono)
  - android.json e APK: caricati dal lavoro Android.

## Schema di voci.json (UTF-8, JSON)
~~~json
{
  "formato": 1,
  "versione": "0.5.0",
  "tag": "v0.5.0",
  "base_url": "https://github.com/Okubai-One/NeuralVoices/releases/download/v0.5.0/",
  "pubblicato": "2026-12-16T18:00:00Z",
  "componente": {
    "id": "okubaiOneNeuralVoices",
    "nome": "Okubai.One Neural Voices",
    "versione": "0.5.0",
    "file": "Okubai.One-Neural-Voices-0.5.0.nvda-addon",
    "dimensione": 102660064,
    "sha256": "<64 hex minuscoli>",
    "nvda_minima": "2026.1",
    "novita": "testo breve in italiano"
  },
  "voci": [
    {
      "id": "francesca",
      "nome": "Francesca",
      "genere": "femminile",
      "descrizione": "...",
      "versione": "0.5.0",
      "inclusa": true,
      "anteprima": {"file": "Okubai.One-Neural-Voices-anteprima-francesca.wav", "dimensione": 123, "sha256": "<hex>"}
    },
    {
      "id": "claudia",
      "nome": "Claudia",
      "genere": "femminile",
      "descrizione": "...",
      "versione": "0.5.0",
      "inclusa": false,
      "file": "Okubai.One-Neural-Voices-Voce-Claudia-0.5.0.nvda-addon",
      "dimensione": 64022368,
      "sha256": "<hex del file .nvda-addon intero>",
      "sha256_contenuto": "<hex, vedi sotto>",
      "versione_minima_nvda_addon": "0.5.0",
      "versione_minima_android": "0.5.0",
      "anteprima": {"file": "Okubai.One-Neural-Voices-anteprima-claudia.wav", "dimensione": 123, "sha256": "<hex>"}
    }
  ]
}
~~~
Regole:
- "formato": intero. Chi conosce il formato 1 ignora i cataloghi con formato > 1 (e invita ad aggiornare).
  I campi sconosciuti si ignorano: si possono aggiungere campi senza cambiare formato.
- "id": regex ^[a-z][a-z0-9]{0,31}$, uguale al nome della cartella della voce e a "id" in voce.json.
- "genere": "femminile" oppure "maschile".
- "inclusa": true solo per francesca (inclusa nel componente base e nell'app). Le voci incluse non hanno
  "file", "dimensione", "sha256", "sha256_contenuto".
- "versione": versione dei dati della voce (x.y.z). Aggiornamento disponibile se versione del catalogo >
  versione installata (confronto numerico per parti) E sha256_contenuto diverso da quello installato
  (se il contenuto è identico non serve riscaricare).
- "dimensione": byte esatti del file; "sha256": del file intero. Il client controlla entrambi prima di estrarre.
- "versione_minima_nvda_addon" / "versione_minima_android": versione minima del client che sa usare la voce;
  un client più vecchio la mostra come "richiede un aggiornamento".
- Ordine dell'array = ordine di visualizzazione (francesca per prima).

## Contenuto di ogni pacchetto voce (.nvda-addon = zip, deflate) — identico alla 0.4.0
~~~
manifest.ini                                          (manifest NVDA del pacchetto; Android lo ignora)
okubaiOneNeuralVoices_voci/<id>/voce.json
okubaiOneNeuralVoices_voci/<id>/<modello>.onnx         (es. it_IT-claudia-medium.onnx)
okubaiOneNeuralVoices_voci/<id>/<modello>.onnx.json
okubaiOneNeuralVoices_voci/<id>/livelli.json
okubaiOneNeuralVoices_voci/<id>/<id>.bin
~~~
- Si estraggono SOLO i file sotto okubaiOneNeuralVoices_voci/<id>/ (un livello, niente sottocartelle,
  niente "..", niente percorsi assoluti o con "\"); <id> deve essere l'id del catalogo.
- voce.json: {"formato":1,"id","nome","genere","lingua":"it_IT","modello","banca","versione","fattore_velocita"}.
  "modello" è il nome base del modello senza ".onnx".
- (In futuro il modello potrebbe essere diviso in <modello>.enc.onnx + <modello>.dec.onnx; oggi no.)

## sha256_contenuto
SHA-256 su tutti i file della cartella okubaiOneNeuralVoices_voci/<id>/ TRANNE voce.json, in ordine di nome
(ordinamento per byte UTF-8); per ogni file si aggiunge: nome (UTF-8) + byte 0x00 + contenuto + byte 0x00.
Serve a capire se il suono è cambiato senza riscaricare; il client lo può ricalcolare sulla cartella installata.

## SHA256SUMS
Formato sha256sum ("<hex>  <nome file>"); copre gli asset NVDA (pacchetti, anteprime), voci.json escluso.
