"""S3-style planner/orchestrator for VyAgent.

CORE planner is rule-based for now. It can be replaced later with LLM planners
without changing the execution interface.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from src.agent.vy_agent import VyAgent


class S3Planner:
    """Simple plan -> execute orchestrator around VyAgent tools."""

    def __init__(self, vy_agent: VyAgent | None = None, logger: logging.Logger | None = None) -> None:
        self.vy_agent = vy_agent or VyAgent()
        self.logger = logger or logging.getLogger("s3_planner")
        self.logger.setLevel(logging.INFO)

    def plan(self, task: str) -> list[dict[str, Any]]:
        """Generate a simple rule-based plan from natural language."""
        normalized = task.strip()
        lowered = normalized.lower()
        steps: list[dict[str, Any]] = []

        # Example rule: open/navigate tasks
        url = self._extract_url(normalized)
        if "open" in lowered and ("chrome" in lowered or "browser" in lowered) and url:
            steps.append(
                {
                    "tool": "browser",
                    "action": "open_chrome_and_navigate",
                    "args": {"url": url},
                }
            )

        # Example rule: "update price ... to 12.99"
        if "update price" in lowered:
            steps.extend(self._price_update_steps(normalized))

        # Generic passthrough patterns to keep backward compatibility.
        if not steps and lowered.startswith("open url:"):
            steps.append(
                {
                    "tool": "browser",
                    "action": "open_chrome_and_navigate",
                    "args": {"url": normalized.split(":", 1)[1].strip()},
                }
            )
        elif not steps and lowered.startswith("type-and-click:"):
            payload = normalized.split(":", 1)[1].strip()
            steps.append(
                {
                    "tool": "browser",
                    "action": "type_and_click_from_json",
                    "args": {"payload": payload},
                }
            )
        elif not steps and lowered.startswith("type:"):
            text = normalized.split(":", 1)[1].strip()
            steps.append(
                {
                    "tool": "desktop",
                    "action": "type_text",
                    "args": {"text": text},
                }
            )
        elif not steps and lowered.startswith("mouse move:"):
            payload = normalized.split(":", 1)[1].strip()
            steps.append(
                {
                    "tool": "desktop",
                    "action": "move_mouse_from_csv",
                    "args": {"payload": payload},
                }
            )
        elif not steps and lowered.startswith("run code:"):
            code = normalized.split(":", 1)[1].strip()
            steps.append(
                {
                    "tool": "code",
                    "action": "run_code_safely",
                    "args": {"code": code},
                }
            )

        # Fallback: wrap into single VyAgent parser call.
        if not steps:
            steps.append(
                {
                    "tool": "agent",
                    "action": "run_task_parser",
                    "args": {"task": normalized},
                }
            )

        return steps

    def execute_plan(self, plan: list[dict[str, Any]], dry_run: bool = False) -> str:
        """Execute planned steps against VyAgent methods."""
        total = len(plan)
        success_count = 0

        for idx, step in enumerate(plan, start=1):
            tool = step.get("tool", "unknown")
            action = step.get("action", "unknown")
            args = step.get("args", {})
            self.logger.info("Executing step %s: %s / %s", idx, tool, action)
            try:
                result = self._dispatch_step(step=step, dry_run=dry_run)
                self.logger.info("Step %s success: %s", idx, result)
                success_count += 1
            except Exception as exc:  # pragma: no cover
                self.logger.exception("Step %s failed: %s", idx, exc)
                if not dry_run:
                    return f"Plan failed at step {idx}/{total}: {tool}/{action} ({exc})"

        return f"Plan completed: {success_count}/{total} steps succeeded (dry_run={dry_run})."

    def run_task(self, task: str, dry_run: bool = False) -> str:
        self.logger.info("Planning task: %s", task)
        plan = self.plan(task)
        self.logger.info("Generated plan with %s step(s): %s", len(plan), plan)
        return self.execute_plan(plan=plan, dry_run=dry_run)

    def _dispatch_step(self, step: dict[str, Any], dry_run: bool) -> str:
        action = step.get("action")
        args = step.get("args", {})

        if action == "open_chrome_and_navigate":
            return self.vy_agent.open_chrome_and_navigate(dry_run=dry_run, **args)
        if action == "type_and_click":
            return self.vy_agent.type_and_click(dry_run=dry_run, **args)
        if action == "type_and_click_from_json":
            return self.vy_agent._run_type_and_click_from_json(dry_run=dry_run, **args)
        if action == "type_text":
            return self.vy_agent.type_text(dry_run=dry_run, **args)
        if action == "move_mouse_from_csv":
            return self.vy_agent._run_mouse_move_from_csv(dry_run=dry_run, **args)
        if action == "run_code_safely":
            return self.vy_agent.run_code_safely(dry_run=dry_run, **args)
        if action == "run_task_parser":
            return self.vy_agent.run_task(dry_run=dry_run, **args)

        raise ValueError(f"Unsupported planner action: {action}")

    def _price_update_steps(self, task: str) -> list[dict[str, Any]]:
        sku_match = re.search(r"\b([A-Z]{2,}-\d+)\b", task)
        price_match = re.search(r"\bto\s+(\d+(?:\.\d{1,2})?)\b", task, flags=re.IGNORECASE)
        sku = sku_match.group(1) if sku_match else "UNKNOWN-SKU"
        price = price_match.group(1) if price_match else "0.00"

        return [
            {
                "tool": "browser",
                "action": "open_chrome_and_navigate",
                "args": {"url": "https://admin.shopify.com"},
            },
            {
                "tool": "browser",
                "action": "type_and_click",
                "args": {
                    "selector": "input[name='search']",
                    "text": sku,
                    "button_selector": "button[type='submit']",
                },
            },
            {
                "tool": "browser",
                "action": "type_and_click",
                "args": {
                    "selector": "#price-input",
                    "text": price,
                    "button_selector": "#save-btn",
                },
            },
        ]

    @staticmethod
    def _extract_url(text: str) -> str | None:
        match = re.search(r"https?://\S+", text)
        return match.group(0).rstrip(".,)") if match else None


# TODO(FUTURE): replace rule-based planner with LangChain/CrewAI/LlamaIndex planner.
# TODO(FUTURE): integrate UI-TARS-desktop as a vision planning/execution tool.
