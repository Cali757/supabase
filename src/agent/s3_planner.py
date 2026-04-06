"""S3-style planner/orchestrator for VyAgent.

CORE Vy-agent (chosen stack).
AGENT S3 extras (bBoN, memory, guardrails, code-agent).
EXTRA options (can be added later).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.agent.vy_agent import VyAgent


class S3Planner:
    """Plan -> score -> execute orchestrator around VyAgent tools."""

    def __init__(self, vy_agent: VyAgent | None = None, logger: logging.Logger | None = None) -> None:
        self.vy_agent = vy_agent or VyAgent()
        self.logger = logger or logging.getLogger("s3_planner")
        self.logger.setLevel(logging.INFO)

        self.base_dir = self.vy_agent.base_dir
        self.memory_path = self.base_dir / "logs" / "agent_memory.json"
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.memory_path.exists():
            self.memory_path.write_text("[]\n", encoding="utf-8")

        planner_cfg = self.vy_agent.config.get("agent", {}).get("s3_planner", {})
        self.default_num_candidates = int(planner_cfg.get("num_candidates", 3))
        self.memory_similarity_threshold = float(planner_cfg.get("memory_similarity_threshold", 0.6))
        guardrail_cfg = planner_cfg.get("guardrails", {})
        allowed_domains = guardrail_cfg.get("allowed_domains") or planner_cfg.get("url_allowlist", [])
        self.allowed_domains = {
            str(domain).strip().lower() for domain in allowed_domains if str(domain).strip()
        }
        self.block_http_external = bool(guardrail_cfg.get("block_http_external", True))
        self.block_unknown_domains = bool(guardrail_cfg.get("block_unknown_domains", True))
        self.high_risk_actions = {
            str(action).strip().lower()
            for action in guardrail_cfg.get(
                "high_risk_actions",
                ["run_code_snippet", "run_code_safely", "safe_write_text_file"],
            )
            if str(action).strip()
        }
        self.high_risk_keywords = tuple(
            str(keyword).strip().lower()
            for keyword in guardrail_cfg.get(
                "high_risk_keywords",
                ["delete", "drop", "remove", "shutdown", "format", "wipe"],
            )
            if str(keyword).strip()
        )

    def plan(self, task: str) -> list[dict[str, Any]]:
        """Generate a single plan from natural language, preferring memory reuse."""
        remembered = self.load_memory_for_task(task)
        if remembered:
            self.logger.info("Using memory-retrieved plan for task.")
            return remembered
        return self._rule_based_plan(task)

    def plan_many(self, task: str, num_candidates: int = 3) -> list[list[dict[str, Any]]]:
        """Generate multiple plan candidates (bBoN mode)."""
        max_candidates = max(1, int(num_candidates))
        normalized = task.strip()
        lowered = normalized.lower()

        candidates: list[list[dict[str, Any]]] = []
        seen: set[str] = set()

        remembered = self.load_memory_for_task(normalized)
        if remembered:
            self._add_unique_plan(candidates, seen, remembered)

        self._add_unique_plan(candidates, seen, self._rule_based_plan(normalized))

        if "update price" in lowered:
            self._add_unique_plan(
                candidates,
                seen,
                self._price_update_steps(normalized, include_products_navigation=True),
            )
            self._add_unique_plan(
                candidates,
                seen,
                self._price_update_steps(normalized, include_verify_step=True),
            )

        if "run code:" in lowered or "run snippet:" in lowered:
            code = normalized.split(":", 1)[1].strip() if ":" in normalized else normalized
            self._add_unique_plan(
                candidates,
                seen,
                [{"tool": "code", "action": "run_code_snippet", "args": {"code": code}}],
            )

        if not candidates:
            candidates.append(self._rule_based_plan(normalized))

        return candidates[:max_candidates]

    def select_best_plan(self, plans: list[list[dict[str, Any]]], task: str) -> list[dict[str, Any]]:
        """Selects best plan using simple safety-first heuristic."""
        if not plans:
            return self._rule_based_plan(task)

        best_plan = plans[0]
        best_score = self._score_plan(best_plan)
        for plan in plans[1:]:
            score = self._score_plan(plan)
            if score < best_score:
                best_plan = plan
                best_score = score
        self.logger.info("Selected best plan with score %.2f and %s step(s).", best_score, len(best_plan))
        return best_plan

    def preview_task_plan(
        self,
        task: str,
        use_bbon: bool = False,
        num_candidates: int | None = None,
        use_bbon_mode: bool | None = None,
    ) -> dict[str, Any]:
        """Builds a preview payload for UI rendering."""
        if use_bbon_mode is not None:
            use_bbon = use_bbon_mode
        if use_bbon:
            candidate_count = num_candidates if num_candidates is not None else self.default_num_candidates
            plans = self.plan_many(task, num_candidates=candidate_count)
            scored = [
                {
                    "index": idx + 1,
                    "score": self._score_plan(plan),
                    "steps": len(plan),
                    "plan": plan,
                }
                for idx, plan in enumerate(plans)
            ]
            selected = self.select_best_plan(plans, task)
            selected_key = json.dumps(selected, sort_keys=True)
            selected_index = 1
            for item in scored:
                if json.dumps(item["plan"], sort_keys=True) == selected_key:
                    selected_index = int(item["index"])
                    break

            return {
                "mode": "bbon",
                "candidate_count": len(plans),
                "selected_index": selected_index,
                "selected_plan": selected,
                "selected_plan_text": self.format_plan(selected),
                "candidate_summaries": [
                    {
                        "index": item["index"],
                        "score": item["score"],
                        "steps": item["steps"],
                    }
                    for item in scored
                ],
            }

        plan = self.plan(task)
        return {
            "mode": "single",
            "candidate_count": 1,
            "selected_index": 1,
            "selected_plan": plan,
            "selected_plan_text": self.format_plan(plan),
            "candidate_summaries": [{"index": 1, "score": self._score_plan(plan), "steps": len(plan)}],
        }

    def format_plan(self, plan: list[dict[str, Any]]) -> str:
        """Formats a plan into readable multi-line text."""
        lines: list[str] = []
        for idx, step in enumerate(plan, start=1):
            tool = str(step.get("tool", "unknown"))
            action = str(step.get("action", "unknown"))
            args = self._extract_step_args(step)
            risk, reason = self.assess_step_risk(step)
            args_text = json.dumps(args, ensure_ascii=True, sort_keys=True)
            lines.append(
                f"{idx}. [{tool}] {action} risk={risk} reason={reason} args={args_text}"
            )
        return "\n".join(lines) if lines else "(empty plan)"

    def execute_plan(
        self,
        plan: list[dict[str, Any]],
        dry_run: bool = False,
        require_dangerous_confirmation: bool = False,
        confirm_dangerous_actions: bool | None = None,
    ) -> str:
        """Executes planned steps with safety guardrails."""
        effective_confirm = (
            confirm_dangerous_actions
            if confirm_dangerous_actions is not None
            else require_dangerous_confirmation
        )
        stats = self._execute_plan_internal(
            plan=plan,
            dry_run=dry_run,
            require_dangerous_confirmation=effective_confirm,
        )
        return stats["summary"]

    def run_task(
        self,
        task: str,
        dry_run: bool = False,
        require_dangerous_confirmation: bool = False,
        confirm_dangerous_actions: bool | None = None,
    ) -> str:
        self.logger.info("Planning task: %s", task)
        plan = self.plan(task)
        self.logger.info("Generated plan with %s step(s): %s", len(plan), plan)
        effective_confirm = (
            confirm_dangerous_actions
            if confirm_dangerous_actions is not None
            else require_dangerous_confirmation
        )
        stats = self._execute_plan_internal(
            plan=plan,
            dry_run=dry_run,
            require_dangerous_confirmation=effective_confirm,
        )
        self.save_memory_entry(
            task_hash=self._task_hash(task),
            plan=plan,
            outcome=stats["summary"],
            success=bool(stats["failed"] == 0 and stats["blocked"] == 0),
            task=task,
        )
        return stats["summary"]

    def run_task_with_candidates(
        self,
        task: str,
        dry_run: bool = False,
        require_dangerous_confirmation: bool = False,
        confirm_dangerous_actions: bool | None = None,
        num_candidates: int | None = None,
    ) -> str:
        candidate_count = num_candidates if num_candidates is not None else self.default_num_candidates
        plans = self.plan_many(task, num_candidates=candidate_count)
        best_plan = self.select_best_plan(plans, task)
        self.logger.info(
            "bBoN mode selected plan (%s candidates considered).", len(plans)
        )
        effective_confirm = (
            confirm_dangerous_actions
            if confirm_dangerous_actions is not None
            else require_dangerous_confirmation
        )
        stats = self._execute_plan_internal(
            plan=best_plan,
            dry_run=dry_run,
            require_dangerous_confirmation=effective_confirm,
        )
        summary = f"bBoN selected 1/{len(plans)} candidate. {stats['summary']}"
        self.save_memory_entry(
            task_hash=self._task_hash(task),
            plan=best_plan,
            outcome=summary,
            success=bool(stats["failed"] == 0 and stats["blocked"] == 0),
            task=task,
        )
        return summary

    def save_memory_entry(
        self,
        task_hash: str,
        plan: list[dict[str, Any]],
        outcome: str,
        success: bool,
        task: str | None = None,
    ) -> None:
        entries = self._read_memory_entries()
        entries.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "task_hash": task_hash,
                "task_text": task or "",
                "plan": plan,
                "outcome": outcome,
                "success": success,
            }
        )
        entries = entries[-200:]
        self.memory_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    def load_memory_for_task(self, task: str) -> list[dict[str, Any]] | None:
        entries = self._read_memory_entries()
        if not entries:
            return None

        requested_hash = self._task_hash(task)
        successful_entries = [e for e in entries if e.get("success") and isinstance(e.get("plan"), list)]
        if not successful_entries:
            return None

        # Exact match first.
        exact = [e for e in successful_entries if e.get("task_hash") == requested_hash]
        if exact:
            return exact[-1]["plan"]

        # Fuzzy match by token overlap.
        task_tokens = self._task_tokens(task)
        best_entry: dict[str, Any] | None = None
        best_score = 0.0
        for entry in successful_entries:
            candidate_tokens = self._task_tokens(str(entry.get("task_text", "")))
            score = self._token_similarity(task_tokens, candidate_tokens)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_score >= self.memory_similarity_threshold:
            self.logger.info("Using similar-memory plan with score %.2f.", best_score)
            return best_entry["plan"]
        return None

    def is_safe_action(self, step: dict[str, Any]) -> bool:
        risk, _ = self.assess_step_risk(step)
        return risk == "low"

    def assess_step_risk(self, step: dict[str, Any]) -> tuple[str, str]:
        """Returns risk level and reason for a step."""
        action = str(step.get("action", "")).lower()
        args = self._extract_step_args(step)

        if any(keyword in action for keyword in self.high_risk_keywords):
            return ("high", "destructive keyword in action")

        if action in self.high_risk_actions:
            return ("high", "action marked high-risk")

        if action == "open_chrome_and_navigate":
            url = str(args.get("url", "")).strip()
            if not url:
                return ("high", "missing URL")

            parsed = urlparse(url)
            scheme = parsed.scheme.lower()
            host = (parsed.hostname or "").lower()
            if scheme not in {"http", "https"}:
                return ("high", f"unsupported URL scheme '{scheme or 'none'}'")

            if scheme == "http" and self.block_http_external and host not in {"localhost", "127.0.0.1"}:
                return ("high", "external plain HTTP blocked")

            if self.block_unknown_domains and self.allowed_domains and host:
                if not self._host_is_allowed(host):
                    return ("medium", f"host '{host}' not in allowlist")

            return ("low", "URL allowed by guardrails")

        return ("low", "action allowed")

    def _execute_plan_internal(
        self,
        plan: list[dict[str, Any]],
        dry_run: bool,
        require_dangerous_confirmation: bool,
    ) -> dict[str, Any]:
        total = len(plan)
        success_count = 0
        failed_count = 0
        blocked_count = 0

        for idx, step in enumerate(plan, start=1):
            tool = step.get("tool", "unknown")
            action = step.get("action", "unknown")
            self.logger.info("Executing step %s/%s: %s / %s", idx, total, tool, action)

            risk, reason = self.assess_step_risk(step)
            if risk != "low":
                if not require_dangerous_confirmation:
                    blocked_count += 1
                    self.logger.warning(
                        "Blocked unsafe step %s (%s/%s) risk=%s reason=%s. "
                        "Set require_dangerous_confirmation=True to allow.",
                        idx,
                        tool,
                        action,
                        risk,
                        reason,
                    )
                    continue
                self.logger.warning(
                    "Dangerous step %s explicitly confirmed by user flag (risk=%s reason=%s).",
                    idx,
                    risk,
                    reason,
                )

            try:
                result = self._dispatch_step(step=step, dry_run=dry_run)
                self.logger.info("Step %s success: %s", idx, result)
                success_count += 1
            except Exception as exc:  # pragma: no cover
                failed_count += 1
                self.logger.exception("Step %s failed: %s", idx, exc)
                if not dry_run:
                    break

        summary = (
            "Plan completed: "
            f"{success_count}/{total} succeeded, "
            f"{blocked_count} blocked, "
            f"{failed_count} failed "
            f"(dry_run={dry_run})."
        )
        return {
            "success": success_count,
            "blocked": blocked_count,
            "failed": failed_count,
            "total": total,
            "summary": summary,
        }

    def _dispatch_step(self, step: dict[str, Any], dry_run: bool) -> str:
        action = str(step.get("action", ""))
        args = self._extract_step_args(step)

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
        if action in {"run_code_safely", "run_code_snippet"}:
            return self.vy_agent.run_code_snippet(dry_run=dry_run, **args)
        if action == "safe_write_text_file":
            return self.vy_agent.safe_write_text_file(dry_run=dry_run, **args)
        if action == "run_task_parser":
            return self.vy_agent.run_task(dry_run=dry_run, **args)

        raise ValueError(f"Unsupported planner action: {action}")

    def _rule_based_plan(self, task: str) -> list[dict[str, Any]]:
        normalized = task.strip()
        lowered = normalized.lower()
        steps: list[dict[str, Any]] = []

        url = self._extract_url(normalized)
        if "open" in lowered and ("chrome" in lowered or "browser" in lowered) and url:
            steps.append(
                {
                    "tool": "browser",
                    "action": "open_chrome_and_navigate",
                    "args": {"url": url},
                }
            )

        if "update price" in lowered:
            steps.extend(self._price_update_steps(normalized))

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
        elif not steps and (lowered.startswith("run code:") or lowered.startswith("run snippet:")):
            code = normalized.split(":", 1)[1].strip()
            steps.append(
                {
                    "tool": "code",
                    "action": "run_code_snippet",
                    "args": {"code": code},
                }
            )

        if not steps:
            steps.append(
                {
                    "tool": "agent",
                    "action": "run_task_parser",
                    "args": {"task": normalized},
                }
            )
        return steps

    def _price_update_steps(
        self,
        task: str,
        include_products_navigation: bool = False,
        include_verify_step: bool = False,
    ) -> list[dict[str, Any]]:
        sku_match = re.search(r"\b([A-Z]{2,}-\d+)\b", task)
        price_match = re.search(r"\bto\s+(\d+(?:\.\d{1,2})?)\b", task, flags=re.IGNORECASE)
        sku = sku_match.group(1) if sku_match else "UNKNOWN-SKU"
        price = price_match.group(1) if price_match else "0.00"

        steps: list[dict[str, Any]] = [
            {
                "tool": "browser",
                "action": "open_chrome_and_navigate",
                "args": {"url": "https://admin.shopify.com"},
            }
        ]

        if include_products_navigation:
            steps.append(
                {
                    "tool": "browser",
                    "action": "open_chrome_and_navigate",
                    "args": {"url": "https://admin.shopify.com/store/products"},
                }
            )

        steps.extend(
            [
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
        )

        if include_verify_step:
            steps.append(
                {
                    "tool": "code",
                    "action": "run_code_snippet",
                    "args": {"code": "print('Verify: check save confirmation appears')"},
                }
            )

        return steps

    def _score_plan(self, plan: list[dict[str, Any]]) -> float:
        score = float(len(plan))
        for step in plan:
            risk, _ = self.assess_step_risk(step)
            if risk == "high":
                score += 10.0
            elif risk == "medium":
                score += 4.0
        return score

    def _add_unique_plan(
        self,
        plans: list[list[dict[str, Any]]],
        seen: set[str],
        candidate: list[dict[str, Any]],
    ) -> None:
        key = json.dumps(candidate, sort_keys=True)
        if key in seen:
            return
        seen.add(key)
        plans.append(candidate)

    def _read_memory_entries(self) -> list[dict[str, Any]]:
        try:
            raw = self.memory_path.read_text(encoding="utf-8").strip()
            parsed = json.loads(raw) if raw else []
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []

    def _task_hash(self, task: str) -> str:
        normalized = " ".join(task.lower().split())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def _task_tokens(self, task: str) -> set[str]:
        return set(re.findall(r"[a-z0-9]+", task.lower()))

    def _token_similarity(self, a: set[str], b: set[str]) -> float:
        if not a or not b:
            return 0.0
        overlap = a & b
        return len(overlap) / len(a | b)

    def _extract_step_args(self, step: dict[str, Any]) -> dict[str, Any]:
        args = step.get("args")
        if isinstance(args, dict):
            return args

        # Backward compatibility with step keys at top-level.
        extracted: dict[str, Any] = {}
        for key in ("url", "selector", "text", "button_selector", "payload", "task", "path", "content", "code"):
            if key in step:
                extracted[key] = step[key]
        return extracted

    @staticmethod
    def _extract_url(text: str) -> str | None:
        match = re.search(r"https?://\S+", text)
        return match.group(0).rstrip(".,)") if match else None

    def _host_is_allowed(self, host: str) -> bool:
        host = host.lower().strip()
        if not host:
            return False

        for allowed in self.allowed_domains:
            normalized = allowed.lower().strip()
            if not normalized:
                continue
            if normalized.startswith("*."):
                suffix = normalized[1:]  # keep leading dot for exact suffix match
                if host.endswith(suffix):
                    return True
                continue
            if normalized.startswith("."):
                if host.endswith(normalized):
                    return True
                continue
            if host == normalized:
                return True
        return False


# TODO(FUTURE): replace rule-based planner with LangChain/CrewAI/LlamaIndex planner.
# TODO(FUTURE): integrate UI-TARS-desktop as a vision planning/execution tool.
