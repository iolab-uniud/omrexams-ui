export function flaggedDifficultyGroups(groups) {
  return groups.flatMap(group => {
    const comparisons = group.comparisons.filter(pair => pair.status === 'anomaly');
    if (!comparisons.length) return [];
    const flagged = new Set(comparisons.flatMap(({ a, b }) => [a, b]));
    return [{ ...group, comparisons, variants: group.variants.filter(row => flagged.has(row.index)) }];
  });
}

const percent = new Intl.NumberFormat('it', { style: 'percent', maximumFractionDigits: 1 });
const decimal = new Intl.NumberFormat('it', { maximumFractionDigits: 1 });
const points = value => decimal.format(value * 100);
const dimensions = { course: 'Corso', cohort: 'Anni dall’iscrizione' };

export const optionDiagnosticsNote = 'Le lettere seguono l’ordine originale delle opzioni, non quello stampato. Il denominatore include i bianchi, ma non le risposte valutabili che non si possono ricondurre alle opzioni originali. Si possono segnare più opzioni, quindi le percentuali non sommano necessariamente al 100%.';

export function optionDiagnosticsSummary(row) {
  const data = row.option_diagnostics;
  if (data?.status !== 'ok') {
    return { expected: '—', coverage: '—', choices: data?.status === 'inconsistent'
      ? 'Chiavi o numero di opzioni non coerenti tra i compiti.'
      : 'Ordine originale delle opzioni non disponibile.' };
  }
  return {
    expected: `${data.correct_options}/${data.options.length}`,
    coverage: `${data.counted}/${row.evaluated}`,
    choices: data.counted ? data.options.map(({ label, expected, marked }) =>
      `${label}${expected ? ' (corretta)' : ''}: ${marked} (${percent.format(marked / data.counted)})`
    ).join('; ') : 'Nessuna risposta valutabile riconducibile alle opzioni originali.',
  };
}

export function yearsSinceEnrollmentNote(year) {
  return `Anno accademico di riferimento: ${year}/${year + 1}. Anni dall’iscrizione = ${year} meno il primo anno indicato nell’elenco. Zero indica lo stesso anno accademico.`;
}

export const betaBinomialExplanation = [
  'Per ogni variante, una risposta valutabile è completamente corretta oppure no. La binomiale descrive il numero di risposte completamente corrette dato il totale valutabile e una probabilità di successo sconosciuta. La distribuzione Beta rappresenta l’incertezza su questa probabilità, compresa tra 0 e 1.',
  'Prima di osservare le risposte usiamo una Beta(1,1), uniforme tra 0 e 1. Dopo aver osservato k risposte corrette su n valutabili, la distribuzione aggiornata è Beta(k + 1, n - k + 1). Per esempio, 6/10 e 60/100 danno entrambi il 60% osservato, ma 6/10 lascia più incertezza.',
  'Confrontare le due distribuzioni permette di stimare direttamente la probabilità che una variante abbia un tasso di risposte corrette più basso, e che lo scarto raggiunga la soglia di rilevanza. Il segnale suggerisce una verifica: non dimostra che sia stata la variante a causare lo scarto.',
];

export function performanceLabel(fields, labels) {
  if (!fields.length) return 'Complessivo';
  return fields.map((field, i) => labels
    ? `${dimensions[field]}: ${labels[i] ?? 'non disponibile'}`
    : dimensions[field]).join(' × ');
}

export const performanceChartTitle = 'Risposte completamente corrette (%)';

export function performanceChartGroups({ dimensions: fields, rows }) {
  const courseIndex = fields.indexOf('course');
  const yearsIndex = fields.indexOf('cohort');
  if (courseIndex < 0 && yearsIndex < 0) return [];
  const groups = new Map();
  for (const row of rows) {
    const course = row.labels[courseIndex];
    const facet = courseIndex >= 0 && yearsIndex >= 0 ? performanceLabel(['course'], [course]) : '';
    const field = yearsIndex >= 0 ? 'cohort' : 'course';
    const value = row.labels[yearsIndex >= 0 ? yearsIndex : courseIndex];
    const fraction = row.evaluated ? row.correct / row.evaluated : null;
    if (!groups.has(facet)) groups.set(facet, []);
    groups.get(facet).push({
      label: performanceLabel([field], [value]),
      fraction,
      result: fraction == null ? 'Non disponibile (0 valutabili)' : `${percent.format(fraction)} (${row.correct}/${row.evaluated})`,
    });
  }
  return [...groups].map(([label, bars]) => ({ label, bars }));
}

export function difficultyEvidence(pair, delta) {
  const harderA = pair.harder === pair.a;
  const harder = harderA ? pair.prob_a_harder : pair.prob_b_harder;
  const beyond = harderA ? pair.prob_a_beyond_delta : pair.prob_b_beyond_delta;
  return `${pair.a} vs ${pair.b}: scarto A - B ${points(pair.gap)} pp (ICr 95% da ${
    points(pair.interval[0])
  } a ${points(pair.interval[1])} pp). P(Variante ${pair.harder} più difficile) = ${percent.format(harder)}; P(Variante ${pair.harder} più difficile di almeno ${
    delta.toLocaleString('it')
  } pp) = ${percent.format(beyond)}.`;
}

export const logisticNote = 'Modello sperimentale: una regressione per gruppo, con effetti regolarizzati di variante, corso e anni dall’iscrizione (0, 1, 2, 3 o più). Per ogni coppia, le predizioni sono mediate con gli stessi pesi sulle combinazioni corso × anni presenti in entrambe le varianti. I dati senza corso o anno non entrano nella regressione. Numerosità e popolazione possono quindi differire da quelle del beta-binomiale. Nessun effetto individuale dello studente.';
export const logisticPlotNote = 'Scarto aggiustato A - B: punto = stima; segmento = intervallo di credibilità al 95%; linee arancioni = soglie ±Δ. A sinistra di zero A ha una probabilità di risposta corretta più bassa; a destra, B.';
export const logisticStrataNote = 'Solo combinazioni osservate in entrambe le varianti. Le stime sono descrittive: nel modello senza interazioni lo scarto in punti percentuali può variare con il tasso di partenza, ma non dimostra che una variante penalizzi un sottogruppo più di un altro.';
export const logisticRankingNote = 'Solo coppie con segnale logistico, ordinate per valore assoluto dello scarto medio stimato. È una classifica delle differenze tra varianti, non della difficoltà assoluta delle domande.';
export const logisticRankingHeaders = ['Gruppo e coppia', 'Variante più difficile', 'Scarto A - B e ICr 95%', 'P(oltre delta)', 'Risposte A/B'];

function rankedContrasts(groups, logistic = false) {
  return groups.flatMap(group => group.comparisons
    .map(pair => ({ file: group.file, title: group.title, a: pair.a, b: pair.b, fit: logistic ? pair.estimate : pair }))
    .filter(({ fit }) => fit?.status === 'anomaly'))
    .sort((a, b) => Math.abs(b.fit.gap) - Math.abs(a.fit.gap)
      || a.file.localeCompare(b.file, 'it') || a.a - b.a || a.b - b.b)
    .map(({ file, title, a, b, fit }) => ({
      key: JSON.stringify([file, a, b]),
      cells: [
        `${title} (${file}) · ${a} vs ${b}`, String(fit.harder), logisticGapLabel(fit),
        percent.format(fit.harder === a ? fit.prob_a_beyond_delta : fit.prob_b_beyond_delta),
        ...(logistic ? [`${fit.shared_n_a}/${fit.shared_n_b}`] : []),
      ],
    }));
}

export function logisticStratumLabel({ course, years }) {
  return `Corso ${course} · ${years === 3 ? '3 o più anni' : years === 1 ? '1 anno' : `${years} anni`}`;
}

export function logisticGapLabel({ gap, interval }) {
  return `${points(gap)} pp (ICr 95% da ${points(interval[0])} a ${points(interval[1])} pp)`;
}

export function logisticReport(report) {
  const unavailable = {};
  const reasons = {
    missing_covariates: 'corso o anzianità mancanti',
    no_joint_support: 'nessuna combinazione corso × anni in comune',
    numerical_uncertainty: 'precisione numerica insufficiente',
    overlap: 'risposte ripetute dello stesso studente nel gruppo',
    insufficient: 'risposte valutabili insufficienti',
    no_shared_courses: 'nessun corso in comune',
  };
  let estimated = 0;
  const groups = report.groups.flatMap(group => {
    const comparisons = group.comparisons.filter(pair => {
      const status = pair.logistic?.status;
      if (['anomaly', 'no_signal'].includes(status)) estimated++;
      else if (status) unavailable[status] = (unavailable[status] || 0) + 1;
      return pair.status === 'anomaly' || status === 'anomaly';
    }).map(pair => {
      const describe = (fit) => ['anomaly', 'no_signal'].includes(fit?.status)
        ? `${fit.status === 'anomaly' ? 'Segnale' : 'Nessun segnale'}. ${difficultyEvidence({ ...fit, a: pair.a, b: pair.b }, report.delta_pp)}`
        : `Non stimato: ${reasons[fit?.status] || 'dati insufficienti'}.`;
      const fit = pair.logistic;
      const coverage = fit?.shared_strata
        ? `Combinazioni in comune: ${fit.shared_strata}. Risposte negli strati comuni A/B: ${fit.shared_n_a}/${fit.shared_n_b}; con corso e anni noti: ${fit.complete_n_a}/${fit.complete_n_b}. Campioni effettivi: ${Math.round(fit.effective_draws)}.`
        : '';
      const estimate = ['anomaly', 'no_signal'].includes(fit?.status) ? fit : null;
      return { a: pair.a, b: pair.b, beta: describe(pair), logistic: describe(fit), coverage, estimate };
    });
    return comparisons.length ? [{ file: group.file, title: group.title, comparisons }] : [];
  });
  const ranking = rankedContrasts(groups, true);
  const skipped = Object.entries(unavailable).map(([status, count]) => `${reasons[status]}: ${count}`).join('; ');
  return { groups, estimated, ranking, summary: `Coppie stimate con la logistica: ${estimated}.${skipped ? ` Non stimate: ${skipped}.` : ''} Nei dettagli sono mostrate solo le coppie con segnale in almeno un modello.` };
}

export async function buildDifficultyPdf(report, folder) {
  const omnibus = {
    ...report,
    groups: report.groups.map(group => ({
      ...group,
      comparisons: group.comparisons.map(pair => pair.pooled
        ? { a: pair.a, b: pair.b, logistic: pair.logistic, ...pair.pooled }
        : pair),
    })),
  };
  const groups = flaggedDifficultyGroups(omnibus.groups);
  const detailGroups = report.groups.flatMap((group, i) => {
    const pooled = omnibus.groups[i].comparisons.filter(pair => pair.status === 'anomaly');
    const adjusted = report.adjusted ? group.comparisons.filter(pair => pair.status === 'anomaly') : [];
    if (!pooled.length && !adjusted.length) return [];
    const shown = new Set([...pooled, ...adjusted].flatMap(({ a, b }) => [a, b]));
    return [{ ...group, pooled, adjusted, variants: group.variants.filter(row => shown.has(row.index)) }];
  });
  const comparison = report.logistic_enabled ? logisticReport(report) : null;
  const { jsPDF } = await import('jspdf');
  const pdf = new jsPDF();
  const width = 178;
  const left = 16;
  let y = 20;

  const reserve = height => {
    if (y + height > 275) {
      pdf.addPage();
      y = 20;
    }
  };
  const text = (value, size = 10, bold = false) => {
    pdf.setFont('helvetica', bold ? 'bold' : 'normal');
    pdf.setFontSize(size);
    pdf.setTextColor(33, 41, 54);
    const lines = pdf.splitTextToSize(value, width);
    const lineHeight = size * 0.43;
    for (const line of lines) {
      reserve(lineHeight);
      pdf.text(line, left, y);
      y += lineHeight;
    }
    y += 2;
  };
  const plotMarks = ({ gap, interval }, x) => {
    const delta = report.delta_pp / 100;
    pdf.setLineWidth(0.25);
    pdf.setDrawColor(89, 99, 114);
    pdf.line(x(-1), y + 3, x(1), y + 3);
    pdf.line(x(0), y - 1, x(0), y + 6);
    if (delta > 0) {
      pdf.setDrawColor(217, 119, 6);
      for (const tick of [-delta, delta]) pdf.line(x(tick), y - 1, x(tick), y + 6);
    }
    pdf.setDrawColor(37, 99, 185);
    pdf.setFillColor(37, 99, 185);
    pdf.setLineWidth(0.8);
    pdf.line(x(interval[0]), y + 3, x(interval[1]), y + 3);
    pdf.circle(x(gap), y + 3, 1, 'F');
  };
  const intervalPlot = estimate => {
    reserve(16);
    const x = value => left + ((value + 1) / 2) * width;
    plotMarks(estimate, x);
    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(8);
    pdf.text('-100 pp', x(-1), y + 10);
    pdf.text('0', x(0), y + 10, { align: 'center' });
    pdf.text('+100 pp', x(1), y + 10, { align: 'right' });
    y += 16;
  };
  const table = (headers, widths, rows, estimates = null) => {
    if (!rows.length) {
      text('Nessuna risposta disponibile.');
      return;
    }
    const lineHeight = 3.8;
    const wrap = (cells, bold = false) => {
      pdf.setFont('helvetica', bold ? 'bold' : 'normal');
      pdf.setFontSize(9);
      return cells.map((cell, i) => pdf.splitTextToSize(String(cell), widths[i] - 4));
    };
    const draw = (columns, offset, lines) => {
      let column = left;
      columns.forEach((cell, i) => {
        cell.slice(offset, offset + lines).forEach((line, j) => pdf.text(line, column, y + j * lineHeight));
        column += widths[i];
      });
    };
    const header = () => {
      const columns = wrap(headers, true);
      const lines = Math.max(...columns.map(cell => cell.length));
      draw(columns, 0, lines);
      y += lines * lineHeight + 1;
      pdf.setDrawColor(173, 183, 197);
      pdf.setLineWidth(0.2);
      pdf.line(left, y - 2, left + width, y - 2);
      y += 2;
    };
    reserve(30);
    pdf.setTextColor(33, 41, 54);
    header();
    rows.forEach((row, i) => {
      const columns = wrap(row);
      const total = Math.max(...columns.map(cell => cell.length), estimates ? 3 : 1);
      if (y + Math.min(total, 4) * lineHeight + 2 > 275) {
        pdf.addPage();
        y = 20;
        header();
        wrap(row);
      }
      for (let offset = 0; offset < total;) {
        const lines = Math.min(total - offset, Math.floor((273 - y) / lineHeight));
        draw(columns, offset, lines);
        if (offset === 0 && estimates) {
          const span = widths[widths.length - 1];
          plotMarks(estimates[i], value => left + width - span + 2 + (value + 1) * (span - 4) / 2);
        }
        y += lines * lineHeight + 2;
        offset += lines;
        if (offset < total) {
          pdf.addPage();
          y = 20;
          header();
          wrap(row);
        }
      }
    });
    y += 4;
  };
  const rate = (count, total) => total ? percent.format(count / total) : '—';
  const performanceCharts = section => {
    const charts = performanceChartGroups(section);
    if (!charts.length) return;
    const barStart = left + 62;
    const barWidth = 67;
    for (const chart of charts) {
      reserve(34);
      text(chart.label ? `${performanceChartTitle} · ${chart.label}` : performanceChartTitle, 11, true);
      const axis = () => {
        pdf.setFont('helvetica', 'normal');
        pdf.setFontSize(8);
        for (const [value, align] of [[0, 'left'], [50, 'center'], [100, 'right']]) {
          pdf.text(`${value}%`, barStart + barWidth * value / 100, y, { align });
        }
        y += 6;
      };
      axis();
      for (const bar of chart.bars) {
        pdf.setFontSize(9);
        const labels = pdf.splitTextToSize(bar.label, 58);
        const height = Math.max(8, labels.length * 4 + 2);
        if (y + height > 275) {
          pdf.addPage();
          y = 20;
          text(chart.label ? `${performanceChartTitle} · ${chart.label} (continua)` : performanceChartTitle, 11, true);
          axis();
        }
        pdf.setFontSize(9);
        pdf.text(labels, left, y, { lineHeightFactor: 1.25 });
        pdf.text(bar.result, barStart + barWidth + 4, y);
        if (bar.fraction != null) {
          pdf.setFillColor(225, 230, 238);
          pdf.rect(barStart, y - 3, barWidth, 4, 'F');
          if (bar.fraction > 0) {
            pdf.setFillColor(37, 99, 185);
            pdf.rect(barStart, y - 3, barWidth * bar.fraction, 4, 'F');
          }
        }
        y += height;
      }
      y += 3;
    }
  };

  pdf.setProperties({ title: 'Difficoltà delle varianti - OMRExams' });
  text('Riepilogo delle varianti più difficili', 21, true);
  text(`Cartella: ${folder}`);
  const hasLogisticRanking = Boolean(comparison?.ranking.length);
  const ranking = hasLogisticRanking ? comparison.ranking : rankedContrasts(groups);
  text(hasLogisticRanking
    ? 'Regressione logistica bayesiana: coppie con segnale, ordinate per valore assoluto dello scarto medio aggiustato.'
    : 'Beta-binomiale complessivo: coppie con segnale, ordinate per valore assoluto dello scarto medio non aggiustato.');
  text(`Probabilità oltre delta: lo scarto supera ${report.delta_pp.toLocaleString('it')} pp nella direzione indicata. La classifica riguarda le differenze tra varianti, non la difficoltà assoluta delle domande.`);
  if (ranking.length) {
    table(hasLogisticRanking ? logisticRankingHeaders : logisticRankingHeaders.slice(0, -1),
      hasLogisticRanking ? [66, 27, 38, 24, 23] : [77, 29, 45, 27], ranking.map(row => row.cells));
  } else {
    text('Nessuna coppia con segnale.');
  }
  reserve(32);
  text('Performance dell’esame', 21, true);
  text('Percentuali calcolate sulle risposte valutabili, non sui voti. Le risposte in bianco non sono corrette; le risposte escluse non entrano nel denominatore.');
  if (report.reference_year != null) text(yearsSinceEnrollmentNote(report.reference_year));
  for (const section of report.performance) {
    reserve(40);
    text(performanceLabel(section.dimensions), 14, true);
    table(['Gruppo', 'Studenti valutati / iscritti', 'Risposte valutabili / assegnate', 'Completamente corrette', 'In bianco'],
      [63, 31, 33, 30, 21], section.rows.map(row => [
        performanceLabel(section.dimensions, row.labels), `${row.students_evaluated} / ${row.students}`,
        `${row.evaluated} / ${row.assigned}`, rate(row.correct, row.evaluated), rate(row.blank, row.evaluated),
      ]));
    performanceCharts(section);
  }
  reserve(32);
  text('Difficoltà delle varianti', 17, true);
  text(`Gruppi analizzati: ${report.groups.length}. Gruppi con segnale: ${groups.length}.`, 11, true);
  reserve(32);
  text('Perché il modello beta-binomiale?', 12, true);
  for (const paragraph of betaBinomialExplanation) text(paragraph);
  text(
    `Segnale se una specifica variante ha probabilità almeno ${
      percent.format(report.probability_threshold)
    } di essere più difficile di almeno ${report.delta_pp.toLocaleString('it')} punti percentuali (soglia per confronto).`,
  );
  text('Sono escluse le risposte dubbie, non acquisite o prive di un esito di correzione.');
  text('Analisi complessiva: il beta-binomiale usa tutte le risposte valutabili, senza aggiustamento per corso o anni dall’iscrizione.');
  text('Il modello non controlla per la preparazione individuale.');
  text('I gruppi provengono dalla banca domande attuale. Se la banca è cambiata dopo la generazione, verifica gli indici (a partire da 0).');
  for (const warning of report.warnings) text(`Avviso: ${warning}`);
  if (!groups.length) text('Nessuna variante con segnale nel beta-binomiale complessivo.', 12, true);

  for (const group of detailGroups) {
    reserve(37);
    y += 5;
    text(group.title, 15, true);
    text(group.file);
    text('Risultati osservati, prima dell’aggiustamento', 11, true);
    table(['Variante (indice)', 'Assegnate', 'Valutabili', 'Escluse', 'Completamente corrette', 'In bianco'],
      [59, 23, 23, 18, 33, 22], group.variants.map(row => [
        `${row.index} · ${row.title}`, row.assigned, row.evaluated, row.excluded,
        rate(row.correct, row.evaluated), rate(row.blank, row.evaluated),
      ]));
    text('Barre osservate, non aggiustate (0–100%): blu = completamente corrette; arancione = in bianco; grigio = altre.');
    for (const row of group.variants) {
      reserve(23);
      text(`Indice ${row.index} - ${row.title}`, 11, true);
      const correct = row.correct / row.evaluated;
      const blank = row.blank / row.evaluated;
      reserve(10);
      pdf.setFillColor(225, 230, 238);
      pdf.rect(left, y - 1, width, 5, 'F');
      if (correct > 0) {
        pdf.setFillColor(37, 99, 185);
        pdf.rect(left, y - 1, width * correct, 5, 'F');
      }
      if (blank > 0) {
        pdf.setFillColor(217, 119, 6);
        pdf.rect(left + width * correct, y - 1, width * blank, 5, 'F');
      }
      y += 9;
    }
    reserve(28);
    text('Diagnostica delle opzioni', 11, true);
    text(optionDiagnosticsNote);
    table(['Indice', 'Opzioni corrette previste', 'Risposte analizzate / valutabili', 'Selezioni per opzione'],
      [17, 35, 40, 86], group.variants.map(row => {
        const { expected, coverage, choices } = optionDiagnosticsSummary(row);
        return [row.index, expected, coverage, choices];
      }));
    if (group.pooled.length) text('Beta-binomiale complessivo: punto = stima dello scarto A - B; segmento = ICr 95%; linee arancioni = soglie +/- delta.');
    for (const pair of group.pooled) {
      reserve(29);
      text(difficultyEvidence(pair, report.delta_pp), 10, true);
      intervalPlot(pair);
    }
    if (group.adjusted.length) text('Beta-binomiale aggiustato per corso (come nella pagina)', 11, true);
    for (const pair of group.adjusted) {
      reserve(35);
      text(difficultyEvidence(pair, report.delta_pp), 10, true);
      if (pair.courses?.length) {
        table(['Corso', 'Peso', `Corrette / valutabili (${pair.a})`, `Corrette / valutabili (${pair.b})`],
          [61, 25, 46, 46], pair.courses.map(row => [
            row.course, percent.format(row.weight), `${row.a.correct}/${row.a.n}`, `${row.b.correct}/${row.b.n}`,
          ]));
        text(`Valutabili fuori dall’aggiustamento: ${pair.a}: ${pair.excluded_a}; ${pair.b}: ${pair.excluded_b}.`);
      }
    }
  }

  if (comparison?.estimated) {
    reserve(35);
    text('Regressione logistica bayesiana (sperimentale)', 16, true);
    text(logisticNote);
    text(comparison.summary);
    if (comparison.groups.some(group => group.comparisons.some(pair => pair.estimate))) {
      text(logisticPlotNote.replace('±Δ', '+/- delta'));
    }
    if (comparison.groups.some(group => group.comparisons.some(pair => pair.estimate?.strata?.length))) {
      text(logisticStrataNote);
    }
    for (const group of comparison.groups) {
      reserve(30);
      text(`${group.title} - ${group.file}`, 11, true);
      for (const pair of group.comparisons) {
        reserve(pair.estimate ? 46 : 25);
        text(`Varianti ${pair.a} e ${pair.b}`, 10, true);
        text(`Beta-binomiale${report.adjusted ? ' aggiustato per corso' : ' complessivo'}: ${pair.beta}`);
        text(`Logistica: ${pair.logistic}`);
        if (pair.estimate) intervalPlot(pair.estimate);
        if (pair.coverage) text(pair.coverage);
        if (pair.estimate?.strata?.length) {
          reserve(38);
          text('Dettaglio per corso e anni dall’iscrizione', 10, true);
          table(['Sottogruppo', 'Risposte A/B', 'Scarto A - B', 'Grafico'],
            [52, 24, 49, 53], pair.estimate.strata.map(stratum => [
              logisticStratumLabel(stratum), `${stratum.n_a}/${stratum.n_b}`, logisticGapLabel(stratum), '',
            ]), pair.estimate.strata);
        }
      }
    }
  } else if (comparison) {
    text(`Regressione logistica non riportata: ${comparison.summary}`);
  }
  const pages = pdf.getNumberOfPages();
  for (let page = 1; page <= pages; page += 1) {
    pdf.setPage(page);
    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(9);
    pdf.setTextColor(89, 99, 114);
    pdf.text(`OMRExams | ${page}/${pages}`, left, 287);
  }
  return pdf;
}
