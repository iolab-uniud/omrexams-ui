import assert from 'node:assert/strict';
import test from 'node:test';
import { searchCorrectedStudents } from './correctedExamSearch.js';

const mapping = { '001': [1], '002': [2], '003': [3] };
const roster = [
  { student_id: '001', fullname: 'Maria Rossi' },
  { student_id: '002', fullname: 'Mario Rossi' },
  { student_id: '004', fullname: 'Maria Rossi' },
];

test('finds indexed students by partial name without conflating namesakes', () => {
  assert.deepEqual(searchCorrectedStudents(mapping, roster, ' ROSSI '), [
    { student_id: '001', fullname: 'Maria Rossi' },
    { student_id: '002', fullname: 'Mario Rossi' },
  ]);
});

test('finds IDs with leading zeroes even when names are unavailable', () => {
  assert.deepEqual(searchCorrectedStudents(mapping, [], '03'), [
    { student_id: '003', fullname: '' },
  ]);
});
