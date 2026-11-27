export default function AnswerStatusTable({ review }) {
  const { page, range, showAll, answers, visibleAnswers } = review;
  const pageLabel = `Pagina ${page?.page ?? review.index + 1}`;
  const scope = showAll
    ? `Tutte le ${answers.length} domande`
    : range
      ? `${pageLabel} — domande ${range[0]}–${range[1]}${review.rangeInferred ? ' (dedotte: QR non leggibile)' : ''}`
      : `${pageLabel} — intervallo domande non letto; mostrate tutte`;

  return (
    <div className="space-y-4">
      <div>
        <h3 className="font-bold text-gray-800">Stato risposte attuale</h3>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-gray-600">{scope}</p>
          <button type="button" onClick={() => review.setShowAll(value => !value)}
            disabled={review.blocked}
            className="rounded border border-blue-300 bg-blue-50 px-3 py-1 text-sm font-medium text-blue-800 hover:bg-blue-100">
            {showAll ? 'Mostra solo pagina corrente' : 'Mostra tutte le domande'}
          </button>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm text-left border">
          <thead className="bg-gray-100">
            <tr>
              <th className="p-2 border">Q</th>
              <th className="p-2 border">Ref Correct</th>
              <th className="p-2 border">Marked</th>
              <th className="p-2 border">Score</th>
            </tr>
          </thead>
          <tbody>
            {visibleAnswers.map(ans => (
              <tr key={ans.question} className={`border-b ${ans.is_doubtful ? 'bg-orange-100 border-orange-300' : ''}`}>
                <td className="p-2 border font-mono">
                  {ans.question}
                  {ans.is_doubtful && <span className="ml-2 text-xs bg-orange-500 text-white px-1 py-0.5 rounded" title="Dubbio segnalato">Dubbio</span>}
                </td>
                <td className="p-2 border text-emerald-600">{ans.correct_ref.join(', ')}</td>
                <td className="p-2 border text-orange-600 font-bold">{ans.marked.length ? ans.marked.join(', ') : '-'}</td>
                <td className="p-2 border">{ans.marking}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
