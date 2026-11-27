import { useState } from 'react';
import { markAPI } from '../api/client';

const issueLabels = {
  missing_from_grades: 'Matricole nell’elenco ma non nel file voti',
  missing_from_roster: 'Matricole nel file voti ma non nell’elenco',
  non_numeric: 'Matricole senza voto numerico',
  out_of_range: 'Voti fuori dall’intervallo 0–30',
};

export default function GradeRosterExport({ folder, gradesFile, studentFiles }) {
  const [roster, setRoster] = useState(studentFiles.length === 1 ? studentFiles[0] : '');
  const [sheet, setSheet] = useState('');
  const [idHeader, setIdHeader] = useState('');
  const [gradeHeader, setGradeHeader] = useState('Voto /30');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const fieldStyle = 'mt-1 block w-full rounded border border-gray-300 p-2';

  const exportRoster = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setResult(null);
    try {
      setResult(await markAPI.fillGradeRoster({
        working_dir: folder, grades_file: gradesFile, students_file: roster,
        sheet, id_header: idHeader, grade_header: gradeHeader.trim(),
      }));
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Impossibile compilare la copia dell’elenco studenti.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
      <h2 className="text-xl font-bold text-gray-700">Compila elenco studenti</h2>
      <p className="text-sm text-gray-700">
        Incrocia le matricole con <strong>{gradesFile}</strong> e riporta il voto in trentesimi in una copia
        dell’Excel. Il file originale resta invariato. Controlla che l’elenco selezionato sia quello del compito.
      </p>
      <form onSubmit={exportRoster}>
        <fieldset disabled={busy} className="space-y-3">
          <label className="block text-sm font-medium">
            Elenco studenti (.xlsx)
            <select className={fieldStyle} required value={roster} onChange={event => {
              setRoster(event.target.value);
              setResult(null);
              setError('');
            }}>
              <option value="">Seleziona un elenco...</option>
              {studentFiles.map(file => <option key={file} value={file}>{file}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium">
            Colonna in cui scrivere il voto
            <input className={fieldStyle} value={gradeHeader} maxLength={128}
              onChange={event => setGradeHeader(event.target.value)} />
          </label>
          <details className="text-sm">
            <summary className="cursor-pointer">Specifica foglio e colonna matricola (facoltativo)</summary>
            <div className="mt-2 grid gap-3 sm:grid-cols-2">
              <label>Nome del foglio
                <input className={fieldStyle} value={sheet} maxLength={31} onChange={event => setSheet(event.target.value)} />
              </label>
              <label>Intestazione della matricola
                <input className={fieldStyle} value={idHeader} maxLength={128} onChange={event => setIdHeader(event.target.value)} />
              </label>
            </div>
          </details>
          <button type="submit" disabled={busy || !roster || !gradeHeader.trim()}
            className="rounded bg-orange-600 px-4 py-2 text-white disabled:opacity-50">
            {busy ? 'Compilazione e verifica…' : 'Crea copia verificata'}
          </button>
        </fieldset>
      </form>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {result && (
        <div className="rounded bg-emerald-50 p-4 text-emerald-900">
          <p role="status">{result.written} voti scritti e verificati dopo il salvataggio.</p>
          <a className="font-semibold underline" download={result.file}
            href={`/api/data/${encodeURIComponent(folder)}/${encodeURIComponent(result.file)}`}>
            Scarica l’elenco compilato
          </a>
          {Object.entries(issueLabels).filter(([key]) => result[key].length > 0).map(([key, label]) => (
            <details key={key} className="mt-2 text-sm text-amber-900">
              <summary>{label}: {result[key].length}</summary>
              <p>{result[key].join(', ')}</p>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
