import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, KeyRound, Users, Plus, FileText } from 'lucide-react';
import logo from '../assets/logo.png';
import api from '../lib/api';
import { useAuth } from '../context/AuthContext';
import NotificationBell from '../components/NotificationBell';

const STAFF_ROLES = [
  { value: 'JUNIOR_UNDERWRITER', label: 'Junior Underwriter' },
  { value: 'SENIOR_UNDERWRITER', label: 'Senior Underwriter' },
];

const errMsg = (error, fallback) => error?.response?.data?.error || fallback;

const inputClass = 'w-full bg-[#182032] border border-slate-700 text-white px-3 py-2 rounded-lg text-sm focus:outline-none focus:border-[#26e6b6] transition';

function BankAdminDashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [staff, setStaff] = useState([]);
  const [form, setForm] = useState({ name: '', email: '', role: 'JUNIOR_UNDERWRITER' });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const notice = (ok, text) => {
    setMessage(ok ? text : '');
    setError(ok ? '' : text);
  };

  const loadStaff = useCallback(async () => {
    try {
      const { data } = await api.get('/api/bank/staff/');
      setStaff(data.staff || []);
    } catch {
      notice(false, 'Could not load underwriters');
    }
  }, []);

  useEffect(() => { loadStaff(); }, [loadStaff]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post('/api/bank/staff/', form);
      setForm({ name: '', email: '', role: 'JUNIOR_UNDERWRITER' });
      notice(true, 'Underwriter created; credentials emailed');
      await loadStaff();
    } catch (err) {
      notice(false, errMsg(err, 'Could not create underwriter'));
    } finally {
      setBusy(false);
    }
  };

  const toggleStaff = async (member) => {
    try {
      await api.patch(`/api/bank/staff/${member.id}/`, { is_active: !member.is_active });
      notice(true, member.is_active ? 'Underwriter deactivated' : 'Underwriter reactivated');
      await loadStaff();
    } catch (err) {
      notice(false, errMsg(err, 'Could not update underwriter'));
    }
  };

  const resend = async (member) => {
    try {
      await api.post(`/api/bank/staff/${member.id}/resend-credentials/`);
      notice(true, 'Credentials resent');
    } catch (err) {
      notice(false, errMsg(err, 'Could not resend credentials'));
    }
  };

  const roleLabel = (role) => STAFF_ROLES.find((r) => r.value === role)?.label || role;

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-200 font-sans">
      <header className="border-b border-slate-800 bg-[#0b101d] px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <img src={logo} alt="CreditFlow" className="h-8 w-auto" />
          <span className="text-sm font-bold text-white">Bank Admin Console</span>
        </div>
        <div className="flex items-center gap-2">
          <NotificationBell />
          <span className="text-xs text-slate-400 hidden sm:inline">
            {user?.bank?.name || user?.name}
          </span>
          <button onClick={() => navigate('/change-password')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-xs font-semibold text-slate-300 hover:bg-slate-700">
            <KeyRound className="w-3.5 h-3.5" /> Password
          </button>
          <button onClick={logout}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50 text-xs font-semibold text-indigo-700 hover:bg-emerald-600 hover:text-white">
            <LogOut className="w-3.5 h-3.5" /> Logout
          </button>
        </div>
      </header>

      <main className="max-w-4xl mx-auto p-6 space-y-6">
        {(message || error) && (
          <div className={`rounded-xl px-4 py-2.5 text-xs font-semibold border ${error
            ? 'bg-red-500/10 border-red-500/40 text-red-300'
            : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'}`}>
            {error || message}
          </div>
        )}

        <section className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <FileText className="w-4 h-4 text-[#26e6b6]" /> Oversight
          </h2>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => navigate('/loan-officer-dashboard')}
              className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200">
              Applications (read-only)
            </button>
            <button onClick={() => navigate('/audit-log')}
              className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200">
              Audit log (read-only)
            </button>
            <button onClick={() => navigate('/bank-admin/settings')}
              className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200">
              Underwriting settings
            </button>
            <button onClick={() => navigate('/bank-admin/policies')}
              className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200">
              Policies
            </button>
          </div>
        </section>

        <section className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-[#26e6b6]" /> Underwriters
          </h2>

          <form onSubmit={handleCreate} className="grid gap-2 sm:grid-cols-4">
            <input className={inputClass} placeholder="Full name" value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            <input className={inputClass} type="email" placeholder="Email" value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            <select className={inputClass} value={form.role}
              onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {STAFF_ROLES.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
            <button type="submit" disabled={busy}
              className="flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-[#26e6b6] text-slate-950 text-xs font-bold hover:bg-[#1fc49a] disabled:opacity-60">
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-500 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {staff.map((member) => (
                  <tr key={member.id} className="border-b border-slate-800/60">
                    <td className="py-2 pr-3 font-semibold text-white">{member.name || '—'}</td>
                    <td className="py-2 pr-3 text-slate-400">{member.email}</td>
                    <td className="py-2 pr-3 text-slate-300">{roleLabel(member.role)}</td>
                    <td className="py-2 pr-3">
                      <span className={member.is_active ? 'text-emerald-400' : 'text-slate-500'}>
                        {member.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-2 flex gap-1.5">
                      <button onClick={() => toggleStaff(member)}
                        className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                        {member.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                      <button onClick={() => resend(member)}
                        className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                        Resend
                      </button>
                    </td>
                  </tr>
                ))}
                {staff.length === 0 && (
                  <tr><td colSpan={5} className="py-4 text-center text-slate-500">No underwriters yet</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}

export default BankAdminDashboard;
