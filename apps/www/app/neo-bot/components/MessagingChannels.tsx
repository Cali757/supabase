import React from 'react';

const CHANNELS = [
  { name: '#ops-alerts', status: 'Monitoring' },
  { name: '#dev', status: 'Synced' },
  { name: '#exec-brief', status: 'Pending' },
  { name: '#neo-bot', status: 'Connected' },
];

export const MessagingChannels: React.FC = () => {
  return (
    <div className="space-y-3">
      {CHANNELS.map((channel) => (
        <div
          key={channel.name}
          className="flex items-center justify-between bg-white/80 border border-slate-200 rounded-2xl px-4 py-3"
        >
          <div className="text-[12px] font-bold text-slate-700">{channel.name}</div>
          <div className="text-[9px] font-black uppercase tracking-widest text-slate-400">
            {channel.status}
          </div>
        </div>
      ))}
    </div>
  );
};
