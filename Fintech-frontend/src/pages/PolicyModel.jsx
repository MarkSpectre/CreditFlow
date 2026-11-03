import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { BrainCircuit, Save, ShieldCheck } from 'lucide-react';

const API = 'http://localhost:8000/api';

function PolicyModel() {
  const [policy, setPolicy] = useState(null);
  const [model, setModel] = useState(null);
  const [form, setForm] = useState({ version: '', min_score: 660, min_dscr: 1, max_amount: 1000000, sla_hours: 48, maker_checker_threshold: 100000 });
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const headers = () => {
    const token = localStorage.getItem('token');
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  const load = async () => {
    setLoading(true);
    try {
      const [policyResponse, modelResponse] = await Promise.all([
        axios.get(`${API}/policy/`, { headers: headers() }),
        axios.get(`${API}/model/info/`, { headers: headers() }),
      ]);
      setPolicy(policyResponse.data.active);
      setModel(modelResponse.data.model);
      if (policyResponse.data.active) setForm(policyResponse.data.active);
    } catch (requestError) {
      setError(requestError.response?.data?.error?.message || 'Unable to load policy and model information.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const publish = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    try {
      await axios.post(`${API}/policy/`, {
        ...form,
        tier_rules: policy?.tier_rules || {
          A: { min_score: 760, rate: '10.5', max_amount: '1000000' },
          B: { min_score: 680, rate: '12.5', max_amount: '750000' },
          C: { min_score: 620, rate: '14.5', max_amount: '500000' },
          D: { min_score: 300, rate: '17.5', max_amount: '250000' },
        },
        auto_decision_rules: policy?.auto_decision_rules || { enabled: false },
      }, { headers: headers() });
      setMessage('Policy version published and audit logged.');
      load();
    } catch (requestError) {
      setError(requestError.response?.data?.error?.message || 'Unable to publish policy.');
    }
  };

  const update = (key) => (event) => setForm((previous) => ({ ...previous, [key]: event.target.value }));
  return (
    <main className="min-h-screen bg-[#0b0f19] text-slate-100 p-6 md:p-10">
      <div className="max-w-7xl mx-auto space-y-6">
        <header className="flex items-center gap-3"><ShieldCheck className="text-[#26e6b6]" />
          <div><h1 className="text-2xl font-bold text-white">Policy & model administration</h1>
            <p className="text-xs text-slate-400">Versioned controls with audited publishing.</p></div>
        </header>
        {loading ? <p className="text-slate-400">Loading administration data...</p> : error ? <p className="text-rose-400">{error}</p> : <>
          <form onSubmit={publish} className="bg-[#111726] border border-slate-800 rounded-2xl p-6 grid grid-cols-2 md:grid-cols-3 gap-4">
            {[
              ['version', 'Version'], ['min_score', 'Minimum score'], ['min_dscr', 'Minimum DSCR'],
              ['max_amount', 'Maximum amount'], ['sla_hours', 'SLA hours'], ['maker_checker_threshold', 'Maker-checker threshold'],
            ].map(([key, label]) => <label key={key} className="text-xs text-slate-400">{label}
              <input required value={form[key] ?? ''} onChange={update(key)} className="mt-1 w-full bg-[#182032] border border-slate-700 rounded-lg px-3 py-2 text-white" />
            </label>)}
            <div className="col-span-full flex justify-end"><button className="px-4 py-2 bg-[#26e6b6] text-slate-950 rounded-xl text-xs font-bold">
              <Save className="w-4 h-4 inline mr-2" />Publish policy version
            </button></div>
          </form>
          {message && <p className="text-[#26e6b6] text-xs">{message}</p>}
          <section className="bg-[#111726] border border-slate-800 rounded-2xl p-6">
            <div className="flex items-center gap-2 mb-4"><BrainCircuit className="text-[#26e6b6]" /><h2 className="font-bold text-white">Active model</h2></div>
            {model ? <><div className="grid grid-cols-3 gap-4 text-xs"><div>Version<strong className="block text-white mt-1">{model.version}</strong></div>
              <div>AUC<strong className="block text-white mt-1">{model.auc}</strong></div><div>KS<strong className="block text-white mt-1">{model.ks}</strong></div></div>
              <h3 className="text-xs text-slate-400 mt-6 mb-2">Feature importances</h3>
              <div className="space-y-2">{model.feature_importances.map((item) => <div key={item.feature} className="flex justify-between text-xs"><span>{item.feature}</span><strong className="text-[#26e6b6]">{item.importance}</strong></div>)}</div>
              <h3 className="text-xs text-slate-400 mt-6 mb-2">Drift</h3>
              <div className="flex gap-3">{model.drift.map((item) => <span key={item.period} className="text-xs bg-[#182032] rounded-lg px-3 py-2">{item.period}: PSI {item.psi}</span>)}</div>
            </> : <p className="text-xs text-slate-400">No active model record.</p>}
          </section>
        </>}
      </div>
    </main>
  );
}

export default PolicyModel;
