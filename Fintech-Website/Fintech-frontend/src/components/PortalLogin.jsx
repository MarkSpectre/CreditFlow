import React, { useState } from 'react';
import { Lock, Mail, ArrowRight } from 'lucide-react';
import logo from '../assets/logo.png';

export default function PortalLogin({
  heading,
  subtitle,
  emailLabel = 'Email',
  emailPlaceholder = 'you@example.com',
  submitLabel = 'Sign in',
  onSubmit,
  footer,
  children,
}) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await onSubmit(email, password);
    } catch (err) {
      const detail = err?.response?.data?.error;
      setError(
        typeof detail === 'object' && detail?.message
          ? detail.message
          : typeof detail === 'string' && detail
            ? detail
            : 'Something went wrong. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-[#0b0f19] min-h-screen flex flex-col justify-center items-center relative overflow-hidden font-sans p-4">
      <div className="absolute top-12 left-1/4 w-72 h-72 rounded-full bg-gradient-to-br from-[#26e6b6]/20 via-cyan-500/20 to-blue-600/20 blur-3xl pointer-events-none"></div>
      <div className="absolute bottom-10 right-1/4 w-80 h-80 rounded-full bg-gradient-to-b from-blue-600/20 to-teal-400/20 blur-3xl pointer-events-none"></div>

      <div className="box-border bg-[#111726]/80 backdrop-blur-xl border border-slate-800 rounded-3xl w-full max-w-md flex flex-col items-center justify-center p-8 gap-y-6 shadow-2xl z-10">
        <div className="flex flex-col items-center gap-2">
          <img src={logo} alt="CreditFlow Logo" className="h-12 w-auto object-contain" />
          <h1 className="text-white text-2xl font-extrabold tracking-tight text-center">{heading}</h1>
          {subtitle && <p className="text-xs text-slate-400 text-center">{subtitle}</p>}
        </div>

        <form onSubmit={handleSubmit} className="w-full space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="email" className="block text-xs font-semibold text-slate-300">{emailLabel}</label>
            <div className="relative">
              <Mail className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={emailPlaceholder}
                required
                className="w-full bg-[#182032] border border-slate-700 text-white pl-10 pr-4 py-3 rounded-xl text-sm focus:outline-none focus:border-[#26e6b6] transition"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="password" className="block text-xs font-semibold text-slate-300">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                className="w-full bg-[#182032] border border-slate-700 text-white pl-10 pr-4 py-3 rounded-xl text-sm focus:outline-none focus:border-[#26e6b6] transition"
              />
            </div>
          </div>

          {error && <p className="text-xs text-red-400 text-center">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-[#26e6b6] text-slate-950 py-3.5 rounded-xl font-extrabold hover:bg-[#1fc49a] active:scale-[0.99] transition-all shadow-lg shadow-[#26e6b6]/20 text-sm flex items-center justify-center gap-2"
          >
            {loading ? 'Please wait...' : (<>{submitLabel}<ArrowRight className="w-4 h-4" /></>)}
          </button>
        </form>

        {children}

        {footer}
      </div>
    </div>
  );
}
