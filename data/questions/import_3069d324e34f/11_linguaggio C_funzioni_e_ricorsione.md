# Linguaggio C (funzioni e ricorsione)

---

## La seguente funzione calcola ricorsivamente il fattoriale di n. Indicare quali espressioni la completano correttamente. {topic:#funzioni-ricorsione-01}

```c
int fattoriale (int n)
{
   if (n == 0)
      return ____________ (A);
   else
      return ____________ (B);
}
```

- [x] (A): 1, (B): n * fattoriale (n-1)
- [ ] (A): n, (B): fattoriale (n-1)
- [ ] (A): n * fattoriale (n-1), (B): 1
- [ ] (A): fattoriale (n-1), (B): n

---

## La seguente funzione calcola ricorsivamente il termine n della successione di Fibonacci. Indicare quali espressioni la completano correttamente. {topic:#funzioni-ricorsione-01}

```c
int fibonacci (int n)
{
   if (n == 0)
      return 0;
   else if (n == 1)
      return 1;
   else
      return _______________________;
}
```

- [x] fibonacci (n-1) + fibonacci (n-2)
- [ ] (n-1) * (n-2)
- [ ] (n-1) * fibonacci (n-2)
- [ ] (n-2) * fibonacci (n-1)

---

