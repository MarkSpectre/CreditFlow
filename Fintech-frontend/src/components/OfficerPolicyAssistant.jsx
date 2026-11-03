import React, { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { Loader2, MessageSquare, Send, X } from 'lucide-react';

const API = 'http://localhost:8000/api/officer/policy-assistant';
const suggestions = [
  'Which policy applies to high credit utilization?',
  'When is manual review required?',
  'What documents are mandatory for loans above the escalation limit?',
  'What are the fraud flag rules?',
];

const authHeaders = () => {
  const token = localStorage.getItem('token');
  return token ? { Authorization: `Bearer ${token}` } : {};
};

function OfficerPolicyAssistant({ applicationId, applicationLabel, open = true, onClose, embedded = false }) {
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const lastRequest = useRef(null);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const send = async (value = question) => {
    const text = String(value || '').trim();
    if (!text || loading) return;
    setMessages((current) => [...current, { role: 'user', text }]);
    setQuestion('');
    setError(null);
    setLoading(true);
    lastRequest.current = text;
    try {
      const response = await axios.post(API, {
        question: text,
        ...(applicationId ? { application_id: applicationId } : {}),
      }, { headers: authHeaders() });
      setMessages((current) => [...current, { role: 'assistant', response: response.data, text: response.data.answer }]);
    } catch (requestError) {
      const data = requestError.response?.data || {};
      setError({
        reason: data.reason || data.error_code || 'llm_error',
        message: data.message || data.error || 'The policy assistant is unavailable. Please try again.',
      });
    } finally {
      setLoading(false);
    }
  };

  if (!open) return null;
  const content = (
    <section className={`flex h-full flex-col bg-[#111726] text-slate-100 ${embedded ? 'rounded-3xl border border-slate-800 shadow-xl' : ''}`}>
      <div className="flex items-start justify-between border-b border-slate-800 p-5">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquare className="text-[#26e6b6]" size={18} />
            <h2 className="font-bold text-white">Policy Assistant</h2>
          </div>
          <p className="mt-1 text-xs text-slate-400">Grounded officer guidance. It suggests; you decide.</p>
          {applicationId && (
            <button onClick={onClose} className="mt-3 rounded-full border border-[#26e6b6]/30 bg-[#26e6b6]/10 px-3 py-1 text-[11px] text-[#26e6b6]">
              Context: {applicationLabel || `Application #${applicationId}`} {onClose && <X size={12} className="ml-1 inline" />}
            </button>
          )}
        </div>
        {onClose && <button onClick={onClose} className="text-slate-400 hover:text-white" aria-label="Close policy assistant"><X size={18} /></button>}
      </div>
      <div className="flex flex-wrap gap-2 p-4">
        {suggestions.map((item) => (
          <button key={item} onClick={() => send(item)} disabled={loading}
            className="rounded-full border border-slate-700 bg-[#182032] px-3 py-1.5 text-left text-[11px] text-slate-300 hover:border-[#26e6b6]/50 disabled:opacity-50">
            {item}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 pb-4">
        {messages.length === 0 && <div className="rounded-2xl border border-dashed border-slate-700 p-6 text-center text-xs text-slate-500">Ask a policy question to begin.</div>}
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={message.role === 'user' ? 'text-right' : 'text-left'}>
            <div className={`inline-block max-w-[92%] rounded-2xl px-3 py-2 text-sm ${message.role === 'user' ? 'bg-[#26e6b6] text-slate-950' : 'bg-[#182032] text-slate-200'}`}>
              {message.text}
            </div>
            {message.response && (
              <div className="mt-2 space-y-2 text-left">
                <span className={`inline-block rounded-full px-2 py-1 text-[10px] font-bold ${
                  message.response.confidence === 'high' ? 'bg-emerald-500/15 text-emerald-300' : message.response.confidence === 'medium' ? 'bg-amber-500/15 text-amber-300' : 'bg-slate-700 text-slate-300'
                }`}>Confidence: {message.response.confidence || 'low'}</span>
                {(message.response.clauses || []).map((clause) => (
                  <details key={clause.clause_id} className="rounded-xl border border-slate-700 bg-[#182032] p-3 text-xs">
                    <summary className="cursor-pointer font-bold text-[#26e6b6]">
                      {clause.clause_id} · {clause.heading} <span className="ml-2 text-slate-500">Similarity {clause.similarity}</span>
                    </summary>
                    <p className="mt-2 leading-5 text-slate-300">{clause.text}</p>
                  </details>
                ))}
                {message.response.reason && message.response.reason !== 'ok' && (
                  <p className="text-xs text-amber-300">{message.response.message} <span className="text-slate-500">({message.response.reason})</span></p>
                )}
              </div>
            )}
          </div>
        ))}
        {loading && <div className="flex items-center gap-2 text-xs text-slate-400"><Loader2 size={14} className="animate-spin" /> Assistant is typing…</div>}
        <div ref={endRef} />
      </div>
      {error && <div className="mx-4 mb-3 flex items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
        <span>{error.message} <span className="text-rose-400/70">({error.reason})</span></span>
        <button onClick={() => send(lastRequest.current)} className="font-bold underline">Retry</button>
      </div>}
      <div className="border-t border-slate-800 p-4">
        <div className="flex items-end gap-2">
          <textarea value={question} onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send(); } }}
            placeholder="Ask an internal policy question…" rows={2}
            className="min-w-0 flex-1 resize-none rounded-xl border border-slate-700 bg-[#0b0f19] px-3 py-2 text-sm text-white outline-none focus:border-[#26e6b6]" />
          <button onClick={() => send()} disabled={!question.trim() || loading} className="rounded-xl bg-[#26e6b6] p-3 text-slate-950 disabled:opacity-50"><Send size={17} /></button>
        </div>
        <p className="mt-3 text-[11px] text-slate-500">AI-assisted. The decision is made by the officer and the scoring model.</p>
      </div>
    </section>
  );
  return onClose ? <div className="fixed inset-0 z-40 bg-slate-950/70 p-0 md:p-6"><div className="ml-auto h-full w-full max-w-xl">{content}</div></div> : content;
}

export default OfficerPolicyAssistant;
