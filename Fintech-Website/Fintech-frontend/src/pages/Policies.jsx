import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, FileText } from 'lucide-react';
import api from '../lib/api';
import useJob from '../hooks/useJob';
import NotificationBell from '../components/NotificationBell';

const inputClass = 'w-full bg-[#182032] border border-slate-700 text-white px-3 py-2 rounded-lg text-sm focus:outline-none focus:border-[#26e6b6]';

export default function Policies({ scope = 'bank' }) {
  const navigate = useNavigate();
  const isPlatform = scope === 'platform';
  const endpoint = isPlatform ? '/api/platform/policies' : '/api/bank/policies';
  const home = isPlatform ? '/platform-admin' : '/bank-admin';
  const [policies, setPolicies] = useState([]);
  const [form, setForm] = useState({ title: '', audience: 'BOTH', version: '1.0', status: 'ACTIVE', effective_from: '', effective_to: '' });
  const [file, setFile] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const job = useJob(jobId);

  const load = useCallback(() => {
    api.get(`${endpoint}/`).then(({ data }) => setPolicies(data.policies || []))
      .catch((err) => setError(err?.response?.data?.error?.message || 'Could not load policies'));
  }, [endpoint]);
  useEffect(load, [load]);

  useEffect(() => {
    if (job.success) { setMessage('Policy indexed successfully.'); setJobId(null); load(); }
    if (job.error) { setError(job.error); setJobId(null); }
  }, [job.success, job.error, load]);

  const upload = async (event) => {
    event.preventDefault();
    setError(''); setMessage('');
    if (!file) { setError('Choose a .md, .txt or .pdf file first.'); return; }
    const body = new FormData();
    body.append('file', file);
    Object.entries(form).forEach(([key, value]) => { if (value) body.append(key, value); });
    try {
      const { data } = await api.post(`${endpoint}/`, body);
      setJobId(data.job_id);
      setMessage('Upload accepted. Indexing policy…');
      load();
    } catch (err) {
      setError(err?.response?.data?.error?.message || 'Could not upload policy');
    }
  };

  const update = async (id, patch) => {
    setError('');
    try {
      await api.patch(`${endpoint}/${id}/`, patch);
      load();
    } catch (err) {
      setError(err?.response?.data?.error?.message || 'Could not update policy');
    }
  };

  const remove = async (id) => {
    setError('');
    try {
      await api.delete(`${endpoint}/${id}/`);
      load();
    } catch (err) {
      setError(err?.response?.data?.error?.message || 'Could not delete policy');
    }
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-200 font-sans">
      <header className="border-b border-slate-800 bg-[#0b101d] px-6 py-3 flex items-center gap-3">
        <button onClick={() => navigate(home)}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-xs font-semibold text-slate-300 hover:bg-slate-700">
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </button>
        <span className="text-sm font-bold text-white flex items-center gap-2">
          <FileText className="w-4 h-4 text-[#26e6b6]" /> Policies
        </span>
        <div className="ml-auto"><NotificationBell /></div>
      </header>

      <main className="max-w-4xl mx-auto p-6 space-y-4">
        {(message || error || job.pending) && (
          <div className={`rounded-xl px-4 py-2.5 text-xs font-semibold border ${error
            ? 'bg-red-500/10 border-red-500/40 text-red-300'
            : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'}`}>
            {error || (job.pending ? `Indexing job ${job.jobId} is running…` : message)}
          </div>
        )}

        <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-slate-400 text-left">
              <tr><th className="py-2">Title</th><th>Scope</th><th>Audience</th><th>Status</th><th>Chunks</th><th /></tr>
            </thead>
            <tbody>
              {policies.map((policy) => (
                <tr key={policy.id} className="border-t border-slate-800">
                  <td className="py-2 font-semibold text-white">{policy.title}</td>
                  <td>{policy.bank || 'Platform-wide'}</td>
                  <td>{policy.audience}</td>
                  <td>{policy.status}</td>
                  <td>{policy.chunk_count}</td>
                  <td className="flex gap-2 py-2">
                    <button onClick={() => update(policy.id, { status: policy.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE' })}
                      className="px-2 py-1 rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-700">
                      {policy.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}
                    </button>
                    <button onClick={() => remove(policy.id)}
                      className="px-2 py-1 rounded-lg border border-red-500/40 text-red-300 hover:bg-red-500/10">
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
              {policies.length === 0 && <tr><td colSpan="6" className="py-4 text-slate-500">No policies uploaded yet.</td></tr>}
            </tbody>
          </table>
        </div>

        <form onSubmit={upload} className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-white">Upload policy (md, txt or pdf · 5 MB max)</h2>
          <div className="grid md:grid-cols-2 gap-3">
            <input type="file" accept=".md,.txt,.pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} className={inputClass} />
            <input placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputClass} />
            <select value={form.audience} onChange={(e) => setForm({ ...form, audience: e.target.value })} className={inputClass}>
              {['BOTH', 'UNDERWRITER', 'OWNER'].map((value) => <option key={value}>{value}</option>)}
            </select>
            <input placeholder="Version" value={form.version} onChange={(e) => setForm({ ...form, version: e.target.value })} className={inputClass} />
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className={inputClass}>
              {['ACTIVE', 'INACTIVE', 'DRAFT'].map((value) => <option key={value}>{value}</option>)}
            </select>
            <input type="date" value={form.effective_from} onChange={(e) => setForm({ ...form, effective_from: e.target.value })} className={inputClass} />
            <input type="date" value={form.effective_to} onChange={(e) => setForm({ ...form, effective_to: e.target.value })} className={inputClass} />
          </div>
          <button type="submit" className="px-4 py-2 rounded-lg bg-[#26e6b6] text-slate-950 text-xs font-bold hover:bg-[#1fc49a]">
            Upload &amp; index
          </button>
        </form>
      </main>
    </div>
  );
}
