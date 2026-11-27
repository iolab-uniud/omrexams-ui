import { useState, useEffect, useRef } from 'react';
import { ClipboardEdit, RefreshCw } from 'lucide-react';
import { manualAPI, generateAPI, sortAPI } from '../api/client';
import PDFPreview from '../components/PDFPreview';
import ExamPageViewer from '../components/review/ExamPageViewer';
import PageNavigator from '../components/review/PageNavigator';
import AnswerStatusTable from '../components/review/AnswerStatusTable';
import ReviewReasons from '../components/review/ReviewReasons';
import UnassignedPagesPanel from '../components/review/UnassignedPagesPanel';
import StopTaskButton from '../components/StopTaskButton';
import useScanReview from '../components/review/useScanReview';
import { useNavigate, useSearchParams } from 'react-router-dom';
import BackButton from '../components/BackButton';
import HomeButton from '../components/HomeButton';
import HelpButton from '../components/HelpButton';
import AnswerBubbles from '../components/AnswerBubbles';
import StudentSearchInput, { findSelectedStudent } from '../components/StudentSearchInput';

function ManualAnswerForm({ studentData, answers, onSavePage }) {
  const [values, setValues] = useState(() => Object.fromEntries(
    studentData.answers_status.map(item => [item.question, item.marked.join('')]),
  ));
  const [changedQuestions, setChangedQuestions] = useState([]);
  const [saving, setSaving] = useState(false);

  const updateAnswer = (question, value) => {
    setValues(current => ({ ...current, [question]: value }));
    setChangedQuestions(current => (
      current.includes(question) ? current : [...current, question]
    ));
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!changedQuestions.length || saving) return;
    setSaving(true);
    try {
      await onSavePage(Object.fromEntries(
        changedQuestions.map(question => [question, values[question] ?? '']),
      ));
      setChangedQuestions([]);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-gray-50 p-6 rounded-xl border border-gray-200">
      <h3 className="font-bold text-gray-800 mb-1">Risposte della pagina</h3>
      <p className="mb-4 text-sm text-gray-600">
        Le risposte riconosciute sono già marcate. Le modifiche restano in bozza cambiando pagina e vengono salvate tutte insieme.
      </p>
      <form onSubmit={submit}>
        <fieldset className="space-y-4" disabled={saving}>
          {answers.map(item => {
            const options = studentData.exam_data.questions[item.question - 1]?.[3] ?? [];
            const choices = options.map((_, index) => String.fromCharCode(65 + index));
            return (
              <fieldset key={item.question}
                className={`rounded-lg border p-3 ${changedQuestions.includes(item.question) ? 'border-yellow-400 bg-yellow-50' : 'border-gray-200 bg-white'}`}>
                <legend className="px-1 text-sm font-bold text-gray-800">
                  Domanda {item.question}{item.is_doubtful ? ' (dubbio)' : ''}
                </legend>
                <AnswerBubbles choices={choices} value={values[item.question] ?? ''}
                  onChange={(value) => updateAnswer(item.question, value ?? '')}
                  recognized={item.recognized} />
                <p className="mt-2 text-xs text-gray-500">
                  Rilevata: {item.marked.length ? item.marked.join('') : 'in bianco'}
                </p>
              </fieldset>
            );
          })}
          <button type="submit" disabled={!changedQuestions.length || saving}
            className="inline-flex w-full items-center justify-center gap-2 py-2 bg-yellow-500 text-white font-bold rounded shadow enabled:hover:bg-yellow-600 disabled:opacity-50">
            {saving && <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />}
            {saving ? 'Salvataggio...' : `Salva ${changedQuestions.length || ''} ${changedQuestions.length === 1 ? 'modifica' : 'modifiche'}`}
          </button>
        </fieldset>
      </form>
    </div>
  );
}

function CountBadge({ value, tone }) {
  const tones = {
    blue: 'bg-blue-100 text-blue-800',
    orange: 'bg-orange-100 text-orange-800',
    purple: 'bg-purple-100 text-purple-800',
    violet: 'bg-violet-100 text-violet-800',
  };
  return (
    <span className={`inline-flex min-w-8 justify-center rounded-full px-2 py-0.5 text-sm font-bold ${tones[tone]}`}>
      {value === 'loading' ? (
        <RefreshCw size={14} className="motion-safe:animate-spin" aria-label="Caricamento conteggio" />
      ) : value === null || value === undefined ? '—' : value}
    </span>
  );
}

export default function ManualCorrection() {
  const [workingDirs, setWorkingDirs] = useState([]);
  const [loadingWorkingDirs, setLoadingWorkingDirs] = useState(true);
  const [workingDir, setWorkingDir] = useState('');
  const viewRevision = useRef(0);
  const studentRevision = useRef(0);
  
  const [mode, setMode] = useState(null);
  const [loadingView, setLoadingView] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  
  // Corrected Mode State
  const [correctedList, setCorrectedList] = useState([]);
  const [selectedCorrected, setSelectedCorrected] = useState('');
  const [correctedMapping, setCorrectedMapping] = useState({});
  const [selectedCorrectedStudent, setSelectedCorrectedStudent] = useState('');
  const [showFullPdf, setShowFullPdf] = useState(false);
  const [roster, setRoster] = useState(null);
  const [rosterError, setRosterError] = useState('');
  const [summary, setSummary] = useState(null);
  
  // Missing Mode State
  const [missingList, setMissingList] = useState([]);
  const [currentMissingIndex, setCurrentMissingIndex] = useState(0);
  const [unsortedStudents, setUnsortedStudents] = useState([]);
  
  // Student Data (Shared for correction panel)
  const [currentStudentId, setCurrentStudentId] = useState('');
  const [studentData, setStudentData] = useState(null);
  const [loadingStudent, setLoadingStudent] = useState(false);
  const [completingReview, setCompletingReview] = useState(false);
  const [savingAnswers, setSavingAnswers] = useState(false);
  const [assigningPage, setAssigningPage] = useState(false);
  
  // Global Feedback (displayed under JSON select)
  const [globalMessage, setGlobalMessage] = useState('');
  const [globalError, setGlobalError] = useState('');
  
  // Panel Feedback (displayed inside Manual Correction Panel)
  const [panelMessage, setPanelMessage] = useState('');
  const [panelError, setPanelError] = useState('');
  
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [pendingView, setPendingView] = useState(() => (
    searchParams.get('view') === 'unassigned' ? { folder: searchParams.get('folder'), mode: 'unassigned' } : null
  ));

  useEffect(() => {
    if (!pendingView || !workingDirs.includes(pendingView.folder)) return;
    if (workingDir !== pendingView.folder) {
      setWorkingDir(pendingView.folder);
      return;
    }
    setPendingView(null);
    setSearchParams({}, { replace: true });
    loadExceptions(pendingView.mode);
  }, [pendingView, workingDirs, workingDir]);

  useEffect(() => {
    loadStatus();
  }, []);

  useEffect(() => {
    if (!workingDir) {
      setSummary(null);
      return;
    }
    let active = true;
    setSummary({
      corrected: 'loading',
      doubtful: 'loading',
      unassigned: 'loading',
      unsorted: 'loading',
    });
    const loadSummary = async () => {
      try {
        const [corrected, missing, unassigned] = await Promise.all([
          manualAPI.getCorrected(workingDir),
          manualAPI.getMissing(workingDir),
          manualAPI.getUnassigned(workingDir),
        ]);
        let correctedCount = null;
        if (corrected.corrected?.length) {
          const { mapping } = await manualAPI.getCorrectedMapping(
            workingDir, corrected.corrected[corrected.corrected.length - 1],
          );
          correctedCount = Object.keys(mapping || {}).length;
        }
        if (active) setSummary({
          corrected: correctedCount ?? 0,
          doubtful: missing.missing?.length ?? 0,
          unassigned: unassigned.pages?.length ?? 0,
          unsorted: missing.unsorted?.length ?? 0,
          analysisRequired: Boolean(missing.analysis_required),
        });
      } catch (e) {
        if (active) setSummary({
          corrected: null, doubtful: null, unassigned: null, unsorted: null,
        });
      }
    };
    loadSummary();
    return () => { active = false; };
  }, [workingDir]);

  useEffect(() => {
    if ((mode !== 'corrected' && mode !== 'unassigned') || !workingDir) return;
    let active = true;
    setRoster(null);
    setRosterError('');
    sortAPI.inspectionStudents(workingDir).then(
      ({ students }) => { if (active) setRoster(students); },
      () => { if (active) setRosterError('Elenco studenti non disponibile. Puoi ancora inserire la matricola esatta.'); },
    );
    return () => { active = false; };
  }, [mode, workingDir]);

  const loadStatus = async () => {
    setLoadingWorkingDirs(true);
    try {
      const res = await generateAPI.getFiles();
      setWorkingDirs(res.working_dirs || []);
    } catch (e) {
      console.error(e);
      setGlobalError("Errore nel caricamento dei dati di base");
    } finally {
      setLoadingWorkingDirs(false);
    }
  };

  const changeWorkingDir = (event) => {
    viewRevision.current += 1;
    studentRevision.current += 1;
    setWorkingDir(event.target.value);
    setMode(null);
    setLoadingView(null);
    setAnalysis(null);
    setCorrectedList([]);
    setSelectedCorrected('');
    setCorrectedMapping({});
    setSelectedCorrectedStudent('');
    setShowFullPdf(false);
    setRoster(null);
    setRosterError('');
    setMissingList([]);
    setUnsortedStudents([]);
    setCurrentMissingIndex(0);
    setCurrentStudentId('');
    setStudentData(null);
    setLoadingStudent(false);
    setGlobalError('');
    setGlobalMessage('');
    setPanelError('');
    setPanelMessage('');
  };

  const loadCorrected = async () => {
    if (!workingDir) return;
    const revision = ++viewRevision.current;
    setLoadingView('corrected');
    setGlobalError('');
    setGlobalMessage('');
    try {
      const res = await manualAPI.getCorrected(workingDir);
      if (revision !== viewRevision.current) return;
      setCorrectedList(res.corrected || []);
      setMode('corrected');
      studentRevision.current += 1;
      setCurrentStudentId('');
      setStudentData(null);
      setCorrectedMapping({});
      setSelectedCorrectedStudent('');
      setSelectedCorrected(res.corrected?.[0] || '');
      if (res.corrected.length > 0) {
        await loadCorrectedMapping(res.corrected[0], revision);
      }
    } catch (e) {
      if (revision === viewRevision.current) setGlobalError("Errore nel caricamento dei PDF corretti");
    } finally {
      if (revision === viewRevision.current) setLoadingView(null);
    }
  };

  const loadCorrectedMapping = async (pdfName, revision) => {
    setGlobalError('');
    setCorrectedMapping({});
    setSelectedCorrectedStudent('');
    studentRevision.current += 1;
    setCurrentStudentId('');
    setStudentData(null);
    try {
      const res = await manualAPI.getCorrectedMapping(workingDir, pdfName);
      if (revision !== viewRevision.current) return;
      setCorrectedMapping(res.mapping || {});
      const students = Object.keys(res.mapping || {});
      if (students.length > 0) {
        setSelectedCorrectedStudent(students[0]);
        await handleStudentSelect(students[0]);
      } else {
        setSelectedCorrectedStudent('');
      }
    } catch (e) {
      if (revision === viewRevision.current) {
        setGlobalError(e.response?.data?.detail || "Indice del PDF non disponibile.");
      }
    }
  };

  const handleCorrectedPdfChange = async (e) => {
    if (review.blocked) return;
    const pdfName = e.target.value;
    const revision = ++viewRevision.current;
    setSelectedCorrected(pdfName);
    setLoadingView('corrected');
    try {
      await loadCorrectedMapping(pdfName, revision);
    } finally {
      if (revision === viewRevision.current) setLoadingView(null);
    }
  };

  const handleCorrectedStudentChange = (e) => {
    if (review.blocked) return;
    const studentId = e.target.value;
    setSelectedCorrectedStudent(studentId);
    handleStudentSelect(studentId);
  };

  const runScanAnalysis = async (revision) => {
    const { task_id: taskId } = await manualAPI.startScanAnalysis(workingDir);
    setAnalysis({ taskId, progress: 0, total: 0, message: 'Analisi delle pagine smistate...', stopping: false });
    for (;;) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      if (revision !== viewRevision.current) return false;
      const status = await manualAPI.getScanAnalysis(taskId);
      setAnalysis(current => current && ({
        ...current, progress: status.progress, total: status.total,
        message: status.message, stopping: Boolean(status.cancel_requested),
      }));
      if (status.completed) {
        if (status.error) throw new Error(status.error);
        return status.status !== 'Cancelled';
      }
    }
  };

  const stopScanAnalysis = async () => {
    if (!analysis) return;
    setAnalysis(current => current && { ...current, stopping: true });
    try {
      await manualAPI.cancelScanAnalysis(analysis.taskId);
    } catch (e) {
      setGlobalError(e.response?.data?.detail || "Impossibile interrompere l'analisi.");
    }
  };

  const loadExceptions = async (targetMode) => {
    if (!workingDir) return;
    const revision = ++viewRevision.current;
    setLoadingView(targetMode);
    setGlobalError('');
    setGlobalMessage('');
    try {
      let res = await manualAPI.getMissing(workingDir);
      if (revision !== viewRevision.current) return;
      if (targetMode === 'missing' && res.analysis_required) {
        const finished = await runScanAnalysis(revision);
        if (revision !== viewRevision.current) return;
        if (!finished) {
          setGlobalError("Analisi delle pagine interrotta: l'elenco degli esami dubbi non è completo.");
          return;
        }
        res = await manualAPI.getMissing(workingDir);
        if (revision !== viewRevision.current) return;
        if (res.analysis_required) {
          setGlobalError('Alcune pagine non sono state analizzate: ripeti il caricamento.');
          return;
        }
      }
      setMissingList(res.missing);
      setUnsortedStudents(res.unsorted);
      setMode(targetMode);
      setCurrentMissingIndex(0);
      if (targetMode === 'missing' && res.missing.length > 0) {
        await handleStudentSelect(res.missing[0].student_id);
      } else {
        studentRevision.current += 1;
        if (targetMode === 'missing') {
          setGlobalMessage(res.unassigned_pages > 0
            ? `Nessun compito smistato da verificare. Restano ${res.unassigned_pages} pagine non assegnate a uno studente.`
            : 'Nessun compito smistato da verificare.');
        }
        setPanelError('');
        setPanelMessage('');
        setCurrentStudentId('');
        setStudentData(null);
      }
    } catch (e) {
      if (revision === viewRevision.current) setGlobalError(
        e.response?.data?.detail || e.message
        || (targetMode === 'missing'
          ? 'Errore nel caricamento degli esami dubbi'
          : {
            unassigned: 'Errore nel caricamento delle pagine non assegnate',
            unsorted: 'Errore nel caricamento degli studenti senza compito smistato',
          }[targetMode]),
      );
    } finally {
      if (revision === viewRevision.current) {
        setAnalysis(null);
        setLoadingView(null);
      }
    }
  };

  const handleStudentSelect = async (id, { silent = false } = {}) => {
    if (!workingDir || !id) return;
    const revision = ++studentRevision.current;
    if (!silent) {
      setPanelError('');
      setPanelMessage('');
      setCurrentStudentId(id);
      setStudentData(null);
      setLoadingStudent(true);
    }
    try {
      const res = await manualAPI.getStudentData(workingDir, id);
      if (revision === studentRevision.current) setStudentData(res);
    } catch (e) {
      if (revision === studentRevision.current) {
        setPanelError(e.response?.data?.detail || "Errore nel caricamento dei dati dello studente");
      }
    } finally {
      if (!silent && revision === studentRevision.current) setLoadingStudent(false);
    }
  };

  const moveToMissingExam = (newIdx) => {
    if (review.blocked) return;
    if (newIdx < 0 || newIdx >= missingList.length) return;
    setCurrentMissingIndex(newIdx);
    handleStudentSelect(missingList[newIdx].student_id);
  };

  const changeStudentSearch = (value) => {
    studentRevision.current += 1;
    setCurrentStudentId(value);
    setStudentData(null);
    setLoadingStudent(false);
    setPanelError('');
    setPanelMessage('');
  };

  const loadStudentFromSearch = (event) => {
    event.preventDefault();
    if (review.blocked) return;
    const query = currentStudentId.trim();
    if (!workingDir || !query) return;
    if (mode !== 'corrected' || rosterError) {
      if (mode === 'corrected') setSelectedCorrectedStudent(Object.hasOwn(correctedMapping, query) ? query : '');
      handleStudentSelect(query);
      return;
    }
    const student = findSelectedStudent(roster ?? [], query);
    if (!student) {
      setPanelError('Seleziona uno studente dai suggerimenti oppure inserisci la matricola esatta.');
      return;
    }
    const id = student.student_id;
    setSelectedCorrectedStudent(Object.hasOwn(correctedMapping, id) ? id : '');
    handleStudentSelect(id);
  };

  const handleForcePageAnswers = async (changes) => {
    if (!workingDir || !studentData || savingAnswers) return;
    const revision = studentRevision.current;
    const studentId = studentData.student_id;
    setSavingAnswers(true);
    try {
      for (const [question, given_answers] of Object.entries(changes)) {
        await manualAPI.forceAnswer({
          working_dir: workingDir,
          student_id: studentId,
          question: Number(question),
          given_answers,
          page: review.page?.page ?? null,
        });
      }
      if (revision !== studentRevision.current) return;
      await handleStudentSelect(studentId, { silent: true });
      setPanelMessage(`${Object.keys(changes).length} risposte della pagina aggiornate con successo.`);
    } catch (e) {
      if (revision === studentRevision.current) {
        setPanelError(e.response?.data?.detail || 'Errore durante il salvataggio delle risposte.');
      }
      throw e;
    } finally {
      setSavingAnswers(false);
    }
  };

  const completeStudentReview = async () => {
    if (!workingDir || !studentData || completingReview) return;
    const studentId = studentData.student_id;
    setCompletingReview(true);
    setPanelError('');
    setPanelMessage('');
    try {
      await manualAPI.completeReview({ working_dir: workingDir, student_id: studentId });
      setPanelMessage('Revisione manuale completata.');
      if (mode !== 'missing') {
        await handleStudentSelect(studentId, { silent: true });
        return;
      }
      const result = await manualAPI.getMissing(workingDir);
      const nextIndex = Math.min(currentMissingIndex, Math.max(result.missing.length - 1, 0));
      setMissingList(result.missing);
      setUnsortedStudents(result.unsorted);
      setSummary(current => current && {
        ...current,
        doubtful: result.missing.length,
        unsorted: result.unsorted.length,
        unassigned: result.unassigned_pages,
      });
      setCurrentMissingIndex(nextIndex);
      if (result.missing.length) {
        await handleStudentSelect(result.missing[nextIndex].student_id);
      } else {
        studentRevision.current += 1;
        setCurrentStudentId('');
        setStudentData(null);
        setGlobalMessage('Tutti gli esami dubbi sono stati verificati.');
      }
    } catch (e) {
      setPanelError(e.response?.data?.detail || 'Errore durante il completamento della revisione.');
    } finally {
      setCompletingReview(false);
    }
  };

  const review = useScanReview({
    workingDir,
    studentData,
    reload: () => handleStudentSelect(studentData.student_id, { silent: true }),
    onError: setPanelError,
    onRotated: (page) => setPanelMessage(`Pagina ${page} ruotata e salvata.`),
    busy: loadingStudent || savingAnswers || completingReview || assigningPage || Boolean(loadingView),
  });

  return (
    <div className="min-h-screen relative bg-gradient-to-br from-yellow-200 via-white to-white pb-20">
      <BackButton />
      <HomeButton />
      <div className="max-w-6xl mx-auto p-6 space-y-6 pb-20">
        <header className="flex items-center gap-4 border-b pb-4 mb-8">
          <div className="bg-yellow-100 p-3 rounded-full text-yellow-700">
            <ClipboardEdit size={32} />
          </div>
          <div>
            <h1 className="text-3xl font-bold text-gray-800">Verifica manuale</h1>
            <p className="text-gray-600 mt-1">Gestisci gli esami dubbi e correggi le risposte manualmente.</p>
          </div>
        </header>


        {/* DATAFILE SELECTION */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-yellow-400 hover:shadow-md transition-all flex flex-col">
          <div className="flex items-center gap-2 mb-2">
            <label htmlFor="manual-working-dir" className="font-semibold text-gray-700">Cartella di lavoro attiva:</label>
            <HelpButton title="Revisione e verifica manuale">
              <div className="text-sm text-gray-700 space-y-3">
                <p>
                  <strong>Esami corretti:</strong> Verranno visualizzate le pagine originali dell'esame per ogni studente, insieme alle risposte rilevate. È possibile inoltre passare alla vista del PDF corretto.
                </p>
                <p>
                  <strong>Esami dubbi:</strong> Compiti con pagine smistate che richiedono un controllo: pagine mancanti, risposte dubbie, domande non lette, nessuna correzione o poche risposte rilevate (marcature troppo chiare). Ogni compito mostra il motivo.
                </p>
                <p>
                  <strong>Studenti senza compito smistato:</strong> Studenti dell’elenco a cui non è stata assegnata alcuna pagina. Questo non significa necessariamente che fossero assenti.
                </p>
                <p>
                  Sia le risposte degli esami dubbi che di quelli corretti possono essere modificate attraverso il <strong>pannello correzione manuale</strong> sottostante. Il pannello consente di forzare qualsiasi domanda, anche se non è stata segnalata come dubbia.
                </p>
              </div>
            </HelpButton>
          </div>
          <select 
            id="manual-working-dir"
            className="border border-gray-300 p-2 rounded focus:ring-2 focus:ring-orange-500 w-64"
            value={workingDir}
            onChange={changeWorkingDir}
            disabled={loadingWorkingDirs || review.blocked}
          >
            <option value="">{loadingWorkingDirs ? 'Caricamento cartelle...' : 'Seleziona...'}</option>
            {workingDirs.map(f => <option key={f} value={f}>{f}</option>)}
          </select>
          {!workingDir && <p className="mt-2 text-sm text-gray-500">Seleziona una cartella per accedere agli esami.</p>}
        </section>

        {/* GLOBAL MESSAGES (under JSON selection) */}
        {globalError && (
          <div className="bg-red-50 text-red-600 p-4 rounded-lg border border-red-200 shadow-sm flex justify-between">
            <span>{globalError}</span>
            <button onClick={() => setGlobalError('')} className="font-bold">&times;</button>
          </div>
        )}
        {globalMessage && (
          <div className="bg-emerald-50 text-emerald-600 p-4 rounded-lg border border-emerald-200 shadow-sm flex justify-between">
            <span>{globalMessage}</span>
            <button onClick={() => setGlobalMessage('')} className="font-bold">&times;</button>
          </div>
        )}

        {/* MODE */}
        <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          <button 
            onClick={loadCorrected}
            disabled={!workingDir || Boolean(loadingView) || review.blocked}
            className={`p-6 rounded-xl border-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed ${mode === 'corrected' ? 'border-blue-500 bg-blue-50' : 'border-gray-200 enabled:hover:border-blue-300 bg-white shadow-sm'}`}
          >
            <h3 className="text-xl font-bold text-blue-800 mb-2">Esami corretti</h3>
            <div className="mb-2 flex justify-center"><CountBadge value={summary?.corrected} tone="blue" /></div>
            <p className="text-sm text-gray-600">Visualizza le pagine originali e riesamina le risposte di ogni studente.</p>
          </button>
          
          <button 
            onClick={() => loadExceptions('missing')}
            disabled={!workingDir || Boolean(loadingView) || review.blocked}
            className={`p-6 rounded-xl border-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed ${mode === 'missing' ? 'border-orange-500 bg-orange-50' : 'border-gray-200 enabled:hover:border-orange-300 bg-white shadow-sm'}`}
          >
            <h3 className="text-xl font-bold text-orange-800 mb-2">Esami dubbi (da verificare)</h3>
            <div className="mb-2 flex justify-center"><CountBadge value={summary?.doubtful} tone="orange" /></div>
            <p className="text-sm text-gray-600">Rivedi i compiti smistati con anomalie: pagine mancanti, risposte dubbie o poche risposte rilevate.</p>
          </button>

          <button
            onClick={() => loadExceptions('unassigned')}
            disabled={!workingDir || Boolean(loadingView) || review.blocked}
            className={`p-6 rounded-xl border-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed ${mode === 'unassigned' ? 'border-purple-500 bg-purple-50' : 'border-gray-200 enabled:hover:border-purple-300 bg-white shadow-sm'}`}
          >
            <h3 className="text-xl font-bold text-purple-800 mb-2">Pagine non assegnate</h3>
            <div className="mb-2 flex justify-center"><CountBadge value={summary?.unassigned} tone="purple" /></div>
            <p className="text-sm text-gray-600">Attribuisci a uno studente le scansioni che lo smistamento non ha riconosciuto.</p>
          </button>

          <button
            onClick={() => loadExceptions('unsorted')}
            disabled={!workingDir || Boolean(loadingView) || review.blocked}
            className={`p-6 rounded-xl border-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed ${mode === 'unsorted' ? 'border-violet-500 bg-violet-50' : 'border-gray-200 enabled:hover:border-violet-300 bg-white shadow-sm'}`}
          >
            <h3 className="text-xl font-bold text-violet-800 mb-2">Studenti senza compito smistato</h3>
            <div className="mb-2 flex justify-center"><CountBadge value={summary?.unsorted} tone="violet" /></div>
            <p className="text-sm text-gray-600">Visualizza gli studenti a cui non è stata assegnata alcuna pagina.</p>
          </button>
        </div>

        {analysis ? (
          <div role="status" className="rounded-lg bg-blue-50 p-4 text-blue-700">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <span>{analysis.message} ({analysis.progress} / {analysis.total})</span>
              <StopTaskButton onStop={stopScanAnalysis} stopping={analysis.stopping} label="Interrompi" />
            </div>
            <div className="mt-3 h-3 overflow-hidden rounded-full bg-blue-100">
              <div className="h-full bg-blue-600 transition-all duration-300"
                style={{ width: `${analysis.total > 0 ? Math.min(100, Math.round((analysis.progress / analysis.total) * 100)) : 0}%` }} />
            </div>
            <p className="mt-2 text-sm">
              I QR delle pagine vengono letti una sola volta e conservati nel database dell'esame.
            </p>
          </div>
        ) : loadingView && (
          <div role="status" className="flex items-center justify-center gap-2 rounded-lg border bg-white p-4 text-gray-700">
            <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />
            {{
              corrected: 'Caricamento esami corretti...',
              missing: 'Caricamento esami dubbi...',
              unsorted: 'Caricamento studenti senza compito smistato...',
              unassigned: 'Caricamento pagine non assegnate...',
            }[loadingView]}
          </div>
        )}

        {/* CORRECTED VIEW */}
        {mode === 'corrected' && (
          <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-yellow-400 hover:shadow-md transition-all flex flex-col">
            <div className="flex flex-col md:flex-row items-start md:items-center gap-4 mb-4">
              <div className="flex items-center gap-4">
                <label className="font-semibold text-gray-700">Seleziona PDF:</label>
                <select 
                  className="border border-gray-300 p-2 rounded w-64"
                  value={selectedCorrected}
                  onChange={handleCorrectedPdfChange}
                  disabled={Boolean(loadingView) || review.blocked}
                >
                  {correctedList.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              
              {Object.keys(correctedMapping).length > 0 && (
                <>
                  <div className="flex items-center gap-4">
                    <label className="font-semibold text-gray-700">Studente:</label>
                    <select 
                      className="border border-gray-300 p-2 rounded w-64"
                      value={selectedCorrectedStudent}
                      onChange={handleCorrectedStudentChange}
                      disabled={review.blocked}
                    >
                      <option value="" disabled>Seleziona uno studente nel PDF...</option>
                      {Object.keys(correctedMapping).map(s => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </div>
                  
                  <div className="flex items-center ml-auto gap-2">
                    <button
                      onClick={() => setShowFullPdf(true)}
                      disabled={review.blocked}
                      className="px-4 py-2 bg-gray-600 text-white rounded-lg shadow hover:bg-gray-700 transition-colors"
                    >
                      Visualizza PDF intero
                    </button>
                  </div>
                </>
              )}
            </div>

            {/* FULL PDF MODAL */}
            {showFullPdf && selectedCorrected && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-75 p-4">
                <div className="bg-white rounded-xl shadow-2xl w-full max-w-6xl h-[90vh] flex flex-col overflow-hidden">
                  <div className="flex justify-between items-center p-4 border-b border-gray-200 bg-gray-50">
                    <h2 className="text-xl font-bold text-gray-800">Visualizzazione completa: {selectedCorrected}</h2>
                    <button 
                      onClick={() => setShowFullPdf(false)}
                      className="text-gray-500 hover:text-red-500 font-bold text-2xl px-2"
                    >
                      &times;
                    </button>
                  </div>
                  <div className="flex-1 overflow-y-auto p-4 bg-gray-100">
                    <PDFPreview url={`/api/data/${workingDir}/corrected/${selectedCorrected}`} />
                  </div>
                </div>
              </div>
            )}

            <div className="border border-gray-200 rounded overflow-hidden">
              {selectedCorrected && selectedCorrectedStudent ? (
                studentData ? (
                  <ExamPageViewer
                    key={`${selectedCorrected}-${selectedCorrectedStudent}`}
                    workingDir={workingDir}
                    review={review}
                    corrected={{
                      pdfName: selectedCorrected,
                      pages: correctedMapping[selectedCorrectedStudent],
                    }}
                  />
                ) : (
                  <p className="p-4 text-gray-500">Caricamento delle pagine dello studente...</p>
                )
              ) : selectedCorrected ? (
                <p className="p-4 text-gray-500">Seleziona uno studente o rigenera il PDF per aggiornare la mappatura.</p>
              ) : (
                <p className="p-4 text-gray-500">Nessun file selezionato</p>
              )}
            </div>
          </section>
        )}

        {/* MISSING VIEW (DOUBTS) */}
        {mode === 'missing' && missingList.length > 0 && (
          <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-yellow-400 hover:shadow-md transition-all flex flex-col">
            <div className="flex justify-between items-center bg-gray-50 p-4 rounded-lg border">
              <button 
                onClick={() => {
                  moveToMissingExam(Math.max(0, currentMissingIndex - 1));
                }}
                disabled={review.blocked || currentMissingIndex === 0}
                className="px-4 py-2 bg-white border border-gray-300 rounded shadow-sm disabled:opacity-50 hover:bg-gray-50"
              >
                &larr; Precedente
              </button>
              <div className="text-center">
                <span className="font-bold text-lg text-gray-800">Studente ID: {missingList[currentMissingIndex].student_id}</span>
                <p className="text-sm text-gray-500">Esame {currentMissingIndex + 1} di {missingList.length}</p>
                <ReviewReasons className="mt-2 inline-block text-left"
                  review={missingList[currentMissingIndex]}
                  totalQuestions={studentData?.exam_data?.questions?.length} />
              </div>
              <button 
                onClick={() => {
                  moveToMissingExam(Math.min(missingList.length - 1, currentMissingIndex + 1));
                }}
                disabled={review.blocked || currentMissingIndex === missingList.length - 1}
                className="px-4 py-2 bg-white border border-gray-300 rounded shadow-sm disabled:opacity-50 hover:bg-gray-50"
              >
                Successivo &rarr;
              </button>
            </div>
            
            {studentData ? (
              <ExamPageViewer
                key={studentData.student_id}
                workingDir={workingDir}
                review={review}
              />
            ) : (
              <p className="p-4 text-gray-500">Caricamento delle pagine dello studente...</p>
            )}
          </section>
        )}

        {mode === 'unassigned' && (
          <UnassignedPagesPanel workingDir={workingDir} roster={roster} rosterError={rosterError}
            onBusyChange={setAssigningPage}
            onChanged={() => setSummary(current => current && {
              ...current, unassigned: Math.max(0, (current.unassigned ?? 1) - 1),
            })} />
        )}

        {mode === 'unsorted' && (
          <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
            <h2 className="text-xl font-semibold text-gray-800">
              Studenti senza compito smistato ({unsortedStudents.length})
            </h2>
            {unsortedStudents.length > 0 ? (
              <>
                <p className="mt-2 text-sm text-gray-600">Nessuna pagina è stata assegnata a questi studenti. L’elenco non è un registro delle assenze.</p>
                <table className="mt-4 w-full text-left text-sm">
                  <thead><tr className="border-b"><th className="p-2">Matricola</th><th className="p-2">Nome</th></tr></thead>
                  <tbody>
                    {unsortedStudents.map(student => (
                      <tr key={student.student_id} className="border-b">
                        <td className="p-2 font-mono">{student.student_id}</td>
                        <td className="p-2">{student.fullname || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            ) : <p className="mt-2 text-sm text-gray-600">Nessuno studente senza compito smistato.</p>}
          </section>
        )}

        {mode !== 'unsorted' && mode !== 'unassigned' && <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-yellow-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold text-gray-700 border-b pb-2 flex items-center">
            Pannello correzione manuale
            <HelpButton title="Revisione e modifica manuale">
              <p className="mb-3">In questa sezione puoi visualizzare lo stato delle risposte rilevate otticamente per un preciso studente.</p>
              <p className="mb-3">Se noti un'imprecisione nel rilevamento, c'è la possibilità di modificare manualmente le singole risposte.</p>
              <div className="bg-yellow-50 border border-yellow-100 p-3 rounded mt-4">
                <p className="text-sm text-yellow-800">Le modifiche manuali effettuate qui sovrascriveranno anche i dati rilevati dal sistema per quel determinato studente nel Cartella di lavoro.</p>
              </div>
            </HelpButton>
          </h2>
          
          {panelError && (
            <div className="bg-red-50 text-red-600 p-4 rounded-lg border border-red-200 shadow-sm flex justify-between">
              <span>{panelError}</span>
              <button onClick={() => setPanelError('')} className="font-bold">&times;</button>
            </div>
          )}
          
          {panelMessage && (
            <div className="bg-emerald-50 text-emerald-600 p-4 rounded-lg border border-emerald-200 shadow-sm flex justify-between">
              <span>{panelMessage}</span>
              <button onClick={() => setPanelMessage('')} className="font-bold">&times;</button>
            </div>
          )}

          {studentData?.review?.reasons?.length > 0 && !studentData.review.manual_reviewed && (
            <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-4">
              <p className="font-medium text-amber-900">
                Questo compito richiede una verifica manuale.
              </p>
              <ReviewReasons className="mt-2"
                review={studentData.review}
                totalQuestions={studentData.exam_data.questions.length} />
              <p className="mt-2 text-sm text-amber-800">
                Controlla visivamente le pagine per distinguere omissioni reali da marcature troppo leggere o non riconosciute.
              </p>
            </div>
          )}
          
          <form onSubmit={loadStudentFromSearch} className="flex gap-4 items-end bg-blue-50 p-4 rounded-lg">
            <div className="flex-1">
              <label htmlFor="manual-student" className="block text-sm font-bold text-gray-700 mb-1">Studente ID in esame:</label>
              {mode === 'corrected' ? (
                <StudentSearchInput id="manual-student" students={roster ?? []}
                  value={currentStudentId} onChange={changeStudentSearch}
                  disabled={review.blocked}
                  className="w-full border border-gray-300 p-2 rounded focus:ring-2 focus:ring-blue-500" />
              ) : (
                <input id="manual-student" type="text" value={currentStudentId}
                  onChange={(event) => changeStudentSearch(event.target.value)}
                  disabled={!workingDir || review.blocked}
                  className="w-full border border-gray-300 p-2 rounded focus:ring-2 focus:ring-blue-500"
                  placeholder="Inserisci ID studente..." />
              )}
            </div>
            <button 
              type="submit"
              disabled={review.blocked || !workingDir || !currentStudentId.trim() || (mode === 'corrected' && !roster && !rosterError)}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 bg-blue-600 text-white rounded shadow enabled:hover:bg-blue-700 disabled:opacity-50"
            >
              {loadingStudent && <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />}
              {loadingStudent ? 'Caricamento maschera...' : 'Carica maschera esame'}
            </button>
          </form>
          {mode === 'corrected' && !roster && (
            <p className="mt-2 text-sm text-gray-600" role="status">{rosterError || 'Caricamento elenco studenti...'}</p>
          )}

          {studentData && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8 mt-6">
              
              {/* Get Answers / Correction Mask table */}
              <AnswerStatusTable review={review} />

              <div className="space-y-4">
                <ManualAnswerForm
                  key={studentData.student_id}
                  studentData={studentData} answers={review.visibleAnswers}
                  onSavePage={handleForcePageAnswers} />
                <div className="border-t pt-4">
                  <PageNavigator review={review} />
                </div>
              </div>
              
            </div>
          )}

          {studentData && mode === 'missing' && studentData.review?.needs_review && (
            <div className="mt-10 flex justify-center border-t border-gray-200 pt-6">
              <button type="button" onClick={completeStudentReview} disabled={completingReview || savingAnswers || assigningPage || review.saving || (review.blocked && !completingReview)}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-6 py-3 font-bold text-white shadow enabled:hover:bg-emerald-700 disabled:opacity-60">
                {completingReview && <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />}
                {completingReview ? 'Conferma in corso...' : 'Conferma revisione manuale completata'}
              </button>
            </div>
          )}

        </section>}

        <div className="flex justify-center gap-4 pt-4 border-t">
          {mode === 'missing' && missingList.length > 0 && (
            <button
              onClick={() => moveToMissingExam(currentMissingIndex + 1)}
              disabled={review.blocked || currentMissingIndex === missingList.length - 1}
              className="px-6 py-3 bg-orange-100 text-orange-800 font-bold rounded-lg border border-orange-300 shadow-sm enabled:hover:bg-orange-200 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {currentMissingIndex === missingList.length - 1
                ? 'Ultimo esame dubbio'
                : `Successivo (${missingList.length - currentMissingIndex - 1} ancora da verificare)`}
            </button>
          )}
          <button 
              onClick={() => navigate('/mark')}
              disabled={savingAnswers || completingReview || assigningPage || review.saving || review.blocked}
              className="px-6 py-3 bg-orange-600 text-white font-bold rounded-lg shadow-md enabled:hover:bg-orange-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Assegna i voti &rarr;
          </button>
        </div>
      </div>
    </div>
  );
}
