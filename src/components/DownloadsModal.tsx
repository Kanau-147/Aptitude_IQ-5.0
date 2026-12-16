import React, { useState } from 'react';
import { Check, Clipboard, Download, FileText, X } from 'lucide-react';

interface DownloadsModalProps {
  open: boolean;
  onClose: () => void;
}

const WINDOWS_LAUNCH = `streamlit run streamlit_app.py`;

export const DownloadsModal: React.FC<DownloadsModalProps> = ({ open, onClose }) => {
  const [downloading, setDownloading] = useState<string>('');
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const triggerDownload = (
    filename:
      | 'AptitudeIQ_Project_Technical_Documentation.pdf'
      | 'AptitudeIQ_Streamlit_Project.zip'
      | 'AptitudeIQ_Windows_Release.zip'
      | 'AptitudeIQ_New_Files_Update.zip',
  ) => {
    setDownloading(filename);
    try {
      const link = document.createElement('a');
      link.href = `/${filename}`;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
    } finally {
      setTimeout(() => setDownloading(''), 600);
    }
  };

  const copyCmd = async () => {
    try {
      await navigator.clipboard.writeText(WINDOWS_LAUNCH);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failures in restricted frames
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="downloadsHeading"
    >
      <div className="w-full sm:max-w-lg bg-white rounded-t-3xl sm:rounded-2xl border border-slate-200 shadow-xl p-5 sm:p-6 max-h-[90vh] overflow-y-auto space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="downloadsHeading" className="text-lg font-semibold text-slate-900">
              Project Report PDF &amp; Desktop Source
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Download the complete Technical Documentation &amp; Viva Guide PDF (architecture, algorithms, tools, frontend &amp; backend) or the Python + Streamlit source ZIPs.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close downloads modal"
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-slate-500 hover:text-slate-900 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <button
          type="button"
          disabled={Boolean(downloading)}
          onClick={() => triggerDownload('AptitudeIQ_Project_Technical_Documentation.pdf')}
          className="w-full min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors shadow-xs"
        >
          <FileText className="h-4 w-4 shrink-0" />
          <span>Download Project Technical Report &amp; Viva PDF (6 Pages)</span>
        </button>

        <button
          type="button"
          disabled={Boolean(downloading)}
          onClick={() => triggerDownload('AptitudeIQ_Streamlit_Project.zip')}
          className="w-full min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 transition-colors"
        >
          <Download className="h-4 w-4 shrink-0" />
          <span>Download Complete Streamlit + Python Project ZIP</span>
        </button>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <button
            type="button"
            disabled={Boolean(downloading)}
            onClick={() => triggerDownload('AptitudeIQ_Windows_Release.zip')}
            className="min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 transition-colors"
          >
            <Download className="h-4 w-4 shrink-0" />
            <span>Full Project ZIP (115)</span>
          </button>

          <button
            type="button"
            disabled={Boolean(downloading)}
            onClick={() => triggerDownload('AptitudeIQ_New_Files_Update.zip')}
            className="min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-colors"
          >
            <Download className="h-4 w-4 shrink-0" />
            <span>New Files ZIP (70)</span>
          </button>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-800">Deploy on Streamlit Community Cloud / Render</span>
            <button
              type="button"
              onClick={copyCmd}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:text-slate-900"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Clipboard className="h-3.5 w-3.5" />}
              <span>{copied ? 'Copied' : 'Copy'}</span>
            </button>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">
            Push the extracted ZIP to a new GitHub repository and deploy on <span className="font-semibold text-slate-900">Streamlit Community Cloud</span> (<span className="font-mono">streamlit_app.py</span>) or <span className="font-semibold text-slate-900">Render Free</span> (using <span className="font-mono">render.yaml</span>).
          </p>
          <pre className="p-3 rounded-lg bg-slate-900 text-slate-100 font-mono text-xs overflow-x-auto">
            <code>{WINDOWS_LAUNCH}</code>
          </pre>
          <p className="text-xs text-slate-500 leading-relaxed">
            Or run standalone locally on Windows with <span className="font-mono text-slate-700">.\run_web.ps1</span> (port 8000).
          </p>
        </div>
      </div>
    </div>
  );
};
