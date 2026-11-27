import { useEffect, useState } from 'react';
import { correctedPageNumber } from '../../utils/reviewPages';
import PageNavigator from './PageNavigator';
import { RefreshCw } from 'lucide-react';

const toggleStyle = 'px-3 py-2 text-sm font-medium disabled:opacity-50';

export default function ExamPageViewer({ workingDir, review, corrected = null }) {
  const [view, setView] = useState('scan');
  const [mediaLoading, setMediaLoading] = useState(true);
  const { page, pages, rotated, saving, blocked } = review;
  const correctedPage = correctedPageNumber(pages, corrected?.pages, review.index);
  const showCorrected = view === 'corrected';
  const name = page?.image?.split('?')[0] ?? '';
  const revision = page?.image?.split('?').slice(1).join('?') ?? '';
  const scanUrl = `/api/data/${encodeURIComponent(workingDir)}/sorted/${encodeURIComponent(name)}${revision ? `?${revision}` : ''}`;
  useEffect(() => {
    setMediaLoading(true);
  }, [view, scanUrl, correctedPage]);

  if (!pages.length) {
    return <p className="p-4 text-gray-500">Le scansioni originali di questo studente non sono disponibili.</p>;
  }

  const label = `Pagina ${page.page}`;

  return (
    <div className="rounded-lg bg-gray-100 p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
        {corrected ? (
          <div role="group" aria-label="Tipo di vista"
            className="inline-flex overflow-hidden rounded border border-gray-300 bg-white">
            <button type="button" disabled={blocked} aria-pressed={!showCorrected}
              onClick={() => setView('scan')}
              className={`${toggleStyle} ${!showCorrected ? 'bg-blue-600 text-white' : 'text-gray-700 hover:bg-gray-50'}`}>
              Scansione
            </button>
            <button type="button" disabled={blocked} aria-pressed={showCorrected}
              onClick={() => setView('corrected')}
              className={`${toggleStyle} border-l ${showCorrected ? 'bg-blue-600 text-white' : 'text-gray-700 hover:bg-gray-50'}`}>
              PDF corretto
            </button>
          </div>
        ) : <span />}
        <PageNavigator review={review} />
        {!showCorrected ? (
          <div className="flex flex-wrap items-center gap-2">
            {rotated ? (
              <>
                <button type="button" onClick={review.saveRotation} disabled={saving}
                  className="inline-flex items-center gap-2 rounded bg-emerald-600 px-3 py-2 text-sm font-bold text-white enabled:hover:bg-emerald-700 disabled:opacity-60">
                  {saving && <span aria-hidden="true" className="size-4 motion-safe:animate-spin rounded-full border-2 border-white/60 border-t-white" />}
                  {saving ? 'Salvataggio...' : 'Salva rotazione'}
                </button>
                <button type="button" onClick={review.cancelRotation} disabled={saving}
                  className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 enabled:hover:bg-gray-50 disabled:opacity-60">
                  Annulla
                </button>
              </>
            ) : (
              <button type="button" onClick={review.toggleRotation}
                disabled={blocked}
                className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 enabled:hover:bg-gray-50 disabled:opacity-60">
                Ruota di 180°
              </button>
            )}
          </div>
        ) : <span />}
      </div>
      {rotated && (
        <p role="status" className="mb-3 text-center text-sm font-medium text-amber-800">
          Rotazione non salvata: salva o annulla per cambiare pagina.
        </p>
      )}

      {!showCorrected ? (
        <figure className="relative flex flex-col items-center">
          {mediaLoading && <LoadingOverlay label="Caricamento scansione..." />}
          <figcaption className="mb-2 text-sm font-medium text-gray-700">{label}</figcaption>
          <img src={scanUrl} alt={label} onLoad={() => setMediaLoading(false)}
            onError={() => setMediaLoading(false)}
            className={`max-h-[75vh] w-auto max-w-full border bg-white object-contain shadow-sm transition-transform ${rotated ? 'rotate-180' : ''}`} />
        </figure>
      ) : correctedPage ? (
        <div className="relative">
          {mediaLoading && <LoadingOverlay label="Caricamento PDF corretto..." />}
          <iframe key={correctedPage} title={`${label} del PDF corretto`} onLoad={() => setMediaLoading(false)}
            src={`/api/manual/corrected_page?${new URLSearchParams({
              working_dir: workingDir, pdf_name: corrected.pdfName, page: correctedPage,
            })}#view=FitH`}
            className="h-[75vh] w-full rounded border-0 bg-white" />
        </div>
      ) : (
        <p className="p-4 text-center text-gray-600">
          Questa pagina non ha una corrispondente pagina nel PDF corretto.
        </p>
      )}
    </div>
  );
}

function LoadingOverlay({ label }) {
  return (
    <span role="status" className="absolute inset-0 z-10 flex items-center justify-center gap-2 rounded bg-gray-100/80 text-gray-600">
      <RefreshCw size={22} className="motion-safe:animate-spin" aria-hidden="true" />
      {label}
    </span>
  );
}
