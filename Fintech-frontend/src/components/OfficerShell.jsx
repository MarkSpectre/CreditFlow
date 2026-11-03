import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  ClipboardList, LogOut, MessageSquare, ShieldCheck,
} from 'lucide-react';
import logo from '../assets/logo.png';

const items = [
  { label: 'Pipeline', path: '/loan-officer-dashboard', icon: ClipboardList },
  { label: 'Policy Assistant', path: '/loan-officer-dashboard/policy-assistant', icon: MessageSquare },
];

export default function OfficerShell({ children, onOpenAssistant }) {
  const navigate = useNavigate();
  const location = useLocation();
  const stored = localStorage.getItem('user_profile');
  const user = stored ? JSON.parse(stored) : {};

  const logout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user_profile');
    navigate('/', { replace: true });
  };

  return (
    <div className="min-h-screen bg-[var(--cf-page)] text-slate-800 font-sans flex">
      <aside className="hidden md:flex w-64 shrink-0 border-r border-slate-800 bg-[var(--cf-sidebar)] p-4 flex-col">
        <button onClick={() => navigate('/loan-officer-dashboard')} className="flex items-center gap-3 px-3 py-4 mb-6 text-left">
          <img src={logo} alt="CreditFlow" className="h-9 w-auto" />
          <span>
            <strong className="block text-white">CreditFlow</strong>
            <small className="text-[11px] text-slate-400">Officer Console</small>
          </span>
        </button>
        <nav className="space-y-1">
          {items.map(({ label, path, icon: Icon }) => {
            const active = location.pathname === path;
            return (
              <button key={path} onClick={() => navigate(path)}
                className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-semibold text-left ${
                  active ? 'bg-[#141d30] text-[#26e6b6] border border-[#26e6b6]/20' : 'text-slate-400 hover:bg-[#121828] hover:text-white'
                }`}>
                <Icon size={18} /> {label}
              </button>
            );
          })}
        </nav>
        <div className="mt-auto border-t border-slate-800 pt-4">
          <div className="px-3 mb-3">
            <p className="text-xs font-bold text-white">{user.first_name || 'Officer'}</p>
            <p className="text-[10px] text-[#26e6b6]">Loan Officer</p>
          </div>
          <button onClick={logout} className="w-full flex items-center justify-center gap-2 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-700 px-3 py-2 text-xs font-bold hover:bg-emerald-600 hover:text-white hover:border-emerald-600 transition">
            <LogOut size={15} /> Logout
          </button>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-[#0b101d] px-4 md:px-8 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2 md:hidden">
            <img src={logo} alt="CreditFlow" className="h-7 w-auto" />
            <span className="text-sm font-bold text-white">Officer Console</span>
          </div>
          <div className="hidden md:block text-xs text-slate-300">Loan officer workspace</div>
          <button onClick={onOpenAssistant} className="flex items-center gap-2 rounded-xl bg-[var(--cf-primary)] px-3 py-2 text-xs font-bold text-slate-950">
            <MessageSquare size={15} /> Policy assistant
          </button>
        </header>
        <nav className="md:hidden flex gap-1 overflow-x-auto border-b border-slate-800 bg-[#0a0f1d] p-2">
          {items.map(({ label, path, icon: Icon }) => (
            <button key={path} onClick={() => navigate(path)}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-[11px] font-bold ${location.pathname === path ? 'bg-[#26e6b6] text-slate-950' : 'text-slate-400'}`}>
              <Icon size={14} className="inline mr-1" />{label}
            </button>
          ))}
        </nav>
        {children}
      </div>
    </div>
  );
}
