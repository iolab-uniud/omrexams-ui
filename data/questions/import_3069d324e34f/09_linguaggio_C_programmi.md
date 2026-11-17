# Linguaggio C (programmi)

---

## Un programmatore distratto doveva scrivere nel seguente frammento di codice `if (a == l)` (“elle”) e invece ha scritto `if (a = 1)` (“uno”, con un solo uguale): {topic:#c-01}

```c
a = 5;
if (a = 1)
   b = a++;
```

Che valori assumono, di conseguenza, le variabili a e b al termine dell'esecuzione del frammento di codice?

- [x] 2 e 1
- [ ] entrambe 2 
- [ ] a=5 e b un valore casuale in quanto non inizializzata
- [ ] 6 e 5
- [ ] entrambe 6


---

## Un programmatore distratto doveva scrivere nel seguente frammento di codice `if (a == O)` (“o” maiuscola) e invece ha scritto `if (a = 0)` (“zero”, con un solo uguale): {topic:#c-01}

```c
a = 5;
if (a = 0)
   b = a++;
```

Che valori assumono, di conseguenza, le variabili a e b al termine dell'esecuzione del frammento di codice? 

- [ ] 1 e 0
- [ ] entrambe 1 
- [x] a=0 e b non viene modificata
- [ ] 6 e 5
- [ ] entrambe 6

---

## Qual è l'effetto dell'istruzione `printf("%d", 'A');` in C? {topic:#c-03}

- [x] Stampa il valore del codice ASCII del carattere 'A'
- [ ] Stampa il carattere 'A'
- [ ] Stampa un valore casuale
- [ ] Stampa 0
- [ ] Genera un errore di compilazione

---

## Cosa viene stampato dal seguente codice? {topic:#c-03}

```c
int a = 2;
if (a = 0)
   printf("Zero");
else
   printf("Non-zero");
```

- [x] "Non-zero"
- [ ] "Zero"
- [ ] Nessun output
- [ ] Errore di compilazione
- [ ] Comportamento indefinito

---
