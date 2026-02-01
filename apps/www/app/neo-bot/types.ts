export enum AgentStatus {
  IDLE = 'idle',
  PLANNING = 'planning',
  EXECUTING = 'executing',
  COMPLETED = 'completed',
  AWAITING_PERMISSION = 'awaiting_permission',
  ERROR = 'error',
  RECORDING = 'recording',
}

export type ActionLogType = 'info' | 'system' | 'warning' | 'action' | 'error' | 'proactive';

export type TaskStepStatus = 'pending' | 'running' | 'completed' | 'failed';

export interface ToolCall {
  tool: string;
  args?: Record<string, unknown>;
}

export interface TaskStep {
  id: string;
  description: string;
  action: string;
  toolCall: ToolCall;
  status: TaskStepStatus;
  requiresPermission?: boolean;
}

export interface AgentTask {
  id: string;
  objective: string;
  steps: TaskStep[];
  startTime: number;
  status: AgentStatus;
}

export interface ActionLog {
  id: string;
  timestamp: number;
  type: ActionLogType;
  message: string;
}

export interface SystemState {
  cpuUsage: number;
  memoryUsage: number;
  activeWindow: string;
  lastScreenshot: string;
  heartbeatActive: boolean;
  voiceActive: boolean;
}

export type MemoryCategory = 'fact' | 'preference' | 'note' | 'warning' | 'idea';

export interface MemoryEntry {
  id: string;
  category: MemoryCategory;
  content: string;
  timestamp: number;
}

export type CanvasNodeType = 'process' | 'decision' | 'input' | 'output';

export interface CanvasNode {
  id: string;
  type: CanvasNodeType;
  label: string;
  x: number;
  y: number;
}
