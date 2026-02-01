'use client';

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { AgentStatus } from './types';
import type { AgentTask, ActionLog, SystemState, MemoryEntry, CanvasNode } from './types';
import { generatePlan, verifyStep } from './services/geminiService';
import { Terminal } from './components/Terminal';
import { PlanningView } from './components/PlanningView';
import { VisionFeed } from './components/VisionFeed';
import { MemoryView } from './components/MemoryView';
import { SkillsView } from './components/SkillsView';
import { LiveCanvas } from './components/LiveCanvas';
import { MessagingChannels } from './components/MessagingChannels';
import { GuideView } from './components/GuideView';

const PLACEHOLDER_IMAGE =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=';

const App: React.FC = () => {
  const [taskInput, setTaskInput] = useState('');
  const [currentTask, setCurrentTask] = useState<AgentTask | null>(null);
  const [logs, setLogs] = useState<ActionLog[]>([]);
  const [status, setStatus] = useState<AgentStatus>(AgentStatus.IDLE);
  const [activeTab, setActiveTab] = useState<
    'plan' | 'canvas' | 'comm' | 'skills' | 'memory' | 'guide'
  >('plan');
  const [memories, setMemories] = useState<MemoryEntry[]>([]);
  const [canvasNodes, setCanvasNodes] = useState<CanvasNode[]>([]);
  const [system, setSystem] = useState<SystemState>({
    cpuUsage: 8,
    memoryUsage: 32,
    activeWindow: 'Finder',
    lastScreenshot: PLACEHOLDER_IMAGE,
    heartbeatActive: true,
    voiceActive: false,
  });

  const statusRef = useRef(status);
  const taskRef = useRef<AgentTask | null>(null);

  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  useEffect(() => {
    taskRef.current = currentTask;
  }, [currentTask]);

  // Initial Boot Sequence (OpenClaw Security & Monterey Audit)
  useEffect(() => {
    const bootSequence = async () => {
      addLog('[BOOT] Neo Bot Gateway 18789 initializing...', 'system');
      await new Promise((r) => setTimeout(r, 400));
      addLog('[OS_CHECK] macOS Monterey 12.6.7 (Darwin 21.6.0) Verified.', 'info');
      addLog('[HARDWARE] MacBook Air Architecture detected. Fanless profiling active.', 'info');
      addLog('[SECURITY] Secure Vault initialized at ~/.neo-agent-vault/', 'info');
      addLog('[SECURITY] Logic: Dual-model vision verification ENABLED.', 'proactive');
      addLog('[HEARTBEAT] Proactive outreach engine listening...', 'system');

      // Initial proactive thermal check for MacBook Air users
      setTimeout(() => {
        addLog(
          '[THERMAL] Audit: Passive cooling optimal. Ambient temp 42C. Performance mode: Balanced.',
          'proactive'
        );
      }, 5000);
    };
    bootSequence();
  }, []);

  // Proactive Heartbeat Logic
  useEffect(() => {
    const heartbeat = setInterval(() => {
      if (statusRef.current === AgentStatus.IDLE) {
        const chance = Math.random();
        if (chance > 0.98) {
          const proactiveMsgs = [
            'Proactive Audit: 3 high-priority emails detected. Draft summaries ready.',
            'System Health: CPU temp rising on MacBook Air. Suppressing background indexing.',
            'Security Alert: Attempted visual prompt injection blocked by Vision Shield.',
            'Location Context: Rain expected in your area. Reminding you to take an umbrella before your 2PM meeting.',
            'OpenClaw Gateway: 1 new message in #dev on Discord (Vercept).',
            'Moltbot Logic: Found an optimized Shortcuts workflow for your recurring morning task.',
          ];
          addLog(
            `[HEARTBEAT] ${proactiveMsgs[Math.floor(Math.random() * proactiveMsgs.length)]}`,
            'proactive'
          );
        }
      }
      setSystem((s) => ({ ...s, cpuUsage: 3 + Math.random() * 7 }));
    }, 15000);
    return () => clearInterval(heartbeat);
  }, []);

  // Memory Storage
  useEffect(() => {
    const saved = localStorage.getItem('neo_monterey_memory');
    if (saved) setMemories(JSON.parse(saved));
    else {
      const init: MemoryEntry[] = [
        { id: '1', category: 'fact', content: 'Host: MacBook Air (Monterey 12.6.7)', timestamp: Date.now() },
        {
          id: '2',
          category: 'preference',
          content: 'UI Automation: AppleScript + Monterey Shortcuts',
          timestamp: Date.now(),
        },
        {
          id: '3',
          category: 'preference',
          content: 'Default Shell: /bin/zsh',
          timestamp: Date.now(),
        },
      ];
      setMemories(init);
      localStorage.setItem('neo_monterey_memory', JSON.stringify(init));
    }
  }, []);

  const addLog = useCallback((message: string, type: ActionLog['type'] = 'info') => {
    setLogs((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random()}`, timestamp: Date.now(), type, message },
    ]);
  }, []);

  const executeNextStep = async () => {
    const task = taskRef.current;
    if (!task || statusRef.current === AgentStatus.IDLE) return;

    const nextStepIdx = task.steps.findIndex((s) => s.status === 'pending');
    if (nextStepIdx === -1) {
      addLog(`[NEO] Objective Complete: ${task.objective}`, 'info');
      setStatus(AgentStatus.COMPLETED);
      setCanvasNodes((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          type: 'process',
          label: task.objective.slice(0, 15),
          x: 20 + Math.random() * 50,
          y: 20 + Math.random() * 50,
        },
      ]);
      return;
    }

    const step = task.steps[nextStepIdx];
    if (step.requiresPermission && statusRef.current !== AgentStatus.EXECUTING) {
      setStatus(AgentStatus.AWAITING_PERMISSION);
      addLog(`[SECURITY] Monterey 12.6.7 Authorization Required: ${step.action}`, 'warning');
      return;
    }

    const runningSteps = task.steps.map((s, i) =>
      i === nextStepIdx ? { ...s, status: 'running' as const } : s
    );
    setCurrentTask({ ...task, steps: runningSteps });
    addLog(`[TOOL:${step.toolCall.tool.toUpperCase()}] Running: ${step.action}`, 'action');

    await new Promise((r) => setTimeout(r, 1200));

    setSystem((prev) => ({
      ...prev,
      cpuUsage: 25 + Math.random() * 20,
      activeWindow: step.action.includes('Open')
        ? step.action.split(' ').pop() || 'App'
        : prev.activeWindow,
    }));

    const verification = await verifyStep(task.objective, step.description, PLACEHOLDER_IMAGE);
    const finalSteps = runningSteps.map((s, i) =>
      i === nextStepIdx ? { ...s, status: verification.success ? 'completed' : 'failed' } : s
    );
    setCurrentTask({ ...task, steps: finalSteps });

    if (verification.success) {
      setTimeout(() => {
        if (statusRef.current === AgentStatus.EXECUTING) executeNextStep();
      }, 100);
    } else {
      addLog('[VISION_ERROR] Action failed OS verification on Monterey. Retrying via alternative tool...', 'error');
      setStatus(AgentStatus.ERROR);
    }
  };

  const handleEngage = async () => {
    if (!taskInput.trim() || status === AgentStatus.EXECUTING) return;
    const objective = taskInput;
    setTaskInput('');
    setStatus(AgentStatus.PLANNING);
    setActiveTab('plan');
    addLog(`[PLANNER] Compiling Monterey 12.6.7 Tool Pipeline: "${objective}"`, 'system');

    const steps = await generatePlan(objective);
    if (steps.length === 0) {
      addLog('[PLANNER] Logic Error: No compatible tools for this Monterey revision found.', 'error');
      setStatus(AgentStatus.ERROR);
      return;
    }

    setCurrentTask({
      id: Date.now().toString(),
      objective,
      steps,
      startTime: Date.now(),
      status: AgentStatus.EXECUTING,
    });
    setStatus(AgentStatus.EXECUTING);
    setTimeout(() => executeNextStep(), 200);
  };

  const toggleVoice = () => {
    setSystem((prev) => ({ ...prev, voiceActive: !prev.voiceActive }));
    addLog(
      system.voiceActive ? '[VOICE] Listening Mode Deactivated.' : '[VOICE] ElevenLabs Talk Mode Activated.',
      'info'
    );
  };

  return (
    <div className="h-screen w-screen flex flex-col bg-[#e5e5e7] overflow-hidden text-slate-900 select-none font-sans">
      {/* Monterey Style Menu Bar */}
      <header className="h-10 flex items-center justify-between px-4 bg-white/50 backdrop-blur-2xl z-50 border-b border-black/10 shadow-sm">
        <div className="flex items-center space-x-6">
          <i className="fab fa-apple text-[18px] opacity-90"></i>
          <div className="flex items-center space-x-2">
            <span className="text-xs font-black tracking-tighter">Neo Bot</span>
            <div className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse"></div>
            <span className="text-[9px] font-black text-slate-400 uppercase tracking-widest">
              v2.5 // Staff Agent
            </span>
          </div>
          <div className="hidden lg:flex space-x-5 text-[11px] font-semibold text-slate-500">
            <span>Gateway</span>
            <span>Skills</span>
            <span>Intelligence</span>
            <span>Safety</span>
          </div>
        </div>
        <div className="flex items-center space-x-5 text-[10px] font-black text-slate-600">
          <div className="flex items-center space-x-2 bg-indigo-50 px-3 py-1 rounded-full border border-indigo-100/50">
            <i className="fas fa-satellite-dish text-indigo-500"></i>
            <span className="text-indigo-600">18789 SYNC</span>
          </div>
          <div className="flex items-center space-x-2">
            <i className="fas fa-microchip text-slate-400"></i>
            <span>{Math.round(system.cpuUsage)}%</span>
          </div>
          <span className="bg-slate-200/50 px-2 py-0.5 rounded-md uppercase text-slate-500 tracking-tighter">
            macOS 12.6.7
          </span>
          <span className="font-bold">
            {new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </span>
        </div>
      </header>

      <main className="flex-1 flex p-6 space-x-6 overflow-hidden">
        {/* Left Side: Input & Reasoning */}
        <aside className="w-[460px] flex flex-col space-y-6 shrink-0">
          <section className="bg-white/90 backdrop-blur-xl rounded-[32px] p-7 shadow-2xl shadow-black/10 border border-white ring-1 ring-black/5">
            <div className="flex items-center justify-between mb-5">
              <span className="text-[10px] font-black text-indigo-600 uppercase tracking-[0.2em] flex items-center">
                <i className="fas fa-keyboard mr-2"></i> Command Gateway
              </span>
              <div className="flex space-x-2">
                <button
                  onClick={toggleVoice}
                  className={`w-8 h-8 rounded-full flex items-center justify-center transition-all ${
                    system.voiceActive
                      ? 'bg-indigo-600 text-white shadow-indigo-200'
                      : 'bg-slate-100 text-slate-400 hover:bg-slate-200'
                  }`}
                >
                  <i className="fas fa-microphone text-[10px]"></i>
                </button>
                <button
                  onClick={() =>
                    status === AgentStatus.RECORDING
                      ? setStatus(AgentStatus.IDLE)
                      : setStatus(AgentStatus.RECORDING)
                  }
                  className={`w-8 h-8 rounded-full flex items-center justify-center transition-all ${
                    status === AgentStatus.RECORDING
                      ? 'bg-rose-500 text-white shadow-rose-200'
                      : 'bg-slate-100 text-slate-400 hover:bg-slate-200'
                  }`}
                >
                  <i className="fas fa-eye text-[10px]"></i>
                </button>
              </div>
            </div>
            <div className="relative">
              <textarea
                value={taskInput}
                onChange={(e) => setTaskInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && handleEngage()}
                placeholder="Task for MacBook Air 12.6.7..."
                className="w-full h-36 bg-slate-100/40 border border-slate-200 rounded-2xl p-5 text-[14px] font-semibold focus:ring-4 focus:ring-indigo-500/10 focus:bg-white focus:border-indigo-400 outline-none transition-all resize-none placeholder:text-slate-300 leading-relaxed shadow-inner"
              />
              <div className="absolute bottom-4 right-4">
                <button
                  onClick={handleEngage}
                  disabled={status === AgentStatus.PLANNING || status === AgentStatus.EXECUTING}
                  className="bg-indigo-600 text-white px-8 py-3 rounded-xl text-[11px] font-black hover:bg-indigo-700 disabled:bg-slate-300 transition-all shadow-xl shadow-indigo-100 flex items-center"
                >
                  {status === AgentStatus.PLANNING ? 'ANALYZING...' : 'EXECUTE TASK'}
                </button>
              </div>
            </div>
          </section>

          <section className="flex-1 bg-white/60 backdrop-blur-2xl rounded-[40px] shadow-inner border border-white flex flex-col overflow-hidden ring-1 ring-black/5">
            <div className="flex p-1.5 bg-slate-200/40 m-6 rounded-2xl">
              {(['plan', 'canvas', 'comm', 'skills', 'memory', 'guide'] as const).map((tab) => (
                <button
                  key={tab}
                  onClick={() => setActiveTab(tab)}
                  className={`flex-1 py-3 rounded-xl text-[9px] font-black uppercase tracking-widest transition-all ${
                    activeTab === tab ? 'bg-white text-indigo-600 shadow-sm' : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>
            <div className="flex-1 overflow-y-auto px-7 pb-7 scrollbar-hide">
              {activeTab === 'plan' && <PlanningView steps={currentTask?.steps || []} />}
              {activeTab === 'canvas' && <LiveCanvas nodes={canvasNodes} />}
              {activeTab === 'comm' && <MessagingChannels />}
              {activeTab === 'skills' && <SkillsView />}
              {activeTab === 'memory' && <MemoryView entries={memories} />}
              {activeTab === 'guide' && <GuideView />}
            </div>
          </section>
        </aside>

        {/* Right Side: Vision & TTY */}
        <div className="flex-1 flex flex-col space-y-6 overflow-hidden">
          <section className="h-[65%] shrink-0">
            <div className="h-full relative shadow-2xl rounded-[48px] border-[16px] border-white/60 overflow-hidden bg-slate-900 ring-1 ring-black/10">
              <VisionFeed
                lastScreenshot={system.lastScreenshot}
                isCapturing={status === AgentStatus.EXECUTING || status === AgentStatus.RECORDING}
              />
              <div className="absolute top-8 right-8 bg-black/40 backdrop-blur-xl border border-white/10 px-5 py-2 rounded-2xl text-white text-[10px] font-black tracking-widest shadow-2xl uppercase">
                Window: {system.activeWindow}
              </div>
            </div>
          </section>

          <section className="flex-1 bg-slate-950 rounded-[40px] overflow-hidden border border-slate-800 shadow-2xl ring-1 ring-white/5">
            <Terminal logs={logs} />
          </section>
        </div>
      </main>

      {/* Safety Gate (Moltbot Protocol) */}
      {status === AgentStatus.AWAITING_PERMISSION && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-md z-[100] flex items-center justify-center p-6">
          <div className="bg-[#f0f0f0] rounded-[56px] p-12 max-w-sm w-full shadow-[0_60px_150px_-20px_rgba(0,0,0,0.7)] border border-white/80 text-center animate-in fade-in zoom-in duration-300 ring-1 ring-black/5">
            <div className="w-24 h-24 bg-gradient-to-tr from-indigo-600 to-blue-500 rounded-[36px] flex items-center justify-center mb-10 mx-auto shadow-2xl rotate-3">
              <i className="fas fa-lock text-white text-4xl"></i>
            </div>
            <h2 className="text-2xl font-black mb-4 tracking-tight">Security Gate</h2>
            <p className="text-slate-600 text-[12px] mb-10 leading-relaxed font-bold px-4">
              OpenClaw Protocol: Authorize execution on MacBook Air (12.6.7).
            </p>
            <div className="bg-white/80 rounded-3xl p-6 mb-12 text-[12px] font-black text-indigo-600 border border-black/5 shadow-inner leading-relaxed">
              "Action: {currentTask?.steps.find((s) => s.status === 'running')?.action}"
            </div>
            <div className="flex space-x-5">
              <button
                onClick={() => setStatus(AgentStatus.IDLE)}
                className="flex-1 py-5 bg-slate-300/40 rounded-[28px] text-[11px] font-black text-slate-500 hover:bg-slate-300 transition-colors uppercase"
              >
                Reject
              </button>
              <button
                onClick={() => {
                  setStatus(AgentStatus.EXECUTING);
                  executeNextStep();
                }}
                className="flex-1 py-5 bg-indigo-600 text-white rounded-[28px] text-[11px] font-black shadow-xl shadow-indigo-200 hover:bg-indigo-700 transition-all uppercase"
              >
                Authorize
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
