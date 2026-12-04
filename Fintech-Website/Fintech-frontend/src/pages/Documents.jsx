import React, { useEffect, useRef, useState } from 'react';
import api from '../lib/api';
import { useAuth } from '../context/AuthContext';
import useJob from '../hooks/useJob';
import Sidebar from '../components/Sidebar';
import Header from '../components/Header';
import {
  Upload,
  FileText,
  Eye,
  Trash2,
  Loader2,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ShieldAlert,
} from 'lucide-react';

const DOC_TYPES = [
  { value: 'BANK_STATEMENT', label: 'Bank Statement' },
  { value: 'GST_RETURN', label: 'GST Return' },
  { value: 'KYC', label: 'KYC' },
  { value: 'OTHER', label: 'Other' },
];

const STATUS_STYLES = {
  UPLOADED: 'bg-slate-100 text-slate-700',
  PARSED: 'bg-emerald-100 text-emerald-700',
  NEEDS_REVIEW: 'bg-amber-100 text-amber-700',
  FAILED: 'bg-red-100 text-red-700',
};

const FLAG_TEXT = {
  BALANCE_MISMATCH: 'Some running balances do not add up with the transactions around them.',
  DATES_OUT_OF_ORDER: 'Some transactions are not in date order.',
  DUPLICATE_ROWS: 'Duplicate rows were found in the statement.',
  SHORT_PERIOD: 'The statement covers less than 3 months.',
  NO_BALANCE_COLUMN: 'The statement has no balance column, so continuity could not be checked.',
  UNSUPPORTED_FORMAT: 'Only CSV statements can be parsed automatically.',
  PARSE_FAILED: 'We could not read this statement. Please check the format.',
};

const formatPeriod = (start, end) => {
  if (!start || !end) return 'unknown';
  const monthYear = (iso) => new Date(iso).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' });
  return `${monthYear(start)} – ${monthYear(end)}`;
};

const formatSize = (bytes) => {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
};

function Documents() {
  const { user } = useAuth();
  const [documents, setDocuments] = useState([]);
  const [docType, setDocType] = useState('BANK_STATEMENT');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [parseSummary, setParseSummary] = useState(null);
  const [parseJobId, setParseJobId] = useState(null);
  const parseJob = useJob(parseJobId);
  const fileInputRef = useRef(null);

  const loadDocuments = async () => {
    try {
      const response = await api.get('/api/documents/');
      setDocuments(response.data.documents || []);
    } catch {
      setError('Could not load your documents.');
    }
  };

  useEffect(() => { loadDocuments(); }, []);

  // Refresh the summary and the document row when background parsing completes.
  useEffect(() => {
    if (parseJob.jobId !== parseJobId || parseJob.pending) return;
    if (parseJob.success && parseJob.result) setParseSummary(parseJob.result);
    else if (parseJob.error) setError(parseJob.error);
    loadDocuments();
  }, [parseJob, parseJobId]);

  const handleUpload = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setError('');
    setUploading(true);
    setProgress(0);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('type', docType);
    try {
      const response = await api.post('/api/documents/', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (e) => {
          if (e.total) setProgress(Math.round((e.loaded / e.total) * 100));
        },
      });
      setParseJobId(null);
      if (response.data.job_id) {
        setParseSummary(null);
        setParseJobId(response.data.job_id);
      } else {
        setParseSummary(response.data.parse || null);
      }
      await loadDocuments();
    } catch (err) {
      const code = err.response?.data?.error?.code;
      const message = err.response?.data?.error?.message;
      setError(message || (code === 'FILE_TOO_LARGE'
        ? 'Files must be 10 MB or smaller.'
        : 'Only pdf and csv files are allowed.'));
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleView = async (id) => {
    setError('');
    setBusyId(id);
    try {
      const response = await api.get(`/api/documents/${id}/url/`);
      window.open(response.data.url, '_blank', 'noopener');
    } catch (err) {
      setError(err.response?.data?.error?.message || 'Could not open the document.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id) => {
    setError('');
    setBusyId(id);
    try {
      await api.delete(`/api/documents/${id}/`);
      setDocuments((docs) => docs.filter((d) => d.id !== id));
    } catch (err) {
      setError(err.response?.data?.error?.message || 'Could not delete the document.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="flex min-h-screen bg-[#f4f7fb] text-slate-800 font-sans">
      <Sidebar user={user} />
      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <Header user={user} />
        <div className="p-6 md:p-10 flex-1 relative bg-[radial-gradient(#e5e7eb_1px,transparent_1px)] [background-size:16px_16px]">
          <div className="max-w-5xl mx-auto space-y-8">

            <div>
              <h1 className="text-2xl font-extrabold text-slate-900">Documents</h1>
              <p className="text-xs text-slate-500 mt-1">Upload bank statements, GST returns and KYC files securely.</p>
            </div>

            {/* Upload widget */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4">
              <div className="flex items-center gap-2">
                <span className="h-9 w-9 rounded-xl bg-[#26e6b6]/10 flex items-center justify-center">
                  <Upload className="h-4 w-4 text-emerald-600" />
                </span>
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Upload a document</h2>
                  <p className="text-[11px] text-slate-500">PDF or CSV, up to 10 MB.</p>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="px-3 py-2.5 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 bg-white focus:outline-none focus:ring-2 focus:ring-[#26e6b6]/40"
                >
                  {DOC_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => fileInputRef.current?.click()}
                  className="px-5 py-2.5 rounded-xl bg-[#26e6b6] text-slate-950 text-xs font-extrabold hover:bg-[#1fc49a] transition shadow-lg shadow-[#26e6b6]/20 flex items-center justify-center gap-2 disabled:opacity-60"
                >
                  {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                  {uploading ? `Uploading ${progress}%` : 'Choose file'}
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.csv"
                  className="hidden"
                  onChange={handleUpload}
                />
              </div>

              {uploading && (
                <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                  <div className="h-full bg-[#26e6b6] transition-all" style={{ width: `${progress}%` }} />
                </div>
              )}

              {error && (
                <div className="flex items-center gap-2 text-xs font-bold text-red-600">
                  <AlertCircle className="h-4 w-4" /> {error}
                </div>
              )}
            </div>

            {parseJobId && parseJob.pending && (
              <div className="flex items-center gap-2 text-xs font-bold text-emerald-700">
                <Loader2 className="h-4 w-4 animate-spin" /> Parsing this statement in the background…
              </div>
            )}

            {/* Parse summary (shown after upload) */}
            {parseSummary && (
              <div className={`bg-white rounded-2xl border shadow-sm p-6 space-y-3 ${parseSummary.verified ? 'border-emerald-200' : 'border-amber-200'}`}>
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    {parseSummary.verified
                      ? <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      : <AlertTriangle className="h-4 w-4 text-amber-500" />}
                    <h2 className="text-sm font-bold text-slate-900">
                      {parseSummary.verified ? 'Statement parsed & verified' : 'Statement needs review'}
                    </h2>
                  </div>
                  <button type="button" onClick={() => setParseSummary(null)} className="text-slate-400 hover:text-slate-600 text-xs font-bold">Dismiss</button>
                </div>
                <div className="grid grid-cols-3 gap-3 text-xs">
                  <div className="rounded-xl bg-slate-50 p-3">
                    <p className="text-slate-500 font-bold text-[11px]">Transactions</p>
                    <p className="text-slate-900 font-extrabold text-base">{parseSummary.transactions_created ?? parseSummary.row_count ?? 0}</p>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3">
                    <p className="text-slate-500 font-bold text-[11px]">Period</p>
                    <p className="text-slate-900 font-extrabold text-base">{formatPeriod(parseSummary.period_start, parseSummary.period_end)}</p>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3">
                    <p className="text-slate-500 font-bold text-[11px]">Integrity score</p>
                    <p className={`font-extrabold text-base ${parseSummary.score >= 80 ? 'text-emerald-600' : 'text-amber-600'}`}>{parseSummary.score ?? 0}/100</p>
                  </div>
                </div>
                {(parseSummary.flags || []).length > 0 && (
                  <ul className="space-y-1.5">
                    {parseSummary.flags.map((flag) => (
                      <li key={flag} className="flex items-start gap-2 text-xs text-slate-600">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-500 mt-0.5 shrink-0" />
                        {FLAG_TEXT[flag] || flag.replace(/_/g, ' ').toLowerCase()}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {/* Document list */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
                <FileText className="h-4 w-4 text-slate-400" />
                <h2 className="text-sm font-bold text-slate-900">Your documents</h2>
              </div>
              {documents.length === 0 ? (
                <p className="px-6 py-8 text-xs text-slate-500">No documents uploaded yet.</p>
              ) : (
                <table className="w-full text-left">
                  <thead>
                    <tr className="text-[11px] uppercase tracking-wide text-slate-400 border-b border-slate-100">
                      <th className="px-6 py-3 font-bold">Name</th>
                      <th className="px-4 py-3 font-bold">Type</th>
                      <th className="px-4 py-3 font-bold">Size</th>
                      <th className="px-4 py-3 font-bold">Status</th>
                      <th className="px-4 py-3 font-bold text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {documents.map((doc) => (
                      <tr key={doc.id} className="text-xs border-b border-slate-50 hover:bg-slate-50/60">
                        <td className="px-6 py-3.5 font-bold text-slate-800">{doc.original_name}</td>
                        <td className="px-4 py-3.5 text-slate-600">
                          {DOC_TYPES.find((t) => t.value === doc.type)?.label || doc.type}
                        </td>
                        <td className="px-4 py-3.5 text-slate-600">{formatSize(doc.size)}</td>
                        <td className="px-4 py-3.5">
                          <span className={`px-2.5 py-1 rounded-full font-bold text-[11px] ${STATUS_STYLES[doc.status] || 'bg-slate-100 text-slate-700'}`}>
                            {doc.status.replace('_', ' ')}
                          </span>
                        </td>
                        <td className="px-4 py-3.5 text-right whitespace-nowrap">
                          <button
                            type="button"
                            disabled={busyId === doc.id}
                            onClick={() => handleView(doc.id)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-slate-700 font-bold hover:bg-slate-100 transition disabled:opacity-50 mr-2"
                          >
                            {busyId === doc.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
                            View
                          </button>
                          <button
                            type="button"
                            disabled={busyId === doc.id || doc.application_id}
                            title={doc.application_id ? 'Attached to an application and cannot be deleted' : 'Delete'}
                            onClick={() => handleDelete(doc.id)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-red-200 text-red-600 font-bold hover:bg-red-50 transition disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            {doc.application_id ? <ShieldAlert className="h-3.5 w-3.5" /> : <Trash2 className="h-3.5 w-3.5" />}
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            {documents.some((d) => d.application_id) && (
              <p className="text-[11px] text-slate-500 flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                Documents attached to a loan application are kept for the underwriter and cannot be deleted.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default Documents;
