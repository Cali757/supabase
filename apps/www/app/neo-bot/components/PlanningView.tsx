import React from 'react';
import type { TaskStep } from '../types';

type PlanningViewProps = {
  steps: TaskStep[];
};

const statusStyles: Record<TaskStep['status'], string> = {
  pending: 'bg-slate-200 text-slate-600',
  running: 'bg-indigo-600 text-white',
  completed: 'bg-emerald-500 text-white',
  failed: 'bg-rose-500 text-white',
};

export const PlanningView: React.FC<PlanningViewProps> = ({ steps }) => {
  if (steps.length === 0) {
    return <div className="text-xs text-slate-400">No active plan loaded.</div>;
  }

  return (
    <div className="space-y-4">
      {steps.map((step, index) => (
        <div
          key={step.id}
          className="rounded-2xl border border-slate-200 bg-white/80 p-4 shadow-sm"
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-[10px] font-black uppercase tracking-widest text-slate-500">
              Step {index + 1}
            </span>
            <span
              className={`px-2 py-1 rounded-full text-[9px] font-black uppercase ${statusStyles[step.status]}`}
            >
              {step.status}
            </span>
          </div>
          <div className="text-[13px] font-bold text-slate-900">{step.description}</div>
          <div className="text-[11px] text-slate-500 mt-1">{step.action}</div>
        </div>
      ))}
    </div>
  );
};
