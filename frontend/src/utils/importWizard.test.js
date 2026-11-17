import assert from 'node:assert/strict';
import test from 'node:test';
import { applyQuestionResolutions, findMissingQuestionReferences } from './importWizard.js';

test('suggests a similarly named Markdown file for a missing reference', () => {
  const issues = findMissingQuestionReferences({
    questions: [{ from: 'import_123/questions/05_codifica_dei_testi_01.md' }]
  }, ['import_123/questions/05_codifica_dei_testi.md']);

  assert.equal(issues.length, 1);
  assert.equal(issues[0].suggestions[0].file, 'import_123/questions/05_codifica_dei_testi.md');
  assert.ok(issues[0].suggestions[0].score >= 0.4);
});

test('does not report exact or matching wildcard references as missing', () => {
  const issues = findMissingQuestionReferences({
    questions: [
      { from: 'questions/task.md' },
      { from: 'questions/topic-*.md' }
    ]
  }, ['questions/task.md', 'questions/topic-a.md']);

  assert.deepEqual(issues, []);
});

test('reviews profile references independently and preserves inherited rules', () => {
  const config = {
    questions: [{ from: 'missing.md', draw: 3 }],
    profiles: {
      intero: {},
      ridotto: { questions: [{ from: 'missing.md', draw: 1 }] }
    }
  };
  const issues = findMissingQuestionReferences(config, ['full.md', 'reduced.md']);
  assert.equal(issues.length, 2);
  assert.notEqual(issues[0].index, issues[1].index);
  const reviewed = applyQuestionResolutions(config, {
    [issues[0].index]: { file: 'full.md' },
    [issues[1].index]: { file: 'reduced.md' }
  });
  assert.equal(reviewed.questions[0].from, 'full.md');
  assert.equal(reviewed.profiles.ridotto.questions[0].from, 'reduced.md');
  assert.equal(reviewed.profiles.intero.questions, undefined);
  assert.equal(config.profiles.ridotto.questions[0].from, 'missing.md');
});
