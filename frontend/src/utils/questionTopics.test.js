import assert from 'node:assert/strict';
import test from 'node:test';
import { formatTopicMarker, normalizeTopic, parseTopicHeading } from './questionTopics.js';

test('parses and writes the supported Markdown topic marker', () => {
  assert.deepEqual(parseTopicHeading('Find the value {topic:#algebra-lineare}'), {
    text: 'Find the value',
    topic: 'algebra-lineare'
  });
  assert.equal(formatTopicMarker(true, 'algebra-lineare'), ' {topic:#algebra-lineare}');
  assert.equal(formatTopicMarker(false, 'algebra-lineare'), '');
});

test('normalizes a user-entered topic to a supported slug', () => {
  assert.equal(normalizeTopic('Algebra lineare'), 'algebra-lineare');
  assert.equal(normalizeTopic('#Calcolo_1'), 'calcolo_1');
});
