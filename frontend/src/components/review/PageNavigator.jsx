export default function PageNavigator({ review, label = 'Pagina' }) {
  if (review.pageCount <= 1) return null;
  const buttonStyle = 'rounded bg-blue-100 px-3 py-2 font-medium text-blue-700 enabled:hover:bg-blue-200 disabled:opacity-50';
  return (
    <div className="flex flex-wrap items-center justify-center gap-3">
      <button type="button" onClick={review.goPrevious}
        disabled={review.blocked || review.index === 0} className={buttonStyle}>
        &larr; {label} precedente
      </button>
      <span aria-live="polite" className="text-sm text-gray-700">
        {label} {review.index + 1} di {review.pageCount}
      </span>
      <button type="button" onClick={review.goNext}
        disabled={review.blocked || review.index === review.pageCount - 1} className={buttonStyle}>
        {label} successiva &rarr;
      </button>
    </div>
  );
}
