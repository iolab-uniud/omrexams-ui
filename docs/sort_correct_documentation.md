# Moduli Sort e Correct: architettura e funzionalità unificata

## 1. Introduzione e scopo del modulo

Il file `Correct.jsx` funge da interfaccia unificata per le due fasi più critiche dell'intera applicazione, ovvero lo smistamento e la successiva correzione ottica. Sebbene a livello di backend la logica computazionale rimanga confinata in due API distinte definite in `backend/api/sort.py` e `backend/api/correct.py`, il frontend maschera questa dicotomia offrendo all'operatore un unico percorso guidato e bloccante dove la fase uno è propedeutica alla fase due, minimizzando gli errori procedurali.

## 2. Flusso di lavoro unificato

L'interfaccia utente governa l'intero processo attraverso un sistema a due fasi.

La prima fase riguarda lo smistamento scansioni e ha l'obiettivo di acquisire un file PDF cumulativo direttamente dallo scanner e scomporlo in file d'esame per singolo studente. L'utente può caricare i PDF grezzi dal proprio dispositivo. Avviando il processo asincrono, il backend rasterizza il PDF pagina per pagina, riconosce il QR code e salva i file smistati in `data/sorted/`. Il frontend consuma lo stream degli eventi dalla pipe asincrona per aggiornare la barra di progresso in tempo reale.
Qualora la cartella di destinazione contenga già dei file, il frontend utilizza un messaggio di conferma per domandare se svuotare preventivamente l'area o effettuare un accodamento. A fine processo, se alcune pagine vengono scartate perché ad esempio il QR code non è stato trovato, l'interfaccia utente riporta esattamente il nome e numero di pagina in un avviso testuale.

La seconda fase riguarda la correzione automatica e diventa interattiva solo se la prima fase è stata completata. Il frontend evoca l'API e il server, delegando il calcolo, esegue le procedure di computer vision determinando le risposte contrassegnate e aggiornando il JSON.
Se spuntata l'opzione apposita, l'operatore deve definire un nome per la generazione del referto visivo in formato PDF. Un meccanismo intelligente controlla se il PDF esiste già, chiedendo se si desidera sovrascriverlo o rinominarlo prima di procedere.
Al termine della computazione, se vengono riscontrate anomalie ottiche come ambiguità del segno o correzioni manuali effettuate a penna dallo studente, un banner arancione si palesa suggerendo vivamente la navigazione rapida verso il modulo per la verifica manuale. In assenza di anomalie, il sistema consiglia il salto diretto verso la pagina di assegnazione voti.

## 3. Implementazione backend e logica

A differenza della convergenza frontend, i livelli API e core applicativo rimangono disaccoppiati per ragioni di manutenibilità ed incapsulamento.

### 3.1 Backend per lo smistamento
Il controller `backend/api/sort.py` è incaricato della manipolazione file I/O e dell'avvio del processo in background. Dispone di uno schema Pydantic atto a validare il file di destinazione e il formato della carta. Interagisce in seguito con il gestore dei task per notificare i progressi al frontend.

L'upload delle scansioni usa `POST /api/sort/upload`. Nginx non impone un limite
dimensionale su questo solo endpoint e inoltra il corpo senza bufferizzarlo
interamente; sono supportati anche PDF cumulativi oltre 1 GB. I timeout di
inattività sono di un'ora. L'interfaccia mostra l'avanzamento del trasferimento
e la successiva fase di salvataggio sul server.

Il backend riceve il multipart usando lo spool su disco di FastAPI e salva il
PDF a blocchi da 1 MiB in un file temporaneo, pubblicandolo fra le scansioni
solo a copia completata. Occorre spazio libero sia per lo spool temporaneo
del backend sia per il file nella directory dati (circa due volte la
dimensione del PDF durante il salvataggio). Eventuali proxy esterni devono
consentire a loro volta richieste di queste dimensioni. Dopo la modifica
alla configurazione Nginx, ricostruire e riavviare il frontend Docker.

Durante lo smistamento il pulsante **Stop smistamento** invia
`POST /api/sort/{task_id}/cancel`. Il coordinatore verifica la richiesta anche
mentre attende la rasterizzazione e termina e attende l'uscita dei processi
worker prima di comunicare lo stato `Cancelled`. Le pagine già smistate
rimangono disponibili; lo stop non ripristina i file eliminati se era stata
scelta l'opzione di svuotamento iniziale della cartella.

Il formato predefinito è **Automatico (dal PDF)**: le dimensioni fisiche
del CropBox, tenendo conto di UserUnit e di una tolleranza dell'8%, identificano
A4 e A3 in entrambi gli orientamenti, anche nello stesso documento. Per
dimensioni non riconosciute viene richiesto di scegliere manualmente A4 o A3.
Gli override manuali restano disponibili; anche la CLI usa `--paper AUTO`
come predefinito.

Le pagine A3 vengono ritagliate in due direttamente nei worker, una pagina
alla volta, senza creare una copia suddivisa dell'intero PDF. La risoluzione
delle scansioni viene calcolata prima del ritaglio. I worker sono processi
avviati con `spawn`, non initializer di un pool creato dal thread HTTP.
Lo stop invia la terminazione ai loro gruppi di processi e, dopo un'attesa
limitata, forza la chiusura dei processi che non rispondono. Le immagini
smistate sono pubblicate con rinomina atomica solo a scrittura completata.

Il pulsante **Interrompi** compare solo mentre un'operazione è attiva. È
disponibile per generazione, smistamento, correzione automatica, verifica dei QR,
creazione del libretto A3 e preparazione delle mazzette. Il trasferimento dei
PDF di scansione si può annullare prima che inizi il salvataggio sul server.

Durante lo smistamento e la correzione automatica, accanto alla percentuale
compare anche il conteggio degli elementi elaborati sul totale della fase
corrente (ad esempio **37 / 240 · 15%**).

In **Verifica manuale**, seleziona prima la cartella di lavoro per abilitare
**Esami corretti** ed **Esami dubbi (da verificare)**. Le matricole con
trattino, ad esempio `0-12345`, sono distinte da `0`. Se un PDF corretto
in precedenza ha un indice con matricole troncate, occorre rigenerare il
PDF con la correzione automatica; non serve caricare o smistare di nuovo
le scansioni.
Durante il caricamento degli **Esami corretti** o degli **Esami dubbi**
la pagina mostra un indicatore di attesa.

Negli **Esami dubbi**, le scansioni sono mostrate in ordine numerico di
pagina e il selettore **N. domanda** elenca solo le domande segnalate.
Seleziona una domanda per modificare le risposte rilevate con i pallini
a selezione multipla, oppure scegli **In bianco** e salva.
In **Esami corretti**, il campo **Studente ID in esame** suggerisce gli
studenti della cartella cercando per matricola o cognome.
La terza voce, **Studenti senza compito smistato**, elenca per matricola e
nome gli studenti per cui non risulta assegnata alcuna pagina. È separata
dagli **Esami dubbi**, che hanno almeno una pagina smistata da verificare.
L'elenco non è un registro delle assenze.

In **Assegnazione voti** la cartella di lavoro selezionata in alto si
applica a voti, report e analisi. Se esistono già i fogli Excel, viene
mostrato il file più recente di ogni tipo senza rigenerarlo, anche se
ha un nome personalizzato. **Scarica il file voti** e **Scarica il file
report** scaricano i rispettivi fogli dalla cartella selezionata.

Con **Compila elenco studenti** puoi scegliere un elenco `.xlsx` caricato
nella sezione Generazione e creare una copia con la colonna **Voto /30**.
L’abbinamento avviene per matricola esatta: tieni come testo le matricole
con zeri iniziali. Il voto proposto viene moltiplicato per 30 senza
arrotondamento; valori fuori scala o non numerici e matricole senza
corrispondenza sono segnalati, non scritti. Duplicati e valori già presenti
ma diversi bloccano l’esportazione. Prima di pubblicare la copia,
il sistema rilegge l’Excel e verifica ogni coppia matricola–voto.

Il metodo **Funzione Python personalizzata** consente di definire
`assegna_punti(correct, marked, missing, wrong, size)` in un editor con
evidenziazione della sintassi Python e numeri di riga. I primi quattro
argomenti sono gli insiemi delle risposte corrette segnate, di tutte le
risposte segnate, delle risposte corrette mancanti e delle risposte errate
segnate; `size` è il numero totale di opzioni. La funzione restituisce
`(punti, massimo)` per domanda, con valori finiti e un massimo positivo.
Il voto proposto è il rapporto tra le due somme. L’editor supporta un
sottoinsieme di Python per formule (assegnazioni, condizioni, operazioni
aritmetiche, `len`, `min`, `max`, `abs`), senza import, cicli o accesso a
file e rete.

In **Difficoltà delle varianti** puoi confrontare le domande raggruppate
dal generatore (stesso titolo o stesso tag `{topic:#…}` nello stesso
file). Il report ricostruisce i gruppi dalla banca attuale: non usare
indici di file riordinati dopo la generazione senza prima verificarli.
Per variante mostra quante risposte sono state assegnate, valutate o
escluse e la quota completamente corretta o in bianco. Risposte
dubbie e non acquisite sono escluse. Il report, a schermo e in PDF,
spiega la scelta del modello beta-binomiale: la binomiale descrive il
conteggio delle risposte corrette, mentre la Beta rappresenta
l’incertezza sul tasso di successo. Il prior uniforme Beta(1,1)
diventa Beta(k + 1, n - k + 1) dopo k risposte corrette su n valutabili:
a parità di percentuale osservata, un campione più piccolo lascia più
incertezza. Il modello segnala un confronto se è almeno del 95% la
probabilità che una specifica variante sia più difficile di almeno Δ
punti percentuali (predefinito 5, modificabile). La soglia è per
confronto, non un controllo globale dei falsi segnali. Non vengono
confrontate varianti con studenti valutabili in comune.

Se selezioni dal menu un elenco studenti `.xls` o `.xlsx` già caricato,
l’analisi abbina le
matricole e stima lo scarto a parità di corso. Per ogni coppia usa
solo i corsi presenti in entrambe le varianti, con gli stessi pesi
proporzionali alle numerosità sommate delle due varianti. Gli studenti
senza un corso abbinato e quelli dei corsi presenti in una sola
variante non contribuiscono allo scarto aggiustato. Il segnale usa
questo scarto e non controlla per la preparazione individuale.

Il riepilogo delle performance usa la quota di risposte completamente
corrette sulle risposte valutabili, non il voto. Se l’Excel riporta
corso e anno di iscrizione, puoi indicare entrambe le intestazioni:
il riepilogo distingue corso, anni dall’iscrizione e il loro incrocio.
Per gli elenchi `.xls` il modulo propone `CDS COD.` per il corso e
`Anno Freq.` per la coorte. Puoi cambiare o svuotare entrambe le
intestazioni, lasciandone almeno una per usare l’elenco nell’analisi.
Gli anni dall’iscrizione si calcolano sottraendo il primo anno indicato
nell’elenco dal primo anno accademico di riferimento: con `2026/2027`
e `2024/2025` il risultato è 2; 0 indica lo stesso anno accademico.
Il modulo propone un anno di riferimento in base alla data (cambio al
1° ottobre), modificabile per gli appelli di un altro anno accademico.
Anni mancanti, non validi o futuri sono riportati come non disponibili.
La distanza dall’iscrizione è descrittiva:
lo scarto bayesiano è aggiustato per corso, non per coorte.

La sezione bayesiana mostra solo le varianti e i confronti con un segnale.
Per le varianti mostrate, la diagnostica riporta il numero di opzioni
corrette previste e la frequenza di selezione per opzione nell’ordine
originale, ricostruito dalle permutazioni dei singoli compiti.
Il denominatore include i bianchi e indica quante risposte valutabili
sono riconducibili alle opzioni originali. La diagnostica è descrittiva,
non aggiustata per corso, e non modifica il segnale bayesiano.
Se le chiavi ricostruite o il numero di opzioni non sono coerenti,
la distribuzione non viene aggregata.

Con corso e anni dall’iscrizione disponibili si può affiancare la
**regressione logistica bayesiana sperimentale**. Il beta-binomiale resta
il riferimento e non cambia. Per ogni gruppo si stima un modello additivo
con intercetta (prior normale centrato con deviazione standard 2,5) ed
effetti di variante, corso e anzianità (0, 1, 2, 3 o più anni). Gli
effetti di ciascun fattore sommano a zero e sono regolarizzati con
prior normali standard su contrasti ortonormali. Le scale dei prior
sono fisse: non vengono stimate tra gruppi. Non c’è un effetto studente;
il modello non è stimato nei gruppi con risposte valutabili ripetute
dello stesso studente. Le risposte senza corso o anno valido non entrano
nel modello.

Lo scarto logistico resta espresso in punti percentuali: per ciascuna
coppia le predizioni sono mediate solo sulle combinazioni corso × anni
presenti in entrambe, con pesi proporzionali ai conteggi sommati. Il
report mostra la copertura e affianca i due risultati se almeno un
modello segnala la coppia. Per le coppie mostrate e stimabili, pagina e
PDF tracciano lo scarto logistico su una scala da −100 a +100 punti
percentuali: stima, intervallo di credibilità al 95%, zero e soglie ±Δ.
Per ogni combinazione corso × anni osservata in entrambe le varianti
mostrano anche i conteggi A/B, lo scarto stimato nello strato e il suo
intervallo di credibilità. È una diagnostica descrittiva dello stesso
modello additivo, non un test di interazione né un nuovo segnale.
La tabella «Maggiori scarti tra varianti» ordina solo le coppie con
segnale logistico per valore assoluto dello scarto medio aggiustato,
non per difficoltà assoluta delle domande.
Una differenza fra modelli può dipendere
anche dalla diversa popolazione di riferimento, non solo dall’effetto
dell’anzianità. Il calcolo usa 8.192 punti Sobol di importance sampling
attorno alla moda a posteriori; se il fit non converge o il numero
effettivo di campioni è sotto 512, non produce un segnale logistico.

La notazione `P(Variante x più difficile)` indica la probabilità di uno
scarto in quella direzione; `P(Variante x più difficile di almeno Δ pp)`
indica la probabilità usata per la segnalazione.
**Scarica report PDF** apre con una classifica delle coppie con segnale:
usa la logistica se ha segnalazioni, altrimenti il beta-binomiale complessivo.
Include le tabelle della pagina (performance complessive e, se
disponibili, per corso, anzianità e loro incrocio; risultati per variante;
diagnostica delle opzioni; dettaglio logistico per sottogruppo).
La pagina e il PDF affiancano alle tabelle di performance grafici a
barre (scala comune 0–100%) delle risposte completamente corrette per
corso, per anni dall’iscrizione e per anni all’interno di ogni corso.
Ogni barra riporta anche corrette/valutabili; senza risposte valutabili
la percentuale non è disponibile.
Il beta-binomiale complessivo e quello aggiustato per corso sono
etichettati separatamente. La logistica è inclusa se è stimabile almeno
una coppia, anche se non è visualizzata a schermo. L’esportazione
riutilizza i risultati già calcolati.
Il report non modifica i voti.

In caso di interruzione della correzione, vengono fermati anche i processi
che elaborano le pagine. Il database e l'eventuale PDF vengono preparati in
una cartella temporanea e pubblicati a correzione conclusa: arrestare il
lavoro non sostituisce i risultati precedenti. Il pulsante rimane disponibile
anche se si ricarica la pagina durante una correzione.

Le pagine non assegnate a uno studente sono archiviate come PDF singoli
in `inspection/` nella cartella di lavoro. Smista e correggi ne mostra il
numero e un pulsante **Attribuisci le pagine**, che apre in Verifica manuale la
vista **Pagine non assegnate**. L'archivio non viene usato per la correzione
automatica finché le pagine non sono attribuite. Se si sceglie
**Svuota risultati precedenti**, vengono eliminati anche i PDF da ispezionare,
ma non le scansioni originali né le risposte già imputate nel database.
Con **Mantieni e aggiungi** l'archivio rimane disponibile.

Se una metà A3 non restituisce una coppia valida di QR alla prima lettura,
lo smistatore prova a renderizzarla di nuovo a 200 dpi, salvo che la prima
lettura fosse già a 200 dpi. Se il tentativo riesce, viene salvata l'immagine
usata per leggere la coppia; altrimenti la metà resta tra le pagine non assegnate.

Nella vista **Pagine non assegnate** si scorrono le scansioni una alla volta
(per un A3, la metà non assegnata è indicata nel nome). Se necessario, **Ruota
di 180°**: la rotazione è una bozza e viene applicata solo quando si attribuisce
la pagina. Si indica la matricola, selezionandola dall'elenco filtrabile per
matricola o nome; il menu propone solo i numeri di pagina di quello studente
non ancora smistati e mostra le domande che le pagine presenti non coprono.
Con **Attribuisci** la pagina viene resa in PNG alla risoluzione della
scansione, salvata come `matricola-pagina.png` in `sorted/` (senza mai
sovrascrivere una pagina esistente) e la voce dell'archivio viene marcata come
assegnata; il PDF archiviato non viene cancellato. L'operazione è rifiutata se
è in corso una correzione o se per quella scansione esistono già risposte
imputate per un'altra matricola.

Una pagina attribuita il cui QR non è leggibile compare tra gli esami dubbi con
il motivo «QR non leggibile»: il suo intervallo di domande viene dedotto dalle
pagine vicine e le risposte si controllano a mano in Verifica manuale. Le
risposte forzate lì valgono finché la correzione non viene rigenerata; le
imputazioni già salvate nel database restano invece valide e prevalgono sulla
lettura automatica delle sole domande compilate. Dopo aver attribuito le pagine,
**rilanciare la correzione automatica** prima di calcolare i voti. Una domanda
non acquisita non è considerata una risposta lasciata in bianco.

Lo smistamento elabora al massimo due pagine in parallelo per contenere
l'uso di memoria. Se un decoder rileva quattro QR code nella stessa pagina,
l'intero smistamento si arresta: l'interfaccia riporta il file e la pagina
e invita a selezionare **A3** e riavviare. Non viene ripetuto il tentativo
con gli altri decoder né vengono elaborate le pagine rimanenti.

La pagina recupera lo smistamento attivo della cartella da `/api/sort/status`,
anche dopo un ricaricamento. Una disconnessione dello stream degli aggiornamenti
non nasconde il pulsante Stop; lo stream tenta di riconnettersi. Se il backend
è stato riavviato e il task non esiste più, viene segnalato esplicitamente.

### 3.2 Backend per la correzione
Il controller `backend/api/correct.py` gestisce le routine di OpenCV. Dispone di una richiesta propedeutica invocata simultaneamente con lo stato dello smistamento per compilare le check visive sul frontend. Gestisce inoltre la persistenza e la risposta HTTP per calcolare esattamente quanti controlli manuali siano emersi.

## 4. Scelte progettuali

### 4.1 Orchestrazione frontend
L'idea di fondere le due pagine in un'unica interfaccia risolve un problema legato all'esperienza utente, in quanto l'utente non deve ricordarsi la sequenzialità dei passi e non è obbligato a saltare tra le pagine. Il componente implementa una macchina a stati visiva, dove il contenitore della seconda fase rimane trasparente e non interattivo finché le condizioni logiche della prima fase non sono del tutto soddisfatte.

### 4.2 Astrazione della sincronicità
L'implementazione degli eventi trasmessi dal server per entrambe le fasi abbatte il problema dei timeout di rete tradizionali per elaborazioni che, specialmente nel processamento delle immagini su grandi PDF, possono durare parecchi minuti, offrendo al contempo rassicurazione visiva costante tramite l'avanzamento in percentuale.
