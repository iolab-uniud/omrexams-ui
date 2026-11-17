const dataPrefix = '/api/data/';

const attribute = (tag, name) => {
  const match = tag.match(new RegExp(`\\b${name}=["']([^"']*)["']`, 'i'));
  return match ? match[1] : '';
};

const escapeAttribute = (value) => value.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');

export const imagesToMarkdown = (html, base = 'questions') => html.replace(/<img\b[^>]*>/gi, (tag) => {
  const source = attribute(tag, 'src');
  if (!source.startsWith(dataPrefix)) {
    throw new Error('Per inserire immagini usa il pulsante Inserisci immagine (PNG, JPEG o PDF).');
  }
  let path = decodeURI(source.slice(dataPrefix.length)).replace(/\.pdf\.png$/i, '.pdf');
  if (base === 'questions') {
    path = path.startsWith('questions/') ? path.slice('questions/'.length) : `../${path}`;
  }
  const widthAttribute = attribute(tag, 'width');
  const width = Number(widthAttribute);
  if (widthAttribute && (!Number.isFinite(width) || width <= 0)) {
    throw new Error("La larghezza dell'immagine deve essere un numero positivo.");
  }
  const size = widthAttribute ? `width=${(width * 2.54 / 96).toFixed(3)}cm` : '';
  return `![${size}](${encodeURI(path)})`;
});

export const markdownImagesToHtml = (markdown, base = 'questions') => markdown.replace(
  /!\[([^\]]*)\]\(([^)\s]+)\)/g,
  (match, alt, path) => {
    // Only local assets are served by the editor; remote references stay as text.
    if (/^(?:\/|[a-z]+:)/i.test(path)) return match;
    const decodedPath = decodeURI(path);
    const previewPath = /\.pdf$/i.test(decodedPath) ? `${decodedPath}.png` : decodedPath;
    const source = dataPrefix + (base === 'questions' ? 'questions/' : '') +
      previewPath.split('/').map(encodeURIComponent).join('/');
    const size = alt.match(/\bwidth=(\d+(?:\.\d+)?)cm\b/);
    const width = size ? ` width="${Math.round(Number(size[1]) * 96 / 2.54)}"` : '';
    return `<img src="${escapeAttribute(source)}"${width}>`;
  }
);
