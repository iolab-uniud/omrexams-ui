// Corrected PDFs only contain the pages that carry answers, in scan order.
export function correctedPageNumber(scanPages, correctedPages, index) {
  if (!correctedPages?.length) return null;
  const withAnswers = scanPages.flatMap((page, position) => (page.range ? [position] : []));
  if (withAnswers.length !== correctedPages.length) return null;
  const position = withAnswers.indexOf(index);
  return position === -1 ? null : correctedPages[position];
}

export function questionsInRange(answers, range, showAll) {
  if (showAll || !range) return answers;
  return answers.filter(answer => answer.question >= range[0] && answer.question <= range[1]);
}
