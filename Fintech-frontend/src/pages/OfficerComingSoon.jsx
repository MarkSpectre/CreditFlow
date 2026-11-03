import React from 'react';
import OfficerShell from '../components/OfficerShell';
import { BookOpen, FileSearch } from 'lucide-react';

export default function OfficerComingSoon({ type = 'Policy Library' }) {
  const Icon = type === 'AI Audit Log' ? FileSearch : BookOpen;
  return (
    <OfficerShell>
      <main className="p-6 md:p-10 max-w-5xl mx-auto">
        <section className="rounded-3xl border border-slate-800 bg-[#111726] p-12 text-center shadow-xl">
          <Icon className="mx-auto text-[#26e6b6]" size={34} />
          <h1 className="mt-4 text-2xl font-bold text-white">{type}</h1>
          <p className="mt-2 text-sm text-slate-400">This officer workspace is coming soon.</p>
        </section>
      </main>
    </OfficerShell>
  );
}
