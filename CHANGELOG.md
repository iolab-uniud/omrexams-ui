# Changelog

## Non rilasciato

- Nella pagina "Esami generati" è possibile preparare le "mazzette" per la consegna in aula, suddivise in un PDF per mezza fila, in formato libretto A3 oppure A4. Con numerosità 6 la numerazione segue `FEDCBA` (01), `LKJIHG` (02), ripetuta per ogni fila.
- La preparazione delle mazzette mostra una barra di avanzamento e può essere interrotta con il pulsante "Interrompi"; anche le altre operazioni della pagina "Esami generati" mostrano ora una barra di avanzamento.
- Dalla prima mazzetta di ogni serie è possibile scaricare tutti i suoi PDF insieme in uno ZIP, anche per serie già create.
- I nuovi file delle mazzette iniziano con il numero d'ordine (ad esempio `01-esame-consegna6-A3.pdf`); le serie già create rimangono scaricabili.
- I PDF nello ZIP mantengono la data di modifica originale anziché riportare il 1° gennaio 1980.
- Il codice inline delle domande e delle risposte va a capo automaticamente senza invadere l'area di lettura ottica.
- Corretto il salvataggio di intestazione/preambolo/piè di pagina: i segnaposto ({{DATA}}, {{NOME}}, {{MATRICOLA}}, {{PAGINA}}) scritti in corsivo, grassetto o sottolineato non vengono più corrotti alla riapertura della configurazione e non compaiono più letteralmente nel PDF.
- La modalità dislessia ora applica anche il font EasyReading (oltre al layout), sia nell'impostazione generale sia nelle varianti.

## 0.5.0 - 2026-09-21

- Aggiunta la verifica automatica della qualità del codice Python (ruff) prima di ogni commit, per prevenire errori
- Ottimizzata la creazione delle immagini Docker, che ora vengono generate in modo incrementale, e passaggio a uv per la gestione delle dipendenze Python, rendendo build e deploy più rapidi


## 0.4.0 - 2026-09-21

- Introdotta l'organizzazione dei file generati (esami, correzioni, scansioni) in cartelle di lavoro separate e indipendenti per ogni sessione.
- Aggiunta la possibilità di scegliere l'intervallo di domande da cui pescare in fase di generazione dell'esame.
- Le dimensioni personalizzate delle domande aperte ora si esprimono in em anziché in cm.
- Aggiunta l'opzione per lasciare uno spazio bianco sotto le domande aperte, in alternativa alle righe tratteggiate.
- Esteso l'editor di testo (stile Word) anche ai testi delle domande e delle opzioni di risposta.
- Migliorata la conversione tra formattazione HTML e LaTeX nei testi degli esami, rendendola più affidabile.
- Risolto un problema che impediva la corretta build dei container Docker in fase di avvio dell'applicazione.
- Rimossi riferimenti a cartelle dati non più utilizzate a seguito della nuova organizzazione dei file di lavoro.


## 0.3.1 - 2026-09-11

start.sh/start.bat ora eseguono sempre un aggiornamento incrementale dei container Docker invece di saltare la build dopo la prima esecuzione.

- Gli script di avvio (`start.sh`/`start.bat`) ora aggiornano sempre in modo incrementale i container Docker all'avvio, sfruttando la cache, invece di limitarsi alla build una tantum al primo utilizzo.


## 0.3.0 - 2026-09-11

- Nessuna novità visibile per gli utenti in questa versione: la modifica riguarda esclusivamente la riorganizzazione interna del codice (spostamento di omrexams in un submodule) e non introduce cambiamenti alle funzionalità dell'applicazione.


## 0.2.1 - 2026-09-11

- Bookkeeping delle versioni


## 0.2.0 - 2026-09-11

- Nessuna novità visibile per gli utenti in questa versione: gli aggiornamenti riguardano esclusivamente la pubblicazione e il versionamento delle immagini Docker (inclusa la variante arm64) e non modificano le funzionalità dell'applicazione.

