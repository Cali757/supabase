import React from 'react';

const SKILLS = [
  { name: 'UI Automation', level: 'Expert' },
  { name: 'OS Scripting', level: 'Advanced' },
  { name: 'Vision Verification', level: 'Expert' },
  { name: 'Memory Retrieval', level: 'Advanced' },
  { name: 'Command Planning', level: 'Expert' },
];

export const SkillsView: React.FC = () => {
  return (
    <div className="space-y-3">
      {SKILLS.map((skill) => (
        <div key={skill.name} className="bg-white/80 border border-slate-200 rounded-2xl p-4">
          <div className="text-[12px] font-bold text-slate-700">{skill.name}</div>
          <div className="text-[10px] text-indigo-500 font-black uppercase tracking-widest mt-2">
            {skill.level}
          </div>
        </div>
      ))}
    </div>
  );
};
