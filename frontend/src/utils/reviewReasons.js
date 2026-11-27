export function formatQuestionRanges(questions) {
  const ranges = [];
  for (const question of questions) {
    const last = ranges[ranges.length - 1];
    if (last && question === last[1] + 1) last[1] = question;
    else ranges.push([question, question]);
  }
  return ranges.map(([start, end]) => (start === end ? `${start}` : `${start}–${end}`)).join(', ');
}

export function describeReasons(review, totalQuestions) {
  if (!review?.reasons?.length) return [];
  const texts = {
    missing_correction: () => 'Nessuna correzione automatica disponibile.',
    doubtful_answers: () => 'Gli algoritmi di correzione non concordano su alcune risposte.',
    unread_questions: () => 'Alcune domande non sono state lette.',
    low_answer_coverage: () => {
      const percent = Math.round(review.answer_coverage * 100);
      return `Poche risposte rilevate: ${review.marked_questions}/${totalQuestions ?? '?'} (${percent}%). Possibili marcature troppo chiare.`;
    },
    assigned_pages: () => {
      const labels = (review.assigned_pages ?? []).map(({ page, range }) =>
        range ? `pagina ${page} (domande ${range[0]}–${range[1]})` : `pagina ${page}`
      );
      return `Risposte da imputare: ${labels.join(', ')}.`;
    },
    unreadable_pages: () => {
      const described = (review.unreadable_pages ?? []).map(({ page, range }) => (
        range ? `pagina ${page} (domande ${range[0]}–${range[1]})` : `pagina ${page}`
      ));
      return `QR non leggibile: ${described.join(', ')}. Le risposte vanno controllate a mano.`;
    },
    missing_pages: () => {
      const pages = review.missing_pages ?? [];
      const uncovered = review.uncovered_questions ?? [];
      const parts = [];
      if (pages.length) parts.push(`${pages.length === 1 ? 'Pagina mancante' : 'Pagine mancanti'}: ${pages.join(', ')}.`);
      if (uncovered.length) {
        parts.push(`Domande non coperte dalle pagine presenti: ${formatQuestionRanges(uncovered)}.`);
      }
      const unassigned = review.unassigned_pages ?? 0;
      if (unassigned === 1) parts.push("C'è 1 pagina non assegnata che potrebbe essere questa.");
      else if (unassigned > 1) parts.push(`Ci sono ${unassigned} pagine non assegnate che potrebbero essere queste.`);
      return parts.join(' ');
    },
  };
  return review.reasons.flatMap(reason => (texts[reason] ? [texts[reason]()] : []));
}
