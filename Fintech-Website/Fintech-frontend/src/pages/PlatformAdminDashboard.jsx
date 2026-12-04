import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, KeyRound, Building2, Plus, Users } from 'lucide-react';
import logo from '../assets/logo.png';
import api from '../lib/api';
import { useAuth } from '../context/AuthContext';
import NotificationBell from '../components/NotificationBell';

const MAX_ADMINS = 2;

const errMsg = (error, fallback) => {
  const detail = error?.response?.data?.error;
  if (typeof detail === 'object' && detail?.message) return detail.message;
  if (typeof detail === 'string') return detail;
  return fallback;
};

const inputClass = 'w-full bg-[#182032] border border-slate-700 text-white px-3 py-2 rounded-lg text-sm focus:outline-none focus:border-[#26e6b6] transition';

function PlatformAdminDashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [banks, setBanks] = useState([]);
  const [selectedBank, setSelectedBank] = useState(null);
  const [admins, setAdmins] = useState([]);
  const [bankForm, setBankForm] = useState({ name: '', code: '' });
  const [adminForm, setAdminForm] = useState({ name: '', email: '' });
  const [users, setUsers] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const notice = (ok, text) => {
    setMessage(ok ? text : '');
    setError(ok ? '' : text);
  };

  const loadBanks = useCallback(async () => {
    try {
      const { data } = await api.get('/api/platform/banks/');
      setBanks(data.banks || []);
    } catch {
      notice(false, 'Could not load banks');
    }
  }, []);

  const loadAdmins = useCallback(async (bankId) => {
    try {
      const { data } = await api.get(`/api/platform/banks/${bankId}/admins/`);
      setAdmins(data.admins || []);
    } catch {
      notice(false, 'Could not load bank admins');
    }
  }, []);

  const loadUsers = useCallback(async () => {
    try {
      const { data } = await api.get('/api/platform/users/');
      setUsers(data.users || []);
    } catch {
      notice(false, 'Could not load users');
    }
  }, []);

  useEffect(() => { loadBanks(); loadUsers(); }, [loadBanks, loadUsers]);

  const selectBank = (bank) => {
    setSelectedBank(bank);
    setAdminForm({ name: '', email: '' });
    notice(true, '');
    loadAdmins(bank.id);
  };

  const handleCreateBank = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post('/api/platform/banks/', bankForm);
      setBankForm({ name: '', code: '' });
      notice(true, 'Bank created');
      await loadBanks();
    } catch (err) {
      notice(false, errMsg(err, 'Could not create bank'));
    } finally {
      setBusy(false);
    }
  };

  const toggleBank = async (bank) => {
    try {
      await api.patch(`/api/platform/banks/${bank.id}/`, { is_active: !bank.is_active });
      notice(true, bank.is_active ? 'Bank deactivated' : 'Bank activated');
      await loadBanks();
      if (selectedBank?.id === bank.id) {
        setSelectedBank({ ...selectedBank, is_active: !bank.is_active });
      }
    } catch (err) {
      notice(false, errMsg(err, 'Could not update bank'));
    }
  };

  const handleCreateAdmin = async (e) => {
    e.preventDefault();
    if (!selectedBank) return;
    setBusy(true);
    try {
      await api.post(`/api/platform/banks/${selectedBank.id}/admins/`, adminForm);
      setAdminForm({ name: '', email: '' });
      notice(true, 'Bank admin created; credentials emailed');
      await loadAdmins(selectedBank.id);
      await loadBanks();
      await loadUsers();
    } catch (err) {
      notice(false, errMsg(err, 'Could not create bank admin'));
    } finally {
      setBusy(false);
    }
  };

  const toggleAdmin = async (admin) => {
    try {
      await api.patch(`/api/platform/admins/${admin.id}/`, { is_active: !admin.is_active });
      notice(true, admin.is_active ? 'Admin deactivated' : 'Admin reactivated');
      await loadAdmins(selectedBank.id);
      await loadBanks();
    } catch (err) {
      notice(false, errMsg(err, 'Could not update admin'));
    }
  };

  const resendAdmin = async (admin) => {
    try {
      await api.post(`/api/platform/admins/${admin.id}/resend-credentials/`);
      notice(true, 'Credentials emailed — older temporary passwords are now invalid');
    } catch (err) {
      notice(false, errMsg(err, 'Could not resend credentials'));
    }
  };

  const deleteAdmin = async (admin) => {
    if (!window.confirm(`Delete bank admin ${admin.email}? This cannot be undone.`)) return;
    try {
      await api.delete(`/api/platform/admins/${admin.id}/`);
      notice(true, 'Bank admin deleted');
      if (selectedBank?.id) await loadAdmins(selectedBank.id);
      await loadBanks();
      await loadUsers();
    } catch (err) {
      notice(false, errMsg(err, 'Could not delete bank admin'));
    }
  };

  const isStaffRole = (role) => ['BANK_ADMIN', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'].includes(role);

  const resendStaff = async (account) => {
    const url = account.role === 'BANK_ADMIN'
      ? `/api/platform/admins/${account.id}/resend-credentials/`
      : `/api/platform/staff/${account.id}/`;
    try {
      await api.post(url);
      notice(true, `Credentials emailed to ${account.email} — older temporary passwords are now invalid`);
    } catch (err) {
      notice(false, errMsg(err, 'Could not resend credentials'));
    }
  };

  const deleteStaff = async (account) => {
    if (!window.confirm(`Delete ${account.role.replace(/_/g, ' ').toLowerCase()} ${account.email}? This cannot be undone.`)) return;
    const url = account.role === 'BANK_ADMIN'
      ? `/api/platform/admins/${account.id}/`
      : `/api/platform/staff/${account.id}/`;
    try {
      await api.delete(url);
      notice(true, 'Account deleted');
      if (account.role === 'BANK_ADMIN' && selectedBank) await loadAdmins(selectedBank.id);
      await loadBanks();
      await loadUsers();
    } catch (err) {
      notice(false, errMsg(err, 'Could not delete account'));
    }
  };

  const activeCount = selectedBank ? admins.filter((a) => a.is_active).length : 0;
  const limitReached = activeCount >= MAX_ADMINS;

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-200 font-sans">
      <header className="border-b border-slate-800 bg-[#0b101d] px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <img src={logo} alt="CreditFlow" className="h-8 w-auto" />
          <span className="text-sm font-bold text-white">Platform Admin Console</span>
        </div>
        <div className="flex items-center gap-2">
          <NotificationBell />
          <span className="text-xs text-slate-400 hidden sm:inline">{user?.name}</span>
          <button onClick={() => navigate('/platform-admin/policies')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-xs font-semibold text-slate-300 hover:bg-slate-700">
            Policies
          </button>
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

      <main className="max-w-6xl mx-auto p-6 space-y-6">
        {(message || error) && (
          <div className={`rounded-xl px-4 py-2.5 text-xs font-semibold border ${error
            ? 'bg-red-500/10 border-red-500/40 text-red-300'
            : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'}`}>
            {error || message}
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          {/* Banks */}
          <section className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <Building2 className="w-4 h-4 text-[#26e6b6]" /> Banks
            </h2>

            <form onSubmit={handleCreateBank} className="flex flex-col sm:flex-row gap-2">
              <input className={inputClass} placeholder="Bank name" value={bankForm.name}
                onChange={(e) => setBankForm({ ...bankForm, name: e.target.value })} required />
              <input className={inputClass} placeholder="Code" value={bankForm.code}
                onChange={(e) => setBankForm({ ...bankForm, code: e.target.value })} required />
              <button type="submit" disabled={busy}
                className="shrink-0 flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-[#26e6b6] text-slate-950 text-xs font-bold hover:bg-[#1fc49a] disabled:opacity-60">
                <Plus className="w-3.5 h-3.5" /> Create
              </button>
            </form>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-500 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Code</th>
                    <th className="py-2 pr-3">Active admins</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {banks.map((bank) => (
                    <tr key={bank.id}
                      className={`border-b border-slate-800/60 cursor-pointer hover:bg-slate-800/40 ${selectedBank?.id === bank.id ? 'bg-slate-800/60' : ''}`}
                      onClick={() => selectBank(bank)}>
                      <td className="py-2 pr-3 font-semibold text-white">{bank.name}</td>
                      <td className="py-2 pr-3 text-slate-400">{bank.code}</td>
                      <td className="py-2 pr-3">{bank.active_admin_count}/{MAX_ADMINS}</td>
                      <td className="py-2 pr-3">
                        <span className={bank.is_active ? 'text-emerald-400' : 'text-slate-500'}>
                          {bank.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="py-2">
                        <button onClick={(e) => { e.stopPropagation(); toggleBank(bank); }}
                          className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                          {bank.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                  {banks.length === 0 && (
                    <tr><td colSpan={5} className="py-4 text-center text-slate-500">No banks yet</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Bank admins */}
          <section className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-white">
              Bank admins {selectedBank ? `— ${selectedBank.name}` : ''}
            </h2>

            {!selectedBank ? (
              <p className="text-xs text-slate-500">Select a bank to manage its admins.</p>
            ) : (
              <>
                <p className="text-[11px] text-slate-400">
                  Active admins: <span className="font-bold text-white">{activeCount}/{MAX_ADMINS}</span>
                </p>

                {limitReached && (
                  <p className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded-lg px-3 py-2">
                    Maximum of {MAX_ADMINS} active admins reached for this bank.
                  </p>
                )}

                <form onSubmit={handleCreateAdmin} className="flex flex-col sm:flex-row gap-2">
                  <input className={inputClass} placeholder="Full name" value={adminForm.name}
                    onChange={(e) => setAdminForm({ ...adminForm, name: e.target.value })} required />
                  <input className={inputClass} type="email" placeholder="Email" value={adminForm.email}
                    onChange={(e) => setAdminForm({ ...adminForm, email: e.target.value })} required />
                  <button type="submit" disabled={busy || limitReached}
                    className="shrink-0 flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-[#26e6b6] text-slate-950 text-xs font-bold hover:bg-[#1fc49a] disabled:opacity-40 disabled:cursor-not-allowed">
                    <Plus className="w-3.5 h-3.5" /> Add
                  </button>
                </form>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-500 border-b border-slate-800">
                      <tr>
                        <th className="py-2 pr-3">Name</th>
                        <th className="py-2 pr-3">Email</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {admins.map((admin) => (
                        <tr key={admin.id} className="border-b border-slate-800/60">
                          <td className="py-2 pr-3 font-semibold text-white">{admin.name || '—'}</td>
                          <td className="py-2 pr-3 text-slate-400">{admin.email}</td>
                          <td className="py-2 pr-3">
                            <span className={admin.is_active ? 'text-emerald-400' : 'text-slate-500'}>
                              {admin.is_active ? 'Active' : 'Inactive'}
                            </span>
                          </td>
                          <td className="py-2 flex gap-1.5">
                            <button onClick={() => toggleAdmin(admin)}
                              className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                              {admin.is_active ? 'Deactivate' : 'Reactivate'}
                            </button>
                            <button onClick={() => resendAdmin(admin)}
                              className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                              Resend
                            </button>
                            <button onClick={() => deleteAdmin(admin)}
                              className="px-2 py-1 rounded-md border border-red-800 bg-red-950/60 text-red-300 hover:bg-red-900/60 text-[11px] font-semibold">
                              Delete
                            </button>
                          </td>
                        </tr>
                      ))}
                      {admins.length === 0 && (
                        <tr><td colSpan={4} className="py-4 text-center text-slate-500">No admins yet</td></tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>
        </div>

        {/* All platform accounts (no financial data) */}
        <section className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-[#26e6b6]" /> All accounts ({users.length})
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-500 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Bank</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Joined</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-b border-slate-800/60">
                    <td className="py-2 pr-3 font-semibold text-white">{u.email || '—'}</td>
                    <td className="py-2 pr-3 text-slate-400">{u.role.replace(/_/g, ' ')}</td>
                    <td className="py-2 pr-3 text-slate-400">{u.bank || '—'}</td>
                    <td className="py-2 pr-3">
                      <span className={u.is_active ? 'text-emerald-400' : 'text-slate-500'}>
                        {u.is_active ? 'Active' : 'Inactive'}
                      </span>
                      {u.must_change_password && (
                        <span className="ml-2 text-[10px] text-amber-300">temp password</span>
                      )}
                    </td>
                    <td className="py-2 text-slate-500">
                      {new Date(u.date_joined).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}
                    </td>
                    <td className="py-2">
                      {isStaffRole(u.role) && (
                        <div className="flex gap-1.5">
                          <button onClick={() => resendStaff(u)}
                            className="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold">
                            Resend
                          </button>
                          <button onClick={() => deleteStaff(u)}
                            className="px-2 py-1 rounded-md border border-red-800 bg-red-950/60 text-red-300 hover:bg-red-900/60 text-[11px] font-semibold">
                            Delete
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {users.length === 0 && (
                  <tr><td colSpan={6} className="py-4 text-center text-slate-500">No accounts yet</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}

export default PlatformAdminDashboard;
