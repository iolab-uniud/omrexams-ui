import React, { useState, useEffect } from 'react';
import { generateAPI } from '../api/client';
import { Play, Square, Upload, CheckCircle2, AlertCircle, ArrowLeft, FilePlus, X, FileText, Copy, Plus, Search, Download } from 'lucide-react';
import HeaderFooterEditor from '../components/HeaderFooterEditor';
import { useNavigate, useLocation } from 'react-router-dom';
import PDFPreview from '../components/PDFPreview';
import BackButton from '../components/BackButton';
import HomeButton from '../components/HomeButton';
import HelpButton from '../components/HelpButton';
import QuestionSettings from '../components/QuestionSettings';
import { renameVariant, orderedSelector } from '../utils/profileEditor';
import { imagesToMarkdown, markdownImagesToHtml } from '../utils/editorImages';
import { usePrompt } from '../hooks/usePrompt';

const LayoutWarnings = ({ warnings, truncated = 0 }) => {
  if (!warnings?.length) return null;
  return (
    <div role="alert" className="mt-4 p-4 bg-orange-50 border border-orange-200 rounded text-orange-800">
      <p className="font-bold">Possibili sconfinamenti nell'area di lettura ottica</p>
      <ul className="list-disc ml-5 mt-2">
        {warnings.map((warning, index) => <li key={index}>{warning}</li>)}
      </ul>
      {truncated > 0 && <p className="mt-2">Altri avvisi non mostrati: {truncated}.</p>}
    </div>
  );
};

const mapQuestionRules = (questions) => {
  const selectedQuestions = questions.filter(question => question.from && question.draw);

  return selectedQuestions.map((question) => {
    const rule = {
      from: question.from,
      draw: parseInt(question.draw, 10)
    };

    if (question.range == null) return rule;
    if (!Array.isArray(question.range) || question.range.length !== 2) {
      throw new Error('Ogni intervallo deve contenere un indice iniziale e uno finale.');
    }

    const parseBound = (value, label) => {
      if (value === '' || value == null) return null;
      const parsed = Number(value);
      if (!Number.isInteger(parsed) || parsed < 1) {
        throw new Error(`L'indice ${label} dell'intervallo deve essere un intero positivo.`);
      }
      return parsed;
    };

    const start = parseBound(question.range[0], 'iniziale');
    const end = parseBound(question.range[1], 'finale');
    if (start !== null && end !== null && end < start) {
      throw new Error("L'indice finale deve essere maggiore o uguale a quello iniziale.");
    }

    if (start !== null || end !== null) {
      rule.range = [start, end];
    }
    return rule;
  });
};

// Helper function to translate HTML (Quill) to LaTeX
const translateToLatex = (text) => {
  if (!text) return text;
  let latex = imagesToMarkdown(text, 'data');
  
  // New magic variables
  latex = latex.replace(/\{\{NOME\}\}/g, '\\thestudent');
  latex = latex.replace(/\{\{MATRICOLA\}\}/g, '\\thematriculationno');
  latex = latex.replace(/\{\{DATA\}\}/g, '\\thedate');
  latex = latex.replace(/\{\{PAGINA\}\}/g, '\\thepage');
  
  // Compatibility of old texts
  if (!latex.includes('\\thepage')) latex = latex.replace(/Numero di pagina/gi, '\\thepage');
  if (!latex.includes('\\thedate')) latex = latex.replace(/Data dell'esame/gi, 'Data: \\thedate');
  if (!latex.includes('\\thestudent')) latex = latex.replace(/Nome del candidato/gi, 'Candidato: \\thestudent');
  if (!latex.includes('\\thematriculationno')) latex = latex.replace(/Matricola/gi, 'Matricola: \\thematriculationno');

  // HTML management from Quill
  if (latex.includes('<')) {
    // Quill applies ql-align-* classes to <p> tags
    latex = latex.replace(/<p class="ql-align-center">(.*?)<\/p>/g, '\\begin{center}$1\\end{center}');
    latex = latex.replace(/<p class="ql-align-right">(.*?)<\/p>/g, '\\begin{flushright}$1\\end{flushright}');
    latex = latex.replace(/<p class="ql-align-justify">(.*?)<\/p>/g, '$1');

    // We keep the <div>s for backwards compatibility
    latex = latex.replace(/<div class="ql-align-center">(.*?)<\/div>/g, '\\begin{center}$1\\end{center}');
    latex = latex.replace(/<div class="ql-align-right">(.*?)<\/div>/g, '\\begin{flushright}$1\\end{flushright}');
    latex = latex.replace(/<div class="ql-align-justify">(.*?)<\/div>/g, '$1');
    latex = latex.replace(/<div[^>]*>(.*?)<\/div>/g, '$1 \\newline ');
    
    latex = latex.replace(/<strong>(.*?)<\/strong>/g, '\\textbf{$1}');
    latex = latex.replace(/<em>(.*?)<\/em>/g, '\\textit{$1}');
    latex = latex.replace(/<u>(.*?)<\/u>/g, '\\underline{$1}');
    
    latex = latex.replace(/<p><br><\/p>/g, ' \\newline ');
    latex = latex.replace(/<\/p>/g, ' \\newline ');
    latex = latex.replace(/<p[^>]*>/g, '');
    latex = latex.replace(/<br\s*\/?>/g, ' \\newline ');
    
    latex = latex.replace(/<[^>]+>/g, '');
    latex = latex.replace(/&nbsp;/g, ' ');
    latex = latex.replace(/&lt;/g, '<');
    latex = latex.replace(/&gt;/g, '>');
    latex = latex.replace(/&amp;/g, '&');
    
    latex = latex.replace(/( \\newline )+$/g, '');
  } else {
    latex = latex.replace(/\n/g, ' \\newline ');
  }
  
  return latex.trim();
};

// Reverse function to decode LaTeX saved in YAML files and restore it to the Quill HTML editor
const latexToHtml = (latex) => {
  if (!latex) return latex;
  let html = markdownImagesToHtml(latex, 'data');

  // Inline formatting first: the variables below introduce braces ({{DATA}}...)
  // that would break these regexes and corrupt the saved placeholders.
  html = html.replace(/\\textbf\{([^}]+)\}/g, '<strong>$1</strong>');
  html = html.replace(/\\textit\{([^}]+)\}/g, '<em>$1</em>');
  html = html.replace(/\\underline\{([^}]+)\}/g, '<u>$1</u>');

  // Variables
  html = html.replace(/\\thestudent/g, '{{NOME}}');
  html = html.replace(/\\thematriculationno/g, '{{MATRICOLA}}');
  html = html.replace(/\\thedate/g, '{{DATA}}');
  html = html.replace(/\\thepage/g, '{{PAGINA}}');
  
  // Alignments (multiline support)
  html = html.replace(/\\begin\{center\}([\s\S]*?)\\end\{center\}/g, '<p class="ql-align-center">$1</p>');
  html = html.replace(/\\begin\{flushright\}([\s\S]*?)\\end\{flushright\}/g, '<p class="ql-align-right">$1</p>');
  
  // Newlines
  html = html.replace(/ \\newline /g, '<br>');
  html = html.replace(/\\newline/g, '<br>');
  
  // Wrap in <p> if needed to be digested well by Quill
  if (!html.includes('<p')) {
    html = `<p>${html}</p>`;
  }
  
  return html;
};

const buildConfigPayload = (config) => {
  const payload = JSON.parse(JSON.stringify(config));
  payload.seed = parseGenerationSeed(payload.seed);
  payload.header = translateToLatex(payload.header);
  payload.preamble = translateToLatex(payload.preamble);
  payload.footer = translateToLatex(payload.footer);

  if (!payload.exam.max_questions) delete payload.exam.max_questions;
  if (!payload.exam.max_open_questions) delete payload.exam.max_open_questions;
  if (!payload.exam.page_limits) delete payload.exam.page_limits;

  const mappedQuestions = mapQuestionRules(payload.questions || []);
  payload.questions = mappedQuestions.length > 0 ? mappedQuestions : undefined;
  for (const profile of Object.values(payload.profiles || {})) {
    if (profile.questions !== undefined) profile.questions = mapQuestionRules(profile.questions);
  }
  return payload;
};

const createDefaultConfig = () => ({
  seed: 42,
  exam: { name: 'Esame', language: 'it', shuffle_questions: true, shuffle_answers: true, max_questions: '', max_open_questions: '', page_limits: '', qr_eclevel: 'H' },
  choices: { circled: false, usesf: false, oneparchoices: false },
  paper: 'A4',
  dyslexia: false,
  easyreading: false,
  header: '',
  footer: '',
  preamble: '',
  excel: {
    data_marker: { skip_until: '', on_column: 0, skip_rows: 0 },
    fields: { id: 'id', name: 'name', surname: 'surname', email: '' }
  },
  questions: []
});

const normalizeConfig = (savedConfig) => {
  const config = createDefaultConfig();
  if (!savedConfig || typeof savedConfig !== 'object') return config;

  if (savedConfig.exam && typeof savedConfig.exam === 'object') {
    config.exam = { ...config.exam, ...savedConfig.exam };
    const language = String(config.exam.language ?? '').trim().toLowerCase();
    if (['italian', 'italiano', 'it'].includes(language)) config.exam.language = 'it';
    if (['english', 'inglese', 'en'].includes(language)) config.exam.language = 'en';
  }
  if (savedConfig.choices && typeof savedConfig.choices === 'object') {
    config.choices = { ...config.choices, ...savedConfig.choices };
  }
  if (savedConfig.excel && typeof savedConfig.excel === 'object') {
    config.excel = { ...config.excel, ...savedConfig.excel };
    if (savedConfig.excel.data_marker && typeof savedConfig.excel.data_marker === 'object') {
      config.excel.data_marker = { ...config.excel.data_marker, ...savedConfig.excel.data_marker };
    }
    if (savedConfig.excel.fields && typeof savedConfig.excel.fields === 'object') {
      config.excel.fields = { ...config.excel.fields, ...savedConfig.excel.fields };
    }
  }

  ['seed', 'paper', 'dyslexia', 'easyreading', 'header', 'footer', 'preamble', 'profiles', 'profile_selector'].forEach(key => {
    if (savedConfig[key] !== undefined && savedConfig[key] !== null) config[key] = savedConfig[key];
  });
  config.header = latexToHtml(config.header);
  config.preamble = latexToHtml(config.preamble);
  config.footer = latexToHtml(config.footer);
  if (Array.isArray(savedConfig.questions)) {
    config.questions = savedConfig.questions.map(question => {
      const rule = question && typeof question === 'object' ? question : {};
      return {
        ...rule,
        from: rule.from ?? rule.source ?? '',
        draw: rule.draw ?? rule.use ?? 1
      };
    });
  }
  return config;
};

const getConfigWarnings = (config) => {
  const warnings = [];
  if (config?.exam?.grading_scale !== undefined) {
    warnings.push('exam.grading_scale è conservato ma non applicato dalla generazione web.');
  }
  if (config?.excel?.encoding !== undefined) {
    warnings.push('excel.encoding è conservato ma non applicato ai file Excel.');
  }
  return warnings;
};

const getRequestError = (error) => {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : error.message;
};

const parseGenerationSeed = (value) => {
  if (value === '' || value === null || value === undefined) {
    throw new Error('Inserisci un seed intero valido.');
  }
  const seed = Number(value);
  if (!Number.isSafeInteger(seed)) {
    throw new Error('Il seed deve essere un intero valido.');
  }
  return seed;
};

const buildStudentFilter = (runtime) => {
  if (!runtime.student_filter_enabled) return undefined;

  const column = runtime.student_filter_column.trim();
  const value = runtime.student_filter_value.trim();
  if (!column) throw new Error('Indica la colonna Excel da usare per il filtro.');
  if (['equals', 'contains'].includes(runtime.student_filter_operator) && !value) {
    throw new Error('Indica il valore da usare per il filtro Excel.');
  }

  return {
    column,
    operator: runtime.student_filter_operator,
    value: ['equals', 'contains'].includes(runtime.student_filter_operator) ? value : undefined
  };
};

export default function Generate() {
  const navigate = useNavigate();
  const location = useLocation();
  const importResult = location.state?.importResult;
  const [config, setConfig] = useState(() => (
    importResult?.config ? normalizeConfig(importResult.config) : createDefaultConfig()
  ));

  const [runtime, setRuntime] = useState({
    date: new Date().toISOString().split('T')[0],
    is_anonymous: false,
    num_anonymous_exams: 1,
    selected_student_file: '',
    student_filter_enabled: false,
    student_filter_column: 'Misure Compensative',
    student_filter_operator: 'not_empty',
    student_filter_value: '',
    output_prefix: 'esame_generato',
    split: '',
    rotated: false,
    save_config: false,
    config_output_name: '',
    dyslexia_count: '',
    check_overfull: false
  });

  const [availableFiles, setAvailableFiles] = useState({ questions: [], students: [], working_dirs: [], jsons_by_dir: {}, configs_by_dir: {} });
  const [taskId, setTaskId] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState(null);
  const [streamError, setStreamError] = useState(null);
  const [cancelError, setCancelError] = useState(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isSavingConfig, setIsSavingConfig] = useState(false);
  const [imageUploads, setImageUploads] = useState(0);
  const onImageUploadStateChange = (active) => setImageUploads(count => count + (active ? 1 : -1));
  const [configSaveMessage, setConfigSaveMessage] = useState('');
  const [studentColumns, setStudentColumns] = useState([]);
  const [columnsFile, setColumnsFile] = useState('');
  const [columnsLoading, setColumnsLoading] = useState(false);
  const [columnsError, setColumnsError] = useState('');
  const [selectedProfile, setSelectedProfile] = useState('');
  const profileNames = Object.keys(config.profiles || {});
  const activeProfile = profileNames.includes(selectedProfile) ? selectedProfile : profileNames[0];
  const matchingStudentColumn = value => studentColumns.find(column => column.toLowerCase() === String(value || '').trim().toLowerCase()) ?? value ?? '';
  const hasQuestionRules = [config, ...Object.values(config.profiles || {})].some(options => (
    options.questions?.some(rule => rule.from && Number(rule.draw) > 0)
  ));
  const [isCancelling, setIsCancelling] = useState(false);
  const [isCheckingActive, setIsCheckingActive] = useState(true);
  const [importWarnings, setImportWarnings] = useState(() => [
    ...(importResult?.warnings || []),
    ...getConfigWarnings(importResult?.config)
  ]);
  const [packageMetadata, setPackageMetadata] = useState(() => ({
    description: '',
    course: '',
    author: '',
    notes: '',
    ...(importResult?.metadata || {})
  }));
  const [isExportingPackage, setIsExportingPackage] = useState(false);
  const [exportMessage, setExportMessage] = useState(null);
  const [dataDir, setDataDir] = useState('');
  const [workingDir, setWorkingDir] = useState('');
  const [selectedConfig, setSelectedConfig] = useState('');
  
  const [isTestLoading, setIsTestLoading] = useState(false);
  const [testPdfUrl, setTestPdfUrl] = useState(null);
  const [testPdfSeed, setTestPdfSeed] = useState(null);
  const [testWarnings, setTestWarnings] = useState([]);
  const [showTestModal, setShowTestModal] = useState(false);
  const [testOutputPrefix, setTestOutputPrefix] = useState('test_layout');
  
  const { prompt, PromptModal } = usePrompt();

  useEffect(() => {
    loadFiles().catch(e => {
      console.error(e);
      setError(getRequestError(e));
    });
  }, []);

  useEffect(() => {
    let mounted = true;
    if (!runtime.selected_student_file) {
      setStudentColumns([]);
      setColumnsFile('');
      setColumnsError('');
      setColumnsLoading(false);
      return;
    }
    setColumnsLoading(true);
    setColumnsError('');
    const marker = config.excel.data_marker;
    generateAPI.getStudentColumns(runtime.selected_student_file, marker)
      .then(({ columns, skip_rows }) => {
        if (!mounted) return;
        setStudentColumns(columns);
        setColumnsFile(runtime.selected_student_file);
        setRuntime(previous => {
          const column = columns.find(value => value.toLowerCase() === previous.student_filter_column.trim().toLowerCase());
          return column ? { ...previous, student_filter_column: column } : previous;
        });
        setConfig(previous => {
          const fields = { ...previous.excel.fields };
          const aliases = {
            id: ['id', 'matricola'], name: ['name', 'nome'],
            surname: ['surname', 'cognome'], email: ['email', 'e-mail']
          };
          for (const [key, candidates] of Object.entries(aliases)) {
            const current = fields[key] || '';
            const match = columns.find(column => column.toLowerCase() === current.trim().toLowerCase());
            if (match) fields[key] = match;
            else if (!current || current === key) {
              const suggested = columns.find(column => candidates.includes(column.toLowerCase()));
              if (suggested) fields[key] = suggested;
            }
          }
          const updated = { ...previous, excel: {
            ...previous.excel, fields, data_marker: { ...previous.excel.data_marker, skip_rows }
          } };
          if (previous.profile_selector) {
            const selector = previous.profile_selector;
            if (selector.rules) {
              updated.profile_selector = { ...selector, rules: selector.rules.map(rule => ({
                ...rule, column: columns.find(column => column.toLowerCase() === rule.column.trim().toLowerCase()) ?? rule.column
              })) };
            } else {
              const match = columns.find(column => column.toLowerCase() === selector.column.trim().toLowerCase());
              if (match) updated.profile_selector = { ...selector, column: match };
            }
          }
          return updated;
        });
      })
      .catch(e => {
        if (mounted) {
          setStudentColumns([]);
          setColumnsError(getRequestError(e));
        }
      })
      .finally(() => { if (mounted) setColumnsLoading(false); });
    return () => { mounted = false; };
  }, [runtime.selected_student_file, config.excel.data_marker?.skip_rows, config.excel.data_marker?.on_column, config.excel.data_marker?.skip_until]);

  useEffect(() => {
    let mounted = true;
    generateAPI.getActiveGeneration()
      .then(active => {
        if (mounted && active) {
          setWorkingDir(active.working_dir);
          setRuntime(prev => ({ ...prev, output_prefix: active.output_prefix }));
          setTaskId(active.task_id);
        }
      })
      .catch(e => {
        if (mounted) setError(`Impossibile controllare la generazione attiva: ${getRequestError(e)}`);
      })
      .finally(() => {
        if (mounted) setIsCheckingActive(false);
      });
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    if (!taskId) return;
    const sse = new EventSource(`/api/sse/stream/${taskId}`);
    sse.onmessage = (e) => {
      const data = JSON.parse(e.data);
      setStreamError(null);
      if (data.error && data.completed === undefined) {
        setError(data.error);
        sse.close();
        setTaskId(null);
        setProgress(null);
      } else {
        setProgress(data);
        if (data.completed) sse.close();
      }
    };
    sse.onerror = () => {
      setStreamError("Connessione allo stato della generazione persa; riconnessione in corso.");
    };
    return () => sse.close();
  }, [taskId]);

  const loadFiles = async () => {
    const files = await generateAPI.getFiles();
    setAvailableFiles(files);
    if (files.configs_by_dir && Object.keys(files.configs_by_dir).length > 0) {
      setSelectedConfig(Object.keys(files.configs_by_dir)[0]);
    }
    return files;
  };

  const loadConfig = async () => {
    if (!selectedConfig) return;
    try {
      const savedConfig = await generateAPI.getConfig(selectedConfig);
      if (savedConfig && Object.keys(savedConfig).length > 0) {
        setConfig(normalizeConfig(savedConfig));
        setImportWarnings(getConfigWarnings(savedConfig));
        
        if (savedConfig.students) {
          setRuntime(prev => ({ ...prev, is_anonymous: false, selected_student_file: savedConfig.students, config_output_name: selectedConfig }));
        } else {
          setRuntime(prev => ({ ...prev, config_output_name: selectedConfig }));
        }
        setError(null);
      } else {
        setError("Configurazione non valida o vuota.");
      }
    } catch (e) {
      setError(getRequestError(e));
    }
  };

  const handleExportPackage = async () => {
    setIsExportingPackage(true);
    setExportMessage(null);
    try {
      const requestData = {
        config: buildConfigPayload(config),
        metadata: packageMetadata
      };
      const result = await generateAPI.exportPackage(requestData);
      const objectUrl = window.URL.createObjectURL(result.blob);
      const link = document.createElement('a');
      const safeName = (config.exam.name || 'omrexams')
        .replace(/[<>:"/\\|?*]/g, '')
        .trim()
        .replace(/\s+/g, '-') || 'omrexams';
      link.href = objectUrl;
      link.download = `${safeName}-package.zip`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
      setExportMessage({
        type: result.warningCount ? 'warning' : 'success',
        text: result.warningCount
          ? `Package esportato con ${result.warningCount} avvisi; consulta manifest.json.`
          : 'Package ZIP esportato.'
      });
    } catch (error) {
      let message = getRequestError(error);
      if (error.response?.data instanceof Blob) {
        const body = await error.response.data.text();
        try {
          const response = JSON.parse(body);
          message = typeof response.detail === 'string' ? response.detail : body || message;
        } catch {
          message = body || message;
        }
      }
      setExportMessage({ type: 'error', text: message });
    } finally {
      setIsExportingPackage(false);
    }
  };

  const handleUploadQuestion = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await generateAPI.uploadQuestion(file);
      await loadFiles();
      setError(null);
    } catch (error) {
      setError(getRequestError(error));
    } finally {
      e.target.value = '';
    }
  };

  const handleUploadStudent = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await generateAPI.uploadStudent(file);
      await loadFiles();
      setError(null);
    } catch (error) {
      setError(getRequestError(error));
    } finally {
      e.target.value = '';
    }
  };

  const handleStart = async () => {
    const safeName = (config.exam.name || "Esame_Generato").replace(/[<>:"/\|?*]/g, '').trim() || "Esame_Generato";
    let currentPrefix = runtime.output_prefix;
    let cleanWorkingDir = false;

    if (availableFiles.working_dirs && availableFiles.working_dirs.includes(safeName)) {
      const userChoice = await prompt(
        `La cartella di lavoro "${safeName}" esiste già.
Puoi sostituire i PDF e il JSON della generazione con prefisso "${currentPrefix}" (compresi fascicoli divisi e libretti A3), aggiungere nuovi file con un altro prefisso oppure cambiare nome dell'esame. Configurazioni, immagini, scansioni e file con altri prefissi vengono conservati.`,
        "",
        [
          { label: "Sostituisci output con questo prefisso", value: "overwrite", className: "bg-red-600 text-white hover:bg-red-700" },
          { label: "Aggiungi file alla cartella", value: "append", className: "bg-green-600 text-white hover:bg-green-700" },
          { label: "Annulla (Cambia nome)", value: "cancel", className: "bg-gray-300 text-gray-800 hover:bg-gray-400" }
        ],
        true
      );

      if (!userChoice || userChoice.action === "cancel") {
        return; // Stop generation
      }

      if (userChoice.action === "overwrite") {
        cleanWorkingDir = true;
      } else if (userChoice.action === "append") {
        const jsonsInDir = availableFiles.jsons_by_dir?.[safeName] || [];
        while (jsonsInDir.includes(`${currentPrefix}.json`)) {
          const prefixChoice = await prompt(
            `Il prefisso "${currentPrefix}" esiste già nella cartella.
Inserisci un nuovo prefisso per i file:`,
            currentPrefix
          );
          if (prefixChoice === null) return;
          currentPrefix = prefixChoice;
        }
      }
    }

    if (currentPrefix !== runtime.output_prefix) {
      setRuntime(prev => ({ ...prev, output_prefix: currentPrefix }));
    }

    setError(null);
    setStreamError(null);
    setCancelError(null);
    setIsCancelling(false);
    setTaskId(null);
    setProgress(null);

    let payloadConfig;
    let studentFilter;
    let seed;
    try {
      payloadConfig = buildConfigPayload(config);
      studentFilter = runtime.is_anonymous ? undefined : buildStudentFilter(runtime);
      seed = parseGenerationSeed(config.seed);
    } catch (e) {
      setError(e.message);
      return;
    }

    const reqData = {
      config: payloadConfig,
      save_config: runtime.save_config,
      config_output_name: runtime.config_output_name,
      date: runtime.date,
      is_anonymous: runtime.is_anonymous,
      num_anonymous_exams: runtime.is_anonymous ? parseInt(runtime.num_anonymous_exams, 10) : undefined,
      selected_student_file: runtime.is_anonymous ? undefined : runtime.selected_student_file,
      student_filter: studentFilter,
      output_prefix: currentPrefix,
      split: runtime.split ? parseInt(runtime.split, 10) : undefined,
      seed,
      folded: runtime.folded,
      rotated: runtime.rotated,
      dyslexia_count: !config.profiles && runtime.dyslexia_count ? parseInt(runtime.dyslexia_count, 10) : undefined,
      clean_working_dir: cleanWorkingDir,
      check_overfull: runtime.check_overfull
    };

    try {
      setIsStarting(true);
      const res = await generateAPI.startGeneration(reqData);
      setTaskId(res.task_id);
      setDataDir(res.data_dir);
      setWorkingDir(res.working_dir);
    } catch (e) {
      let errorMsg = e.message;
      if (e.response?.data?.detail) {
        errorMsg = typeof e.response.data.detail === 'string' 
          ? e.response.data.detail 
          : JSON.stringify(e.response.data.detail);
      }
      setError(errorMsg);
      if (e.response?.status === 409) {
        try {
          const active = await generateAPI.getActiveGeneration();
          if (active) {
            setWorkingDir(active.working_dir);
            setRuntime(prev => ({ ...prev, output_prefix: active.output_prefix }));
            setTaskId(active.task_id);
          }
        } catch (activeError) {
          setError(`${errorMsg} Impossibile recuperare la generazione attiva: ${getRequestError(activeError)}`);
        }
      }
    } finally {
      setIsStarting(false);
    }
  };

  const handleCancel = async () => {
    setCancelError(null);
    setIsCancelling(true);
    try {
      await generateAPI.cancelGeneration(taskId);
    } catch (e) {
      setCancelError(getRequestError(e));
      setIsCancelling(false);
    }
  };

  const handleTestLayout = async () => {
    let currentPrefix = testOutputPrefix;
    while (availableFiles.pdfs && availableFiles.pdfs.includes(`${currentPrefix}.pdf`)) {
      const userChoice = await prompt(`Il file PDF di test "${currentPrefix}.pdf" esiste già.\nInserisci un nuovo nome per creare un nuovo file, oppure lascia questo per sovrascriverlo (Annulla per fermare):`, currentPrefix);
      if (userChoice === null) {
        return;
      }
      if (userChoice === currentPrefix) {
        break;
      }
      currentPrefix = userChoice;
    }
    
    if (currentPrefix !== testOutputPrefix) {
      setTestOutputPrefix(currentPrefix);
    }

    let payloadConfig;
    let seed;
    try {
      payloadConfig = buildConfigPayload(config);
      seed = parseGenerationSeed(config.seed);
    } catch (e) {
      setError(e.message);
      return;
    }

    setError(null);
    setIsTestLoading(true);
    setTestPdfUrl(null);
    setTestPdfSeed(null);
    setTestWarnings([]);

    try {
      const reqData = {
        config: payloadConfig,
        save_config: false,
        config_output_name: '',
        date: runtime.date,
        is_anonymous: false,
        output_prefix: currentPrefix,
        seed,
        folded: runtime.folded,
        rotated: runtime.rotated,
        check_overfull: runtime.check_overfull
      };
      const res = await generateAPI.testLayout(reqData);
      setTestPdfUrl(res.pdf_url);
      setTestPdfSeed(seed);
      setTestWarnings(res.warnings || []);
    } catch (e) {
      let errorMsg = e.message;
      if (e.response?.data?.detail) {
        errorMsg = typeof e.response.data.detail === 'string' 
          ? e.response.data.detail 
          : JSON.stringify(e.response.data.detail);
      }
      setError(errorMsg);
    } finally {
      setIsTestLoading(false);
    }
  };

  return (
    <div className="min-h-screen relative bg-gradient-to-br from-blue-200 via-white to-white">
      <PromptModal />
      <BackButton />
      <HomeButton />
      <div className="max-w-5xl mx-auto p-8 font-sans">
        <header className="flex flex-col md:flex-row md:justify-between md:items-center gap-4 mb-8 border-b pb-4">
          <div className="flex items-center gap-4">
            <div className="bg-blue-100 p-3 rounded-full text-blue-700">
              <FilePlus size={32} />
            </div>
            <div>
              <h1 className="text-3xl font-bold text-gray-800">Genera esami</h1>
              <p className="text-gray-600 mt-1">Genera esami in base alla configurazione fornita.</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-2">
              <select 
                className="bg-white/80 backdrop-blur px-3 py-2 rounded-lg shadow-sm border border-gray-200 text-sm focus:outline-none focus:border-blue-400"
                value={selectedConfig}
                onChange={e => setSelectedConfig(e.target.value)}
                disabled={!availableFiles.working_dirs || availableFiles.working_dirs.length === 0}
              >
                {availableFiles.working_dirs && availableFiles.working_dirs.length > 0 ? (
                  availableFiles.working_dirs.map(c => <option key={c} value={c}>{c}</option>)
                ) : (
                  <option value="">Nessuna configurazione presente</option>
                )}
              </select>
            </div>
            <button 
              onClick={loadConfig} 
              disabled={!selectedConfig || imageUploads > 0}
              className="bg-white/80 backdrop-blur px-4 py-2 rounded-lg shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all font-medium text-sm disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Precompila configurazione
            </button>
            <button type="button" disabled={isSavingConfig || imageUploads > 0} className="bg-white px-4 py-2 rounded-lg border font-medium text-sm disabled:opacity-50"
              onClick={async () => {
                setError(null);
                setConfigSaveMessage('');
                setIsSavingConfig(true);
                try {
                  const result = await generateAPI.saveConfig(buildConfigPayload(config));
                  const files = await generateAPI.getFiles();
                  setAvailableFiles(files);
                  setSelectedConfig(result.folder);
                  setConfigSaveMessage(`Configurazione salvata in ${result.folder}/${result.path}`);
                } catch (e) {
                  setError(getRequestError(e));
                } finally {
                  setIsSavingConfig(false);
                }
              }}>
              {isSavingConfig ? 'Salvataggio…' : 'Salva configurazione'}
            </button>
          </div>
          {configSaveMessage && <p role="status" className="text-sm text-green-700 mt-3">{configSaveMessage}</p>}
        </header>

        {importWarnings.length > 0 && (
          <div className="mb-6 p-4 bg-amber-50 border border-amber-200 text-amber-900 rounded-lg" role="status">
            <p className="font-semibold mb-1">Avvisi della configurazione o dell’importazione</p>
            <ul className="list-disc pl-5 text-sm space-y-1">
              {importWarnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}
            </ul>
          </div>
        )}

        {showTestModal && testPdfUrl && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
            <div className="bg-white rounded-xl shadow-2xl w-full max-w-5xl h-[90vh] flex flex-col overflow-hidden">
              <div className="flex justify-between items-center px-6 py-4 border-b bg-gray-50">
                <div className="flex flex-wrap items-center gap-3">
                  <h3 className="text-xl font-bold text-gray-800">Test del layout - anteprima</h3>
                  <span className="text-sm text-gray-600">Seed: {testPdfSeed}</span>
                </div>
                <button 
                  onClick={() => setShowTestModal(false)}
                  className="p-2 bg-gray-200 hover:bg-gray-300 rounded-full transition-colors"
                >
                  <X size={24} className="text-gray-700" />
                </button>
              </div>
              <div className="flex-1 overflow-auto bg-gray-100 p-6">
                <LayoutWarnings warnings={testWarnings} />
                <PDFPreview url={testPdfUrl} title="Layout Test" />
              </div>
            </div>
          </div>
        )}

      <div className="space-y-8">
        
        {/* Exam Settings section */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold mb-4 text-gray-700 border-b pb-2 flex items-center">
            Impostazioni esame
            <HelpButton title="Generazione Esami">
              <div className="space-y-4 text-sm text-gray-700 leading-relaxed">
                <p>
                  Per generare degli esami è possibile compilare manualmente tutte le sezioni sottostanti, specificando tutte le impostazione desiderate.
                </p>
                <p>
                  In alternativa, è possibile precompilare i campi scegliendo una configurazione salvata oppure importando un YAML o un package ZIP da <strong>Strumenti di ausilio</strong>.
                </p>
              </div>
            </HelpButton>
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Titolo esame</label>
              <input type="text" className="w-full border p-2 rounded" value={config.exam.name} onChange={e => setConfig({...config, exam: {...config.exam, name: e.target.value}})} />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Lingua</label>
              <select className="w-full border p-2 rounded" value={config.exam.language} onChange={e => setConfig({...config, exam: {...config.exam, language: e.target.value}})}>
                <option value="it">Italiano</option>
                <option value="en">Inglese</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Data esame</label>
              <input type="date" className="w-full border p-2 rounded" value={runtime.date} onChange={e => setRuntime({...runtime, date: e.target.value})} />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Prefisso output file</label>
              <input type="text" className="w-full border p-2 rounded" value={runtime.output_prefix} onChange={e => setRuntime({...runtime, output_prefix: e.target.value})} />
            </div>
          </div>
        </section>

        {/* Student Settings section */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold mb-4 text-gray-700 border-b pb-2">Impostazioni studenti</h2>
          
          <div className="flex gap-6 mb-4">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="radio" name="student_mode" checked={runtime.is_anonymous} onChange={() => setRuntime({...runtime, is_anonymous: true})} className="w-4 h-4 text-blue-600 focus:ring-blue-500" />
              <span className="text-sm font-medium text-gray-700">Generazione anonima</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="radio" name="student_mode" checked={!runtime.is_anonymous} onChange={() => setRuntime({...runtime, is_anonymous: false})} className="w-4 h-4 text-blue-600 focus:ring-blue-500" />
              <span className="text-sm font-medium text-gray-700">Utilizza file studenti</span>
            </label>
          </div>

          <div className="mt-2">
            {runtime.is_anonymous ? (
              <div className="max-w-md">
                <label className="block text-sm font-medium text-gray-700 mb-1">Numero esami da generare</label>
                <input type="number" min="1" className="w-full border p-2 rounded" value={runtime.num_anonymous_exams} onChange={e => setRuntime({...runtime, num_anonymous_exams: e.target.value})} />
              </div>
            ) : (
              <div className="space-y-6">
                <div className="max-w-md">
                  <label className="flex items-center text-sm font-medium text-gray-700 mb-1">
                    Seleziona file excel studenti
                    <HelpButton title="Come preparare il file Excel">
                      <p className="mb-3">Il file Excel deve avere una riga con le <strong>intestazioni delle colonne</strong>. Il backend cerca automaticamente il blocco tabellare, saltando le righe preliminari; puoi correggere manualmente l'offset dopo la lettura.</p>
                      <p className="mb-2">Per funzionare correttamente, il sistema deve poter estrapolare questi tre dati per ogni riga:</p>
                      <ul className="list-disc pl-5 mb-4 space-y-1">
                        <li><code className="bg-gray-100 px-1 rounded text-grey-900">id</code> (la matricola o identificativo)</li>
                        <li><code className="bg-gray-100 px-1 rounded text-grey-900">name</code> (il nome)</li>
                        <li><code className="bg-gray-100 px-1 rounded text-grey-900">surname</code> (il cognome)</li>
                      </ul>
                      <p>Dopo aver caricato o selezionato l'Excel e letto le intestazioni, compare <strong>Mappatura colonne Excel</strong>: scegli le colonne corrispondenti a id, name e surname.</p>
                    </HelpButton>
                  </label>
                  <div className="flex gap-2">
                    <select className="flex-1 border p-2 rounded" value={runtime.selected_student_file} onChange={e => setRuntime({
                      ...runtime,
                      selected_student_file: e.target.value,
                      student_filter_enabled: e.target.value ? runtime.student_filter_enabled : false
                    })}>
                      <option value="">-- Seleziona --</option>
                      {availableFiles.students.map(f => <option key={f} value={f}>{f}</option>)}
                    </select>
                    <label className="bg-gray-100 border p-2 rounded cursor-pointer hover:bg-gray-200 flex items-center justify-center w-10">
                      <Upload size={20} />
                      <input type="file" accept=".xls,.xlsx" className="hidden" onChange={handleUploadStudent} />
                    </label>
                  </div>
                </div>

                <div className="border rounded-lg p-4 bg-blue-50/60">
                  <label className="flex items-center gap-2 text-sm font-medium text-gray-700">
                    <input
                      type="checkbox"
                      checked={runtime.student_filter_enabled}
                      onChange={e => setRuntime({ ...runtime, student_filter_enabled: e.target.checked })}
                      disabled={!runtime.selected_student_file}
                    />
                    Filtra gli studenti per una colonna Excel
                  </label>
                  <p className="text-xs text-gray-600 mt-1">
                    Verranno generati esami solo per le righe che soddisfano la condizione. Per versioni diverse nella stessa generazione, usa i profili della configurazione.
                  </p>
                  {runtime.student_filter_enabled && (
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4">
                      <div>
                        <label className="block text-xs text-gray-600 mb-1">Colonna Excel</label>
                        <select
                          aria-label="Colonna Excel del filtro"
                          className="w-full border p-2 rounded text-sm"
                          value={matchingStudentColumn(runtime.student_filter_column)}
                          disabled={columnsLoading || !studentColumns.length}
                          onChange={e => setRuntime({ ...runtime, student_filter_column: e.target.value })}
                        >
                          <option value="">Seleziona colonna</option>
                          {!studentColumns.includes(matchingStudentColumn(runtime.student_filter_column)) && runtime.student_filter_column && <option value={runtime.student_filter_column} disabled>{runtime.student_filter_column} (non presente)</option>}
                          {studentColumns.map(column => <option key={column} value={column}>{column}</option>)}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs text-gray-600 mb-1">Condizione</label>
                        <select
                          className="w-full border p-2 rounded text-sm"
                          value={runtime.student_filter_operator}
                          onChange={e => setRuntime({ ...runtime, student_filter_operator: e.target.value })}
                        >
                          <option value="not_empty">Non è vuota</option>
                          <option value="empty">È vuota</option>
                          <option value="equals">È uguale a</option>
                          <option value="contains">Contiene</option>
                        </select>
                      </div>
                      {['equals', 'contains'].includes(runtime.student_filter_operator) && (
                        <div>
                          <label className="block text-xs text-gray-600 mb-1">Valore</label>
                          <input
                            type="text"
                            className="w-full border p-2 rounded text-sm"
                            value={runtime.student_filter_value}
                            onChange={e => setRuntime({ ...runtime, student_filter_value: e.target.value })}
                            placeholder="Valore da cercare"
                          />
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {columnsLoading && <p role="status" className="text-sm text-gray-600">Lettura intestazioni Excel…</p>}
                {columnsError && <p role="alert" className="text-sm text-red-700">{columnsError}</p>}
                {runtime.selected_student_file && columnsFile === runtime.selected_student_file && studentColumns.length > 0 && !columnsError && (
                <div className="border-t pt-4">
                  <h3 className="text-sm font-semibold text-gray-700 mb-3">Mappatura colonne Excel</h3>
                  <label className="block text-xs text-gray-600 mb-3">
                    Righe preliminari da saltare (rilevate dalla struttura tabellare)
                    <input type="number" min="0" className="block w-24 border p-2 rounded mt-1"
                      value={config.excel.data_marker.skip_rows ?? 0}
                      onChange={e => setConfig({ ...config, excel: { ...config.excel, data_marker: {
                        ...config.excel.data_marker, skip_until: '', skip_rows: Number(e.target.value)
                      } } })} />
                  </label>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {[
                      ['id', 'Matricola'], ['name', 'Nome'], ['surname', 'Cognome'], ['email', 'Email (facoltativa)']
                    ].map(([key, label]) => {
                      const value = matchingStudentColumn(config.excel.fields[key]);
                      return (
                        <div key={key}>
                          <label className="block text-xs text-gray-600 mb-1">{key} → {key === 'email' ? 'colonna Excel (facoltativa)' : 'colonna Excel'}</label>
                          <select aria-label={`Colonna Excel per ${key}`} title={label} className="w-full border p-2 rounded text-sm"
                            value={value} disabled={columnsLoading || !studentColumns.length}
                            onChange={e => setConfig({...config, excel: {...config.excel, fields: {...config.excel.fields, [key]: e.target.value}}})}>
                            <option value="">{key === 'email' ? 'Non utilizzata' : 'Seleziona colonna'}</option>
                            {!studentColumns.includes(value) && value && <option value={value} disabled>{value} (non presente)</option>}
                            {studentColumns.map(column => <option key={column} value={column}>{column}</option>)}
                          </select>
                        </div>
                      );
                    })}
                  </div>
                </div>
                )}
              </div>
            )}
          </div>
        </section>

        {/* Question Settings section */}
        <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
          <label className="font-semibold flex items-center gap-2">
            <input type="checkbox" checked={Boolean(config.profiles)} onChange={e => {
              const updated = { ...config };
              if (e.target.checked) {
                updated.profiles = {
                  'Variante 1': { questions: structuredClone(config.questions) },
                  'Variante 2': { questions: structuredClone(config.questions) }
                };
                updated.profile_selector = {
                  default: 'Variante 1',
                  rules: [{
                    column: studentColumns.find(column => column.toLowerCase() === 'misure compensative') || 'Misure Compensative',
                    operator: 'not_empty', profile: 'Variante 2'
                  }]
                };
              } else {
                delete updated.profiles;
                delete updated.profile_selector;
              }
              setConfig(updated);
            }} />
            Usa varianti selezionate da un metadato Excel
          </label>
          <p className="text-sm text-gray-600 mt-2">
            Il backend salva impostazioni comuni e seed in config/config.yaml, varianti in config/variants/
            e header, footer e preambolo in config/templates/. I template si modificano nei rispettivi editor.
          </p>
        </section>
        {config.profiles && config.profile_selector && (
          <section className="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
            <h2 className="text-xl font-semibold text-gray-700 mb-4">Selezione varianti da Excel</h2>
            <p className="text-sm text-gray-600 mb-4">
              Le condizioni vengono valutate dall'alto verso il basso: alla prima corrispondenza si assegna la variante e ci si ferma.
              La variante predefinita è <strong>{config.profile_selector.default}</strong>, scelta nel suo tab sotto Impostazioni domande.
              Gli esami anonimi la usano sempre; con le condizioni ordinate, anche gli studenti senza corrispondenza.
              L'anteprima include tutti i file, con il layout generale.
            </p>
            <div className="space-y-2 mb-5">
              {profileNames.map(name => (
                <div key={name} className="flex items-center justify-between gap-3 border rounded p-3">
                  <span className="font-medium">{name}{config.profile_selector.default === name && ' (predefinita)'}</span>
                  <button type="button" className="text-blue-600 text-sm" aria-label={`Rinomina ${name}`} onClick={async () => {
                    const value = await prompt(`Nuovo nome per "${name}":`);
                    if (value === null) return;
                    try {
                      setConfig(renameVariant(config, name, value));
                      if (activeProfile === name) setSelectedProfile(value.trim());
                    } catch (e) {
                      setError(getRequestError(e));
                    }
                  }}>Rinomina</button>
                </div>
              ))}
            </div>
            {config.profile_selector.rules == null ? (
              <div className="bg-amber-50 border rounded p-3 text-sm">
                <p className="mb-2">Questa configurazione usa le associazioni del formato precedente. La conversione conserva le associazioni specifiche prima della condizione generale; le righe senza corrispondenza useranno la variante predefinita.</p>
                <button type="button" className="text-blue-600" onClick={() => setConfig({
                  ...config, profile_selector: orderedSelector(config.profile_selector)
                })}>Converti in condizioni ordinate</button>
              </div>
            ) : !runtime.selected_student_file || columnsFile !== runtime.selected_student_file || !studentColumns.length ? (
              <p className="text-sm text-gray-600">Carica o seleziona un Excel per scegliere le colonne delle condizioni.</p>
            ) : (
              <div className="space-y-3">
                {config.profile_selector.rules.map((rule, index) => {
                  const update = patch => setConfig({ ...config, profile_selector: {
                    ...config.profile_selector, rules: config.profile_selector.rules.map((entry, i) => i === index ? { ...entry, ...patch } : entry)
                  } });
                  const move = direction => {
                    const rules = [...config.profile_selector.rules];
                    [rules[index], rules[index + direction]] = [rules[index + direction], rules[index]];
                    setConfig({ ...config, profile_selector: { ...config.profile_selector, rules } });
                  };
                  return (
                    <div key={index} className="border rounded p-3 flex flex-wrap items-end gap-3">
                      <span className="self-center font-semibold">{index + 1}.</span>
                      <label className="flex-1 min-w-40 text-sm">Colonna Excel
                        <select aria-label={`Colonna condizione ${index + 1}`} className="block w-full border p-2 rounded mt-1"
                          value={matchingStudentColumn(rule.column)} disabled={columnsLoading}
                          onChange={e => update({ column: e.target.value })}>
                          <option value="">Seleziona colonna</option>
                          {!studentColumns.includes(matchingStudentColumn(rule.column)) && rule.column && <option value={rule.column} disabled>{rule.column} (non presente)</option>}
                          {studentColumns.map(column => <option key={column} value={column}>{column}</option>)}
                        </select>
                      </label>
                      <label className="text-sm">Condizione
                        <select aria-label={`Operatore condizione ${index + 1}`} className="block border p-2 rounded mt-1"
                          value={rule.operator} onChange={e => update({ operator: e.target.value })}>
                          <option value="not_empty">Non è vuota</option><option value="empty">È vuota</option>
                          <option value="equals">È uguale a</option><option value="contains">Contiene</option>
                        </select>
                      </label>
                      {['equals', 'contains'].includes(rule.operator) && (
                        <label className="text-sm">Valore
                          <input aria-label={`Valore condizione ${index + 1}`} className="block w-40 border p-2 rounded mt-1"
                            value={rule.value ?? ''} onChange={e => update({ value: e.target.value })} />
                        </label>
                      )}
                      <label className="text-sm">Variante
                        <select aria-label={`Variante condizione ${index + 1}`} className="block border p-2 rounded mt-1"
                          value={rule.profile} onChange={e => update({ profile: e.target.value })}>
                          {profileNames.map(name => <option key={name} value={name}>{name}</option>)}
                        </select>
                      </label>
                      <button type="button" className="text-blue-600 disabled:text-gray-400" disabled={index === 0}
                        aria-label={`Sposta condizione ${index + 1} in alto`} onClick={() => move(-1)}>Su</button>
                      <button type="button" className="text-blue-600 disabled:text-gray-400" disabled={index === config.profile_selector.rules.length - 1}
                        aria-label={`Sposta condizione ${index + 1} in basso`} onClick={() => move(1)}>Giù</button>
                      <button type="button" className="text-red-600" aria-label={`Elimina condizione ${index + 1}`} onClick={() => setConfig({
                        ...config, profile_selector: { ...config.profile_selector, rules: config.profile_selector.rules.filter((_, i) => i !== index) }
                      })}>Elimina</button>
                    </div>
                  );
                })}
                <button type="button" className="text-blue-600 text-sm" disabled={columnsLoading} onClick={() => setConfig({
                  ...config, profile_selector: { ...config.profile_selector, rules: [...config.profile_selector.rules, {
                    column: studentColumns.find(column => column.toLowerCase() === 'misure compensative') ?? studentColumns[0],
                    operator: 'not_empty', profile: config.profile_selector.default
                  }] }
                })}>Aggiungi condizione</button>
              </div>
            )}
          </section>
        )}
        {config.profiles && config.profile_selector && (
          <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all">
            <div role="tablist" aria-label="Varianti delle domande" className="flex gap-2 overflow-x-auto border-b mb-4">
              {profileNames.map((name, index) => (
                <button key={name} type="button" role="tab" id={`question-profile-tab-${index}`}
                  aria-controls={`question-profile-panel-${index}`} aria-selected={activeProfile === name}
                  tabIndex={activeProfile === name ? 0 : -1}
                  className={`shrink-0 px-4 py-2 border-b-2 font-medium ${activeProfile === name ? 'border-blue-600 text-blue-700' : 'border-transparent text-gray-600 hover:text-blue-700'}`}
                  onClick={() => setSelectedProfile(name)}
                  onKeyDown={e => {
                    let next;
                    if (e.key === 'ArrowRight') next = (index + 1) % profileNames.length;
                    else if (e.key === 'ArrowLeft') next = (index + profileNames.length - 1) % profileNames.length;
                    else if (e.key === 'Home') next = 0;
                    else if (e.key === 'End') next = profileNames.length - 1;
                    else return;
                    e.preventDefault();
                    setSelectedProfile(profileNames[next]);
                    e.currentTarget.parentElement.querySelectorAll('[role="tab"]')[next].focus();
                  }}>{name}</button>
              ))}
            </div>
            {Object.entries(config.profiles).map(([name, profile], index) => activeProfile === name && (
              <div key={name} role="tabpanel" id={`question-profile-panel-${index}`}
                aria-labelledby={`question-profile-tab-${index}`} tabIndex={0}>
                <div className="flex justify-between items-center mb-3">
                  <h3 className="font-semibold">{name}</h3>
                  <button type="button" className="text-red-600 text-sm disabled:text-gray-400"
                    disabled={config.profile_selector.default === name || config.profile_selector.non_empty === name || Object.values(config.profile_selector.mapping || {}).includes(name) || config.profile_selector.rules?.some(rule => rule.profile === name)}
                    title="Rimuovi prima le condizioni Excel e cambia la variante predefinita"
                    onClick={e => {
                      e.stopPropagation();
                      const profiles = { ...config.profiles };
                      delete profiles[name];
                      setConfig({ ...config, profiles });
                    }}>Elimina variante</button>
                </div>
                <QuestionSettings questions={profile.questions ?? config.questions} files={availableFiles.questions}
                  variant={name} onUpload={handleUploadQuestion}
                  onChange={questions => setConfig({ ...config, profiles: { ...config.profiles, [name]: { ...profile, questions } } })} />
                <label className="flex items-center gap-2 text-sm mt-4 mb-2">
                  <input type="radio" name="default-variant" aria-label={`Usa ${name} come variante predefinita`}
                    checked={config.profile_selector.default === name} onChange={() => setConfig({
                      ...config, profile_selector: { ...config.profile_selector, default: name }
                    })} />
                  Usa questa variante come predefinita
                </label>
                <p className="text-xs text-gray-600 mb-4">Viene usata per esami anonimi e, con le condizioni ordinate, per gli studenti senza corrispondenza.</p>
                <div className="mb-3">
                    <label className="text-sm">Totale massimo di domande per {name}
                      <input type="number" min="1" placeholder="Nessun limite aggiuntivo" className="w-full border p-2 rounded mt-1"
                        value={profile.exam?.max_total_questions ?? ''} onChange={e => {
                          const exam = { ...profile.exam };
                          if (e.target.value === '') delete exam.max_total_questions;
                          else exam.max_total_questions = Number(e.target.value);
                          setConfig({ ...config, profiles: { ...config.profiles, [name]: { ...profile, exam } } });
                        }} />
                    </label>
                </div>
                <p className="text-xs text-gray-600 mb-3">Il totale comprende domande chiuse e aperte; vengono mantenute prima le chiuse, poi le aperte fino al limite.</p>
                {[
                  ['easyreading', 'EasyReading'], ['dyslexia', 'Modalità dislessia (layout e font EasyReading)']
                ].map(([key, label]) => {
                  const current = profile[key];
                  return <label key={key} className="block text-sm mb-2">
                  {label} per {name}
                  <select className="w-full border p-2 rounded mt-1" value={current === undefined ? 'inherit' : String(current)}
                    onChange={e => {
                      const updated = { ...profile };
                      if (e.target.value === 'inherit') delete updated[key];
                      else updated[key] = e.target.value === 'true';
                      setConfig({ ...config, profiles: { ...config.profiles, [name]: updated } });
                    }}>
                    <option value="inherit">Usa l'impostazione generale</option>
                    <option value="true">Attivo</option>
                    <option value="false">Disattivo</option>
                  </select>
                </label>;
                })}
              </div>
            ))}
            <button type="button" className="text-blue-600 font-medium mt-3" onClick={async () => {
              const name = await prompt('Nome della nuova variante:');
              if (name === null) return;
              if (!name.trim() || Object.hasOwn(config.profiles, name.trim())) {
                setError('Indica un nome di variante non vuoto e non già presente.');
                return;
              }
              setConfig({ ...config, profiles: { ...config.profiles, [name.trim()]: { questions: [] } } });
              setSelectedProfile(name.trim());
            }}>Aggiungi variante</button>
          </section>
        )}
        {!config.profiles && (
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <QuestionSettings questions={config.questions} files={availableFiles.questions}
            onUpload={handleUploadQuestion} onChange={questions => setConfig({ ...config, questions })} />
        </section>
        )}

        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold mb-2 text-gray-700 border-b pb-2">Esporta package ZIP</h2>
          <p className="text-sm text-gray-600 mb-4">
            Esporta la configurazione corrente e tutta la libreria di domande, immagini e allegati supportati. Il package include un manifest con versione, data, titolo, metadati e hash dei file; non include studenti o risultati.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Corso o materia</label>
              <input
                type="text"
                maxLength="500"
                className="w-full border p-2 rounded"
                value={packageMetadata.course}
                onChange={e => setPackageMetadata(prev => ({ ...prev, course: e.target.value }))}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Autore</label>
              <input
                type="text"
                maxLength="500"
                className="w-full border p-2 rounded"
                value={packageMetadata.author}
                onChange={e => setPackageMetadata(prev => ({ ...prev, author: e.target.value }))}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Descrizione del compito</label>
              <textarea
                maxLength="4000"
                rows="3"
                className="w-full border p-2 rounded"
                value={packageMetadata.description}
                onChange={e => setPackageMetadata(prev => ({ ...prev, description: e.target.value }))}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Note</label>
              <textarea
                maxLength="4000"
                rows="3"
                className="w-full border p-2 rounded"
                value={packageMetadata.notes}
                onChange={e => setPackageMetadata(prev => ({ ...prev, notes: e.target.value }))}
              />
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleExportPackage}
              disabled={isExportingPackage || imageUploads > 0}
              className="flex items-center gap-2 bg-indigo-600 text-white px-5 py-2 rounded-lg font-semibold hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Download size={18} />
              {isExportingPackage ? 'Preparazione ZIP…' : 'Esporta package'}
            </button>
            {exportMessage && (
              <p
                role={exportMessage.type === 'error' ? 'alert' : 'status'}
                className={`text-sm ${exportMessage.type === 'error' ? 'text-red-600' : exportMessage.type === 'warning' ? 'text-amber-700' : 'text-green-700'}`}
              >
                {exportMessage.text}
              </p>
            )}
          </div>
        </section>

        {/* Additional settings section */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold mb-4 text-gray-700 border-b pb-2">Impostazioni aggiuntive</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.exam.shuffle_questions} onChange={e => setConfig({...config, exam: {...config.exam, shuffle_questions: e.target.checked}})} />
              <label className="text-sm text-gray-600">Mescola domande</label>
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.exam.shuffle_answers} onChange={e => setConfig({...config, exam: {...config.exam, shuffle_answers: e.target.checked}})} />
              <label className="text-sm text-gray-600">Mescola risposte</label>
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.exam.separate_open_questions || false} onChange={e => setConfig({...config, exam: {...config.exam, separate_open_questions: e.target.checked}})} />
              <label className="text-sm text-gray-600">Domande chiuse e aperte in pagine differenti</label>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="generation-seed" className="text-sm text-gray-600">Seed per la generazione</label>
              <input
                id="generation-seed"
                type="number"
                step="1"
                className="w-48 border p-1 rounded text-sm"
                value={config.seed}
                onChange={e => setConfig({...config, seed: e.target.value})}
              />
              <span className="text-xs text-gray-500">Salvato nella configurazione. Riutilizza lo stesso seed per riprodurre estrazioni e permutazioni.</span>
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.easyreading} onChange={e => setConfig({...config, easyreading: e.target.checked})} />
              <label className="text-sm text-gray-600 mr-2">Usa il font EasyReading</label>
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.dyslexia} onChange={e => setConfig({...config, dyslexia: e.target.checked})} />
              <label className="text-sm text-gray-600 mr-2">Modalità dislessia (layout e font EasyReading)</label>
              {config.dyslexia && !config.profiles && (
                <input type="number" min="1" placeholder="Quanti esami? (vuoto = tutti)" className="w-48 border p-1 rounded text-sm" value={runtime.dyslexia_count} onChange={e => setRuntime({...runtime, dyslexia_count: e.target.value})} />
              )}
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.choices?.circled || false} onChange={e => setConfig({...config, choices: {...(config.choices || {}), circled: e.target.checked}})} />
              <label className="text-sm text-gray-600">Cerchia opzioni di risposta</label>
            </div>
            <div className="flex items-center">
              <input type="checkbox" className="mr-2" checked={config.choices?.oneparchoices || false} onChange={e => setConfig({...config, choices: {...(config.choices || {}), oneparchoices: e.target.checked}})} />
              <label className="text-sm text-gray-600">Opzioni di risposta su una riga</label>
            </div>
            
            <div className="flex items-center gap-2">
              <input type="checkbox" className="mr-2" checked={config.exam.max_questions !== '' && config.exam.max_questions !== undefined} onChange={e => {
                if(e.target.checked) setConfig({...config, exam: {...config.exam, max_questions: 10}});
                else setConfig({...config, exam: {...config.exam, max_questions: ''}});
              }} />
              <label className="text-sm text-gray-600">Numero max domande chiuse</label>
              {(config.exam.max_questions !== '' && config.exam.max_questions !== undefined) && (
                <input type="number" min="1" className="w-20 border p-1 rounded text-sm ml-auto" value={config.exam.max_questions} onChange={e => setConfig({...config, exam: {...config.exam, max_questions: e.target.value}})} />
              )}
            </div>


            <div className="flex items-center gap-2">
              <input type="checkbox" className="mr-2" checked={config.exam.max_open_questions !== '' && config.exam.max_open_questions !== undefined} onChange={e => {
                if(e.target.checked) setConfig({...config, exam: {...config.exam, max_open_questions: 5}});
                else setConfig({...config, exam: {...config.exam, max_open_questions: ''}});
              }} />
              <label className="text-sm text-gray-600">Numero max domande aperte</label>
              {(config.exam.max_open_questions !== '' && config.exam.max_open_questions !== undefined) && (
                <input type="number" min="1" className="w-20 border p-1 rounded text-sm ml-auto" value={config.exam.max_open_questions} onChange={e => setConfig({...config, exam: {...config.exam, max_open_questions: e.target.value}})} />
              )}
            </div>

            <div className="flex items-center gap-2">
              <input type="checkbox" className="mr-2" checked={config.exam.page_limits !== '' && config.exam.page_limits !== undefined} onChange={e => {
                if(e.target.checked) setConfig({...config, exam: {...config.exam, page_limits: 2}});
                else setConfig({...config, exam: {...config.exam, page_limits: ''}});
              }} />
              <label className="text-sm text-gray-600">Numero max pagine pdf</label>
              {(config.exam.page_limits !== '' && config.exam.page_limits !== undefined) && (
                <input type="number" min="1" className="w-20 border p-1 rounded text-sm ml-auto" value={config.exam.page_limits} onChange={e => setConfig(prev => ({...prev, exam: {...prev.exam, page_limits: e.target.value}}))} />
              )}
            </div>

            <div className="mt-2 md:col-span-2">
              <label className="block text-sm text-gray-600 mb-1">Formato carta</label>
              <select className="w-full md:w-1/2 border p-2 rounded" value={config.paper} onChange={e => setConfig(prev => ({...prev, paper: e.target.value}))}>
                <option value="A4">A4</option>
                <option value="A3">Libretto A3</option>
              </select>
              {config.paper === 'A3' && <p className="mt-1 text-sm text-gray-500">Genera prima il PDF A4 e prepara automaticamente una copia come libretto A3.</p>}
            </div>
            
            <div className="mt-2 md:col-span-2">
              <label className="text-sm text-gray-600 mb-1 flex items-center">
                Livello Correzione QR (ECLevel)
                <HelpButton title="Livello Correzione QR">
                  <div className="space-y-4 text-sm text-gray-700 leading-relaxed">
                    <p>
                      Il livello scelto determina la <strong>percentuale di tolleranza agli errori</strong> dei QR code generati. Una tolleranza maggiore permette al sistema di leggere correttamente il QR code anche se parzialmente danneggiato, sporco o scansionato male.
                    </p>
                    <ul className="list-disc pl-5 space-y-1">
                      <li><strong>L:</strong> circa 7% di tolleranza</li>
                      <li><strong>M:</strong> circa 15% di tolleranza</li>
                      <li><strong>Q:</strong> circa 25% di tolleranza</li>
                      <li><strong>H:</strong> circa 30% di tolleranza</li>
                    </ul>
                    <div className="bg-blue-50 border border-blue-100 p-3 rounded">
                      <p className="text-blue-800">
                        <strong>Altamente consigliato: Livello H</strong>
                      </p>
                      <p className="text-blue-700 mt-1">
                        Garantisce la massima affidabilità in fase di lettura. L'unico compromesso è che, contenendo più dati per la correzione, il lato dei QR code stampati sarà lungo <strong>2.8 cm</strong>, a differenza degli altri livelli che producono QR code da <strong>2.5 cm</strong>.
                      </p>
                    </div>
                  </div>
                </HelpButton>
              </label>
              <select className="w-full md:w-1/2 border p-2 rounded" value={config.exam.qr_eclevel || 'H'} onChange={e => setConfig({...config, exam: {...config.exam, qr_eclevel: e.target.value}})}>
                <option value="L">Low (L)</option>
                <option value="M">Medium (M)</option>
                <option value="Q">Quartile (Q)</option>
                <option value="H">High (H)</option>
              </select>
            </div>
          </div>
        </section>

        {/* Structure (Header, Preamble, Footer) */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:border-blue-400 hover:shadow-md transition-all flex flex-col">
          <h2 className="text-xl font-semibold mb-4 text-gray-700 border-b pb-2 flex items-center">
            Struttura e layout della pagina
            <HelpButton title="Struttura e Layout">
              <div className="space-y-4 text-sm text-gray-700">
                <p>
                  In questa sezione puoi determinare come appariranno le diverse parti della pagina per tutti gli esami generati:
                </p>
                <ul className="list-disc pl-5 space-y-1">
                  <li><strong>Header:</strong> La testata dell'esame</li>
                  <li><strong>Preamble:</strong> Le istruzioni iniziali</li>
                  <li><strong>Footer:</strong> Il piè di pagina</li>
                </ul>
                <p>
                  È possibile inserire anche dei comandi che stampano: data dell'esame, nome del candidato (se utilizzato file excel per nominare gli studenti), matricola del candidato (con la stessa condizione), numero della pagina attuale.
                </p>
                <p>
                  Nel caso si volesse scrivere direttamente in <strong>LaTeX</strong>, si è liberi di farlo. L'unica accortezza è quella di andare a capo con <kbd className="bg-gray-100 border border-gray-300 rounded px-1.5 py-0.5 text-xs font-mono font-bold">Shift+Invio</kbd> per evitare l'inserimento di <code>\newline</code> indesiderati (che verrebbero generati in automatico premendo solo <kbd className="bg-gray-100 border border-gray-300 rounded px-1.5 py-0.5 text-xs font-mono font-bold">Invio</kbd>).
                </p>
                <p>
                  Nella parte di destra verrà visualizzato un'anteprima dell'esame contenente le sezioni aggiunte, utilizzando come template un esempio di esame generato.
                </p>
              </div>
            </HelpButton>
          </h2>
          <p className="text-sm text-gray-500 mb-6">Personalizza la testata, le istruzioni e il piè di pagina visualizzando l'anteprima in tempo reale.</p>
          <HeaderFooterEditor config={config} setConfig={setConfig} onUploadStateChange={onImageUploadStateChange} />
        </section>

        <label className="flex items-start gap-3 bg-white p-4 rounded-xl border border-gray-200 text-gray-700">
          <input type="checkbox" className="mt-1 h-5 w-5" checked={runtime.check_overfull}
            onChange={e => setRuntime(prev => ({ ...prev, check_overfull: e.target.checked }))} />
          <span>
            <span className="font-semibold block">Segnala possibili sconfinamenti nell'area di lettura ottica</span>
            <span className="text-sm text-gray-500">Analizza gli overfull del log LaTeX nel prossimo test o generazione.</span>
          </span>
        </label>

        {/* Layout Test */}
        <section className="group bg-white p-6 rounded-xl shadow-sm border border-gray-300 hover:border-blue-400 hover:shadow-md transition-all flex flex-col md:flex-row justify-between items-center gap-6">
          <div className="flex-1">
            <h2 className="text-xl font-semibold mb-2 text-blue-900">Test del layout</h2>
            <p className="text-blue-700/80 mb-4 text-sm">
              Genera un singolo esame contenente tutte le domande selezionate per verificare rapidamente l'impaginazione e il formato senza generare l'intero set di esami.
            </p>
            <button
              onClick={handleTestLayout}
              disabled={isTestLoading || !hasQuestionRules || imageUploads > 0}
              className="px-6 py-2.5 bg-blue-600 text-white rounded-lg font-semibold shadow-sm hover:bg-blue-700 focus:ring-4 focus:ring-blue-300 transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {isTestLoading ? (
                <>
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                  Generazione test...
                </>
              ) : (
                'Esegui test layout'
              )}
            </button>
          </div>
          
          {testPdfUrl && (
            <div 
              onClick={() => setShowTestModal(true)}
              className="cursor-pointer group/card shrink-0 w-32 h-40 bg-white border-2 border-dashed border-blue-300 rounded-xl flex flex-col items-center justify-center gap-2 hover:border-blue-500 hover:bg-blue-50 transition-all shadow-sm relative overflow-hidden"
            >
              <div className="absolute inset-0 bg-blue-600/10 opacity-0 group-hover/card:opacity-100 transition-opacity flex items-center justify-center">
                <span className="bg-blue-600 text-white text-xs px-3 py-1 rounded-full font-medium shadow-sm">Apri test</span>
              </div>
              <FileText className="text-red-500" size={40} />
              <span className="text-xs font-semibold text-gray-500 text-center px-2 break-all">{testOutputPrefix}.pdf</span>
            </div>
          )}
        </section>

        {/* Submit */}
        {(!taskId || progress?.completed) && (
          <div className="flex items-center justify-between bg-gray-50 p-6 rounded-xl border border-gray-200">
            <div className="flex items-center gap-4">
              <div className="flex items-center">
                <input type="checkbox" className="mr-2 h-5 w-5" checked={runtime.save_config}
                  onChange={e => setRuntime({...runtime, save_config: e.target.checked})} />
                <label className="font-medium text-gray-700">Salva configurazione in config/config.yaml</label>
              </div>
            </div>
            <button 
              onClick={handleStart}
              disabled={imageUploads > 0 || isStarting || isCheckingActive || (!runtime.is_anonymous && Boolean(runtime.selected_student_file) && (columnsLoading || Boolean(columnsError) || columnsFile !== runtime.selected_student_file))}
              className="flex items-center gap-2 bg-blue-600 text-white px-6 py-3 rounded-lg font-bold hover:bg-blue-700 transition-colors disabled:opacity-50"
            >
              <Play size={20} /> Avvia generazione
            </button>
          </div>
        )}

        {/* Progress Bar, Errors and Preview */}
        {error && <div className="p-4 mt-6 bg-red-100 text-red-700 rounded-lg">{error}</div>}
        {streamError && <div className="p-4 mt-6 bg-red-100 text-red-700 rounded-lg">{streamError}</div>}
        
        {taskId && (
          <div className="mt-6 p-6 bg-blue-50 rounded-xl border border-blue-100">
            <h2 className="text-xl font-bold text-blue-800 mb-2">Stato Generazione</h2>
            <div className="w-full bg-blue-200 rounded-full h-4 mb-2">
              <div className="bg-blue-600 h-4 rounded-full transition-all duration-500" style={{ width: `${progress?.total ? (progress.progress / progress.total) * 100 : 0}%` }}></div>
            </div>
            <p className="text-blue-700">{progress ? `${progress.message} (${progress.progress} / ${progress.total})` : 'Inizializzazione...'}</p>
            {!progress?.completed && (
              <button
                type="button"
                onClick={handleCancel}
                disabled={isCancelling || progress?.status === 'Cancelling'}
                className="mt-4 flex items-center gap-2 bg-red-600 text-white px-4 py-2 rounded-lg font-bold hover:bg-red-700 disabled:opacity-50"
              >
                <Square size={18} /> {isCancelling || progress?.status === 'Cancelling' ? 'Interruzione in corso...' : 'Blocca generazione'}
              </button>
            )}
            {cancelError && <p className="text-red-600 mt-2">{cancelError}</p>}
            <LayoutWarnings warnings={progress?.warnings} truncated={progress?.warnings_truncated} />
            {progress?.status === 'Cancelled' && (
              <p className="text-orange-700 font-bold mt-4">Generazione interrotta. I file già creati potrebbero essere incompleti.</p>
            )}
            {progress?.completed && progress.status !== 'Cancelled' && !progress.error && (
              <div className="mt-4">
                <p className="text-green-600 font-bold mb-4"><CheckCircle2 className="inline mr-1" /> Generazione Completata!</p>
                <p className="text-gray-800 mb-4 bg-white p-4 rounded border border-gray-200 shadow-sm">
                  Il file pdf degli esami è stato generato ed è presente nella cartella:<br />
                  <span className="font-mono text-sm text-blue-600 block mb-3">cartella data/ del progetto</span>
                  <div className="text-sm text-orange-600 font-medium flex items-start gap-1.5 bg-orange-50 p-3 rounded border border-orange-100">
                    <AlertCircle size={16} className="mt-0.5 shrink-0" />
                    <span>
                      Non spostare il file <strong className="font-mono">{runtime.output_prefix}.json</strong> per poter svolgere in seguito la correzione di questi esami dato che contiene le informazioni sugli esami generati.
                    </span>
                  </div>
                </p>
                
                {/* PDF Preview */}
                <PDFPreview url={`/api/data/${workingDir}/${runtime.output_prefix}.pdf`} />
                
                {/* Return Dashboard */}
                <div className="mt-6 flex justify-center">
                  <button 
                    onClick={() => navigate('/dashboard')}
                    className="flex items-center gap-2 bg-gray-800 text-white px-6 py-3 rounded-lg font-bold hover:bg-gray-900"
                  >
                    <ArrowLeft size={20} /> Torna alla Dashboard
                  </button>
                </div>
              </div>
            )}
            {progress?.error && <p className="text-red-600 font-bold mt-2"><AlertCircle className="inline mr-1" /> Errore: {progress.error}</p>}
          </div>
        )}

      </div>
    </div>
    </div>
  );
}
