import React from 'react';
import type { CanvasNode } from '../types';

type LiveCanvasProps = {
  nodes: CanvasNode[];
};

const nodeColors: Record<CanvasNode['type'], string> = {
  process: 'bg-indigo-500/20 text-indigo-700 border-indigo-300',
  decision: 'bg-amber-500/20 text-amber-700 border-amber-300',
  input: 'bg-emerald-500/20 text-emerald-700 border-emerald-300',
  output: 'bg-rose-500/20 text-rose-700 border-rose-300',
};

export const LiveCanvas: React.FC<LiveCanvasProps> = ({ nodes }) => {
  return (
    <div className="relative h-full w-full bg-slate-100/50 rounded-3xl border border-slate-200 overflow-hidden">
      {nodes.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center text-xs text-slate-400">
          No live canvas nodes yet.
        </div>
      )}
      {nodes.map((node) => (
        <div
          key={node.id}
          className={`absolute px-3 py-2 rounded-xl border text-[10px] font-bold ${nodeColors[node.type]}`}
          style={{ left: `${node.x}%`, top: `${node.y}%` }}
        >
          {node.label}
        </div>
      ))}
    </div>
  );
};
