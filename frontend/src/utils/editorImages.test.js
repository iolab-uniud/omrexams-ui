import test from 'node:test';
import assert from 'node:assert/strict';
import { imagesToMarkdown, markdownImagesToHtml } from './editorImages.js';
import { translateToLatex, latexToHtml } from './latexTranslator.js';

test('question and answer images survive translation and reload inline with their size', () => {
  const html = '<p>Testo <strong>prima</strong><img src="/api/data/questions/editor-images/figure.png" width="240"> dopo</p>';
  const markdown = translateToLatex(html);
  assert.equal(markdown, 'Testo \\textbf{prima}![width=6.350cm](editor-images/figure.png) dopo');
  assert.equal(latexToHtml(markdown), html);
  assert.ok(!markdown.includes('\n'));
});

test('template images use the data root and PDF previews round-trip to the vector source', () => {
  const html = '<img src="/api/data/questions/editor-images/figure.pdf.png" width="96">';
  const markdown = imagesToMarkdown(html, 'data');
  assert.equal(markdown, '![width=2.540cm](questions/editor-images/figure.pdf)');
  assert.equal(markdownImagesToHtml(markdown, 'data'), html);
  assert.equal(imagesToMarkdown(html), '![width=2.540cm](editor-images/figure.pdf)');
});

test('images without fixed dimensions preserve the renderer default and reject unmanaged uploads', () => {
  const html = '<img src="/api/data/questions/editor-images/figure.png">';
  assert.equal(imagesToMarkdown(html), '![](editor-images/figure.png)');
  assert.equal(markdownImagesToHtml(imagesToMarkdown(html)), html);
  assert.throws(() => imagesToMarkdown('<img src="data:image/png;base64,AAAA">'), /Inserisci immagine/);
  assert.throws(() => imagesToMarkdown('<img src="https://example.com/image.png">'), /Inserisci immagine/);
  assert.throws(() => imagesToMarkdown(html.replace('>', ' width="-2">')), /larghezza/);
});

test('natural PDF dimensions are not replaced with a fixed width and template paths support spaces', () => {
  const html = '<img src="/api/data/Esame%20di%20prova/config/assets/instructions.pdf.png">';
  const markdown = imagesToMarkdown(html, 'data');
  assert.equal(markdown, '![](Esame%20di%20prova/config/assets/instructions.pdf)');
  assert.equal(markdownImagesToHtml(markdown, 'data'), html);
  assert.ok(!markdown.includes('width='));
});
