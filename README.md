# OMR-Exams

[![Docker images](https://github.com/iolab-uniud/omrexams-ui/actions/workflows/publish-images.yml/badge.svg)](https://github.com/iolab-uniud/omrexams-ui/actions/workflows/publish-images.yml)

OMR-Exams è un'applicazione web completa progettata per creare, gestire e correggere automaticamente esami a risposta multipla utilizzando la tecnologia OMR (Optical Mark Recognition).
Nato come evoluzione di un software OMR preesistente, questo progetto integra la logica di correzione all'interno di un'interfaccia web facile da usare anche per gli utenti senza competenze informatiche, offrendo un metodo di distribuzione completamente automatizzato.

## Funzionalità del progetto

- **Creazione Esami:** Genera fogli d'esame stampabili dotati di codici QR per domande a scelta multipla.
- **Correzione Automatica:** Permette di caricare le scansioni dei fogli compilati e utilizza algoritmi OMR per rilevare automaticamente i segni, calcolare i punteggi e associarli agli studenti.
- **Strumenti di ausilio:** Presenza di diversi strumenti secondari rispetto al flusso di generazione e correzione principale, che permettono una gestione completa del sistema.
- **Interfaccia Web:** Il frontend permette agli utenti di gestire l'intero flusso di lavoro direttamente dal browser, senza dover interagire con interfacce a riga di comando.
- **Distribuzione Isolata:** L'intero sistema è "containerizzato" tramite Docker. Ciò vuol dire che funziona allo stesso modo su qualsiasi sistema operativo senza interferire e senza richiedere l'installazione manuale di librerie o dipendenze.

## Come utilizzare l'applicazione

La suite è progettata per essere completamente plug-and-play. Sono richiesti Git e Docker Desktop (oppure Docker Engine con Docker Compose su Linux).

### Avvio

Clona il repository includendo il core OMRExams, mantenuto come submodule in `backend/omrexams`:

```sh
git clone --recurse-submodules https://github.com/iolab-uniud/omrexams-ui.git
```

Se hai già clonato il progetto, inizializza il submodule con `git submodule update --init --recursive`. Gli script di avvio eseguono comunque questo controllo automaticamente e interrompono l'avvio se il core non è disponibile.

1. Apri la cartella principale del progetto.
2. Avvia lo script corrispondente al tuo sistema operativo:
   - Windows: Esegui `start.bat`
   - Mac/Linux: Esegui `./start.sh` da terminale
3. Lo script controllerà che il motore Docker sia acceso, aggiornerà in modo incrementale le immagini, attiverà i container e aprirà in automatico la pagina web corretta (`http://localhost:8080`) nel tuo browser, da dove sarà possibile utilizzare l'applicazione.
La prima build può richiedere diversi minuti; negli avvii successivi Docker riutilizzerà i layer invariati dalla cache.

4. **Spegnimento dell'app:** Basterà premere un tasto qualsiasi nella finestra del terminale rimasta aperta. Lo script si occuperà di spegnere in modo pulito i container e spegnere il Docker Engine qualora richiesto.

### Importare configurazioni e domande

Dalla home, in **Strumenti di ausilio → Importa compito**, puoi caricare un file `.yaml`/`.yml` oppure uno ZIP con file Markdown, allegati PDF/PNG/JPEG/EPS e un eventuale `config.yaml`. Se i file sono racchiusi in un'unica directory radice, il wizard ne rimuove il prefisso; i file studenti `.xls` e `.xlsx` vengono ignorati. Il wizard verifica i riferimenti alle domande, suggerisce file con nomi simili e permette di scegliere un sostituto, caricare un Markdown mancante oppure escludere una regola. Gli altri avvisi, ad esempio allegati mancanti, vengono mostrati prima di proseguire. I file ZIP sono copiati in una cartella dedicata sotto `data/questions/` senza sovrascrivere quelli presenti; gli ZIP possono pesare al massimo 100 MiB, contenere fino a 300 elementi e produrre al massimo 250 MiB di file estratti.

Negli ZIP, i riferimenti agli allegati in `header`, `footer` e `preamble` vengono risolti dalla radice dati (`questions/...`); quelli nei Markdown restano relativi alla libreria delle domande.

Se i campi di configurazione o le domande usano il simbolo LaTeX `\CIRCLE`, viene caricato automaticamente il pacchetto `wasysym`.

Quando si usa un file Excel per gli studenti, la generazione può essere limitata alle righe che soddisfano un filtro su una colonna (uguale a, contiene, vuota o non vuota).

Durante la generazione, **Blocca generazione** interrompe l'elaborazione e i relativi processi. La generazione attiva è mostrata anche dopo aver ricaricato la pagina. Eventuali file già creati rimangono nella cartella dell'esame e potrebbero essere incompleti. È possibile eseguire una sola generazione alla volta.

Dalla home, **Strumenti di ausilio → Esami generati** mostra i PDF presenti nelle cartelle degli esami e permette di aprirli o scaricarli, anche successivamente alla generazione. Un file nascosto `.omrexams-interrotto-*.json` nella cartella segnala i PDF presenti quando una generazione viene interrotta; l'avviso viene rimosso dai file rigenerati con successo.

Selezionando **Libretto A3** durante la generazione, viene creato prima il PDF A4 e poi una copia come libretto A3. Per un PDF di esami A4 completi già esistente, **Prepara libretto A3** esegue lo stesso passaggio: riconosce i singoli compiti dai QR e crea un nuovo PDF per la stampa fronte-retro e la piegatura. Il pulsante non viene mostrato per i PDF già in A3, riconosciuti dalle dimensioni della prima pagina, né quando nella stessa cartella esiste già il corrispondente `prefisso-libretto-A3.pdf` (anche con suffisso numerico). Per la lettura dei QR, le aree trasparenti vengono composte su sfondo bianco. Il file originale non viene modificato; se i QR non sono leggibili o la sequenza non è coerente, la conversione si interrompe con un errore.

Sugli **A4 originali**, **Verifica QR e correzioni** controlla tutte le pagine e confronta le matricole e le risposte decodificate con il JSON della stessa generazione. Il report segnala QR illeggibili, chiavi discordanti, compiti mancanti o duplicati, sequenze e intervalli incoerenti. Il controllo è di sola lettura e usa un'unica implementazione nel core `omrexams`, disponibile anche da CLI come `omrexams check-qrs exam.pdf --json-output`. Il JSON deve essere accanto al PDF con lo stesso prefisso; per le parti `exam-01.pdf` viene usato `exam.json` e si controlla solo il sottoinsieme di compiti della parte.

### Configurazione modulare e varianti da Excel

In **Genera esami**, abilita **Usa varianti selezionate da un metadato Excel**. **Impostazioni domande** presenta un tab per variante con lo stesso editor della variante singola: file, numerosità e intervalli facoltativi, più totale massimo ed EasyReading/dislessia. Le modifiche restano memorizzate quando cambi tab; un nuovo tab viene selezionato automaticamente. Nel tab scegli esplicitamente la variante predefinita per gli esami anonimi e gli studenti senza corrispondenza.

In **Selezione varianti da Excel** puoi rinominare le varianti: tab, predefinita e riferimenti nelle condizioni si aggiornano insieme. Ogni condizione sceglie una colonna Excel, un operatore (uguale a, contiene, vuota o non vuota) e la variante. Le condizioni sono riordinabili e vengono valutate dall'alto verso il basso: **alla prima corrispondenza ci si ferma**. Se nessuna corrisponde si usa la predefinita. Le colonne si scelgono dall'Excel letto dal backend; i confronti ignorano maiuscole e spazi esterni, e "contiene" non usa espressioni regolari. Le vecchie associazioni restano leggibili con il comportamento originario; **Converti in condizioni ordinate** rende esplicito il passaggio al nuovo fallback.

Le varianti ereditano le impostazioni comuni, salvo override espliciti. EasyReading può essere generale o abilitato solo per alcune varianti, indipendentemente dal layout dislessia.

Per gli Excel con righe preliminari, il core cerca il blocco tabellare confrontando intestazioni testuali distinte e righe successive coerenti, senza dipendere dai nomi delle colonne. Il backend salva l'offset rilevato nel config. La rilevazione è euristica: puoi indicare manualmente le righe da saltare per strutture ambigue; i marcatori delle configurazioni esistenti restano supportati. La mappatura compare solo dopo aver caricato o selezionato l'Excel e letto le sue intestazioni, nel verso `id → Matricola`, `name → Nome`, ecc.

**Salva configurazione** salva senza avviare la generazione. Anche il salvataggio durante la generazione usa questa struttura nella directory dell'esame:

```text
config/
  config.yaml
  variants/
    intero.yaml
    ridotto.yaml
  templates/
    header.md
    footer.md
    preamble.md
```

Esempio di `config/config.yaml`:

```yaml
seed: 42
exam:
  name: Esame
  language: it
excel:
  fields:
    id: Matricola
    name: Nome
    surname: Cognome
profile_selector:
  default: intero
  rules:
    - column: Misure Compensative
      operator: not_empty
      profile: ridotto
profiles:
  intero: variants/intero.yaml
  ridotto: variants/ridotto.yaml
header_file: templates/header.md
footer_file: templates/footer.md
```

Le parti sono relative alla directory del file principale e devono restarvi contenute. In `variants/intero.yaml`, ad esempio:

```yaml
questions:
  - from: argomento.md
    draw: 10
exam:
  max_total_questions: 10
```

In `variants/ridotto.yaml`:

```yaml
questions:
  - from: argomento-ridotto.md
    draw: 6
exam:
  max_total_questions: 6
easyreading: true
dyslexia: true
```

I file domanda sono relativi alla libreria domande; ogni variante può indicare fonti differenti. Il totale massimo comprende chiuse e aperte: vengono mantenute prima le chiuse, poi le aperte fino al limite. Il totale e il limite pagine devono essere positivi; i limiti separati di chiuse/aperte, ancora supportati nei YAML, ammettono zero. Gli intervalli delle configurazioni importate rimangono applicati e vengono mostrati. Header, footer e preambolo si modificano negli editor frontend e vengono salvati separatamente dal backend.

La selezione predefinita usa **Misure Compensative** e nomi neutri: celle vuote → **Variante 1**, compilate → **Variante 2**, entrambe senza override di formattazione. I nomi intero/ridotto nell'esempio sono personalizzazioni esplicite. Le associazioni aggiuntive in `mapping` hanno precedenza su `non_empty` e consentono un numero arbitrario di varianti. Se `non_empty` è omesso, ogni valore non vuoto deve essere associato esplicitamente. Valori e intestazione vengono confrontati senza distinguere maiuscole e spazi esterni. Valori sconosciuti o colonne mancanti causano un errore esplicito. Gli esami anonimi usano la variante predefinita; con le varianti non si applica la vecchia selezione delle prime N righe per dislessia. Il JSON di correzione include il profilo di ogni compito e il seed effettivo.

Il seed è salvato nel config e vale **42** se omesso; la richiesta API o `--seed` CLI possono sostituirlo per una generazione. L'anteprima resta completa e non casuale: include anche i file delle varianti, usando il layout comune.

I vecchi YAML monolitici restano leggibili. Import/export ZIP includono tutte le parti, i template e gli allegati; per importare una configurazione con riferimenti esterni usa lo ZIP, non il solo file principale. Caricamento e selezione sono condivisi nel core `omrexams`, utilizzato da backend e CLI.

L'importazione dei package OMRExams ripristina domande e allegati nei percorsi originali della libreria globale, senza aggiungere livelli `import_…/questions/` a ogni passaggio. Configurazione, varianti e template vengono salvati separatamente in `data/<nome esame>/config/` e sono subito disponibili nel frontend. I file identici vengono riutilizzati; prima di importare versioni diverse viene richiesto se mantenere quelle esistenti o creare copie separate, aggiornando anche i riferimenti e il nome dell'esame se necessario. Se una regola usa wildcard, le copie mantengono l'intero gruppo per non alterare l'estrazione delle domande. Nessun file esistente viene sovrascritto. Gli ZIP generici/legacy rimangono isolati in una nuova directory di importazione.

La schermata **Genera esami** permette di esportare la configurazione corrente e l'intera libreria in un package ZIP ri-importabile. Il `manifest.json` contiene versione del formato, data, titolo, metadati facoltativi e dimensione/hash SHA-256 per ciascun file (escluso il manifest stesso); vengono inclusi configurazione, Markdown e allegati supportati (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.eps`), non dati degli studenti o risultati.

Nell'**Editor domande** puoi abilitare i topic per il file aperto, selezionare un topic esistente o crearne uno. Il marcatore viene salvato nell'intestazione Markdown, ad esempio `## Domanda {topic:#algebra-lineare}`.

Il pulsante **Inserisci immagine** è disponibile nelle domande, risposte, testata, istruzioni e piè di pagina. Accetta PNG, JPEG e PDF fino a 10 MB (massimo 20 megapixel per le immagini raster). Dei PDF viene inserita sempre la **prima pagina**, conservata come PDF vettoriale per la stampa; il PNG è solo l'anteprima nell'editor. La dimensione naturale viene mantenuta: si riduce solo se supera la larghezza disponibile nel documento. **Dimensioni originali** rimuove le dimensioni fisse dalle immagini già inserite in quell'editor.

Le immagini delle domande sono salvate in `data/questions/editor-images/`; quelle dei template in `data/<nome esame>/config/assets/`. Al salvataggio anche gli allegati dei template precedentemente nella libreria vengono copiati dentro `config/assets/`, senza eliminare gli originali. PDF e anteprime sono inclusi nei package ZIP. Non vengono inseriti dati base64 nella configurazione; PDF protetti da password e file non leggibili vengono rifiutati. I file delle varianti usano nomi normalizzati minuscoli, ad esempio `variants/esame_intero.yaml`; le etichette visualizzate non cambiano e gli eventuali omonimi dopo la normalizzazione restano distinti.

Quando rigeneri nella stessa cartella, **Sostituisci output con questo prefisso** elimina soltanto i PDF e il JSON con quel prefisso, incluse parti numerate e libretti A3. Configurazioni, asset, scansioni, allegati e output con altri prefissi restano intatti. Gli asset dei template vengono controllati prima di rimuovere i risultati precedenti; gli errori di pulizia vengono segnalati.

Il valore legacy `choices.oneparchoices` è supportato. `exam.grading_scale` ed `excel.encoding` vengono conservati nella configurazione, ma non sono applicati dall'interfaccia web; eventuali riferimenti a immagini o domande assenti nell'archivio vengono segnalati dopo l'importazione.

### Dipendenze backend con uv

Il backend usa `backend/pyproject.toml` e `backend/uv.lock` per una risoluzione riproducibile delle dipendenze. Dopo aver modificato il manifest, aggiorna il lockfile dalla radice del repository:

```sh
uv lock --project backend
```

Per preparare un ambiente locale, installa prima le dipendenze bloccate e poi il core incluso come submodule, senza risolverne nuovamente le dipendenze:

```sh
cd backend
uv sync --locked
uv pip install --no-deps -e ./omrexams
```

Il pacchetto `omrexams` include i font EasyReading e la relativa nota d’uso come package data; gli stessi file vengono installati nell’immagine Docker del backend. Il README del core elenca i TTF distribuiti.

Il sottocomando `uv pip` usa direttamente uv e mantiene il core separato dal manifest della UI, riducendo i conflitti quando il submodule viene aggiornato dal progetto originale.

Per installare il controllo Ruff prima di ogni commit ed eseguirlo manualmente su tutto il repository:

```sh
uv run --project backend pre-commit install
uv run --project backend pre-commit run --all-files
```

Il controllo analizza il codice Python del backend UI ed esclude `backend/omrexams`, che mantiene la configurazione del progetto upstream.

### Avvio dalle immagini Docker pubblicate

Ogni release contrassegnata da un tag `v*` pubblica immagini multi-architettura per sistemi AMD64 e ARM64, incluse le macchine Mac con Apple Silicon. Il tag `latest` identifica la release più recente.

Crea un file `compose.yaml` in una cartella vuota con questo contenuto:

```yaml
services:
   backend:
      image: ghcr.io/iolab-uniud/omrexams-backend:latest
      init: true
      environment:
         DATA_DIR: /app/data
      volumes:
         - ./data:/app/data
      restart: unless-stopped

   frontend:
      image: ghcr.io/iolab-uniud/omrexams-frontend:latest
      ports:
         - "8080:80"
      depends_on:
         - backend
      restart: unless-stopped
```

Avvia quindi l'applicazione con `docker compose up -d` e apri `http://localhost:8080`. Se la porta 8080 è già occupata, puoi scegliere un'altra porta host, ad esempio con `HTTP_PORT=8081 docker compose up -d`, e aprire `http://localhost:8081`. La directory locale `data/` viene creata automaticamente da Docker e conserva esami, scansioni e risultati anche dopo l'arresto dei container. Per fermare l'applicazione, usa `docker compose down`.

### Creazione di una release

Dopo aver committato tutte le modifiche della release, usa lo script per incrementare la versione e pubblicare il tag che avvia il workflow GHCR:

```sh
./scripts/release.sh patch
```

Sono disponibili anche gli incrementi `minor` e `major`, oppure puoi indicare direttamente una versione, ad esempio `./scripts/release.sh vX.Y.Z`. `frontend/package.json` e' la fonte di verita della versione: lo script la incrementa, aggiorna il lockfile, genera una voce in `CHANGELOG.md`, crea il commit di release e poi pubblica il tag. Se disponibile, `claude -p` prepara la bozza dai commit dall'ultimo tag; altrimenti lo script apre nell'editor l'elenco dei commit, da completare manualmente. Usa `--no-llm` per non usare Claude e `--no-edit` per non aprire l'editor. Lo script controlla inoltre che l'albero di lavoro sia pulito, che l'ultimo tag sia allineato alla versione dichiarata e che il nuovo tag non esista gia'; con `--yes` salta la conferma.

## Parti principali e architettura

Il progetto è diviso in tre blocchi logici principali, orchestrati da `docker-compose.yaml`:

- **Frontend (`frontend/`)**
   È sviluppato in React e compilato con Vite. Il codice applicativo si trova in `frontend/src`, suddiviso in pagine, componenti, hook, client API e utilità.

   La build di produzione viene servita da **Nginx**, che inoltra al backend le richieste dirette a `/api`.

- **Backend (`backend/`)**
   È sviluppato in Python con FastAPI e funge da ponte tra l'interfaccia web e il motore di elaborazione OMR. `backend/main.py` configura l'applicazione, mentre gli endpoint, i modelli di richiesta e risposta, i servizi condivisi e la gestione dello stato risiedono rispettivamente in `api/`, `schemas/`, `services/` e `state/`.

   Il motore OMR riutilizzabile è il progetto separato incluso come submodule in `backend/omrexams/` e installato come pacchetto Python durante la build del container. Gestisce l'elaborazione delle immagini, la generazione dei PDF e le conversioni dei dati degli esami.

- **Dati persistenti (`data/`)**
   La directory locale `data/` è montata nel container backend come `/app/data`. Compiti generati, scansioni, risultati e altri file applicativi restano quindi sul computer dell'utente anche quando i container vengono arrestati o ricreati.

### Struttura del repository

```text
omrexams-ui/
├── backend/
│   ├── api/          # endpoint FastAPI
│   ├── schemas/      # modelli di validazione e trasferimento dati
│   ├── services/     # servizi applicativi condivisi
│   ├── state/        # gestione dello stato applicativo
│   ├── omrexams/     # core OMRExams (Git submodule)
│   └── main.py       # entry point FastAPI
├── frontend/
│   └── src/
│       ├── api/      # client HTTP
│       ├── components/
│       ├── hooks/
│       ├── pages/
│       └── utils/
├── data/             # dati applicativi persistenti
├── docs/             # documentazione delle funzionalità
├── scripts/          # strumenti di release e manutenzione
├── docker-compose.yaml
├── start.bat
└── start.sh
```

---
La documentazione delle singole funzionalità è disponibile nella cartella `docs/`.
