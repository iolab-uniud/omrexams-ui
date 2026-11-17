# Programmazione strutturata 

---

## Dette A, B, C, ecc. le condizioni e istruzioni rappresentate nel seguente diagramma di flusso, si indichi la corretta traduzione in forma testuale: {topic:#ps-01}

![width=4.5cm](import_3069d324e34f/fig_programmazione_strutturata_01.pdf)

```latex-inline
\footnotesize % Set the font size to tiny
\begin{tabular}{c|c|c|c|c}
\textbf{Traduzione ♥} & \textbf{Traduzione ♦} & \textbf{Traduzione ◼️} & \textbf{Traduzione ♣} & \textbf{Traduzione ★} \\
\hline
\begin{minipage}[t]{0.16\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  while (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
}
C;
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.16\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  if (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
}
C;
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.16\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  if (B) 
  {
      D;
  } 
  else 
  {
      E;
  }
}
else
{
  C;
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.16\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
if (A) 
{
  while (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
} 
else 
{
  C;
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.16\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  while (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
}
else 
{
  C;
}
\end{lstlisting}
\end{minipage} \\
\end{tabular}
\normalsize
```

- [ ] traduzione ♥
- [x] traduzione ♦
- [ ] traduzione ◼️
- [ ] traduzione ♣
- [ ] traduzione ★
- [ ] Il diagramma di flusso non è strutturato e quindi non può essere tradotto in forma testuale

---

## Dette A, B, C, ecc. le condizioni e istruzioni rappresentate nel seguente diagramma di flusso, si indichi la corretta traduzione in forma testuale: {topic:#ps-01}

![width=4.5cm](import_3069d324e34f/fig_programmazione_strutturata_02.pdf)

```latex-inline
\footnotesize
\begin{tabular}{c|c|c|c}
\hline
\textbf{Traduzione ♥} & \textbf{Traduzione ♦} & \textbf{Traduzione ◼️} & \textbf{Traduzione ♣} \\
\hline
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  C;
}
if (B) 
{
  D;
} 
else 
{
  E;
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  C;
} 
else 
{
  if (B) 
  {
    E;
  } else 
  {
    D;
  }
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
do 
{
  while (A) 
  {
    C;
  } 
}
else 
{
  if (B) 
  {
    E;
  } else 
  {
    D;
  }
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
if (A) 
{
  C;
} 
else 
{
  while (B) 
  {
    E;
  } 
  else 
  {
    D;
  }
}
\end{lstlisting}
\end{minipage} \\
\end{tabular}
\normalsize
```

- [x] traduzione ♥
- [ ] traduzione ♦
- [ ] traduzione ◼️
- [ ] traduzione ♣
- [ ] Il diagramma di flusso non è strutturato e quindi non può essere tradotto in forma testuale

---

## Dette A, B, C, ecc. le condizioni e istruzioni rappresentate nel seguente diagramma di flusso, si indichi la corretta traduzione in forma testuale: {topic:#ps-01}


![width=4.5cm](import_3069d324e34f/fig_programmazione_strutturata_03.pdf)

```latex-inline
\footnotesize
\begin{tabular}{c|c|c|c}
\textbf{Traduzione ♥} & \textbf{Traduzione ♦} & \textbf{Traduzione ◼️} & \textbf{Traduzione ♣} \\
\hline
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  C;
} 
else 
{
  while (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
if (A) 
{
  C;
} 
else 
{
  if (B) 
  {
    D;
  } 
  else 
  {
    E;
  }
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  C;
}
if (B) 
{
  D;
} 
else 
{
  E;
}
\end{lstlisting}
\end{minipage} &
\begin{minipage}[t]{0.18\textwidth}
\begin{lstlisting}[basicstyle=\ttfamily\footnotesize,escapeinside={(*@}{@*)},tabsize=1,columns=fullflexible]
while (A) 
{
  C;
}
while (B) 
{
  D;
}
E;
\end{lstlisting}
\end{minipage} \\
\end{tabular}
\normalsize
```

- [ ] traduzione ♥
- [ ] traduzione ♦
- [ ] traduzione ◼️
- [x] traduzione ♣
- [ ] Il diagramma di flusso non è strutturato e quindi non può essere tradotto in forma testuale

---

## Il ciclo `while`: {topic:#ps-02}

- [ ] ripete un blocco di istruzioni finché la condizione non diventa vera
- [x] ripete un blocco di istruzioni finché la condizione non diventa falsa
- [ ] ripete un blocco di istruzioni finché l'`if` al suo interno non diventa vero
- [ ] ripete un blocco di istruzioni un numero fissato di volte

---

## Il ciclo `do-while`: {topic:#ps-02}

- [ ] ripete un blocco di istruzioni finché la condizione non diventa vera
- [x] ripete un blocco di istruzioni finché la condizione non diventa falsa
- [ ] ripete un blocco di istruzioni finché l'`if` al suo interno non diventa vero
- [ ] esegue un blocco di istruzioni solo una volta, indipendentemente dalla condizione

---

## Il costrutto `if`: {topic:#ps-02}

- [ ] richiede sempre la presenza del costrutto `else`
- [ ] esegue le istruzioni del ramo `else` se la condizione è vera al momento della valutazione della condizione dell'`if`
- [x] esegue le istruzioni del ramo `else` se la condizione è falsa al momento della valutazione della condizione dell'`if`
- [ ] esegue le istruzioni del ramo `else` se la condizione è vera al momento della valutazione della condizione dell'`if` oppure diventa falsa durante l'esecuzione delle istruzioni del ramo "vero"

---

## L'istruzione `while (0);` {topic:#ps-02}

- [ ] è un ciclo infinito
- [x] non esegue nulla
- [ ] contiene un errore sintattico
- [ ] contiene un errore lessicale
- [ ] è rifiutata dal compilatore

---

## L'istruzione `while (1);` {topic:#ps-02}

- [x] è un ciclo infinito
- [ ] non esegue nulla
- [ ] contiene un errore sintattico
- [ ] contiene un errore lessicale
- [ ] è rifiutata dal compilatore

---

## Il ciclo `for` in C:  {topic:#ps-03}

- [ ] esegue sempre il corpo del ciclo almeno una volta
- [ ] effettua il primo controllo della condizione dopo la prima esecuzione del corpo
- [x] consente di specificare l'inizializzazione, la condizione e l'aggiornamento
- [ ] termina sempre dopo un numero fisso di iterazioni
- [ ] non può contenere degli `if` all'interno del corpo del ciclo

---
