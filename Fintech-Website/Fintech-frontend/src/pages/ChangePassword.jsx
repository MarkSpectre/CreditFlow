import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, ArrowRight } from 'lucide-react';
import logo from '../assets/logo.png';
import { useAuth, homeForRole } from '../context/AuthContext';

function ChangePassword() {
  const { user, changePassword } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const forced = Boolean(user?.must_change_password);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (next !== confirm) {
      setError('Passwords do not match');
      return;
    }
    setLoading(true);
    try {
      const updated = await changePassword(current, next);
      navigate(homeForRole(updated.role), { replace: true });
    } catch (err) {
      // The backend sends validator messages as an array, some errors as a
      // {code, message} object, and others as a plain string — show all of them.
      const detail = err?.response?.data?.error;
      if (Array.isArray(detail) && detail.length) {
        setError(detail.join(' '));
      } else if (typeof detail === 'object' && detail?.message) {
        setError(detail.message);
      } else if (typeof detail === 'string' && detail) {
        setError(detail);
      } else {
        setError('Unable to change password');
      }
    } finally {
      setLoading(false);
    }
  };

  const inputClass = 'w-full bg-[#182032] border border-slate-700 text-white pl-10 pr-4 py-3 rounded-xl text-sm focus:outline-none focus:border-[#26e6b6] transition';

  return (
    <div className="bg-[#0b0f19] min-h-screen flex flex-col justify-center items-center relative overflow-hidden font-sans p-4">
      <div className="absolute top-12 left-1/4 w-72 h-72 rounded-full bg-gradient-to-br from-[#26e6b6]/20 via-cyan-500/20 to-blue-600/20 blur-3xl pointer-events-none"></div>
      <div className="absolute bottom-10 right-1/4 w-80 h-80 rounded-full bg-gradient-to-b from-blue-600/20 to-teal-400/20 blur-3xl pointer-events-none"></div>

      <div className="box-border bg-[#111726]/80 backdrop-blur-xl border border-slate-800 rounded-3xl w-full max-w-md flex flex-col items-center justify-center p-8 gap-y-6 shadow-2xl z-10">
        <div className="flex flex-col items-center gap-2">
          <img src={logo} alt="CreditFlow Logo" className="h-12 w-auto object-contain" />
          <h1 className="text-white text-2xl font-extrabold tracking-tight text-center">Change Password</h1>
          <p className="text-xs text-slate-400 text-center">
            {forced
              ? 'You must set a new password before continuing.'
              : 'Update your account password.'}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="w-full space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="current" className="block text-xs font-semibold text-slate-300">Current password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
              <input id="current" type="password" value={current} onChange={(e) => setCurrent(e.target.value)}
                placeholder="••••••••" required className={inputClass} />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="next" className="block text-xs font-semibold text-slate-300">New password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
              <input id="next" type="password" value={next} onChange={(e) => setNext(e.target.value)}
                placeholder="At least 10 characters" required className={inputClass} />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="confirm" className="block text-xs font-semibold text-slate-300">Confirm new password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
              <input id="confirm" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)}
                placeholder="Repeat new password" required className={inputClass} />
            </div>
          </div>

          {error && <p className="text-xs text-red-400 text-center">{error}</p>}

          <button type="submit" disabled={loading}
            className="w-full bg-[#26e6b6] text-slate-950 py-3.5 rounded-xl font-extrabold hover:bg-[#1fc49a] active:scale-[0.99] transition-all shadow-lg shadow-[#26e6b6]/20 text-sm flex items-center justify-center gap-2">
            {loading ? 'Updating...' : (<>Update password<ArrowRight className="w-4 h-4" /></>)}
          </button>
        </form>

        {!forced && (
          <button type="button" onClick={() => navigate(-1)}
            className="text-[11px] text-slate-500 hover:text-slate-300">
            Back
          </button>
        )}
      </div>
    </div>
  );
}

export default ChangePassword;
