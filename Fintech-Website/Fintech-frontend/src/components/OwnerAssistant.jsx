import React, { useRef, useState } from 'react';
import api from '../lib/api';
import { Mic, Send, Square, Volume2 } from 'lucide-react';

const API = '/api/owner/assistant';
const suggestions = [
  'Why was my application rejected?',
  'What documents do I need?',
  'How does my credit score work?',
  'What determines my eligibility?',
];

function OwnerAssistant({ applicationId }) {
  const [question, setQuestion] = useState('');
  const [language, setLanguage] = useState('en-IN');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState(null);
  const recorder = useRef(null);
  const chunks = useRef([]);
  const lastRequest = useRef(null);
  const endRef = useRef(null);

  const send = async (value = question, audio = null) => {
    const text = String(value || '').trim();
    if ((!text && !audio) || loading) return;
    const userMessage = { role: 'user', text: text || 'Voice question', language };
    setMessages((current) => [...current, userMessage]);
    setQuestion('');
    setError(null);
    setLoading(true);
    lastRequest.current = { text, audio, language };
    try {
      const body = audio || {
        question: text,
        language,
        application_id: applicationId,
      };
      const response = await api.post(API, body);
      if (response.data.reason && response.data.reason !== 'ok') {
        setError({
          reason: response.data.reason,
          message: response.data.message || 'The assistant could not answer from the available guidance.',
        });
        return;
      }
      setMessages((current) => [...current, {
        role: 'assistant',
        text: response.data.answer,
        translated: response.data.translated_question,
        transcript: response.data.transcript,
        response: response.data,
      }]);
    } catch (requestError) {
      const data = requestError.response?.data || {};
      setError({
        reason: data.reason || data.error_code || 'llm_error',
        message: data.message || data.error || 'We could not answer that question.',
      });
    } finally {
      setLoading(false);
      setTimeout(() => endRef.current?.scrollIntoView({ behavior: 'smooth' }), 0);
    }
  };

  const retry = () => {
    const request = lastRequest.current;
    if (request) send(request.text, request.audio);
  };

  const toggleRecording = async () => {
    if (recording) {
      recorder.current?.stop();
      setRecording(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError({ reason: 'unsupported_browser', message: 'Voice questions are not supported in this browser.' });
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : 'audio/ogg';
      const next = new MediaRecorder(stream, { mimeType });
      chunks.current = [];
      next.ondataavailable = (event) => event.data.size && chunks.current.push(event.data);
      next.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const body = new FormData();
        body.append('audio', new Blob(chunks.current, { type: mimeType }), `assistant.${mimeType.includes('ogg') ? 'ogg' : 'webm'}`);
        try {
          setLoading(true);
          const transcriptResponse = await api.post('/api/owner/voice/transcribe', body);
          setLoading(false);
          send(transcriptResponse.data.transcript);
        } catch (requestError) {
          setLoading(false);
          const data = requestError.response?.data || {};
          setError({ reason: data.code || data.reason || 'transcribe_error',
            message: data.message || 'We could not transcribe that recording.' });
        }
      };
      recorder.current = next;
      next.start();
      setRecording(true);
    } catch {
      setError({ reason: 'permission_denied', message: 'Microphone access was denied. Allow microphone access and try again.' });
    }
  };

  const playAudio = (base64) => {
    if (!base64) return;
    const bytes = atob(base64);
    const buffer = Uint8Array.from(bytes, (char) => char.charCodeAt(0));
    new Audio(URL.createObjectURL(new Blob([buffer], { type: 'audio/wav' }))).play();
  };

  return (
    <section className="rounded-3xl border border-slate-200 bg-white/90 p-5 shadow-xl">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="font-bold text-slate-900">Ask about your loan</h2>
          <p className="text-xs text-slate-500">Plain-language answers from borrower guidance.</p>
        </div>
        <select value={language} onChange={(event) => setLanguage(event.target.value)}
          className="rounded-lg border border-slate-200 px-2 py-1 text-xs">
          <option value="en-IN">English</option>
          <option value="hi-IN">Hindi</option>
          <option value="mr-IN">Marathi</option>
        </select>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {suggestions.map((item) => (
          <button key={item} onClick={() => send(item)} disabled={loading}
            className="rounded-full bg-slate-100 px-3 py-1 text-[11px] text-slate-600 disabled:opacity-50">{item}</button>
        ))}
      </div>
      <div className="mt-4 max-h-80 space-y-3 overflow-y-auto pr-1">
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={message.role === 'user' ? 'text-right' : 'text-left'}>
            <div className={`inline-block max-w-[90%] rounded-2xl px-3 py-2 text-sm ${
              message.role === 'user' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700'
            }`}>{message.text}</div>
            {message.translated && <p className="mt-1 text-[10px] text-slate-400">Translated: {message.translated}</p>}
            {message.transcript && <p className="mt-1 text-[10px] text-slate-400">Transcript: {message.transcript}</p>}
            {message.response?.citations?.length > 0 && (
              <div className="mt-2">
                <p className="text-[10px] font-bold text-slate-500">Sources</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {message.response.citations.map((citation) => (
                    <details key={citation} className="rounded bg-slate-200 px-2 py-1 text-[10px] text-slate-600">
                      <summary className="cursor-pointer">{citation}</summary>
                      <p className="mt-1 max-w-xs">{message.response.clauses?.find((item) => item.clause_id === citation)?.text}</p>
                    </details>
                  ))}
                </div>
              </div>
            )}
            {message.response?.disclaimer && (
              <p className="mt-1 text-[10px] text-slate-400">{message.response.disclaimer}</p>
            )}
            {message.response?.audio_base64 && (
              <button onClick={() => playAudio(message.response.audio_base64)} className="mt-2 flex items-center gap-1 text-xs text-slate-500">
                <Volume2 size={14} /> Play audio
              </button>
            )}
          </div>
        ))}
        {loading && <div className="text-xs text-slate-400">Assistant is typing…</div>}
        <div ref={endRef} />
      </div>
      {error && <div className="mt-3 flex items-center justify-between rounded-lg bg-rose-50 p-2 text-xs text-rose-700">
        <span>{error.message} ({error.reason})</span><button onClick={retry} className="font-bold underline">Retry</button>
      </div>}
      <div className="mt-3 flex items-end gap-2">
        <textarea value={question} onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send(); } }}
          placeholder="Ask a question..." rows={1} className="min-w-0 flex-1 resize-none rounded-lg border border-slate-200 px-3 py-2 text-sm" />
        <button onClick={toggleRecording} disabled={loading} className="rounded-lg bg-slate-900 p-2 text-white" aria-label="Record question">
          {recording ? <Square size={16} /> : <Mic size={16} />}
        </button>
        <button onClick={() => send()} disabled={!question.trim() || loading}
          className="rounded-lg bg-[#26e6b6] p-2 text-slate-950 disabled:opacity-50" aria-label="Ask question">
          <Send size={16} />
        </button>
      </div>
      <p className="mt-3 text-[11px] text-slate-400">Guidance only — not a lending decision or an approval promise.</p>
    </section>
  );
}

export default OwnerAssistant;
