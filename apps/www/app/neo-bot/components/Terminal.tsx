import React, { useEffect, useRef } from 'react';
import type { ActionLog } from '../types';

type TerminalProps = {
  logs: ActionLog[];
};

const typeStyles: Record<ActionLog['type'], string> = {
  info: 'text-slate-200',
  system: 'text-indigo-200',
  warning: 'text-amber-300',
  action: 'text-emerald-300',
  error: 'text-rose-300',
  proactive: 'text-cyan-300',
};

const formatTime = (timestamp: number) =>
  new Date(timestamp).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

export const Terminal: React.FC<TerminalProps> = ({ logs }) => {
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs.length]);

  return (
    <div className="h-full w-full bg-slate-950">
      <div className="h-full overflow-y-auto px-6 py-5 space-y-2 text-[11px] font-mono">
        {logs.length === 0 ? (
          <div className="text-slate-500">Awaiting mission logs...</div>
        ) : (
          logs.map((log) => (
            <div key={log.id} className="flex items-start space-x-3">
              <span className="text-slate-500">{formatTime(log.timestamp)}</span>
              <span className={typeStyles[log.type]}>{log.message}</span>
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>
    </div>
  );
};
