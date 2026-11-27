import { useEffect, useMemo, useRef, useState } from 'react';
import { FileSearch, RefreshCw, Search } from 'lucide-react';
import { generateAPI, manualAPI, sortAPI } from '../api/client';
import BackButton from '../components/BackButton';
import HomeButton from '../components/HomeButton';
import ExamPageViewer from '../components/review/ExamPageViewer';
import PageNavigator from '../components/review/PageNavigator';
import AnswerStatusTable from '../components/review/AnswerStatusTable';
import useScanReview from '../components/review/useScanReview';
import { searchCorrectedStudents } from '../utils/correctedExamSearch';

export default function CorrectedExams() {
  const [workingDirs, setWorkingDirs] = useState([]);
  const [workingDir, setWorkingDir] = useState('');
  const [correctedPdfs, setCorrectedPdfs] = useState([]);
  const [selectedPdf, setSelectedPdf] = useState('');
  const [mapping, setMapping] = useState({});
  const [roster, setRoster] = useState([]);
  const [rosterError, setRosterError] = useState('');
  const [search, setSearch] = useState('');
  const [selectedStudent, setSelectedStudent] = useState('');
  const [studentData, setStudentData] = useState(null);
  const [loadingStudent, setLoadingStudent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const requestRevision = useRef(0);

  useEffect(() => {
    let active = true;
    generateAPI.getFiles().then(
      ({ working_dirs = [] }) => {
        if (active) setWorkingDirs(working_dirs);
      },
      () => {
        if (active) setError('Errore nel caricamento delle cartelle di lavoro.');
      },
    );
    return () => {
      active = false;
      requestRevision.current += 1;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setRoster([]);
    setRosterError('');
    if (workingDir) {
      sortAPI.inspectionStudents(workingDir).then(
        ({ students }) => { if (active) setRoster(students); },
        () => {
          if (active) setRosterError('Elenco studenti non disponibile: puoi cercare solo per matricola.');
        },
      );
    }
    return () => { active = false; };
  }, [workingDir]);

  const loadMapping = async (folder, pdfName, revision) => {
    const { mapping: pdfMapping } = await manualAPI.getCorrectedMapping(folder, pdfName);
    if (revision !== requestRevision.current) return;
    setMapping(pdfMapping || {});
    setSearch('');
    setSelectedStudent('');
    if (!Object.keys(pdfMapping || {}).length) {
      setMessage('Il PDF non contiene esami indicizzati.');
    }
  };

  const selectWorkingDir = async (event) => {
    const folder = event.target.value;
    const revision = ++requestRevision.current;
    setWorkingDir(folder);
    setCorrectedPdfs([]);
    setSelectedPdf('');
    setMapping({});
    setSearch('');
    setSelectedStudent('');
    setError('');
    setMessage('');
    if (!folder) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const { corrected = [] } = await manualAPI.getCorrected(folder);
      if (revision !== requestRevision.current) return;
      setCorrectedPdfs(corrected);
      if (!corrected.length) {
        setMessage('Non sono presenti PDF di esami corretti in questa cartella.');
        return;
      }
      setSelectedPdf(corrected[0]);
      await loadMapping(folder, corrected[0], revision);
    } catch (e) {
      if (revision === requestRevision.current) {
        setError(e.response?.data?.detail || 'Errore nel caricamento dell’indice del PDF.');
      }
    } finally {
      if (revision === requestRevision.current) setLoading(false);
    }
  };

  const selectPdf = async (event) => {
    const pdfName = event.target.value;
    const revision = ++requestRevision.current;
    setSelectedPdf(pdfName);
    setMapping({});
    setSearch('');
    setSelectedStudent('');
    setError('');
    setMessage('');
    if (!pdfName || !workingDir) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      await loadMapping(workingDir, pdfName, revision);
    } catch (e) {
      if (revision === requestRevision.current) {
        setError(e.response?.data?.detail || 'Errore nel caricamento dell’indice del PDF.');
      }
    } finally {
      if (revision === requestRevision.current) setLoading(false);
    }
  };

  const filteredStudents = useMemo(
    () => searchCorrectedStudents(mapping, roster, search),
    [mapping, roster, search],
  );

  const fetchStudent = (folder, student) => manualAPI.getStudentData(folder, student);

  useEffect(() => {
    setStudentData(null);
    if (!workingDir || !selectedStudent) return undefined;
    let active = true;
    setLoadingStudent(true);
    fetchStudent(workingDir, selectedStudent).then(
      data => { if (active) setStudentData(data); },
      e => {
        if (active) setError(e.response?.data?.detail || 'Errore nel caricamento dei dati dello studente.');
      },
    ).finally(() => {
      if (active) setLoadingStudent(false);
    });
    return () => { active = false; };
  }, [workingDir, selectedStudent]);

  const review = useScanReview({
    workingDir,
    studentData,
    reload: async () => setStudentData(await fetchStudent(workingDir, selectedStudent)),
    onError: setError,
    onRotated: page => setMessage(`Pagina ${page} ruotata e salvata.`),
    busy: loading || loadingStudent,
  });

  return (
    <div className="min-h-screen relative bg-gradient-to-br from-blue-100 via-white to-white pb-20">
      <BackButton />
      <HomeButton />
      <main className="max-w-6xl mx-auto p-6 space-y-6 pb-20">
        <header className="flex items-center gap-4 border-b pb-4 mb-8">
          <div className="bg-blue-100 p-3 rounded-full text-blue-700">
            <FileSearch size={32} />
          </div>
          <div>
            <h1 className="text-3xl font-bold text-gray-800">Esami corretti</h1>
            <p className="text-gray-600 mt-1">Cerca per matricola o nome e visualizza l’esame indicizzato nel PDF.</p>
          </div>
        </header>

        <section className="grid gap-4 md:grid-cols-2 bg-white p-6 rounded-xl shadow-sm border border-gray-200">
          <label className="block font-semibold text-gray-700">
            Cartella di lavoro
            <select value={workingDir} onChange={selectWorkingDir} disabled={review.blocked}
              className="mt-2 block w-full border border-gray-300 p-2 rounded focus:ring-2 focus:ring-blue-500 disabled:bg-gray-100">
              <option value="">Seleziona...</option>
              {workingDirs.map(folder => <option key={folder} value={folder}>{folder}</option>)}
            </select>
          </label>
          <label className="block font-semibold text-gray-700">
            PDF corretto
            <select value={selectedPdf} onChange={selectPdf} disabled={!correctedPdfs.length || loading || review.blocked}
              className="mt-2 block w-full border border-gray-300 p-2 rounded focus:ring-2 focus:ring-blue-500 disabled:bg-gray-100">
              <option value="">Seleziona un PDF...</option>
              {correctedPdfs.map(pdf => <option key={pdf} value={pdf}>{pdf}</option>)}
            </select>
          </label>
        </section>

        {loading && (
          <div role="status" className="flex items-center justify-center gap-2 rounded-lg border bg-white p-4 text-gray-700">
            <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />
            Caricamento indice...
          </div>
        )}
        {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</p>}
        {message && <p role="status" className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-blue-800">{message}</p>}

        {selectedPdf && Object.keys(mapping).length > 0 && (
          <>
            <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
              <label htmlFor="corrected-student-search" className="block font-semibold text-gray-700">
                Cerca per matricola o nome
              </label>
              <div className="relative mt-2">
                <Search size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" aria-hidden="true" />
                <input id="corrected-student-search" type="search" value={search}
                  disabled={review.blocked}
                  onChange={event => {
                    setSearch(event.target.value);
                    setSelectedStudent('');
                  }}
                  placeholder="Digita la matricola o il nome..."
                  className="w-full border border-gray-300 p-2 pl-10 rounded focus:ring-2 focus:ring-blue-500"
                  autoComplete="off" />
              </div>
              {rosterError && <p role="status" className="mt-2 text-sm text-amber-700">{rosterError}</p>}
              <p className="mt-2 text-sm text-gray-600">
                {search.trim()
                  ? `${filteredStudents.length} ${filteredStudents.length === 1 ? 'matricola trovata' : 'matricole trovate'}`
                  : `${Object.keys(mapping).length} matricole indicizzate`}
              </p>
              {search.trim() && filteredStudents.length > 0 && (
                <ul className="mt-3 max-h-64 overflow-y-auto divide-y rounded border" aria-label="Risultati della ricerca">
                  {filteredStudents.map(student => (
                    <li key={student.student_id}>
                      <button type="button" onClick={() => setSelectedStudent(student.student_id)}
                        disabled={review.blocked || loadingStudent}
                        aria-pressed={selectedStudent === student.student_id}
                        className={`w-full px-3 py-2 text-left enabled:hover:bg-blue-50 disabled:opacity-60 ${selectedStudent === student.student_id ? 'bg-blue-100 text-blue-900' : ''}`}>
                        <span className="font-mono">{student.student_id}</span>
                        {student.fullname && <span> — {student.fullname}</span>}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {search.trim() && !filteredStudents.length && (
                <p className="mt-3 text-sm text-gray-600">Nessuno studente corrisponde alla ricerca.</p>
              )}
            </section>

            {selectedStudent && (
              <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
                <div className="mb-4">
                  <h2 className="text-xl font-semibold text-gray-800">Esame — matricola {selectedStudent}</h2>
                </div>
                <div className="overflow-x-auto rounded border border-gray-200 bg-gray-50">
                  {studentData ? (
                    <ExamPageViewer
                      key={`${selectedPdf}-${selectedStudent}`}
                      workingDir={workingDir}
                      review={review}
                      corrected={{ pdfName: selectedPdf, pages: mapping[selectedStudent] }}
                    />
                  ) : (
                    <p className="flex items-center gap-2 p-4 text-gray-500" role="status">
                      <RefreshCw size={18} className="motion-safe:animate-spin" aria-hidden="true" />
                      Caricamento delle pagine dello studente...
                    </p>
                  )}
                </div>
                {studentData && (
                  <div className="mt-6 space-y-6">
                    <AnswerStatusTable review={review} />
                    <div className="border-t pt-4">
                      <PageNavigator review={review} />
                    </div>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
