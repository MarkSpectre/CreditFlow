import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { BarChart3, Download, RefreshCw } from 'lucide-react';

const API = 'http://localhost:8000/api/analytics/reporting/';

function Analytics() {
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const headers = () => {
    const token = localStorage.getItem('token');
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await axios.get(API, { headers: headers(), params: { from: from || undefined, to: to || undefined } });
      setData(response.data);
    } catch (requestError) {
      setError(requestError.response?.data?.error?.message || 'Unable to load analytics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const exportCsv = async () => {
    const response = await axios.get(API, {
      headers: headers(), params: { from: from || undefined, to: to || undefined, export: 'csv' }, responseType: 'blob',
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'creditflow-analytics.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  const maxCount = Math.max(...(data?.funnel || []).map((item) => item.count), 1);
  return (
    <main className="min-h-screen bg-[#0b0f19] text-slate-100 p-6 md:p-10">
      <div className="max-w-7xl mx-auto space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <BarChart3 className="text-[#26e6b6]" />
            <div><h1 className="text-2xl font-bold text-white">Analytics</h1>
              <p className="text-xs text-slate-400">Power BI-ready underwriting and disbursement reporting.</p></div>
          </div>
          <div className="flex gap-2">
            <button onClick={exportCsv} className="px-4 py-2 bg-[#182032] border border-slate-700 rounded-xl text-xs font-bold">
              <Download className="w-4 h-4 inline mr-2 text-[#26e6b6]" />Export CSV
            </button>
            <button onClick={load} className="px-4 py-2 bg-[#182032] border border-slate-700 rounded-xl text-xs font-bold">
              <RefreshCw className="w-4 h-4 inline mr-2" />Refresh
            </button>
          </div>
        </header>
        <div className="flex flex-wrap items-end gap-3 bg-[#111726] border border-slate-800 rounded-2xl p-4">
          <label className="text-xs text-slate-400">From<input type="date" value={from} onChange={(event) => setFrom(event.target.value)}
            className="block mt-1 bg-[#182032] border border-slate-700 rounded-lg px-3 py-2 text-white" /></label>
          <label className="text-xs text-slate-400">To<input type="date" value={to} onChange={(event) => setTo(event.target.value)}
            className="block mt-1 bg-[#182032] border border-slate-700 rounded-lg px-3 py-2 text-white" /></label>
          <button onClick={load} className="px-4 py-2 bg-[#26e6b6] text-slate-950 rounded-lg text-xs font-bold">Apply dates</button>
        </div>
        {loading ? <div className="p-16 text-center text-slate-400"><RefreshCw className="animate-spin inline mr-2" />Loading analytics...</div>
          : error ? <div className="p-16 text-center text-rose-400">{error}</div>
            : data && <><div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                ['Applications', data.totals.applications],
                ['Approved', data.totals.approved],
                ['Disbursed', data.totals.disbursed],
                ['Approval rate', `${data.totals.applications ? Math.round(data.totals.approved / data.totals.applications * 100) : 0}%`],
              ].map(([label, value]) => <div key={label} className="bg-[#111726] border border-slate-800 rounded-2xl p-5">
                <p className="text-xs text-slate-400">{label}</p><p className="text-2xl font-bold text-white mt-2">{value}</p>
              </div>)}
            </div>
            <div className="grid lg:grid-cols-2 gap-6">
              <section className="bg-[#111726] border border-slate-800 rounded-2xl p-5">
                <h2 className="font-bold text-white mb-4">Application funnel</h2>
                <div className="space-y-3">{data.funnel.filter((item) => item.count > 0).map((item) => <div key={item.status}>
                  <div className="flex justify-between text-xs mb-1"><span>{item.status.replaceAll('_', ' ')}</span><span>{item.count}</span></div>
                  <div className="h-2 bg-[#182032] rounded-full"><div className="h-2 bg-[#26e6b6] rounded-full" style={{ width: `${item.count / maxCount * 100}%` }} /></div>
                </div>)}</div>
              </section>
              <section className="bg-[#111726] border border-slate-800 rounded-2xl p-5">
                <h2 className="font-bold text-white mb-4">Weekly approval and decision time</h2>
                <div className="overflow-auto"><table className="w-full text-xs"><thead className="text-slate-400"><tr><th className="text-left p-2">Week</th><th className="p-2">Approval rate</th><th className="p-2">Avg days</th></tr></thead>
                  <tbody>{data.weekly_decisions.map((row) => <tr key={row.week} className="border-t border-slate-800"><td className="p-2">{row.week}</td><td className="p-2 text-center">{row.approval_rate}%</td><td className="p-2 text-center">{row.avg_decision_days ?? '-'}</td></tr>)}</tbody>
                </table></div>
              </section>
            </div>
            <div className="grid lg:grid-cols-3 gap-6">
              {[
                ['Tier distribution', data.tier_distribution, 'tier', 'count'],
                ['Score histogram', data.score_histogram, 'bucket', 'count'],
                ['Approval by loan band', data.approval_by_loan_band, 'name', 'approval_rate'],
              ].map(([title, rows, labelKey, valueKey]) => <section key={title} className="bg-[#111726] border border-slate-800 rounded-2xl p-5">
                <h2 className="font-bold text-white mb-4">{title}</h2><div className="space-y-3">{rows.map((row) => <div key={row[labelKey]} className="flex justify-between text-xs">
                  <span>{row[labelKey]}</span><strong className="text-[#26e6b6]">{row[valueKey]}{valueKey === 'approval_rate' ? '%' : ''}</strong>
                </div>)}</div>
              </section>)}
            </div>
          </>}
      </div>
    </main>
  );
}

export default Analytics;
