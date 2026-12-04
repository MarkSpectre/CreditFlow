import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import api from '../lib/api';

function NotificationBell() {
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);

  const load = async () => {
    try {
      const [count, feed] = await Promise.all([
        api.get('/api/notifications/unread-count/'),
        api.get('/api/notifications/?page_size=8'),
      ]);
      setUnread(count.data.unread_count || 0);
      setItems(feed.data.notifications || []);
    } catch { /* notifications are optional */ }
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 60000);
    return () => window.clearInterval(timer);
  }, []);

  const markRead = async (item) => {
    if (item.read) return;
    try {
      await api.post(`/api/notifications/${item.id}/read/`, {});
      setUnread((value) => Math.max(0, value - 1));
      setItems((list) => list.map((row) => row.id === item.id ? { ...row, read: true } : row));
    } catch { /* keep the bell usable if marking fails */ }
  };

  const markAll = async () => {
    try {
      await api.post('/api/notifications/read-all/', {});
      setUnread(0);
      setItems((list) => list.map((row) => ({ ...row, read: true })));
    } catch { /* keep the bell usable if marking fails */ }
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="relative p-2 rounded-xl border border-slate-700 bg-slate-800 text-slate-300 hover:text-white transition"
        title="Notifications"
      >
        <Bell className="w-4 h-4" />
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-[#26e6b6] text-slate-950 text-[10px] font-extrabold flex items-center justify-center">
            {unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-80 max-h-96 overflow-y-auto rounded-2xl border border-slate-700 bg-[#111726] shadow-2xl z-50">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
            <p className="text-xs font-bold text-white">Notifications</p>
            <button
              type="button"
              onClick={markAll}
              className="flex items-center gap-1 text-[11px] font-bold text-[#26e6b6] hover:underline"
            >
              <CheckCheck className="w-3 h-3" /> Mark all read
            </button>
          </div>
          {items.length === 0 ? (
            <p className="px-4 py-6 text-center text-xs text-slate-500">No notifications yet.</p>
          ) : items.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                markRead(item);
                setOpen(false);
                if (item.link) navigate(item.link);
              }}
              className={`block w-full text-left px-4 py-3 border-b border-slate-800/70 hover:bg-slate-800/60 ${
                item.read ? '' : 'bg-slate-800/40'
              }`}
            >
              <span className="block text-xs font-bold text-white">{item.title}</span>
              <span className="block text-[11px] text-slate-400 mt-1">{item.message}</span>
              <span className="block text-[10px] text-slate-500 mt-1">
                {new Date(item.created_at).toLocaleString('en-IN')}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default NotificationBell;
