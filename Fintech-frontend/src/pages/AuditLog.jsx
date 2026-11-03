import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { Download, RefreshCw, ShieldCheck } from 'lucide-react';

function AuditLog() {
  const [logs, setLogs] = useState([]);
  const [action, setAction] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const headers = () => {
    const token = localStorage.getItem('token');
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  const loadLogs = async () => {
    setLoading(true);
    setError('');
    try {
      const params = action ? { action } : {};
      const response = await axios.get('http://localhost:8000/api/audit-logs/', { headers: headers(), params });
      setLogs(response.data.audit_logs || []);
    } catch (requestError) {
      setError(requestError.response?.data?.error?.message || 'Unable to load audit events.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadLogs(); }, [action]);

  const exportCsv = async () => {
    const response = await axios.get('http://localhost:8000/api/audit-logs/', {
      headers: headers(), params: { action, export: 'csv' }, responseType: 'blob',
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'creditflow-audit-log.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <main className="min-h-screen bg-[#0b0f19] text-slate-100 p-6 md:p-10">
      <div className="max-w-7xl mx-auto">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
          <div className="flex items-center gap-3">
            <ShieldCheck className="text-[#26e6b6]" />
            <div>
              <h1 className="text-2xl font-bold text-white">Audit log</h1>
              <p className="text-xs text-slate-400">Append-only underwriting and disbursement activity.</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={exportCsv} className="px-4 py-2 rounded-xl bg-[#182032] border border-slate-700 text-xs font-bold flex items-center gap-2">
              <Download className="w-4 h-4 text-[#26e6b6]" /> Export CSV
            </button>
            <button onClick={loadLogs} className="px-4 py-2 rounded-xl bg-[#182032] border border-slate-700 text-xs font-bold">
              <RefreshCw className="w-4 h-4 inline mr-2" />Refresh
            </button>
          </div>
        </div>
        <select value={action} onChange={(event) => setAction(event.target.value)}
          className="mb-4 bg-[#111726] border border-slate-700 rounded-xl px-3 py-2 text-xs">
          <option value="">All actions</option>
          <option value="DECISION_APPROVE">Decision approve</option>
          <option value="DECISION_REJECT">Decision reject</option>
          <option value="DISBURSEMENT_STARTED">Disbursement started</option>
        </select>
        <section className="bg-[#111726] border border-slate-800 rounded-2xl overflow-auto">
          {loading ? <div className="p-12 text-center text-slate-400"><RefreshCw className="animate-spin inline mr-2" />Loading audit events...</div>
            : error ? <div className="p-12 text-center text-rose-400">{error}</div>
              : logs.length === 0 ? <div className="p-12 text-center text-slate-400">No audit events match the selected filter.</div>
                : <table className="w-full text-left text-xs">
                  <thead className="bg-[#161f33] text-slate-400 uppercase"><tr>
                    <th className="p-4">Time</th><th className="p-4">Actor</th><th className="p-4">Action</th>
                    <th className="p-4">Entity</th><th className="p-4">Reason</th>
                  </tr></thead>
                  <tbody className="divide-y divide-slate-800">
                    {logs.map((log) => <tr key={log.id} className="hover:bg-[#182136]">
                      <td className="p-4 text-slate-400 whitespace-nowrap">{new Date(log.created_at).toLocaleString()}</td>
                      <td className="p-4">{log.actor}</td><td className="p-4 text-[#26e6b6] font-bold">{log.action}</td>
                      <td className="p-4">{log.entity} #{log.entity_id}</td><td className="p-4 text-slate-400">{log.reason || '-'}</td>
                    </tr>)}
                  </tbody>
                </table>}
        </section>
      </div>
    </main>
  );
}

export default AuditLog;
