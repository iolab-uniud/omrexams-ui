import assert from 'node:assert/strict';
import test from 'node:test';
import { correctedPageNumber, questionsInRange } from './reviewPages.js';

const scans = [{ range: [1, 3] }, { range: null }, { range: [4, 8] }];

test('maps scan pages with answers to corrected PDF pages in order', () => {
  assert.equal(correctedPageNumber(scans, [10, 11], 0), 10);
  assert.equal(correctedPageNumber(scans, [10, 11], 2), 11);
});

test('has no corrected page for scans without answers or when counts disagree', () => {
  assert.equal(correctedPageNumber(scans, [10, 11], 1), null);
  assert.equal(correctedPageNumber(scans, [10], 0), null);
  assert.equal(correctedPageNumber(scans, [], 0), null);
});

test('limits questions to the page range unless all are requested', () => {
  const answers = [1, 2, 3, 4, 5].map(question => ({ question }));
  assert.deepEqual(questionsInRange(answers, [2, 3], false).map(a => a.question), [2, 3]);
  assert.equal(questionsInRange(answers, [2, 3], true).length, 5);
  assert.equal(questionsInRange(answers, null, false).length, 5);
});
