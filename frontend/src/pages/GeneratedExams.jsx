import React, { useEffect, useState } from 'react';
import { Download, ExternalLink, FileText, RefreshCw } from 'lucide-react';
import { dashboardAPI } from '../api/client';
import BackButton from '../components/BackButton';
import HomeButton from '../components/HomeButton';
import StopTaskButton from '../components/StopTaskButton';
import { getDistributionFileInfo } from '../utils/distributionFilenames';

function TaskProgressBox({ status, fallback, onStop, stopping }) {
  const percent = status && status.total > 0
    ? Math.min(100, Math.round((status.progress / status.total) * 100))
    : 0;
  return (
    <div role="status" className="p-4 rounded-lg bg-blue-50 text-blue-700">
      <div className="flex items-center justify-between gap-4">
        <span>{status ? `${status.message} (${status.progress} / ${status.total})` : fallback}</span>
        {onStop && (
          <StopTaskButton onStop={onStop} stopping={stopping || status?.cancel_requested} label="Interrompi" />
        )}
      </div>
      <div className="mt-3 bg-blue-100 rounded-full h-3 overflow-hidden">
        <div className="bg-blue-600 h-full transition-all duration-300" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export default function GeneratedExams() {
  const [pdfs, setPdfs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [bookletTask, setBookletTask] = useState(null);
  const [bookletStatus, setBookletStatus] = useState(null);
  const [bookletError, setBookletError] = useState(null);
  const [startingBooklet, setStartingBooklet] = useState(false);
  const [validationTask, setValidationTask] = useState(null);
  const [validationStatus, setValidationStatus] = useState(null);
  const [validationError, setValidationError] = useState(null);
  const [startingValidation, setStartingValidation] = useState(false);
  const [distributionTask, setDistributionTask] = useState(null);
  const [distributionStatus, setDistributionStatus] = useState(null);
  const [distributionError, setDistributionError] = useState(null);
  const [startingDistribution, setStartingDistribution] = useState(false);
  const [stoppingTask, setStoppingTask] = useState(null);
  const [halfRow, setHalfRow] = useState(6);

  const loadPdfs = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await dashboardAPI.getGeneratedPdfs();
      setPdfs(data.pdfs);
    } catch (err) {
      setError(err.response?.data?.detail || err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPdfs();
  }, []);

  useEffect(() => {
    const kinds = {
      validation: {
        task: validationTask,
        getStatus: dashboardAPI.getQrValidationStatus,
        setStatus: setValidationStatus,
        setTask: setValidationTask,
        setError: setValidationError,
        errorPrefix: 'Impossibile controllare la verifica',
        reload: false,
      },
      booklet: {
        task: bookletTask,
        getStatus: dashboardAPI.getBookletStatus,
        setStatus: setBookletStatus,
        setTask: setBookletTask,
        setError: setBookletError,
        errorPrefix: 'Impossibile controllare la conversione',
        reload: true,
      },
      distribution: {
        task: distributionTask,
        getStatus: dashboardAPI.getDistributionStatus,
        setStatus: setDistributionStatus,
        setTask: setDistributionTask,
        setError: setDistributionError,
        errorPrefix: 'Impossibile controllare la preparazione delle mazzette',
        reload: true,
      },
    };
    const kind = Object.values(kinds).find(({ task }) => Boolean(task));
    if (!kind) return;
    let active = true;
    let timer;
    const check = async () => {
      try {
        const status = await kind.getStatus(kind.task);
        if (!active) return;
        kind.setStatus(status);
        if (status.completed) {
          kind.setTask(null);
          setStoppingTask(null);
          if (status.error) kind.setError(status.error);
          else if (kind.reload && status.status !== 'Cancelled') loadPdfs();
        } else {
          timer = window.setTimeout(check, 1500);
        }
      } catch (err) {
        if (active) {
          kind.setError(`${kind.errorPrefix}: ${err.response?.data?.detail || err.message}`);
          if (err.response?.status === 404) {
            kind.setTask(null);
            setStoppingTask(null);
          } else {
            timer = window.setTimeout(check, 1500);
          }
        }
      }
    };
    check();
    return () => { active = false; window.clearTimeout(timer); };
  }, [bookletTask, validationTask, distributionTask]);

  const startBooklet = async (folder, filename) => {
    setBookletError(null);
    setBookletStatus(null);
    setStartingBooklet(true);
    try {
      const result = await dashboardAPI.startBooklet(folder, filename);
      setBookletTask(result.task_id);
    } catch (err) {
      setBookletError(err.response?.data?.detail || err.message);
    } finally {
      setStartingBooklet(false);
    }
  };

  const startValidation = async (folder, filename) => {
    setValidationError(null);
    setValidationStatus(null);
    setStartingValidation(true);
    try {
      const result = await dashboardAPI.startQrValidation(folder, filename);
      setValidationTask(result.task_id);
    } catch (err) {
      setValidationError(err.response?.data?.detail || err.message);
    } finally {
      setStartingValidation(false);
    }
  };

  const startDistribution = async (folder, filename, paper) => {
    setDistributionError(null);
    setDistributionStatus(null);
    const size = Number.parseInt(halfRow, 10);
    if (!Number.isInteger(size) || size < 1) {
      setDistributionError('La numerosità per mezza fila deve essere un intero maggiore di zero.');
      return;
    }
    setStartingDistribution(true);
    try {
      const result = await dashboardAPI.startDistribution(folder, filename, size, paper);
      setDistributionTask(result.task_id);
    } catch (err) {
      setDistributionError(err.response?.data?.detail || err.message);
    } finally {
      setStartingDistribution(false);
    }
  };

  const stopTask = async (id, cancel, setError) => {
    setStoppingTask(id);
    try {
      await cancel(id);
    } catch (err) {
      setError(err.response?.data?.detail || err.message);
      setStoppingTask(null);
    }
  };

  const busy = startingBooklet || startingValidation || startingDistribution
    || Boolean(bookletTask) || Boolean(validationTask) || Boolean(distributionTask);
  const report = validationStatus?.result_data;

  return (
    <div className="min-h-screen relative bg-gradient-to-br from-blue-200 via-white to-white">
      <BackButton />
      <HomeButton />
      <div className="max-w-6xl mx-auto p-6 space-y-8 pb-20">
        <header className="flex items-center gap-4 border-b pb-4 mb-8">
          <div className="bg-blue-100 p-3 rounded-full text-blue-700">
            <FileText size={32} />
          </div>
          <div>
            <h1 className="text-3xl font-bold text-gray-800">Esami generati</h1>
            <p className="text-gray-600 mt-1">Apri o scarica i PDF presenti nelle cartelle degli esami.</p>
          </div>
        </header>

        {bookletError && <p role="alert" className="p-4 rounded-lg bg-red-50 text-red-700">{bookletError}</p>}
        {validationError && <p role="alert" className="p-4 rounded-lg bg-red-50 text-red-700">{validationError}</p>}
        {distributionError && <p role="alert" className="p-4 rounded-lg bg-red-50 text-red-700">{distributionError}</p>}
        {validationTask && (
          <TaskProgressBox status={validationStatus} fallback="Avvio della verifica dei QR..."
            onStop={() => stopTask(validationTask, dashboardAPI.cancelQrValidation, setValidationError)}
            stopping={stoppingTask === validationTask} />
        )}
        {report && (
          <div role={report.valid ? 'status' : 'alert'} className={`p-4 rounded-lg ${report.valid ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>
            <p className="font-semibold">{report.valid ? 'Verifica superata' : 'Verifica non superata'}: {report.pdf_filename}</p>
            <p className="text-sm mt-1">JSON: {report.json_filename} — {report.exams_checked} compiti, {report.qr_pages} pagine con QR su {report.pages_total}, {report.padding_pages} pagine bianche di riempimento.</p>
            {report.seed != null && <p className="text-sm">Seed della generazione: {report.seed}</p>}
            {report.is_chunk && <p className="text-sm">Verificati i compiti di questa parte; il JSON contiene {report.json_exams} compiti complessivi.</p>}
            {report.issues.length > 0 && (
              <ul className="list-disc pl-5 mt-3 text-sm space-y-1 max-h-80 overflow-auto">
                {report.issues.map((issue, index) => (
                  <li key={index}>
                    {issue.page != null && `Pagina ${issue.page}: `}
                    {issue.student_id && `Matricola ${issue.student_id}: `}
                    {issue.message}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {bookletTask && (
          <TaskProgressBox status={bookletStatus} fallback="Preparazione del libretto..."
            onStop={() => stopTask(bookletTask, dashboardAPI.cancelBooklet, setBookletError)}
            stopping={stoppingTask === bookletTask} />
        )}
        {bookletStatus?.status === 'Completed' && (
          <p className="p-4 rounded-lg bg-green-50 text-green-700">
            Libretto creato: {bookletStatus.result_data?.filename}
          </p>
        )}
        {distributionTask && (
          <TaskProgressBox
            status={distributionStatus}
            fallback="Preparazione delle mazzette..."
            onStop={() => stopTask(distributionTask, dashboardAPI.cancelDistribution, setDistributionError)}
            stopping={stoppingTask === distributionTask}
          />
        )}
        {[validationStatus, bookletStatus, distributionStatus].some(status => status?.status === 'Cancelled') && (
          <p role="status" className="p-4 rounded-lg bg-amber-50 text-amber-800">Operazione interrotta.</p>
        )}
        {distributionStatus?.status === 'Completed' && (
          <p className="p-4 rounded-lg bg-green-50 text-green-700">
            Mazzette create: {distributionStatus.result_data?.filenames?.join(', ')}
          </p>
        )}

        <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="p-4 border-b border-gray-200 flex flex-wrap justify-between items-center gap-4 bg-gray-50">
            <h2 className="text-lg font-bold text-gray-800">PDF disponibili</h2>
            <div className="flex items-center gap-4">
              <label className="flex items-center gap-2 text-sm text-gray-700">
                Numerosità per mezza fila
                <input
                  type="number"
                  min="1"
                  value={halfRow}
                  onChange={(event) => setHalfRow(event.target.value)}
                  className="w-20 px-2 py-1 border border-gray-300 rounded-md"
                  aria-label="Numerosità per mezza fila"
                />
              </label>
              <button type="button" onClick={loadPdfs} disabled={loading} className="flex items-center gap-2 text-blue-700 hover:text-blue-900 disabled:opacity-50">
                <RefreshCw size={18} /> Aggiorna
              </button>
            </div>
          </div>
          {error ? (
            <p role="alert" className="p-6 text-red-700">Errore nel caricamento dei PDF: {error}</p>
          ) : loading ? (
            <p className="p-6 text-gray-500">Caricamento PDF in corso...</p>
          ) : pdfs.length === 0 ? (
            <p className="p-6 text-gray-500">Nessun PDF di esame trovato.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead className="bg-gray-50 text-gray-600 text-sm border-b">
                  <tr>
                    <th className="p-4">Cartella</th>
                    <th className="p-4">File</th>
                    <th className="p-4">Azioni</th>
                  </tr>
                </thead>
                <tbody>
                  {pdfs.map(({ folder, filename, interrupted, paper_format }) => {
                    const url = `/api/data/${[folder, filename].filter(Boolean).map(encodeURIComponent).join('/')}`;
                    const stem = filename.replace(/\.pdf$/i, '');
                    const { isDistribution, isFirstDistribution } = getDistributionFileInfo(filename);
                    const zipUrl = `/api/dashboard/distribution-zip?${new URLSearchParams({ folder, filename })}`;
                    const hasA3Booklet = pdfs.some(pdf => (
                      pdf.folder === folder && pdf.paper_format === 'A3' &&
                      pdf.filename.match(/^(.+)-libretto-A3(?:-\d+)?\.pdf$/i)?.[1] === stem
                    ));
                    return (
                      <tr key={url} className="border-b last:border-0">
                        <td className="p-4 text-gray-700 break-words">{folder || 'data'}</td>
                        <td className="p-4 font-medium text-gray-800 break-all">
                          {filename}
                          {interrupted && (
                            <span className="block mt-1 text-sm font-semibold text-orange-700">
                              Generazione interrotta: file potenzialmente incompleto
                            </span>
                          )}
                        </td>
                        <td className="p-4">
                          <div className="flex flex-wrap gap-4">
                            <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-blue-700 hover:underline" aria-label={`Apri ${filename}`}>
                              <ExternalLink size={16} /> Apri
                            </a>
                            <a href={url} download={filename} className="inline-flex items-center gap-1 text-blue-700 hover:underline" aria-label={`Scarica ${filename}`}>
                              <Download size={16} /> Scarica
                            </a>
                            {isFirstDistribution && !interrupted && (
                              <a href={zipUrl} className="inline-flex items-center gap-1 text-blue-700 hover:underline" aria-label={`Scarica tutte le mazzette della serie ${filename} in ZIP`}>
                                <Download size={16} /> Scarica serie ZIP
                              </a>
                            )}
                            {paper_format !== 'A3' && !isDistribution && !hasA3Booklet && (
                              <button
                                type="button"
                                disabled={interrupted || busy}
                                onClick={() => startBooklet(folder, filename)}
                                className="text-blue-700 hover:underline disabled:text-gray-400 disabled:no-underline"
                                aria-label={`Prepara libretto A3 da ${filename}`}
                              >
                                Prepara libretto A3
                              </button>
                            )}
                            {paper_format === 'A4' && !isDistribution && ['A3', 'A4'].map(paper => (
                              <button
                                key={paper}
                                type="button"
                                disabled={interrupted || busy}
                                onClick={() => startDistribution(folder, filename, paper)}
                                className="text-blue-700 hover:underline disabled:text-gray-400 disabled:no-underline"
                                aria-label={`Prepara mazzette ${paper} per la consegna da ${filename}`}
                              >
                                Mazzette consegna {paper}
                              </button>
                            ))}
                            {paper_format === 'A4' && !isDistribution && (
                              <button
                                type="button"
                                disabled={interrupted || busy}
                                onClick={() => startValidation(folder, filename)}
                                className="text-blue-700 hover:underline disabled:text-gray-400 disabled:no-underline"
                                aria-label={`Verifica QR e correzioni di ${filename}`}
                              >
                                Verifica QR e correzioni
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <p className="text-sm text-gray-600">I file prodotti da generazioni interrotte potrebbero essere incompleti.</p>
      </div>
    </div>
  );
}
