import React from 'react';
import type { MemoryEntry } from '../types';

type MemoryViewProps = {
  entries: MemoryEntry[];
};

const categoryStyles: Record<MemoryEntry['category'], string> = {
  fact: 'bg-slate-100 text-slate-600',
  preference: 'bg-indigo-50 text-indigo-600',
  note: 'bg-amber-50 text-amber-600',
  warning: 'bg-rose-50 text-rose-600',
  idea: 'bg-emerald-50 text-emerald-600',
};

export const MemoryView: React.FC<MemoryViewProps> = ({ entries }) => {
  if (entries.length === 0) {
    return <div className="text-xs text-slate-400">No memory entries stored.</div>;
  }

  return (
    <div className="space-y-3">
      {entries.map((entry) => (
        <div key={entry.id} className="bg-white/80 border border-slate-200 rounded-2xl p-4">
          <div className="flex items-center justify-between mb-2">
            <span
              className={`px-2 py-1 rounded-full text-[9px] font-black uppercase ${categoryStyles[entry.category]}`}
            >
              {entry.category}
            </span>
            <span className="text-[9px] text-slate-400 font-semibold">
              {new Date(entry.timestamp).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </span>
          </div>
          <div className="text-[12px] font-semibold text-slate-700">{entry.content}</div>
        </div>
      ))}
    </div>
  );
};
