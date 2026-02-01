import React from 'react';

const GUIDE_STEPS = [
  'Enter a task in the Command Gateway.',
  'Review the generated plan and authorize secure steps.',
  'Monitor the Vision feed and terminal logs.',
  'Switch tabs to inspect memory, canvas, or comms.',
];

export const GuideView: React.FC = () => {
  return (
    <div className="space-y-3">
      {GUIDE_STEPS.map((step, index) => (
        <div key={step} className="bg-white/80 border border-slate-200 rounded-2xl p-4">
          <div className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-2">
            Guide {index + 1}
          </div>
          <div className="text-[12px] font-semibold text-slate-700">{step}</div>
        </div>
      ))}
    </div>
  );
};
