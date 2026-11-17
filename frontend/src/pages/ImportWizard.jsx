import React, { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, CheckCircle2, FileArchive, FileUp, RefreshCw, RotateCcw } from 'lucide-react';
import { generateAPI } from '../api/client';
import BackButton from '../components/BackButton';
import HomeButton from '../components/HomeButton';
import { usePrompt } from '../hooks/usePrompt';
import { applyQuestionResolutions, basename, findMissingQuestionReferences, questionRuleGroups } from '../utils/importWizard';

const getErrorMessage = (error) => {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : error.message;
};

export default function ImportWizard() {
  const navigate = useNavigate();
  const [importResult, setImportResult] = useState(null);
  const [availableFiles, setAvailableFiles] = useState([]);
  const [resolutions, setResolutions] = useState({});
  const [acknowledgeWarnings, setAcknowledgeWarnings] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [error, setError] = useState('');
  const { prompt, PromptModal } = usePrompt();

  const missingReferences = useMemo(
    () => findMissingQuestionReferences(importResult?.config, availableFiles),
    [importResult, availableFiles]
  );
  const unresolvedReferences = missingReferences.filter(({ index }) => {
    const resolution = resolutions[index];
    return !resolution?.file && !resolution?.exclude;
  });
  const warnings = importResult?.warnings || [];
  const activeWarnings = warnings.filter((warning) => {
    const relatedIssue = missingReferences.find(({ reference }) => (
      warning.includes(reference) || warning.includes(basename(reference))
    ));
    if (!relatedIssue) return true;
    const resolution = resolutions[relatedIssue.index];
    return !resolution?.file && !resolution?.exclude;
  });
  const reviewedConfig = importResult?.config && applyQuestionResolutions(importResult.config, resolutions);
  const allRulesExcluded = questionRuleGroups(importResult?.config).some(({ profile, rules }) => (
    rules.length > 0 && questionRuleGroups(reviewedConfig).find(group => group.profile === profile).rules.length === 0
  ));
  const canContinue = !isImporting
    && unresolvedReferences.length === 0
    && (!activeWarnings.length || acknowledgeWarnings)
    && !allRulesExcluded;

  const handleUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    setIsImporting(true);
    setImportResult(null);
    setResolutions({});
    setAcknowledgeWarnings(false);
    try {
      const isArchive = file.name.toLowerCase().endsWith('.zip');
      let result;
      if (isArchive) {
        try {
          result = await generateAPI.uploadQuestionsArchive(file);
        } catch (uploadError) {
          const detail = uploadError.response?.data?.detail;
          if (uploadError.response?.status !== 409 || detail?.code !== 'package_conflicts') throw uploadError;
          const response = await prompt(
            `Questi file sono gia' presenti ma diversi dal package:\n\n${detail.files.join('\n')}\n\nNessun file e' stato sovrascritto. Scegli se mantenere le versioni esistenti o importare copie separate con riferimenti aggiornati.`,
            '', [
              { label: 'Annulla', value: 'cancel', className: 'bg-gray-200 text-gray-800' },
              { label: 'Mantieni esistenti', value: 'keep' },
              { label: 'Importa copie separate', value: 'copy' },
            ], true,
          );
          if (!response || response.action === 'cancel') return;
          result = await generateAPI.uploadQuestionsArchive(file, response.action);
        }
      } else {
        result = await generateAPI.uploadConfig(file);
      }
      const library = await generateAPI.getFiles();
      const resultWarnings = [...new Set(result.warnings || [])];
      if (isArchive && !result.config) {
        resultWarnings.unshift('Archivio importato senza config.yaml: imposta manualmente i parametri e seleziona le domande.');
      }
      setImportResult({
        config: result.config || null,
        metadata: result.metadata || null,
        warnings: resultWarnings,
        configFolder: result.config_folder,
        reusedFiles: result.reused_files || [],
        importedFiles: result.files || []
      });
      setAvailableFiles(library.questions || []);
    } catch (uploadError) {
      setError(getErrorMessage(uploadError));
    } finally {
      setIsImporting(false);
      event.target.value = '';
    }
  };

  const setResolution = (index, file) => {
    setResolutions((current) => ({
      ...current,
      [index]: { file, exclude: false }
    }));
  };

  const uploadReplacement = async (index, event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    setIsImporting(true);
    try {
      const result = await generateAPI.uploadQuestionReplacement(file);
      setAvailableFiles((current) => [...new Set([...current, result.file])].sort());
      setResolution(index, result.file);
    } catch (uploadError) {
      setError(getErrorMessage(uploadError));
    } finally {
      setIsImporting(false);
      event.target.value = '';
    }
  };

  const toggleExcluded = (index, exclude) => {
    setResolutions((current) => ({
      ...current,
      [index]: { file: '', exclude }
    }));
  };

  const continueToGeneration = () => {
    if (!canContinue) return;
    const config = reviewedConfig;

    const warningsAfterReview = [...activeWarnings];
    const excludedCount = Object.values(resolutions).filter(({ exclude }) => exclude).length;
    if (excludedCount) {
      warningsAfterReview.push(`${excludedCount} regole di domande escluse durante la revisione.`);
    }
    navigate('/generate', {
      state: {
        importResult: {
          config,
          warnings: warningsAfterReview,
          metadata: importResult.metadata
        }
      }
    });
  };

  return (
    <div className="min-h-screen relative bg-gradient-to-br from-blue-200 via-white to-white">
      <BackButton />
      <HomeButton />
      <main className="max-w-4xl mx-auto p-6 space-y-6 pb-20">
        <header className="flex items-center gap-4 border-b pb-4">
          <div className="bg-blue-100 p-3 rounded-full text-blue-700"><FileUp size={32} /></div>
          <div>
            <h1 className="text-3xl font-bold text-gray-800">Importa compito</h1>
            <p className="text-gray-600 mt-1">Carica una configurazione legacy o un package ZIP, poi verifica i riferimenti ai file.</p>
          </div>
        </header>

        <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
          <h2 className="text-xl font-semibold text-gray-800 mb-2">1. Seleziona un file</h2>
          <p className="text-sm text-gray-600 mb-4">
            I package OMRExams ripristinano la libreria nei percorsi originali e salvano separatamente configurazione, varianti e template. I file identici vengono riutilizzati; per quelli diversi viene chiesto come procedere. Gli altri ZIP restano in una cartella dedicata.
          </p>
          <label className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-white font-semibold ${isImporting ? 'bg-gray-400' : 'bg-blue-600 hover:bg-blue-700 cursor-pointer'}`}>
            {isImporting ? <RefreshCw className="animate-spin" size={18} /> : <FileArchive size={18} />}
            {isImporting ? 'Importazione in corso…' : 'Scegli YAML o ZIP'}
            <input
              type="file"
              accept=".yaml,.yml,.zip,application/zip"
              className="hidden"
              disabled={isImporting}
              onChange={handleUpload}
            />
          </label>
          {error && (
            <p className="mt-4 flex items-center gap-2 text-sm text-red-700" role="alert">
              <AlertCircle size={18} /> {error}
            </p>
          )}
        </section>

        {importResult && (
          <>
            <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
              <h2 className="text-xl font-semibold text-gray-800 mb-2">2. Verifica i file delle domande</h2>
              {importResult.configFolder && (
                <p className="text-sm text-gray-600 mb-3">
                  Configurazione salvata in <code>{importResult.configFolder}/config/</code>.
                  {importResult.reusedFiles.length > 0 && ` ${importResult.reusedFiles.length} file gia' presenti riutilizzati.`}
                </p>
              )}
              <p className="text-sm text-gray-600 mb-4">
                Libreria disponibile: {availableFiles.length} file Markdown
                {importResult.importedFiles.length > 0 && `; ${importResult.importedFiles.length} inclusi in questo ZIP`}.
              </p>
              {missingReferences.length === 0 ? (
                <p className="flex items-center gap-2 text-sm text-green-700">
                  <CheckCircle2 size={18} /> Tutti i riferimenti delle domande sono presenti.
                </p>
              ) : (
                <div className="space-y-4">
                  {missingReferences.map((issue) => {
                    const resolution = resolutions[issue.index] || {};
                    return (
                      <div key={`${issue.index}-${issue.reference}`} className="rounded-lg border border-amber-200 bg-amber-50 p-4">
                        <p className="font-medium text-amber-950">File non trovato: <code>{issue.reference}</code></p>
                        {issue.suggestions.length > 0 && (
                          <p className="mt-1 text-sm text-amber-900">
                            Possibili corrispondenze per nome: {issue.suggestions.map(({ file, score }) => (
                              <span key={file} className="mr-2">{file} ({Math.round(score * 100)}%)</span>
                            ))}
                          </p>
                        )}
                        <div className="mt-3 flex flex-wrap items-center gap-3">
                          <select
                            className="min-w-64 flex-1 rounded border border-amber-300 bg-white p-2 text-sm"
                            value={resolution.file || ''}
                            disabled={resolution.exclude || isImporting}
                            onChange={(event) => setResolution(issue.index, event.target.value)}
                            aria-label={`Sostituisci ${issue.reference}`}
                          >
                            <option value="">Seleziona un file sostitutivo…</option>
                            {issue.suggestions.length > 0 && (
                              <optgroup label="Corrispondenze suggerite">
                                {issue.suggestions.map(({ file }) => <option key={file} value={file}>{file}</option>)}
                              </optgroup>
                            )}
                            <optgroup label="Tutti i file Markdown">
                              {availableFiles
                                .filter((file) => !issue.suggestions.some((suggestion) => suggestion.file === file))
                                .map((file) => <option key={file} value={file}>{file}</option>)}
                            </optgroup>
                          </select>
                          <label className={`inline-flex cursor-pointer items-center gap-2 rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm font-medium text-amber-950 hover:bg-amber-100 ${isImporting ? 'opacity-50' : ''}`}>
                            <FileUp size={16} /> Carica sostituto
                            <input
                              type="file"
                              accept=".md,text/markdown"
                              className="hidden"
                              disabled={isImporting}
                              onChange={(event) => uploadReplacement(issue.index, event)}
                            />
                          </label>
                          <label className="flex items-center gap-2 text-sm text-gray-700">
                            <input
                              type="checkbox"
                              checked={Boolean(resolution.exclude)}
                              onChange={(event) => toggleExcluded(issue.index, event.target.checked)}
                            />
                            Escludi questa regola
                          </label>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
              {allRulesExcluded && (
                <p className="mt-3 text-sm text-red-700" role="alert">
                  Non puoi proseguire escludendo tutte le regole di domande.
                </p>
              )}
            </section>

            {activeWarnings.length > 0 && (
              <section className="bg-amber-50 p-6 rounded-xl border border-amber-200">
                <h2 className="text-lg font-semibold text-amber-950 mb-2">Altri avvisi dell’importazione</h2>
                <ul className="list-disc pl-5 text-sm text-amber-900 space-y-1">
                  {activeWarnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}
                </ul>
                <label className="mt-4 flex items-start gap-2 text-sm text-amber-950">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={acknowledgeWarnings}
                    onChange={(event) => setAcknowledgeWarnings(event.target.checked)}
                  />
                  Ho preso visione degli avvisi non risolti e voglio continuare.
                </label>
              </section>
            )}

            <div className="flex flex-wrap justify-between gap-3">
              <button
                type="button"
                onClick={() => { setImportResult(null); setResolutions({}); }}
                className="inline-flex items-center gap-2 rounded-lg border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700 hover:bg-gray-50"
              >
                <RotateCcw size={18} /> Scegli un altro file
              </button>
              <button
                type="button"
                onClick={continueToGeneration}
                disabled={!canContinue}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2 font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Vai alla generazione <ArrowRight size={18} />
              </button>
            </div>
          </>
        )}
      </main>
      <PromptModal />
    </div>
  );
}
