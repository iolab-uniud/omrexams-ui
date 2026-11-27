import { useState } from 'react';
import { markAPI } from '../api/client';
import { betaBinomialExplanation, buildDifficultyPdf, difficultyEvidence, flaggedDifficultyGroups, logisticGapLabel, logisticNote, logisticPlotNote, logisticRankingHeaders, logisticRankingNote, logisticReport, logisticStrataNote, logisticStratumLabel, optionDiagnosticsNote, optionDiagnosticsSummary, performanceChartGroups, performanceChartTitle, performanceLabel, yearsSinceEnrollmentNote } from './variantDifficultyPdf';

const percent = new Intl.NumberFormat('it', { style: 'percent', maximumFractionDigits: 1 });

function rate(count, total) {
  return total ? percent.format(count / total) : '—';
}

function PerformanceCharts({ section }) {
  return performanceChartGroups(section).map(({ label, bars }) => (
    <figure key={label} className="my-3 rounded border border-gray-200 p-3 text-sm">
      <figcaption className="font-semibold">{performanceChartTitle}{label && ` · ${label}`}</figcaption>
      <div className="mt-2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)_minmax(0,1fr)] items-center gap-x-3 gap-y-2">
        <div className="col-start-2 flex justify-between text-xs text-gray-600" aria-hidden="true">
          <span>0%</span><span>50%</span><span>100%</span>
        </div>
        {bars.map(bar => (
          <div className="col-span-3 grid grid-cols-subgrid items-center" key={bar.label}>
            <span className="break-words">{bar.label}</span>
            <div aria-hidden="true" className={`h-3 overflow-hidden rounded ${bar.fraction == null ? '' : 'bg-gray-200'}`}>
              {bar.fraction != null && <div className="h-full bg-blue-600" style={{ width: `${bar.fraction * 100}%` }} />}
            </div>
            <span>{bar.result}</span>
          </div>
        ))}
      </div>
    </figure>
  ));
}

function LogisticIntervalPlot({ estimate, delta }) {
  const x = fraction => 240 + 220 * fraction;
  const ticks = delta > 0 ? [-delta / 100, delta / 100] : [];
  return (
    <svg aria-hidden="true" viewBox="0 0 480 48" className="my-1 block w-full max-w-lg">
      <line x1={x(-1)} x2={x(1)} y1="18" y2="18" stroke="#596372" />
      <line x1={x(0)} x2={x(0)} y1="6" y2="29" stroke="#596372" />
      {ticks.map(tick => <line key={tick} x1={x(tick)} x2={x(tick)} y1="6" y2="29" stroke="#d97706" />)}
      <line x1={x(estimate.interval[0])} x2={x(estimate.interval[1])} y1="18" y2="18" stroke="#2563b9" strokeWidth="3" />
      <circle cx={x(estimate.gap)} cy="18" r="4" fill="#2563b9" />
      <g fill="#596372" fontSize="12">
        <text x={x(-1)} y="43">-100 pp</text>
        <text x={x(0)} y="43" textAnchor="middle">0</text>
        <text x={x(1)} y="43" textAnchor="end">+100 pp</text>
      </g>
    </svg>
  );
}

function currentAcademicYear() {
  const today = new Date();
  const start = today.getFullYear() - (today.getMonth() < 9 ? 1 : 0);
  return `${start}/${start + 1}`;
}

export default function VariantDifficultyReport({ folder, studentFiles }) {
  const [report, setReport] = useState(null);
  const [delta, setDelta] = useState('5');
  const [roster, setRoster] = useState('');
  const [courseHeaderOverride, setCourseHeader] = useState(null);
  const [cohortHeaderOverride, setCohortHeader] = useState(null);
  const [academicYear, setAcademicYear] = useState(currentAcademicYear);
  const [showLogistic, setShowLogistic] = useState(false);
  const [sheet, setSheet] = useState('');
  const [idHeader, setIdHeader] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const isLegacyRoster = /\.xls$/i.test(roster);
  const courseHeader = courseHeaderOverride ?? (isLegacyRoster ? 'CDS COD.' : 'Corso di studio');
  const cohortHeader = cohortHeaderOverride ?? (isLegacyRoster ? 'Anno Freq.' : '');
  const groups = report ? flaggedDifficultyGroups(report.groups) : [];
  const logisticAvailable = Boolean(roster && courseHeader.trim() && cohortHeader.trim());
  const logistic = report?.logistic_enabled && showLogistic ? logisticReport(report) : null;
  const noCommonCourseCount = report?.groups.reduce((total, group) =>
    total + group.comparisons.filter(pair => pair.status === 'no_shared_courses').length, 0) ?? 0;

  const load = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setExportError('');
    setReport(null);
    try {
      setReport(await markAPI.getVariantDifficulty({
        working_dir: folder, delta_pp: Number(delta),
        ...(roster && { students_file: roster, course_header: courseHeader, cohort_header: cohortHeader, sheet, id_header: idHeader }),
        ...(roster && cohortHeader.trim() && { academic_year: academicYear }),
        ...(logisticAvailable && { logistic: true }),
      }));
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Impossibile calcolare il report di difficoltà.');
    } finally {
      setBusy(false);
    }
  };

  const download = async () => {
    setExporting(true);
    setExportError('');
    try {
      const pdf = await buildDifficultyPdf(report, folder);
      await pdf.save('omrexams-difficolta-varianti.pdf', { returnPromise: true });
    } catch (err) {
      console.error('Download del report di difficoltà non riuscito:', err);
      setExportError('Impossibile scaricare il report PDF. Riprova.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
      <h2 className="text-xl font-bold text-gray-700">Difficoltà delle varianti</h2>
      <p className="text-sm text-gray-700">
        Confronta le versioni della stessa domanda secondo i gruppi riconosciuti dal generatore.
        Sono escluse le risposte dubbie, non acquisite o prive di un esito di correzione.
      </p>
      <form onSubmit={load} className="space-y-3">
        <fieldset disabled={busy || exporting} className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium">
          Scarto rilevante Δ (punti percentuali)
          <input type="number" min="0" max="100" step="any" required value={delta}
            onChange={event => setDelta(event.target.value)} disabled={busy || exporting}
            className="mt-1 block w-28 rounded border px-3 py-2" />
        </label>
        {studentFiles.length > 0 && (
          <label className="text-sm font-medium">
            Elenco studenti per corso e coorte
            <select value={roster} onChange={event => {
              setRoster(event.target.value);
              setCourseHeader(null);
              setCohortHeader(null);
            }}
              className="mt-1 block max-w-full rounded border px-3 py-2">
              <option value="">Nessuno — solo analisi complessiva</option>
              {studentFiles.map(file => <option key={file} value={file}>{file}</option>)}
            </select>
          </label>
        )}
        {roster && (
          <>
            <label className="text-sm font-medium">
              Intestazione del corso (facoltativa)
              <input value={courseHeader} onChange={event => setCourseHeader(event.target.value)}
                maxLength={128} className="mt-1 block rounded border px-3 py-2" />
            </label>
            <label className="text-sm font-medium">
              Intestazione della coorte (facoltativa)
              <input value={cohortHeader} onChange={event => setCohortHeader(event.target.value)}
                placeholder="Es. Anno di immatricolazione" maxLength={128} className="mt-1 block rounded border px-3 py-2" />
            </label>
            {cohortHeader.trim() && (
              <label className="text-sm font-medium">
                Anno accademico di riferimento
                <input value={academicYear} onChange={event => setAcademicYear(event.target.value)}
                  required maxLength={16} className="mt-1 block rounded border px-3 py-2" />
              </label>
            )}
          </>
        )}
        {roster && (
          <details className="basis-full text-sm">
            <summary className="cursor-pointer">Specifica foglio e colonna matricola (facoltativo)</summary>
            <div className="mt-2 flex flex-wrap gap-3">
              <label>Nome del foglio
                <input value={sheet} onChange={event => setSheet(event.target.value)} maxLength={31}
                  className="ml-2 rounded border p-2" />
              </label>
              <label>Intestazione della matricola
                <input value={idHeader} onChange={event => setIdHeader(event.target.value)} maxLength={128}
                  className="ml-2 rounded border p-2" />
              </label>
            </div>
          </details>
        )}
        {logisticAvailable && (
          <label className="basis-full text-sm">
            <input type="checkbox" className="mr-2" checked={showLogistic}
              onChange={event => setShowLogistic(event.target.checked)} />
            Mostra anche a schermo la regressione logistica bayesiana (sperimentale)
          </label>
        )}
        <button type="submit" disabled={busy || exporting || (Boolean(roster) && !courseHeader.trim() && !cohortHeader.trim())}
          className="rounded bg-orange-600 px-4 py-2 text-white disabled:opacity-50">
          {busy ? 'Analisi in corso…' : 'Analizza difficoltà delle varianti'}
        </button>
        </fieldset>
      </form>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {report && (
        <>
          <button type="button" onClick={download} disabled={exporting}
            className="rounded border border-orange-600 px-4 py-2 text-orange-800 disabled:opacity-50">
            {exporting ? 'Preparazione del PDF…' : 'Scarica report PDF'}
          </button>
          {exportError && <p role="alert" className="text-red-700">{exportError}</p>}
          <h3 className="text-lg font-semibold">Performance complessive e per gruppo</h3>
          <p className="text-sm text-gray-700">
            Percentuali sul totale delle risposte valutabili, non media dei voti. Le risposte in bianco sono
            valutabili e non corrette. Le risposte escluse non entrano nel denominatore.
          </p>
          {report.reference_year != null && <p className="text-sm text-gray-700">{yearsSinceEnrollmentNote(report.reference_year)}</p>}
          {report.performance.map(section => (
            <div className="overflow-x-auto" key={section.dimensions.join(':')}>
              <table className="w-full text-left text-sm">
                <caption className="p-2 text-left font-semibold">{performanceLabel(section.dimensions)}</caption>
                <thead><tr className="border-b">
                  {['Gruppo', 'Studenti valutati / iscritti', 'Risposte valutabili / assegnate', 'Completamente corrette', 'In bianco'].map(
                    heading => <th scope="col" key={heading} className="p-2">{heading}</th>,
                  )}
                </tr></thead>
                <tbody>
                  {section.rows.map(row => (
                    <tr key={JSON.stringify(row.labels)} className="border-b">
                      <th scope="row" className="p-2 font-medium">{performanceLabel(section.dimensions, row.labels)}</th>
                      <td className="p-2">{row.students_evaluated} / {row.students}</td>
                      <td className="p-2">{row.evaluated} / {row.assigned}</td>
                      <td className="p-2">{rate(row.correct, row.evaluated)}</td>
                      <td className="p-2">{rate(row.blank, row.evaluated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <PerformanceCharts section={section} />
            </div>
          ))}
          <h3 className="text-lg font-semibold">Confronti bayesiani tra varianti</h3>
          <p className="text-sm font-semibold">Gruppi analizzati: {report.groups.length}. Gruppi con segnale: {groups.length}.</p>
          <div className="space-y-2 text-sm text-gray-700">
            <h4 className="font-semibold">Perché il modello beta-binomiale?</h4>
            {betaBinomialExplanation.map(paragraph => <p key={paragraph}>{paragraph}</p>)}
          </div>
          <p className="text-sm text-gray-700">
            Un confronto è segnalato se la probabilità
            che una specifica variante sia più difficile di almeno {report.delta_pp.toLocaleString('it')}{' '}
            punti percentuali raggiunge il {percent.format(report.probability_threshold)}.
            La soglia è per confronto, non un controllo globale dei falsi segnali.
          </p>
          <p className="text-sm text-gray-700">
            {report.adjusted
              ? `Aggiustato per corso: ${report.students_with_course} studenti su ${report.student_count} abbinati con un corso. Le varianti sono confrontate sulla stessa distribuzione dei corsi presenti in entrambe; il segnale usa lo scarto aggiustato. Non è un controllo per la preparazione individuale.`
              : 'Analisi senza aggiustamento per corso o preparazione degli studenti.'}
          </p>
          {report.adjusted && report.students_with_course === 0 && (
            <p role="status" className="text-amber-800">Nessuna matricola è stata abbinata a un corso: verifica che l’elenco sia quello del compito.</p>
          )}
          {noCommonCourseCount > 0 && (
            <p className="text-sm text-amber-800">Confronti non stimati perché senza corsi in comune: {noCommonCourseCount}.</p>
          )}
          <p className="text-sm text-gray-700">
            I gruppi sono ricostruiti dalla banca domande attuale: se è stata modificata dopo la generazione,
            controlla che gli indici corrispondano. Gli indici del report partono da 0, come in Analisi domanda specifica.
          </p>
          {report.warnings.map(message => <p key={message} className="text-sm text-amber-800">{message}</p>)}
          {!groups.length && <p>{report.groups.length
            ? 'Nessuna variante con segnale secondo i criteri del report.'
            : 'Nessun gruppo di varianti confrontabile trovato nella banca domande.'}</p>}
          {groups.map(group => (
              <details key={`${group.file}:${group.variants[0].index}`} open
                className="rounded-lg border border-gray-200 p-3">
                <summary className="cursor-pointer font-semibold">
                  {group.title} — {group.file} ({group.variants.length} varianti segnalate)
                  <span className="ml-2 text-amber-800">· Da verificare</span>
                </summary>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <caption className="text-left text-sm text-gray-600">Risultati osservati, prima dell’aggiustamento</caption>
                    <thead><tr className="border-b">
                      {['Variante (indice)', 'Assegnate', 'Valutabili', 'Escluse', 'Completamente corrette', 'In bianco'].map(
                        heading => <th key={heading} scope="col" className="p-2">{heading}</th>,
                      )}
                    </tr></thead>
                    <tbody>
                      {group.variants.map(row => (
                        <tr key={row.index} className="border-b">
                          <th scope="row" className="p-2 font-medium">{row.index} · {row.title}</th>
                          <td className="p-2">{row.assigned}</td><td className="p-2">{row.evaluated}</td>
                          <td className="p-2">{row.excluded}</td>
                          <td className="p-2">{rate(row.correct, row.evaluated)}</td>
                          <td className="p-2">{rate(row.blank, row.evaluated)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <caption className="text-left">
                      <span className="font-semibold">Diagnostica delle opzioni</span>
                      <p className="text-gray-600">{optionDiagnosticsNote}</p>
                    </caption>
                    <thead><tr className="border-b">
                      {['Variante (indice)', 'Opzioni corrette previste', 'Risposte analizzate / valutabili', 'Selezioni per opzione'].map(
                        heading => <th key={heading} scope="col" className="p-2">{heading}</th>,
                      )}
                    </tr></thead>
                    <tbody>
                      {group.variants.map(row => {
                        const { expected, coverage, choices } = optionDiagnosticsSummary(row);
                        return <tr key={row.index} className="border-b">
                          <th scope="row" className="p-2 font-medium">{row.index}</th>
                          <td className="p-2">{expected}</td><td className="p-2">{coverage}</td>
                          <td className="p-2">{choices}</td>
                        </tr>;
                      })}
                    </tbody>
                  </table>
                </div>
                <ul className="mt-3 space-y-1 text-sm">
                  {group.comparisons.map(pair => (
                    <li key={`${pair.a}:${pair.b}`} className="font-semibold text-amber-800">
                      {difficultyEvidence(pair, report.delta_pp)}
                      {pair.courses && (
                        <ul className="ml-4 list-disc font-normal text-gray-700">
                          {pair.courses.map(row => (
                            <li key={row.course}>{row.course} (peso {percent.format(row.weight)}):{' '}
                              {pair.a} {row.a.correct}/{row.a.n} · {pair.b} {row.b.correct}/{row.b.n} risposte corrette
                            </li>
                          ))}
                          <li>Valutabili fuori dall’aggiustamento: {pair.a}: {pair.excluded_a}; {pair.b}: {pair.excluded_b}.</li>
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
          ))}
          {logistic && <section className="space-y-2 border-t pt-4 text-sm">
            <h3 className="text-lg font-semibold">Regressione logistica bayesiana (sperimentale)</h3>
            <p>{logisticNote}</p>
            <p>{logistic.summary}</p>
            <h4 className="font-semibold">Maggiori scarti tra varianti</h4>
            <p>{logisticRankingNote}</p>
            {logistic.ranking.length ? <div className="overflow-x-auto">
              <table className="w-full text-left" aria-label="Maggiori scarti tra varianti">
                <thead><tr className="border-b">
                  {logisticRankingHeaders.map(heading => <th key={heading} scope="col" className="p-2">{heading}</th>)}
                </tr></thead>
                <tbody>{logistic.ranking.map(({ key, cells: [label, ...values] }) => (
                  <tr key={key} className="border-b">
                    <th scope="row" className="p-2 font-medium">{label}</th>
                    {values.map((value, i) => <td key={logisticRankingHeaders[i + 1]} className="p-2">{value}</td>)}
                  </tr>
                ))}</tbody>
              </table>
            </div> : <p>Nessuna coppia con segnale logistico.</p>}
            {logistic.groups.some(group => group.comparisons.some(pair => pair.estimate)) && <p>{logisticPlotNote}</p>}
            {logistic.groups.map(group => (
              <details key={`${group.file}:${group.comparisons[0].a}:${group.comparisons[0].b}`} className="rounded border p-3">
                <summary className="cursor-pointer font-semibold">{group.title} — {group.file}</summary>
                <ul className="space-y-2 pt-2">
                  {group.comparisons.map(pair => <li key={`${pair.a}:${pair.b}`}>
                    <p className="font-semibold">Varianti {pair.a} e {pair.b}</p>
                    <p>Beta-binomiale: {pair.beta}</p>
                    <p>Logistica: {pair.logistic}</p>
                    {pair.estimate && <LogisticIntervalPlot estimate={pair.estimate} delta={report.delta_pp} />}
                    {pair.coverage && <p className="text-gray-600">{pair.coverage}</p>}
                    {Boolean(pair.estimate?.strata?.length) && <details className="mt-2">
                      <summary className="cursor-pointer font-medium">Dettaglio per corso e anni dall’iscrizione</summary>
                      <p className="my-1 text-gray-600">{logisticStrataNote}</p>
                      <div className="overflow-x-auto">
                        <table className="w-full text-left">
                          <thead><tr className="border-b">
                            {['Sottogruppo', 'Risposte A/B', 'Scarto A − B', 'Grafico'].map(
                              heading => <th key={heading} scope="col" className="p-2">{heading}</th>,
                            )}
                          </tr></thead>
                          <tbody>{pair.estimate.strata.map(stratum => (
                            <tr key={JSON.stringify([stratum.course, stratum.years])} className="border-b">
                              <th scope="row" className="p-2 font-medium">{logisticStratumLabel(stratum)}</th>
                              <td className="p-2">{stratum.n_a}/{stratum.n_b}</td>
                              <td className="p-2">{logisticGapLabel(stratum)}</td>
                              <td className="min-w-40 p-2"><LogisticIntervalPlot estimate={stratum} delta={report.delta_pp} /></td>
                            </tr>
                          ))}</tbody>
                        </table>
                      </div>
                    </details>}
                  </li>)}
                </ul>
              </details>
            ))}
          </section>}
        </>
      )}
    </section>
  );
}
