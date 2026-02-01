import type { TaskStep } from '../types';

const buildSteps = (objective: string): TaskStep[] => [
  {
    id: `${Date.now()}-analyze`,
    description: 'Interpret objective and scope',
    action: `Analyze request: ${objective}`,
    toolCall: { tool: 'planner' },
    status: 'pending',
  },
  {
    id: `${Date.now()}-prepare`,
    description: 'Prepare tools and context',
    action: 'Open required apps and gather context',
    toolCall: { tool: 'context' },
    status: 'pending',
    requiresPermission: true,
  },
  {
    id: `${Date.now()}-execute`,
    description: 'Execute the requested workflow',
    action: 'Run the Monterey task pipeline',
    toolCall: { tool: 'executor' },
    status: 'pending',
  },
];

export const generatePlan = async (objective: string): Promise<TaskStep[]> => {
  if (!objective.trim()) return [];
  return buildSteps(objective);
};

export const verifyStep = async (
  _objective: string,
  _description: string,
  _imageData: string
): Promise<{ success: boolean }> => {
  return { success: true };
};
