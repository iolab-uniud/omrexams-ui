import React, { useMemo, useRef, useState } from 'react';
import ReactQuill from 'react-quill';
import { ImagePlus } from 'lucide-react';
import { generateAPI } from '../api/client';
import 'react-quill/dist/quill.snow.css';

export default function ImageRichTextEditor({ editorRef, label, assetFolder, onUploadStateChange, ...props }) {
  const localRef = useRef(null);
  const quillRef = editorRef || localRef;
  const fileRef = useRef(null);
  const cursorRef = useRef(0);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const modules = useMemo(() => ({
    toolbar: { container: [['bold', 'italic', 'underline'], [{ align: [] }], ['clean']] }
  }), []);

  const chooseImage = () => {
    cursorRef.current = quillRef.current.getEditor().getSelection(true)?.index ?? 0;
    fileRef.current.click();
  };

  const insertImage = async (event) => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    setError('');
    setUploading(true);
    onUploadStateChange?.(true);
    try {
      const image = await generateAPI.uploadImage(file, assetFolder);
      const quill = quillRef.current.getEditor();
      const index = Math.min(cursorRef.current, quill.getLength() - 1);
      quill.insertEmbed(index, 'image', image.preview_url, 'user');
      quill.setSelection(index + 1, 0, 'user');
    } catch (err) {
      setError(err.response?.data?.detail || err.message);
    } finally {
      setUploading(false);
      onUploadStateChange?.(false);
    }
  };

  const resetImageSizes = () => {
    const quill = quillRef.current.getEditor();
    let index = 0;
    for (const operation of quill.getContents().ops) {
      if (typeof operation.insert === 'object' && operation.insert.image) {
        quill.formatText(index, 1, { width: false, height: false }, 'user');
      }
      index += typeof operation.insert === 'string' ? operation.insert.length : 1;
    }
  };

  return (
    <>
      <div className="flex items-center gap-3 flex-wrap px-3 py-2 border-b border-gray-200">
        <button type="button" disabled={uploading} onClick={chooseImage}
          aria-label={`Inserisci immagine: ${label}`}
          className="flex items-center gap-1 text-sm text-blue-600 hover:text-blue-800 disabled:opacity-50">
          <ImagePlus size={16} /> {uploading ? 'Caricamento...' : 'Inserisci immagine'}
        </button>
        {props.value?.includes('<img') && (
          <button type="button" disabled={uploading} onClick={resetImageSizes}
            aria-label={`Dimensioni originali: ${label}`}
            title="Ripristina le dimensioni naturali di tutte le immagini in questo editor"
            className="text-sm text-blue-600 hover:text-blue-800 disabled:opacity-50">
            Dimensioni originali
          </button>
        )}
        <span className="text-xs text-gray-500">PNG, JPEG, PDF (prima pagina) - max 10 MB</span>
        <input ref={fileRef} type="file" accept=".png,.jpg,.jpeg,.pdf" className="hidden"
          aria-label={`File immagine: ${label}`} onChange={insertImage} />
      </div>
      {error && <p role="alert" className="px-3 py-2 text-sm text-red-600">{error}</p>}
      <ReactQuill ref={quillRef} theme="snow" modules={modules} {...props} />
    </>
  );
}
