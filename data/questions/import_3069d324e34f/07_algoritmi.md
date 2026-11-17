# Algoritmi 

---

## Il seguente segmento di codice deve calcolare l'elevazione a potenza $y = x^n$ mediante moltiplicazioni successive. Si indichi la sostituzione corretta delle due istruzioni contrassegnate da $\blacklozenge$ e $\CIRCLE$. {topic:#alg-01}

```
cnt <- 0;
y <- 1;
while ( %*$\blacklozenge$*) ) 
{
  %*$\CIRCLE$*)
  cnt <- cnt + 1;
}
```


- [x] $\blacklozenge$: `cnt < n`  $\CIRCLE$: `y <- y * x;`
- [ ] $\blacklozenge$: `cnt < n`  $\CIRCLE$: `y <- y * (x + 1);`
- [ ] $\blacklozenge$: `cnt <= n` $\CIRCLE$: `y <- y * (x - 1);`
- [ ] $\blacklozenge$: `cnt > n`  $\CIRCLE$: `y <- y * x;`
- [ ] $\blacklozenge$: `cnt > n`  $\CIRCLE$: `y <- y * (x + 1);`
- [ ] $\blacklozenge$: `cnt >= n` $\CIRCLE$: `y <- y * (x - 1);`

---

## Il seguente segmento di codice deve calcolare la moltiplicazione $y = x \cdot n$ mediante somme successive. Si indichi la sostituzione corretta delle due istruzioni contrassegnate da $\blacklozenge$ e $\CIRCLE$. {topic:#alg-01}

```
cnt <- 0;
y <- 0;
while ( %*$\blacklozenge$*) )
{
  %*$\CIRCLE$*)
  cnt <- cnt + 1;
}
```

- [x] $\blacklozenge$: `cnt < n`  $\CIRCLE$: `y <- y + x;`
- [ ] $\blacklozenge$: `cnt < n`  $\CIRCLE$: `y <- y + (x + 1);`
- [ ] $\blacklozenge$: `cnt <= n` $\CIRCLE$: `y <- y + (x - 1);`
- [ ] $\blacklozenge$: `cnt > n`  $\CIRCLE$: `y <- y + x;`
- [ ] $\blacklozenge$: `cnt > n`  $\CIRCLE$: `y <- y + (x + 1);`
- [ ] $\blacklozenge$: `cnt >= n` $\CIRCLE$: `y <- y + (x - 1);`

---

## Il seguente segmento di codice deve calcolare il quoziente della divisione intera $y = x / n$ mediante sottrazioni successive. Si indichi la sostituzione corretta delle due istruzioni contrassegnate da $\blacklozenge$ e $\CIRCLE$. {topic:#alg-01}

```
y <- 0;
t <- x;
while ( %*$\blacklozenge$*) )
{
  %*$\CIRCLE$*)
  y <- y + 1;
}
```

- [x] $\blacklozenge$: `t >= n`  $\CIRCLE$: `t <- t - n;`
- [ ] $\blacklozenge$: `t > x`   $\CIRCLE$: `t <- t - n;`
- [ ] $\blacklozenge$: `t >= n`  $\CIRCLE$: `t <- t - 1;`
- [ ] $\blacklozenge$: `t > n`   $\CIRCLE$: `t <- t - 1;`
- [ ] $\blacklozenge$: `t <= x`  $\CIRCLE$: `t <- t - n;`
- [ ] $\blacklozenge$: `t <= n`  $\CIRCLE$: `t <- t - 1;`

---

## Il seguente segmento di codice deve calcolare il resto della divisione intera $r = x \bmod n$ mediante sottrazioni successive. Si indichi la sostituzione corretta delle due istruzioni contrassegnate da $\blacklozenge$ e $\CIRCLE$. {topic:#alg-01}

```
r <- x;
while ( %*$\blacklozenge$*) )
{
  %*$\CIRCLE$*)
}
```

- [x] $\blacklozenge$: `r >= n`  $\CIRCLE$: `r <- r - n;`
- [ ] $\blacklozenge$: `r > x`   $\CIRCLE$: `r <- r - n;`
- [ ] $\blacklozenge$: `r >= n`  $\CIRCLE$: `r <- r - 1;`
- [ ] $\blacklozenge$: `r > n`   $\CIRCLE$: `r <- r - 1;`
- [ ] $\blacklozenge$: `r <= x`  $\CIRCLE$: `r <- r - n;`
- [ ] $\blacklozenge$: `r <= n`  $\CIRCLE$: `r <- r - 1;`

---

## Il seguente segmento di codice deve calcolare il primo e il secondo massimo di una sequenza di almeno due valori, contando anche le ripetizioni. {topic:#alg-02}

Si supponga che i primi due valori siano già stati letti e che `primo_massimo` e `secondo_massimo` contengano rispettivamente il maggiore e il minore di questi due valori. Il ciclo deve elaborare i valori rimanenti della sequenza.

Si indichi la versione corretta.

```latex-inline
\footnotesize
\begin{tabular}{l|l}
\hline
\textbf{\large A} &
\textbf{\large B} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  else
  {
     if (valore_corrente > secondo_massimo)
     {
       secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
     }
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
  }
  else
  {
     if (valore_corrente > secondo_massimo)
     {
       secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
     }
  }
}
\end{lstlisting} \\
\hline
\textbf{\large C} &
\textbf{\large D} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
  }
  if (valore_corrente > secondo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  if (valore_corrente > secondo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} \\
\hline
\end{tabular}
\normalsize
```

1) [x] versione A
2) [ ] versione B
3) [ ] versione C
4) [ ] versione D
5) [ ] nessuna delle versioni è corretta

---

## Il seguente segmento di codice deve calcolare il primo e il secondo massimo di una sequenza di almeno due valori, contando anche le ripetizioni. {topic:#alg-02}

Si supponga che i primi due valori siano già stati letti e che `primo_massimo` e `secondo_massimo` contengano rispettivamente il maggiore e il minore di questi due valori. Il ciclo deve elaborare i valori rimanenti della sequenza.

Si indichi la versione corretta.

```latex-inline
\footnotesize
\begin{tabular}{l|l}
\hline
\textbf{\large A} &
\textbf{\large B} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
  }
  if (valore_corrente > secondo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  if (valore_corrente > secondo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} \\
\hline
\textbf{\large C} &
\textbf{\large D} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  else
  {
    if (valore_corrente > secondo_massimo)
    {
      secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente > primo_massimo)
  {
    primo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_massimo(*@ $\leftarrow$ @*)primo_massimo;
  }
  else
  {
    if (valore_corrente > secondo_massimo)
    {
      secondo_massimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} \\
\hline
\end{tabular}
\normalsize
```

1) [ ] versione A
2) [ ] versione B
3) [x] versione C
4) [ ] versione D
5) [ ] nessuna delle versioni è corretta

---

## Il seguente segmento di codice deve calcolare il primo e il secondo minimo di una sequenza di almeno due valori, contando anche le ripetizioni. {topic:#alg-02}

Si supponga che i primi due valori siano già stati letti e che `primo_minimo` e `secondo_minimo` contengano rispettivamente il minore e il maggiore di questi due valori. Il ciclo deve elaborare i valori rimanenti della sequenza.

Si indichi la versione corretta.

```latex-inline
\footnotesize
\begin{tabular}{l|l}
\hline
\textbf{\large A} &
\textbf{\large B} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  else
  {
    if (valore_corrente < secondo_minimo)
    {
      secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
  }
  else
  {
    if (valore_corrente < secondo_minimo)
    {
      secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} \\
\hline
\textbf{\large C} &
\textbf{\large D} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  if (valore_corrente < secondo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
  }
  if (valore_corrente < secondo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} \\
\hline
\end{tabular}
\normalsize
```

1) [x] versione A
2) [ ] versione B
3) [ ] versione C
4) [ ] versione D
5) [ ] nessuna delle versioni è corretta

---

## Il seguente segmento di codice deve calcolare il primo e il secondo minimo di una sequenza di almeno due valori, contando anche le ripetizioni. {topic:#alg-02}

Si supponga che i primi due valori siano già stati letti e che `primo_minimo` e `secondo_minimo` contengano rispettivamente il minore e il maggiore di questi due valori. Il ciclo deve elaborare i valori rimanenti della sequenza.

Si indichi la versione corretta.

```latex-inline
\footnotesize
\begin{tabular}{l|l}
\hline
\textbf{\large A} &
\textbf{\large B} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  if (valore_corrente < secondo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
  }
  if (valore_corrente < secondo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
}
\end{lstlisting} \\
\hline
\textbf{\large C} &
\textbf{\large D} \\
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
  }
  else
  {
    if (valore_corrente < secondo_minimo)
    {
      secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} &
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (ci sono ancora valori)
{
  leggi il nuovo valore corrente;
  if (valore_corrente < primo_minimo)
  {
    primo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    secondo_minimo(*@ $\leftarrow$ @*)primo_minimo;
  }
  else
  {
    if (valore_corrente < secondo_minimo)
    {
      secondo_minimo(*@ $\leftarrow$ @*)valore_corrente;
    }
  }
}
\end{lstlisting} \\
\hline
\end{tabular}
\normalsize
```

1) [ ] versione A
2) [ ] versione B
3) [x] versione C
4) [ ] versione D
5) [ ] nessuna delle versioni è corretta

---

## Il seguente schema calcola correttamente la somma dei primi $n$ numeri interi? {topic:#alg-03}

```
somma <- 0;
i <- 1;
while (i <= n)
{
   somma <- somma + i;
   i <- i + 1;
}
```

- [x] Sì, lo schema è corretto
- [ ] No, manca l'inizializzazione di `i`
- [ ] No, il ciclo dovrebbe terminare quando `i < n`
- [ ] No, l'operazione `somma <- somma + i` dovrebbe essere `somma <- somma - i`

---

## Il seguente schema calcola correttamente il prodotto dei primi $n$ numeri interi positivi? {topic:#alg-03}

```
prodotto <- 1;
i <- 1;
while (i <= n)
{
   prodotto <- prodotto * i;
   i <- i + 1;
}
```

- [x] Sì, lo schema è corretto
- [ ] No, `prodotto` dovrebbe essere inizializzato a 0
- [ ] No, il ciclo dovrebbe terminare quando `i < n`
- [ ] No, l'operazione `prodotto <- prodotto * i` dovrebbe essere `prodotto <- prodotto + i`

---

## Il seguente schema verifica correttamente se un numero $x$ è pari? {topic:#alg-03}

```
if (x % 2 == 0)
{
   // Il numero è pari
}
else
{
   // Il numero è dispari
}
```

- [x] Sì, lo schema è corretto
- [ ] No, la condizione dovrebbe essere `x % 2 != 0`
- [ ] No, `x` deve essere positivo per funzionare
- [ ] No, lo schema non considera i numeri negativi

---

## Il seguente schema determina correttamente se un numero $anno$ rappresentante un anno è bisestile? {topic:#alg-03}

```
if ( ( (anno % 4 == 0) && (anno % 100 != 0) ) || (anno % 400 == 0) )
{
   is_bisestile <- true;
}
else
{
   is_bisestile <- false;
}
```

- [x] Sì, lo schema è corretto
- [ ] No, dovrebbe essere `anno % 4 != 0`
- [ ] No, dovrebbe essere `anno % 400 != 0`
- [ ] No, dovrebbe essere `anno % 100 == 0`

