# Linguaggio C (funzioni e puntatori)

---

## Che valori restituisce la funzione f? {topic:#funzioni-puntatori-01}

```c
int f (int *pz)
{
   *pz = 10;
   return (*pz)++;
}
```

- [x] 10 come valore di ritorno, 11 nella variabile passata *by reference*
- [ ] 11 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 11 come valore di ritorno, 11 nella variabile passata *by reference*
- [ ] 10 come valore di ritorno, 10 nella variabile passata *by reference*

---

## Che valori restituisce la funzione g? {topic:#funzioni-puntatori-01}

```c
int g (int *pz)
{
   *pz = 10;
   return (*pz)--;
}
```

- [x] 10 come valore di ritorno, 9 nella variabile passata *by reference*
- [ ] 9 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 9 come valore di ritorno, 9 nella variabile passata *by reference*
- [ ] 10 come valore di ritorno, 10 nella variabile passata *by reference*

---

## Che valori restituisce la funzione h? {topic:#funzioni-puntatori-02}

```c
int h (int *pz)
{
   return (*pz) += 5;
}
```

- [x] Il valore incrementato di 5, con `*pz` aggiornato al nuovo valore
- [ ] Il valore originale di `*pz`, senza alcuna modifica
- [ ] Il valore incrementato di 5, con `*pz` rimasto invariato
- [ ] Un valore casuale, con `*pz` non modificato

---

## Che valori restituisce la funzione k? {topic:#funzioni-puntatori-02}

```c
int k (int *pz)
{
   int temp = *pz;
   *pz *= 2;
   return temp;
}
```

- [x] Il valore originale di `*pz` come valore di ritorno, `*pz` raddoppiato
- [ ] Il valore raddoppiato di `*pz` come valore di ritorno, `*pz` invariato
- [ ] Il valore originale di `*pz` come valore di ritorno, `*pz` rimasto invariato
- [ ] Un valore casuale come valore di ritorno, `*pz` raddoppiato

---

## Cosa stampa il seguente codice? {topic:#funzioni-puntatori-04}

```c
void printVal(int *p)
{
   *p += 2;
   printf("%d\n", *p);
}

int main()
{
   int x = 5;
   printVal(&x);
   printf("%d\n", x);
   return 0;
}
```

- [x] 7 e 7
- [ ] 7 e 5
- [ ] 5 e 7
- [ ] 5 e 5

---

## Cosa stampa il seguente codice? {topic:#funzioni-puntatori-04}

```c
int modify (int *p)
{
   *p = 20;
   return *p;
}

int main()
{
   int val = 15;
   printf("%d\n", modify(&val));
   printf("%d\n", val);
   return 0;
}
```

- [x] 20 e 20
- [ ] 20 e 15
- [ ] 15 e 20
- [ ] 15 e 15

---

## Che valori restituisce la funzione m? {topic:#funzioni-puntatori-02}

```c
int m (int *pz)
{
   (*pz)--;
   return (*pz);
}
```

- [x] Il valore decrementato di `*pz`, con `*pz` aggiornato
- [ ] Il valore originale di `*pz`, con `*pz` rimasto invariato
- [ ] Il valore decrementato di `*pz`, ma `*pz` non modificato
- [ ] Un valore casuale, con `*pz` non modificato

---

## Che valori restituisce la funzione h? {topic:#funzioni-puntatori-02}
 
```c
int h (int *pz)
{
   *pz = 5;
   return ++(*pz);
}
```
 
- [x] 6 come valore di ritorno, 6 nella variabile passata *by reference*
- [ ] 5 come valore di ritorno, 6 nella variabile passata *by reference*
- [ ] 6 come valore di ritorno, 5 nella variabile passata *by reference*
- [ ] 5 come valore di ritorno, 5 nella variabile passata *by reference*
 
---
 
## Che valori restituisce la funzione i? {topic:#funzioni-puntatori-02}
 
```c
int i (int *pz)
{
   *pz = 7;
   return *pz += 3;
}
```
 
- [x] 10 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 7 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 10 come valore di ritorno, 7 nella variabile passata *by reference*
- [ ] 3 come valore di ritorno, 10 nella variabile passata *by reference*
 
---
 
## Che valori restituisce la funzione j? {topic:#funzioni-puntatori-02}
 
```c
int j (int *pz)
{
   *pz = 15;
   return --(*pz);
}
```
 
- [x] 14 come valore di ritorno, 14 nella variabile passata *by reference*
- [ ] 15 come valore di ritorno, 14 nella variabile passata *by reference*
- [ ] 14 come valore di ritorno, 15 nella variabile passata *by reference*
- [ ] 15 come valore di ritorno, 15 nella variabile passata *by reference*
 
---
 
## Che valori restituisce la funzione k? {topic:#funzioni-puntatori-02}
 
```c
int k (int *pz)
{
   *pz = 20;
   return *pz /= 2;
}
```
 
- [x] 10 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 20 come valore di ritorno, 10 nella variabile passata *by reference*
- [ ] 10 come valore di ritorno, 20 nella variabile passata *by reference*
- [ ] 5 come valore di ritorno, 10 nella variabile passata *by reference*
 
---
 
## Che valori restituisce la funzione l? {topic:#funzioni-puntatori-02}
 
```c
int l (int *pz)
{
   *pz = 8;
   return *pz *= 3;
}
```
 
- [x] 24 come valore di ritorno, 24 nella variabile passata *by reference*
- [ ] 8 come valore di ritorno, 24 nella variabile passata *by reference*
- [ ] 24 come valore di ritorno, 8 nella variabile passata *by reference*
- [ ] 3 come valore di ritorno, 24 nella variabile passata *by reference*
 