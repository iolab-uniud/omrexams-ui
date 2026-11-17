import test from 'node:test';
import assert from 'node:assert/strict';
import { translateToLatex, latexToHtml } from './latexTranslator.js';

test('placeholders inside italic survive the LaTeX/HTML round trip', () => {
  const latex = '\\textit{Prova Parziale del \\thedate}';
  const html = latexToHtml(latex);
  assert.equal(html, '<p><em>Prova Parziale del {{DATA}}</em></p>');
  assert.equal(translateToLatex(html), latex);
});

test('placeholders inside bold and underline are converted, not left verbatim', () => {
  assert.equal(
    latexToHtml('\\textbf{\\thematriculationno} \\underline{\\thestudent}'),
    '<p><strong>{{MATRICOLA}}</strong> <u>{{NOME}}</u></p>',
  );
  assert.equal(
    translateToLatex('<p><strong>{{MATRICOLA}}</strong> <u>{{NOME}}</u></p>'),
    '\\textbf{\\thematriculationno} \\underline{\\thestudent}',
  );
});
