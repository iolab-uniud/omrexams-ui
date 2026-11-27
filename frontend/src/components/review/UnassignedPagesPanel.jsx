import { useEffect, useRef, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { manualAPI } from '../../api/client';
import { formatQuestionRanges } from '../../utils/reviewReasons';
import StudentSearchInput, { findSelectedStudent } from '../StudentSearchInput';
import PageNavigator from './PageNavigator';

const sourceLabel = (page) =>
  `${page.filename}, pagina ${page.page}${page.half != null ? `, metà ${page.half + 1}` : ''}`;

export default function UnassignedPagesPanel({ workingDir, roster, rosterError, onChanged, onBusyChange }) {
  const [pages, setPages] = useState(null);
  const [index, setIndex] = useState(0);
  const [rotated, setRotated] = useState(false);
  const [studentText, setStudentText] = useState('');
  const [candidates, setCandidates] = useState(null);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [targetPage, setTargetPage] = useState('');
  const [assigning, setAssigning] = useState(false);
  const [loadingPreview, setLoadingPreview] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const candidatesRevision = useRef(0);

  const current = pages?.[Math.min(index, Math.max((pages?.length ?? 1) - 1, 0))];
  const pageKey = current ? `${current.batch}/${current.number}` : '';
  const selected = findSelectedStudent(roster ?? [], studentText);
  const studentId = selected?.student_id ?? (rosterError ? studentText.trim() : '');

  const reload = async () => {
    try {
      const { pages: loaded } = await manualAPI.getUnassigned(workingDir);
      setPages(loaded);
      setIndex(position => Math.min(position, Math.max(loaded.length - 1, 0)));
    } catch (e) {
      setError(e.response?.data?.detail || 'Errore nel caricamento delle pagine non assegnate.');
      setPages([]);
    }
  };

  useEffect(() => {
    setPages(null);
    setIndex(0);
    setError('');
    setMessage('');
    reload();
  }, [workingDir]);

  useEffect(() => {
    onBusyChange?.(assigning || loadingCandidates || loadingPreview || pages === null);
    return () => onBusyChange?.(false);
  }, [assigning, loadingCandidates, loadingPreview, pages]);

  useEffect(() => {
    setLoadingPreview(true);
    setRotated(false);
    setTargetPage('');
    setCandidates(null);
    setStudentText(current?.suggested_student ?? '');
  }, [pageKey]);

  useEffect(() => {
    const revision = ++candidatesRevision.current;
    setCandidates(null);
    setTargetPage('');
    if (!studentId) {
      setLoadingCandidates(false);
      return;
    }
    setLoadingCandidates(true);
    manualAPI.getAssignCandidates(workingDir, studentId).then(
      (result) => {
        if (revision !== candidatesRevision.current) return;
        setCandidates(result);
        setError('');
        if (result.candidates.length === 1) setTargetPage(String(result.candidates[0]));
      },
      (e) => {
        if (revision !== candidatesRevision.current) return;
        setError(e.response?.data?.detail || 'Impossibile leggere le pagine dello studente.');
      },
    ).finally(() => {
      if (revision === candidatesRevision.current) setLoadingCandidates(false);
    });
  }, [workingDir, studentId, pageKey]);

  const assign = async () => {
    if (!current || !studentId || !targetPage || assigning) return;
    setAssigning(true);
    setError('');
    setMessage('');
    try {
      await manualAPI.assignPage({
        working_dir: workingDir, batch: current.batch, number: current.number,
        student_id: studentId, page: Number(targetPage), rotate: rotated,
      });
      setMessage(`Pagina attribuita alla matricola ${studentId}, pagina ${targetPage}. Salvata tra le pagine smistate.`);
      await reload();
      onChanged?.();
    } catch (e) {
      setError(e.response?.data?.detail || "Errore durante l'attribuzione della pagina.");
    } finally {
      setAssigning(false);
    }
  };

  const navigation = {
    pageCount: pages?.length ?? 0, index, blocked: assigning || loadingCandidates || loadingPreview,
    goPrevious: () => setIndex(position => Math.max(position - 1, 0)),
    goNext: () => setIndex(position => Math.min(position + 1, (pages?.length ?? 1) - 1)),
  };

  return (
    <section className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
      <h2 className="text-xl font-semibold text-gray-800">
        Pagine non assegnate{pages ? ` (${pages.length})` : ''}
      </h2>
      <p className="mt-1 text-sm text-gray-600">
        Scansioni che lo smistamento non ha saputo attribuire. Indica la matricola, scegli quale pagina
        del compito è e conferma: la pagina viene salvata tra quelle smistate.
      </p>
      {error && <p role="alert" className="mt-4 rounded border border-red-200 bg-red-50 p-3 text-red-700">{error}</p>}
      {message && <p role="status" className="mt-4 rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-700">{message}</p>}

      {pages === null && (
        <p role="status" className="mt-4 flex items-center gap-2 text-gray-600">
          <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" /> Caricamento...
        </p>
      )}
      {pages && pages.length === 0 && <p className="mt-4 text-gray-600">Nessuna pagina da attribuire.</p>}

      {current && (
        <div className="mt-6 grid gap-8 md:grid-cols-2">
          <div className="rounded-lg bg-gray-100 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <PageNavigator review={navigation} label="Scansione" />
              <button type="button" onClick={() => setRotated(value => !value)} disabled={assigning}
                className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 enabled:hover:bg-gray-50 disabled:opacity-60">
                {rotated ? 'Ripristina orientamento' : 'Ruota di 180°'}
              </button>
            </div>
            <p className="mb-2 text-center text-sm text-gray-600">
              {sourceLabel(current)}{rotated ? ' — rotazione applicata al salvataggio' : ''}
            </p>
            <figure className="flex justify-center">
              <div className="relative">
              {loadingPreview && (
                <span className="absolute inset-0 z-10 grid place-items-center bg-gray-100/80">
                  <RefreshCw size={28} className="motion-safe:animate-spin text-blue-700" aria-label="Caricamento anteprima" />
                </span>
              )}
              <img key={pageKey} src={manualAPI.unassignedPreviewUrl(workingDir, current)}
                onLoad={() => setLoadingPreview(false)}
                onError={() => {
                  setLoadingPreview(false);
                  setError('Impossibile caricare l’anteprima della pagina.');
                }}
                alt={`Scansione non assegnata: ${sourceLabel(current)}`}
                className={`max-h-[75vh] w-auto max-w-full border bg-white object-contain shadow-sm transition-transform ${rotated ? 'rotate-180' : ''}`} />
              </div>
            </figure>
          </div>

          <div className="space-y-4">
            <label className="block text-sm font-bold text-gray-700">
              Matricola
              <StudentSearchInput students={roster ?? []} value={studentText} onChange={setStudentText}
                disabled={assigning}
                className="mt-1 block w-full rounded border border-gray-300 p-2 font-normal focus:ring-2 focus:ring-blue-500" />
            </label>
            {!roster && !rosterError && <p className="text-sm text-gray-600" role="status">Caricamento elenco studenti...</p>}
            {rosterError && <p className="text-sm text-amber-700" role="status">{rosterError}</p>}
            {current.suggested_student && (
              <p className="text-sm text-gray-600">
                Per questa scansione risultano già risposte imputate per la matricola {current.suggested_student}.
              </p>
            )}
            {studentText.trim() && !studentId && (
              <p className="text-sm text-gray-600">Seleziona uno studente dai suggerimenti.</p>
            )}
            {loadingCandidates && (
              <p role="status" className="flex items-center gap-2 text-sm text-gray-600">
                <RefreshCw size={16} className="motion-safe:animate-spin" aria-hidden="true" /> Lettura delle pagine dello studente...
              </p>
            )}
            {candidates && (
              <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50 p-4">
                <p className="text-sm text-gray-700">
                  {candidates.fullname ? `${candidates.fullname} — ` : ''}pagine già smistate:{' '}
                  {candidates.present.length ? candidates.present.join(', ') : 'nessuna'}.
                  {candidates.uncovered_questions.length > 0 &&
                    ` Domande non coperte: ${formatQuestionRanges(candidates.uncovered_questions)}.`}
                </p>
                {candidates.candidates.length ? (
                  <label className="block text-sm font-bold text-gray-700">
                    Pagina del compito
                    <select value={targetPage} onChange={event => setTargetPage(event.target.value)}
                      disabled={assigning}
                      className="mt-1 block w-full rounded border border-gray-300 bg-white p-2 font-normal">
                      <option value="">Scegli la pagina…</option>
                      {candidates.candidates.map(page => {
                        const range = candidates.candidate_ranges?.[String(page)];
                        return (
                          <option key={page} value={page}>
                            Pagina {page}{range ? ` — domande ${range[0]}–${range[1]}` : ''}
                          </option>
                        );
                      })}
                    </select>
                  </label>
                ) : (
                  <p className="text-sm text-amber-800">
                    Tutte le pagine di questo studente risultano già smistate.
                  </p>
                )}
              </div>
            )}
            <button type="button" onClick={assign} disabled={!studentId || !targetPage || assigning}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-purple-700 px-5 py-3 font-bold text-white shadow enabled:hover:bg-purple-800 disabled:opacity-50">
              {assigning && <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />}
              {assigning ? 'Salvataggio...'
                : studentId && targetPage ? `Attribuisci a matricola ${studentId}, pagina ${targetPage}` : 'Attribuisci pagina'}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
