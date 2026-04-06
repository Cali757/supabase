"""Tiny Tkinter panel for the CORE Vy-agent stack."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
except ModuleNotFoundError as tk_import_error:  # pragma: no cover
    tk = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    ScrolledText = None  # type: ignore[assignment]
    _TK_IMPORT_ERROR = tk_import_error
else:
    _TK_IMPORT_ERROR = None

from src.agent.s3_planner import S3Planner


class VyAgentApp:
    """Minimal Tkinter shell for running natural-language tasks."""

    def __init__(self, root: tk.Tk, planner: S3Planner) -> None:
        self.root = root
        self.root.title("VyAgent")
        self.root.geometry("760x560")
        self.base_dir = Path(__file__).resolve().parents[2]

        self.planner = planner
        self.result_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.poll_interval_ms = int(
            self.planner.vy_agent.config.get("ui", {}).get("poll_interval_ms", 200)
        )

        self.status_var = tk.StringVar(value="Idle")
        self.dry_run_var = tk.BooleanVar(value=False)
        ui_cfg = self.planner.vy_agent.config.get("ui", {})
        self.bbon_mode_var = tk.BooleanVar(value=bool(ui_cfg.get("bbon_default", False)))
        self.confirm_dangerous_var = tk.BooleanVar(
            value=bool(ui_cfg.get("confirm_dangerous_default", True))
        )
        self._build_ui()
        self._poll_result_queue()

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=12)
        container.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(container, text="Vy-style Agent (CORE stack)", font=("Segoe UI", 12, "bold"))
        title.pack(anchor="w")

        info = ttk.Label(
            container,
            text="Enter a natural-language task and click Run this task.",
        )
        info.pack(anchor="w", pady=(0, 8))

        input_label = ttk.Label(container, text="Task input")
        input_label.pack(anchor="w")

        self.task_input = ScrolledText(container, height=5, wrap=tk.WORD)
        self.task_input.pack(fill=tk.X, pady=(4, 8))
        self.task_input.insert("1.0", "open url: https://example.com")

        controls = ttk.Frame(container)
        controls.pack(fill=tk.X, pady=(0, 8))

        self.run_button = ttk.Button(controls, text="Run this task", command=self._on_run_click)
        self.run_button.pack(side=tk.LEFT)
        self.preview_button = ttk.Button(
            controls, text="Preview plan", command=self._on_preview_click
        )
        self.preview_button.pack(side=tk.LEFT, padx=(8, 0))

        dry_run_checkbox = ttk.Checkbutton(controls, text="Dry Run", variable=self.dry_run_var)
        dry_run_checkbox.pack(side=tk.LEFT, padx=(12, 0))
        bbon_checkbox = ttk.Checkbutton(
            controls,
            text="Use bBoN-mode (try multiple plans)",
            variable=self.bbon_mode_var,
        )
        bbon_checkbox.pack(side=tk.LEFT, padx=(12, 0))
        confirm_checkbox = ttk.Checkbutton(
            controls,
            text="Confirm dangerous actions",
            variable=self.confirm_dangerous_var,
        )
        confirm_checkbox.pack(side=tk.LEFT, padx=(12, 0))

        status_label = ttk.Label(controls, textvariable=self.status_var)
        status_label.pack(side=tk.RIGHT)

        output_label = ttk.Label(container, text="Run log")
        output_label.pack(anchor="w")

        self.log_output = ScrolledText(container, height=18, wrap=tk.WORD, state=tk.DISABLED)
        self.log_output.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

        preview_label = ttk.Label(container, text="Plan preview")
        preview_label.pack(anchor="w", pady=(8, 0))
        self.plan_preview = ScrolledText(container, height=10, wrap=tk.WORD, state=tk.DISABLED)
        self.plan_preview.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

        preview_controls = ttk.Frame(container)
        preview_controls.pack(fill=tk.X, pady=(8, 4))
        preview_button = ttk.Button(
            preview_controls, text="Preview selected plan", command=self._on_preview_plan
        )
        preview_button.pack(side=tk.LEFT)

        preview_label = ttk.Label(container, text="Plan preview")
        preview_label.pack(anchor="w")

        self.plan_preview = ScrolledText(container, height=8, wrap=tk.WORD, state=tk.DISABLED)
        self.plan_preview.pack(fill=tk.BOTH, expand=False, pady=(4, 0))

    def _on_run_click(self) -> None:
        task = self.task_input.get("1.0", tk.END).strip()
        if not task:
            messagebox.showwarning("VyAgent", "Please enter a task first.")
            return

        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("VyAgent", "A task is already running.")
            return

        self.status_var.set("Running...")
        self.run_button.state(["disabled"])
        dry_run = self.dry_run_var.get()
        use_bbon = self.bbon_mode_var.get()
        require_confirm = self.confirm_dangerous_var.get()
        self._append_log(f"Running task: {task}")
        self._append_log(
            "Planning: task received "
            f"(dry_run={dry_run}, bbon_mode={use_bbon}, confirm_dangerous={require_confirm})"
        )

        self.worker_thread = threading.Thread(
            target=self._run_task_in_background,
            args=(task, dry_run, use_bbon, require_confirm),
            daemon=True,
        )
        self.worker_thread.start()

    def _on_preview_click(self) -> None:
        task = self.task_input.get("1.0", tk.END).strip()
        if not task:
            messagebox.showwarning("VyAgent", "Please enter a task first.")
            return

        use_bbon = self.bbon_mode_var.get()
        preview = self.planner.preview_task_plan(task, use_bbon=use_bbon)
        mode = str(preview.get("mode", "single"))
        selected_index = preview.get("selected_index", 1)
        candidate_count = preview.get("candidate_count", 1)
        summaries = preview.get("candidate_summaries", [])
        selected_plan_text = str(preview.get("selected_plan_text", ""))

        lines = [
            f"Mode: {mode}",
            f"Candidates: {candidate_count}",
            f"Selected candidate: {selected_index}",
            "Candidate summaries:",
        ]
        for item in summaries:
            lines.append(
                f"- #{item.get('index')} | score={item.get('score')} | "
                f"steps={item.get('steps')} | high={item.get('high_risk_steps')} "
                f"medium={item.get('medium_risk_steps')}"
            )
        lines.append("")
        lines.append("Selected plan:")
        lines.append(selected_plan_text)
        self._set_plan_preview("\n".join(lines))
        self._append_log("Plan preview generated.")

    def _on_preview_plan(self) -> None:
        task = self.task_input.get("1.0", tk.END).strip()
        if not task:
            messagebox.showwarning("VyAgent", "Please enter a task first.")
            return

        use_bbon = self.bbon_mode_var.get()
        if use_bbon:
            plans = self.planner.plan_many(task, num_candidates=self.planner.default_num_candidates)
            selected = self.planner.select_best_plan(plans, task)
            lines = [f"bBoN candidates: {len(plans)}", "Selected plan:"]
            lines.extend(self._format_plan(selected))
        else:
            plan = self.planner.plan(task)
            lines = ["Single-plan mode:", *self._format_plan(plan)]
        self._set_plan_preview("\n".join(lines))
        self._append_log("Planning preview generated.")

    def _run_task_in_background(
        self, task: str, dry_run: bool, use_bbon: bool, require_confirm: bool
    ) -> None:
        try:
            if use_bbon:
                result = self.planner.run_task_with_candidates(
                    task,
                    dry_run=dry_run,
                    require_dangerous_confirmation=require_confirm,
                )
            else:
                result = self.planner.run_task(
                    task,
                    dry_run=dry_run,
                    require_dangerous_confirmation=require_confirm,
                )
            self.result_queue.put(("success", result))
        except Exception as exc:  # pylint: disable=broad-except
            self.result_queue.put(("error", f"Task failed with exception: {exc}"))

    def _poll_result_queue(self) -> None:
        try:
            while True:
                status, message = self.result_queue.get_nowait()
                self._append_log(message)
                self._append_recent_file_logs()
                self.status_var.set("Idle")
                self.run_button.state(["!disabled"])
                if status == "error":
                    messagebox.showerror("VyAgent", message)
        except queue.Empty:
            pass
        finally:
            self.root.after(self.poll_interval_ms, self._poll_result_queue)

    def _append_recent_file_logs(self) -> None:
        log_path = self.base_dir / "logs" / "task_log.log"
        if not log_path.exists():
            return
        try:
            lines = log_path.read_text(encoding="utf-8").splitlines()
            recent_lines = lines[-20:] if len(lines) > 20 else lines
            self._append_log("---- Recent file logs ----")
            for line in recent_lines:
                self._append_log(line)
            self._append_log("---- End file logs ----")
        except Exception as exc:  # pylint: disable=broad-except
            self._append_log(f"Could not read task_log.log: {exc}")

    def _append_log(self, message: str) -> None:
        self.log_output.configure(state=tk.NORMAL)
        self.log_output.insert(tk.END, f"{message}\n")
        self.log_output.see(tk.END)
        self.log_output.configure(state=tk.DISABLED)

    def _set_plan_preview(self, text: str) -> None:
        self.plan_preview.configure(state=tk.NORMAL)
        self.plan_preview.delete("1.0", tk.END)
        self.plan_preview.insert(tk.END, f"{text}\n")
        self.plan_preview.see(tk.END)
        self.plan_preview.configure(state=tk.DISABLED)

    def _set_plan_preview(self, text: str) -> None:
        self.plan_preview.configure(state=tk.NORMAL)
        self.plan_preview.delete("1.0", tk.END)
        self.plan_preview.insert(tk.END, text)
        self.plan_preview.see(tk.END)
        self.plan_preview.configure(state=tk.DISABLED)

    def _format_plan(self, plan: list[dict]) -> list[str]:
        formatted: list[str] = []
        for index, step in enumerate(plan, start=1):
            tool = step.get("tool", "unknown")
            action = step.get("action", "unknown")
            args = step.get("args", {})
            risk = self.planner.get_action_risk_level(step)
            safe = self.planner.is_safe_action(step)
            formatted.append(
                f"{index}. {tool}/{action} risk={risk} safe={safe} args={args}"
            )
        return formatted


def start_app(planner: S3Planner) -> None:
    if tk is None:
        raise RuntimeError(
            "Tkinter is not available in this environment. Install tkinter and run in a desktop "
            f"session to launch the UI. Import error: {_TK_IMPORT_ERROR}"
        )
    root = tk.Tk()
    VyAgentApp(root, planner=planner)
    root.mainloop()


def run_app(planner: S3Planner) -> None:
    """Compatibility alias used by run_vy.py."""
    start_app(planner)

