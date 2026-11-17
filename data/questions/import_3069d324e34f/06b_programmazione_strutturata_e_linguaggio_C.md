# Programmazione strutturata e linguaggio C

---

## Quale delle seguenti istruzioni è equivalente a `for (i = 0; i < 10; i++) { /* istruzioni */ }`? {topic:#ps-03}

- [ ] `while (i <= 10) i++;`
- [x] `i = 0; while (i < 10) { /* istruzioni */ i++; }`
- [ ] `do { i++; } while (i < 10);`
- [ ] `i = 1; while (i < 10) { /* istruzioni */ }`
- [ ] `i = 10; while (i > 0) { /* istruzioni */ }`

---

## Qual è l'output del seguente codice in C? {topic:#ps-04}

```c
int i = 0;
do {
    printf("%d ", i);
    i++;
} while (i < 3);
```


- [ ] `1 2 3`
- [x] `0 1 2`
- [ ] `0 1 2 3`
- [ ] `0 0 1 2`
- [ ] Nessun output, il codice ha un errore

---

## Qual è l'output del seguente codice in C? {topic:#ps-04}

```c
int i;
for (i = 0; i < 3; i++)
    printf("%d ", i);
```


- [ ] `1 2 3`
- [x] `0 1 2`
- [ ] `0 1 2 3`
- [ ] `0 0 1 2`
- [ ] Nessun output, il codice ha un errore

