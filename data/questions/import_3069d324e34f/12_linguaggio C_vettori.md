# Linguaggio C (vettori)

---

## La seguente funzione deve scambiare il primo e l'ultimo elemento del vettore passato come argomento. Indicare il completamento corretto.

```c
void scambia_estremi (int v[], int dim)
{
   swap (__________________);
   return;
}
```

- [x] &v[0], &v[dim-1]
- [ ] &v[1], &v[dim]
- [ ] v[0], v[dim-1]
- [ ] v[1], v[dim]

---

## La seguente funzione deve inizializzare a zero il vettore passato come argomento. Indicare il completamento corretto.

```c
void inizializza_vettore_a_zero (int v[], int dim)
{
   ___________________________________
   return;
}
```

- [x] for (int i = 0; i < dim; i++)  v[i] = 0;
- [ ] for (int i = 0; i <= dim; i++)  v[i] = 0;
- [ ] v = { 0 };
- [ ] v[dim] = { 0 };
- [ ] V[0 : dim-1] = { 0 };

---

## La seguente funzione deve copiare il vettore v nel vettore w, entrambi passati come argomenti e della medesima dimensione. Indicare il completamento corretto.

```c
void copia_vettore (int v[], int w[], int dim)
{
   ___________________________________
   return;
}
```

- [x] for (int i = 0; i < dim; i++)  w[i] = v[i];
- [ ] for (int i = 0; i <= dim; i++)  w[i] = v[i];
- [ ] w = v;
- [ ] w[dim] = v[dim];
- [ ] w[0 : dim-1] = v[0 : dim-1];

---


