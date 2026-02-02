import logging
from typing import Any, Dict, Optional

from agent.memory import MemoryStore


class Reporter:
    def __init__(self, memory: MemoryStore) -> None:
        self.memory = memory
        self.logger = logging.getLogger("vy_agent")

    def event(self, level: str, message: str, meta: Optional[Dict[str, Any]] = None) -> None:
        self.memory.log_event(level, message, meta)
        getattr(self.logger, level.lower(), self.logger.info)(message)

    def task_started(self, task_id: int, instruction: str) -> None:
        self.event("info", f"Task {task_id} started", {"instruction": instruction})

    def task_completed(self, task_id: int, status: str) -> None:
        self.event("info", f"Task {task_id} {status}", {"status": status})

    def action_logged(self, task_id: int, action_type: str, status: str) -> None:
        self.event("info", f"Action {action_type} ({status})", {"task_id": task_id})
