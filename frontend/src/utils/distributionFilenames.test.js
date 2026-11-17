import test from 'node:test';
import assert from 'node:assert/strict';
import { getDistributionFileInfo } from './distributionFilenames.js';

test('recognizes first and later mazzette in new and legacy series', () => {
  for (const filename of [
    '01-esame-consegna6-A3.pdf',
    '001-esame-consegna6-A4-v2.pdf',
    'esame-consegna6-A3-01.pdf',
    'esame-consegna6-A4-01-2.pdf'
  ]) {
    assert.deepEqual(getDistributionFileInfo(filename), {
      isDistribution: true, isFirstDistribution: true
    });
  }
  for (const filename of [
    '02-esame-consegna6-A3.pdf',
    '002-esame-consegna6-A4-v2.pdf',
    '01-esame-consegna6-A3-100.pdf'
  ]) {
    assert.deepEqual(getDistributionFileInfo(filename), {
      isDistribution: true, isFirstDistribution: false
    });
  }
  assert.deepEqual(getDistributionFileInfo('esame.pdf'), {
    isDistribution: false, isFirstDistribution: false
  });
});
