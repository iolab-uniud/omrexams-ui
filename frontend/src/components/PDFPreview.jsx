import React, { useEffect, useState } from 'react';
import { FileText } from 'lucide-react';
import { RefreshCw } from 'lucide-react';

export default function PDFPreview({ url, title = "Anteprima PDF" }) {
  const [loading, setLoading] = useState(true);
  useEffect(() => setLoading(Boolean(url)), [url]);
  if (!url) return null;

  return (
    <div className="bg-white p-4 rounded-xl shadow-sm border border-gray-200 mt-6 flex flex-col">
      <div className="flex items-center gap-2 mb-3 border-b pb-2">
        <FileText className="text-red-500" size={24} />
        <h3 className="text-lg font-semibold text-gray-700">{title}</h3>
      </div>
      <div className="relative w-full bg-gray-100 rounded-lg overflow-hidden h-[600px]">
        {loading && (
          <span role="status" className="absolute inset-0 z-10 flex items-center justify-center gap-2 bg-gray-100/80 text-gray-600">
            <RefreshCw size={22} className="motion-safe:animate-spin" aria-hidden="true" />
            Caricamento PDF...
          </span>
        )}
        <iframe
          src={`${url}#view=FitH`}
          title={title}
          onLoad={() => setLoading(false)}
          className="w-full h-full border-0"
        />
      </div>
    </div>
  );
}
