import os
import threading
import traceback
from typing import Any, Dict, Optional, Tuple

from agent.controller import Controller
from agent.memory import MemoryStore
from agent.planner import Planner
from agent.reporter import Reporter
from agent.utils import ensure_dirs, load_config, now_iso, resolve_path, setup_logging
from agent.vision import Vision
from ui.dashboard import create_app


class AgentCore:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        agent_cfg = config.get("agent", {})

        data_dir = resolve_path(agent_cfg.get("data_dir", "data"))
        screenshot_dir = resolve_path(agent_cfg.get("screenshot_dir", "data/screenshots"))
        db_path = resolve_path(agent_cfg.get("db_path", "data/agent.db"))

        ensure_dirs(data_dir, screenshot_dir)
        setup_logging(os.path.join(data_dir, "agent.log"))

        self.memory = MemoryStore(db_path)
        self.vision = Vision(screenshot_dir)

        anthropic_cfg = config.get("anthropic", {})
        api_key = anthropic_cfg.get("api_key", "") or ""
        self.planner = Planner(
            api_key=api_key,
            model=anthropic_cfg.get("model", "claude-3-5-sonnet-latest"),
            max_tokens=int(anthropic_cfg.get("max_tokens", 1200)),
            temperature=float(anthropic_cfg.get("temperature", 0.2)),
        )

        self.controller = Controller(action_delay=float(agent_cfg.get("action_delay_sec", 0.4)))
        self.reporter = Reporter(self.memory)

        self.auto_execute_default = bool(agent_cfg.get("auto_execute", False))
        self.max_actions = int(agent_cfg.get("max_actions_per_run", 12))

        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._state: Dict[str, Any] = {
            "running": False,
            "last_instruction": "",
            "last_summary": "",
            "last_plan": [],
            "last_actions": [],
            "last_error": "",
            "last_screenshot": "",
            "last_task_id": None,
            "last_updated": now_iso(),
        }

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def start_task(self, instruction: str, auto_execute: Optional[bool] = None) -> Tuple[bool, str]:
        if not instruction.strip():
            return False, "Instruction cannot be empty."

        with self._lock:
            if self._state["running"]:
                return False, "Agent is already running a task."
            self._state.update(
                {
                    "running": True,
                    "last_instruction": instruction,
                    "last_error": "",
                    "last_updated": now_iso(),
                }
            )

        thread = threading.Thread(
            target=self._run_task,
            args=(instruction, auto_execute),
            daemon=True,
        )
        self._thread = thread
        thread.start()
        return True, "Task started."

    def _run_task(self, instruction: str, auto_execute: Optional[bool]) -> None:
        task_id = self.memory.create_task(instruction)
        self.reporter.task_started(task_id, instruction)

        effective_auto_execute = self.auto_execute_default if auto_execute is None else bool(auto_execute)

        try:
            if not self.config.get("anthropic", {}).get("api_key") and not os.getenv("ANTHROPIC_API_KEY"):
                raise RuntimeError("Missing Anthropic API key. Set it in config.yaml or ANTHROPIC_API_KEY.")

            capture = self.vision.capture()
            plan = self.planner.plan(instruction, capture["base64"])

            summary = plan.get("summary", "")
            actions = plan.get("actions", [])
            plan_steps = plan.get("plan", [])

            self.memory.update_task(task_id, status="planned", plan=plan, summary=summary)

            with self._lock:
                self._state.update(
                    {
                        "last_summary": summary,
                        "last_plan": plan_steps,
                        "last_actions": actions,
                        "last_screenshot": capture["path"],
                        "last_task_id": task_id,
                        "last_updated": now_iso(),
                    }
                )

            if effective_auto_execute and actions:
                for action in actions[: self.max_actions]:
                    success, error = self.controller.execute_action(action)
                    status = "completed" if success else "failed"
                    self.memory.log_action(task_id, action.get("type", "unknown"), action, status=status, error=error)
                    self.reporter.action_logged(task_id, action.get("type", "unknown"), status)
                self.memory.update_task(task_id, status="completed")
                self.reporter.task_completed(task_id, "completed")
            else:
                for action in actions[: self.max_actions]:
                    self.memory.log_action(task_id, action.get("type", "unknown"), action, status="planned")
                self.memory.update_task(task_id, status="planned")
                self.reporter.task_completed(task_id, "planned")

        except Exception as exc:
            error_message = str(exc)
            self.memory.update_task(task_id, status="error", error=error_message)
            self.reporter.event("error", f"Task {task_id} failed: {error_message}")
            with self._lock:
                self._state["last_error"] = error_message
        finally:
            with self._lock:
                self._state["running"] = False
                self._state["last_updated"] = now_iso()


def main() -> None:
    config = load_config()
    app_cfg = config.get("app", {})

    agent = AgentCore(config)
    app = create_app(agent, config)

    app.run(
        host=app_cfg.get("host", "127.0.0.1"),
        port=int(app_cfg.get("port", 5000)),
        debug=bool(app_cfg.get("debug", False)),
        use_reloader=False,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
