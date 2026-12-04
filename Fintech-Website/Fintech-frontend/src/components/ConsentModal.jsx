import React, { useEffect, useState } from 'react';
import api from '../lib/api';
import { useAuth } from '../context/AuthContext';

const PURPOSE_TEXT = {
  VOICE_RECORDING: 'Allow your voice recordings to be transcribed by our AI providers.',
  DOCUMENT_AI: 'Allow AI processing of documents you upload for insights.',
};

export default function ConsentModal() {
  const { user } = useAuth();
  const [pending, setPending] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!user) return undefined;
    let active = true;
    api.get('/api/consent/').then(({ data }) => {
      if (active) {
        setPending((data.required || []).filter((item) => !item.granted).map((item) => item.purpose));
      }
    }).catch(() => {});
    return () => { active = false; };
  }, [user]);

  if (!user || pending.length === 0) return null;

  const grant = async () => {
    setBusy(true);
    setError('');
    try {
      for (const purpose of pending) await api.post('/api/consent/', { purpose });
      setPending([]);
    } catch {
      setError('Could not save your consent. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xl p-6 space-y-4">
        <h2 className="text-lg font-extrabold text-slate-900">Privacy consent</h2>
        <p className="text-xs text-slate-500">Please review and accept before using AI features.</p>
        <ul className="space-y-2">
          {pending.map((purpose) => (
            <li key={purpose} className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
              {PURPOSE_TEXT[purpose] || purpose}
            </li>
          ))}
        </ul>
        {error && <p className="text-xs font-bold text-red-600">{error}</p>}
        <button
          type="button"
          onClick={grant}
          disabled={busy}
          className="w-full px-5 py-2.5 rounded-xl bg-[#26e6b6] text-slate-950 text-xs font-extrabold hover:bg-[#1fc49a] transition disabled:opacity-60"
        >
          {busy ? 'Saving…' : 'I agree'}
        </button>
      </div>
    </div>
  );
}
