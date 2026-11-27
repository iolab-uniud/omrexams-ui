import assert from 'node:assert/strict';
import test from 'node:test';
import { describeReasons, formatQuestionRanges } from './reviewReasons.js';

test('describes pages that still require answer imputation', () => {
  const review = {
    reasons: ['assigned_pages'],
    assigned_pages: [{ page: 2, range: [4, 8] }, { page: 4, range: null }],
  };
  assert.deepEqual(describeReasons(review, 14), [
    'Risposte da imputare: pagina 2 (domande 4–8), pagina 4.',
  ]);
});

test('describes unreadable pages with the inferred question range', () => {
  const review = {
    reasons: ['unreadable_pages'],
    unreadable_pages: [{ page: 2, range: [3, 4] }, { page: 5, range: null }],
  };
  assert.deepEqual(describeReasons(review, 14), [
    'QR non leggibile: pagina 2 (domande 3–4), pagina 5. Le risposte vanno controllate a mano.',
  ]);
});

test('formats uncovered questions as ranges', () => {
  assert.equal(formatQuestionRanges([3, 4, 5, 9, 11, 12]), '3–5, 9, 11–12');
  assert.equal(formatQuestionRanges([]), '');
});

test('describes uncovered questions even without a numbering gap', () => {
  const review = { reasons: ['missing_pages'], missing_pages: [], uncovered_questions: [12, 13, 14], unassigned_pages: 0 };
  assert.deepEqual(describeReasons(review, 14), ['Domande non coperte dalle pagine presenti: 12–14.']);
});

test('describes missing pages and hints at pending unassigned pages', () => {
  const single = { reasons: ['missing_pages'], missing_pages: [2], uncovered_questions: [4, 5, 6, 7, 8], unassigned_pages: 2 };
  assert.deepEqual(describeReasons(single, 14), [
    'Pagina mancante: 2. Domande non coperte dalle pagine presenti: 4–8. Ci sono 2 pagine non assegnate che potrebbero essere queste.',
  ]);
  const several = { reasons: ['missing_pages'], missing_pages: [2, 3], unassigned_pages: 0 };
  assert.deepEqual(describeReasons(several, 14), ['Pagine mancanti: 2, 3.']);
  assert.match(describeReasons({ ...single, unassigned_pages: 1 }, 14)[0], /C'è 1 pagina non assegnata/);
});

test('describes low coverage with counts and ignores unknown reasons', () => {
  const review = { reasons: ['low_answer_coverage', 'mystery'], marked_questions: 8, answer_coverage: 8 / 14 };
  assert.deepEqual(describeReasons(review, 14), [
    'Poche risposte rilevate: 8/14 (57%). Possibili marcature troppo chiare.',
  ]);
  assert.deepEqual(describeReasons(null, 14), []);
});
