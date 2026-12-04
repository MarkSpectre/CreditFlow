import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, SlidersHorizontal } from 'lucide-react';
import api from '../lib/api';
import NotificationBell from '../components/NotificationBell';

const FIELDS = [
  { key: 'auto_approve_max', label: 'Auto-approve limit', type: 'number', step: '0.01',
    help: 'Applications at or below this amount can be approved automatically.' },
  { key: 'min_score_auto_approve', label: 'Minimum score (auto-approve)', type: 'number',
    help: 'Credit score needed for an instant approval.' },
  { key: 'min_dscr_auto_approve', label: 'Minimum DSCR (auto-approve)', type: 'number', step: '0.01',
    help: 'Debt service coverage ratio needed for an instant approval.' },
  { key: 'preapprove_min_score', label: 'Minimum score (pre-approve)', type: 'number',
    help: 'Credit score needed for a pre-approval with adjustments.' },
  { key: 'preapprove_min_dscr', label: 'Minimum DSCR (pre-approve)', type: 'number', step: '0.01',
    help: 'DSCR needed for a pre-approval with adjustments.' },
  { key: 'junior_approval_limit', label: 'Second-approval threshold', type: 'number', step: '0.01',
    help: 'Approvals above this amount require a second underwriter.' },
  { key: 'max_loan_amount', label: 'Maximum loan amount', type: 'number', step: '0.01',
    help: 'Largest loan this bank will accept.' },
  { key: 'min_tenure_months', label: 'Minimum tenure (months)', type: 'number',
    help: 'Shortest loan tenure allowed.' },
  { key: 'max_tenure_months', label: 'Maximum tenure (months)', type: 'number',
    help: 'Longest loan tenure allowed.' },
  { key: 'cooldown_days', label: 'Rejection cooldown (days)', type: 'number',
    help: 'Days a business must wait before reapplying after a rejection.' },
  { key: 'sla_hours', label: 'Underwriting SLA (hours)', type: 'number',
    help: 'Target time to complete underwriting.' },
];

const inputClass = 'w-full bg-[#182032] border border-slate-700 text-white px-3 py-2 rounded-lg text-sm focus:outline-none focus:border-[#26e6b6] transition';

function BankSettings() {
  const navigate = useNavigate();
  const [values, setValues] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get('/api/bank/settings/')
      .then(({ data }) => setValues(data))
      .catch((err) => setError(err?.response?.data?.error || 'Could not load settings'));
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    setError('');
    try {
      const { data } = await api.patch('/api/bank/settings/', values);
      setValues(data);
      setMessage('Underwriting settings saved');
    } catch (err) {
      setError(err?.response?.data?.error || 'Could not save settings');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-200 font-sans">
      <header className="border-b border-slate-800 bg-[#0b101d] px-6 py-3 flex items-center gap-3">
        <button onClick={() => navigate('/bank-admin')}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-xs font-semibold text-slate-300 hover:bg-slate-700">
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </button>
        <span className="text-sm font-bold text-white flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-[#26e6b6]" /> Underwriting settings
        </span>
        <div className="ml-auto"><NotificationBell /></div>
      </header>

      <main className="max-w-2xl mx-auto p-6 space-y-4">
        {(message || error) && (
          <div className={`rounded-xl px-4 py-2.5 text-xs font-semibold border ${error
            ? 'bg-red-500/10 border-red-500/40 text-red-300'
            : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'}`}>
            {error || message}
          </div>
        )}

        {values && (
          <form onSubmit={submit} className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-4">
            {FIELDS.map((field) => (
              <div key={field.key}>
                <label className="block text-xs font-semibold text-slate-300 mb-1">{field.label}</label>
                <input
                  className={inputClass}
                  type={field.type}
                  step={field.step}
                  value={values[field.key] ?? ''}
                  onChange={(e) => setValues({ ...values, [field.key]: e.target.value })}
                />
                <p className="text-[11px] text-slate-500 mt-1">{field.help}</p>
              </div>
            ))}
            <button type="submit" disabled={busy}
              className="px-4 py-2 rounded-lg bg-[#26e6b6] text-slate-950 text-xs font-bold hover:bg-[#1fc49a] disabled:opacity-60">
              Save settings
            </button>
          </form>
        )}
      </main>
    </div>
  );
}

export default BankSettings;
