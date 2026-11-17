import React from 'react';
import { Link } from 'react-router-dom';
import { FileEdit, Library, Upload } from 'lucide-react';
import HelpButton from './HelpButton';

export default function QuestionSettings({ questions, files, onChange, onUpload, variant }) {
  const suffix = variant ? ` per ${variant}` : '';
  const update = (index, patch) => onChange(questions.map((rule, i) => i === index ? { ...rule, ...patch } : rule));
  return (
    <div>
      <div className="flex flex-wrap justify-between items-center gap-3 border-b pb-2 mb-4">
        <h2 className="text-xl font-semibold text-gray-700 flex items-center">
          Impostazioni domande
          <HelpButton title="Sintassi Markdown delle domande">
            <div className="space-y-4">
              <div>
                <p className="font-semibold text-gray-800 mb-2">Il file markdown delle domande può essere creato o modificato attraverso il pulsante <strong>Editor domande</strong> qui a destra, oppure convertito da un file delle domande esportato da Moodle tramite il collegamento <strong>Converti da Moodle</strong>. In alternativa il file markdown può essere compilato seguendo le seguenti convenzioni. Esempio pratico:</p>
                <pre className="bg-slate-800 text-gray-100 p-3 rounded-lg overflow-x-auto text-sm font-mono leading-relaxed">
{`---
## Quale linguaggio viene eseguito nel browser?

- [ ] Java
- [x] JavaScript
- [ ] Python
- [ ] C`}
                </pre>
              </div>
              <div>
                <p className="font-semibold text-gray-800 mb-2">Convenzioni strutturali:</p>
                <ul className="list-disc pl-5 space-y-2">
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">[x]</code> indica la risposta corretta</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">[ ]</code> indica una risposta errata</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">---</code> funge da separatore tra una domanda e l'altra</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">##</code> definisce una domanda chiusa (a scelta multipla)</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">###</code> definisce una domanda aperta</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">\vspace{'{'}-0.3cm{'}'}</code> sceglie di quanto avvicinare le linee per la risposta al testo di una domanda aperta</li>
                  <li><code className="bg-gray-100 px-1 rounded text-pink-600 font-bold">{'{'}lines:2cm{'}'}</code> definisce lo spazio da lasciare per rispondere ad una domanda aperta</li>
                  <li>È possibile avere domande con più risposte corrette</li>
                </ul>
              </div>
            </div>
          </HelpButton>
        </h2>
        <div className="flex flex-wrap gap-2">
          <Link to="/questions" className="text-sm bg-indigo-50 text-indigo-600 px-3 py-1 rounded hover:bg-indigo-100 flex items-center gap-1 font-medium transition-colors">
            <FileEdit size={16} /> Editor domande
          </Link>
          <Link to="/moodle" className="text-sm bg-teal-50 text-teal-600 px-3 py-1 rounded hover:bg-teal-100 flex items-center gap-1 font-medium transition-colors">
            <Library size={16} /> Converti da Moodle
          </Link>
          <label className="text-sm bg-blue-50 text-blue-600 px-3 py-1 rounded cursor-pointer hover:bg-blue-100 flex items-center gap-1 transition-colors">
            <Upload size={16} /> Carica file .md
            <input type="file" accept=".md" className="hidden" onChange={onUpload} />
          </label>
        </div>
      </div>
      {questions.length > 0 && (
        <div className="flex flex-wrap gap-4 mb-2 px-1">
          <label className="flex-1 text-sm font-medium text-gray-700">File delle domande</label>
          <label className="w-48 text-sm font-medium text-gray-700 flex items-center">
            Domande da estrarre
            <HelpButton title="Estrazione delle domande">
              <p className="mb-3">Il numero indicato vale per ciascun tipo: n domande chiuse e n domande aperte dal file.</p>
              <p className="mb-3">Per limitare i tipi separatamente usa Numero max domande chiuse/aperte nelle impostazioni aggiuntive. Nelle varianti puoi anche impostare il totale massimo.</p>
              <p>Puoi tenere domande chiuse e aperte in due file <code>.md</code> distinti.</p>
            </HelpButton>
          </label>
          <p className="text-xs text-gray-500">Intervallo facoltativo, estremi inclusivi e numerati da 1.</p>
        </div>
      )}
      {questions.map((rule, index) => (
        <div key={index} className="flex flex-wrap gap-3 mb-2 items-center">
          <select className="flex-1 min-w-48 border p-2 rounded" aria-label={`File domanda ${index + 1}${suffix}`}
            value={rule.from} onChange={e => update(index, { from: e.target.value })}>
            <option value="">-- Seleziona file markdown --</option>
            {!files.includes(rule.from) && rule.from && <option value={rule.from}>{rule.from}</option>}
            {files.map(file => <option key={file} value={file}>{file}</option>)}
          </select>
          <input type="number" min="0" placeholder="Quante estrarne?" className="w-48 border p-2 rounded"
            aria-label={`Numero domande ${index + 1}${suffix}`} value={rule.draw ?? ''}
            onChange={e => update(index, { draw: e.target.value })} />
          <div className="flex items-center gap-2">
            <input type="number" min="1" placeholder="Da" className="w-20 border p-2 rounded"
              aria-label={`Indice iniziale domande ${index + 1}, incluso${suffix}`} title="Indice iniziale incluso (facoltativo)"
              value={rule.range?.[0] ?? ''} onChange={e => update(index, { range: [e.target.value, rule.range?.[1] ?? ''] })} />
            <span className="text-gray-500">-</span>
            <input type="number" min="1" placeholder="A" className="w-20 border p-2 rounded"
              aria-label={`Indice finale domande ${index + 1}, incluso${suffix}`} title="Indice finale incluso (facoltativo)"
              value={rule.range?.[1] ?? ''} onChange={e => update(index, { range: [rule.range?.[0] ?? '', e.target.value] })} />
          </div>
          <button type="button" className="text-red-500 hover:bg-red-50 p-2 rounded"
            aria-label={`Elimina domanda ${index + 1}${suffix}`} onClick={() => onChange(questions.filter((_, i) => i !== index))}>X</button>
        </div>
      ))}
      <button type="button" className="text-sm text-blue-600 hover:underline mt-2 inline-block text-left"
        onClick={() => onChange([...questions, { from: '', draw: 1, range: ['', ''] }])}>
        + Aggiungi file delle domande
      </button>
    </div>
  );
}
