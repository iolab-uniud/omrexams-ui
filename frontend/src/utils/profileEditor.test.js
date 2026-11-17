import test from 'node:test';
import assert from 'node:assert/strict';
import { renameVariant, orderedSelector } from './profileEditor.js';

test('renaming preserves order and updates default and all selector references without mutating input', () => {
  const config = {
    profiles: { First: { questions: [{ from: 'First.md', draw: 2 }] }, Second: {} },
    profile_selector: {
      default: 'First', non_empty: 'First', mapping: { First: 'First', other: 'Second' },
      rules: [{ column: 'First', operator: 'equals', value: 'First', profile: 'First' }]
    }
  };
  const original = structuredClone(config);
  const renamed = renameVariant(config, 'First', ' New name ');
  assert.deepEqual(Object.keys(renamed.profiles), ['New name', 'Second']);
  assert.equal(renamed.profiles['New name'].questions[0].from, 'First.md');
  assert.equal(renamed.profile_selector.default, 'New name');
  assert.equal(renamed.profile_selector.non_empty, 'New name');
  assert.deepEqual(renamed.profile_selector.mapping, { First: 'New name', other: 'Second' });
  assert.deepEqual(renamed.profile_selector.rules[0], { column: 'First', operator: 'equals', value: 'First', profile: 'New name' });
  assert.deepEqual(config, original);
});

test('renaming rejects blank and duplicate names', () => {
  const config = { profiles: { First: {}, Second: {} }, profile_selector: { default: 'First', rules: [] } };
  assert.throws(() => renameVariant(config, 'First', ' '), /non vuoto/);
  assert.throws(() => renameVariant(config, 'First', 'Second'), /già/);
});

test('explicit legacy conversion places specific matches before the general non-empty condition', () => {
  assert.deepEqual(orderedSelector({ column: 'Flag', default: 'First', mapping: { special: 'Third' }, non_empty: 'Second' }), {
    default: 'First',
    rules: [
      { column: 'Flag', operator: 'equals', value: 'special', profile: 'Third' },
      { column: 'Flag', operator: 'not_empty', profile: 'Second' }
    ]
  });
});
