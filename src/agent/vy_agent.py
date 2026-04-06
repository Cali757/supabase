"""CORE Vy-agent (chosen stack).

Extra options (UI-TARS-desktop, Langfuse, CrewAI, etc.) can be added later.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from playwright.sync_api import Playwright, sync_playwright

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib

try:
    import pyautogui as _pyautogui
except BaseException as pyautogui_import_error:  # pragma: no cover
    _pyautogui = None
    _PYAUTOGUI_IMPORT_ERROR = pyautogui_import_error
else:
    _PYAUTOGUI_IMPORT_ERROR = None


class VyAgent:
    """Vy-style desktop automation agent using PyAutoGUI + Playwright."""

    def __init__(self, config_path: str | None = None, log_path: str | None = None) -> None:
        self.base_dir = Path(__file__).resolve().parents[2]
        self.log_path = Path(log_path) if log_path else self.base_dir / "logs" / "task_log.log"
        self.config_path = (
            Path(config_path) if config_path else self.base_dir / "config" / "config.yaml"
        )
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

        self.undo_log_path = self.base_dir / "logs" / "undo_log.json"
        self.backup_dir = self.base_dir / "logs" / "backups"
        self.undo_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        if not self.undo_log_path.exists():
            self.undo_log_path.write_text("[]\n", encoding="utf-8")

        self.logger = self._setup_logger()
        self.config = self._load_config(self.config_path)

        agent_cfg = self.config.get("agent", {}) if isinstance(self.config, dict) else {}
        playwright_cfg = agent_cfg.get("playwright", {}) if isinstance(agent_cfg, dict) else {}
        pyautogui_cfg = agent_cfg.get("pyautogui", {}) if isinstance(agent_cfg, dict) else {}
        safety_cfg = agent_cfg.get("safe_execution", {}) if isinstance(agent_cfg, dict) else {}

        self.default_timeout_ms = int(playwright_cfg.get("timeout_ms", 15_000))
        self.default_headless = bool(playwright_cfg.get("headless", False))
        self.default_slow_mo = int(playwright_cfg.get("slow_mo_ms", 0))
        self.playwright_channel = playwright_cfg.get("channel")
        self.default_dry_run = bool(safety_cfg.get("dry_run", False))

        self.pyautogui = _pyautogui
        if self.pyautogui:
            self.pyautogui.PAUSE = float(pyautogui_cfg.get("pause_seconds", 0.05))
            self.pyautogui.FAILSAFE = bool(pyautogui_cfg.get("fail_safe", True))
        else:
            self.logger.warning(
                "PyAutoGUI is unavailable in this environment. Desktop mouse/keyboard "
                "actions will return a clear error until GUI dependencies are installed. "
                "Import error: %s",
                _PYAUTOGUI_IMPORT_ERROR,
            )
        self._last_page_url: str | None = None

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger("vy_agent")
        logger.setLevel(logging.INFO)
        logger.propagate = False

        if logger.handlers:
            return logger

        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(self.log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)
        return logger

    def _load_config(self, config_path: Path | None) -> dict[str, Any]:
        if not config_path:
            return {}
        if not config_path.exists():
            self.logger.info("Config file not found at %s. Using defaults.", config_path)
            return {}

        try:
            suffix = config_path.suffix.lower()
            if suffix in {".yaml", ".yml"}:
                with config_path.open("r", encoding="utf-8") as fh:
                    data = yaml.safe_load(fh) or {}
                if not isinstance(data, dict):
                    raise ValueError("YAML config root must be a mapping.")
                return data

            if suffix == ".toml":
                with config_path.open("rb") as fh:
                    data = tomllib.load(fh)
                if not isinstance(data, dict):
                    raise ValueError("TOML config root must be a mapping.")
                return data

            self.logger.warning("Unsupported config extension '%s'. Using defaults.", suffix)
            return {}
        except Exception as exc:  # pragma: no cover
            self.logger.exception("Failed to load config from %s: %s", config_path, exc)
            return {}

    def run_task(self, task: str, dry_run: bool = False) -> str:
        task = task.strip()
        if not task:
            return "Task is empty. Please enter a task description."

        if task.lower().startswith("run this task:"):
            task = task.split(":", 1)[1].strip()

        effective_dry_run = dry_run if dry_run else self.default_dry_run
        self.logger.info("Task started: %s | dry_run=%s", task, effective_dry_run)
        try:
            lowered = task.lower()
            if lowered.startswith("open url:"):
                url = task.split(":", 1)[1].strip()
                result = self.open_chrome_and_navigate(url, dry_run=effective_dry_run)
            elif "open chrome" in lowered and "navigate" in lowered:
                url = self._extract_url(task)
                if not url:
                    raise ValueError("Could not find URL in task. Use 'open url: https://...'.")
                result = self.open_chrome_and_navigate(url, dry_run=effective_dry_run)
            elif lowered.startswith("type-and-click:"):
                result = self._run_type_and_click_from_json(
                    task.split(":", 1)[1].strip(), dry_run=effective_dry_run
                )
            elif lowered.startswith("mouse move:"):
                result = self._run_mouse_move_from_csv(
                    task.split(":", 1)[1].strip(), dry_run=effective_dry_run
                )
            elif lowered.startswith("click"):
                result = self.click(dry_run=effective_dry_run)
            elif lowered.startswith("type:"):
                result = self.type_text(task.split(":", 1)[1].strip(), dry_run=effective_dry_run)
            elif lowered.startswith("run code:"):
                result = self.run_code_safely(
                    task.split(":", 1)[1].strip(), dry_run=effective_dry_run
                )
            elif lowered.startswith("write file:"):
                result = self._run_safe_file_write_from_json(
                    task.split(":", 1)[1].strip(), dry_run=effective_dry_run
                )
            else:
                result = (
                    "Task parser could not map this instruction yet. Try one of: "
                    "'open url: https://example.com', "
                    "'type: hello', "
                    "'mouse move: 300,500', "
                    "'type-and-click: {\"url\":\"...\",\"selector\":\"...\",\"text\":\"...\",\"button_selector\":\"...\"}', "
                    "'write file: {\"path\":\"config/example.txt\",\"content\":\"value\"}'."
                )
                self.logger.info("Task not recognized by parser.")

            self.logger.info("Task completed successfully: %s", result)
            return result
        except Exception as exc:
            self.logger.exception("Task failed: %s", exc)
            return f"Task failed: {exc}"

    def open_chrome_and_navigate(self, url: str, dry_run: bool = False) -> str:
        self.logger.info(
            "Opening Chrome (Playwright Chromium) and navigating to %s | dry_run=%s", url, dry_run
        )
        if dry_run:
            self._record_undo_entry(
                action="open_chrome_and_navigate",
                dry_run=True,
                touched_paths=[],
                notes=f"Would navigate to {url}",
            )
            return f"[dry-run] Would open Chrome and navigate to {url}"

        with sync_playwright() as p:
            browser = self._launch_browser(p)
            try:
                page = browser.new_page()
                page.set_default_timeout(self.default_timeout_ms)
                page.goto(url, wait_until="domcontentloaded")
                title = page.title()
                self._last_page_url = page.url
                self.logger.info("Navigation done. Title='%s' URL='%s'", title, page.url)
                return f"Opened Chrome and navigated to {page.url} (title: {title})"
            finally:
                browser.close()

    def type_and_click(
        self,
        selector: str,
        text: str,
        button_selector: str,
        url: str | None = None,
        dry_run: bool = False,
    ) -> str:
        self.logger.info(
            "Starting type_and_click selector='%s' button_selector='%s' url='%s' dry_run=%s",
            selector,
            button_selector,
            url,
            dry_run,
        )
        if dry_run:
            self._record_undo_entry(
                action="type_and_click",
                dry_run=True,
                touched_paths=[],
                before_values={"selector": selector, "button_selector": button_selector},
                notes=f"Would type '{text}'",
            )
            return (
                "[dry-run] Would type into "
                f"'{selector}' and click '{button_selector}'"
                + (f" on {url}" if url else "")
                + "."
            )

        with sync_playwright() as p:
            browser = self._launch_browser(p)
            try:
                page = browser.new_page()
                page.set_default_timeout(self.default_timeout_ms)
                if url:
                    page.goto(url, wait_until="domcontentloaded")
                elif self._last_page_url:
                    page.goto(self._last_page_url, wait_until="domcontentloaded")
                else:
                    raise ValueError("No URL provided and no previous page URL is available.")

                page.fill(selector, text)
                page.click(button_selector)
                self._last_page_url = page.url
                self.logger.info("type_and_click completed on URL '%s'", page.url)
                return (
                    f"Typed text into '{selector}' and clicked '{button_selector}' on {page.url}."
                )
            finally:
                browser.close()

    def move_mouse(self, x: int, y: int, duration: float = 0.2, dry_run: bool = False) -> str:
        self.logger.info(
            "PyAutoGUI move mouse to x=%s y=%s duration=%s dry_run=%s", x, y, duration, dry_run
        )
        if dry_run:
            self._record_undo_entry(
                action="move_mouse", dry_run=True, touched_paths=[], notes=f"Would move to {x},{y}"
            )
            return f"[dry-run] Would move mouse to ({x}, {y})."

        pyautogui = self._require_pyautogui()
        pyautogui.moveTo(x, y, duration=duration)
        return f"Mouse moved to ({x}, {y})."

    def click(self, x: int | None = None, y: int | None = None, dry_run: bool = False) -> str:
        self.logger.info("PyAutoGUI click at x=%s y=%s dry_run=%s", x, y, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="click",
                dry_run=True,
                touched_paths=[],
                notes=f"Would click at ({x}, {y})" if x is not None and y is not None else None,
            )
            if x is not None and y is not None:
                return f"[dry-run] Would click at ({x}, {y})."
            return "[dry-run] Would click at current mouse position."

        pyautogui = self._require_pyautogui()
        if x is not None and y is not None:
            pyautogui.click(x=x, y=y)
            return f"Clicked at ({x}, {y})."
        pyautogui.click()
        return "Clicked at current mouse position."

    def type_text(self, text: str, interval: float = 0.02, dry_run: bool = False) -> str:
        self.logger.info("PyAutoGUI typing text length=%s dry_run=%s", len(text), dry_run)
        if dry_run:
            self._record_undo_entry(
                action="type_text",
                dry_run=True,
                touched_paths=[],
                before_values={"text_length": len(text)},
            )
            return f"[dry-run] Would type text: {text}"

        pyautogui = self._require_pyautogui()
        pyautogui.write(text, interval=interval)
        return f"Typed text: {text}"

    def run_code_safely(self, code: str, dry_run: bool = False) -> str:
        """Optional Open Interpreter sandbox method."""
        self.logger.info("Requested optional run_code_safely | dry_run=%s", dry_run)
        if dry_run:
            self._record_undo_entry(
                action="run_code_safely",
                dry_run=True,
                touched_paths=[],
                notes="Would execute code in Open Interpreter sandbox.",
            )
            return f"[dry-run] Would run code in Open Interpreter sandbox: {code}"

        try:
            from interpreter import interpreter  # type: ignore
        except Exception:
            msg = (
                "Open Interpreter is not installed. "
                "Install it later with: pip install open-interpreter"
            )
            self.logger.warning(msg)
            return msg

        # TODO(FUTURE): restrict capabilities further if needed for stricter sandboxing.
        try:
            result = interpreter.chat(code)
            result_text = str(result)
            self.logger.info("Open Interpreter execution completed.")
            return f"Open Interpreter result: {result_text}"
        except Exception as exc:  # pragma: no cover
            self.logger.exception("Open Interpreter execution failed: %s", exc)
            return f"Open Interpreter execution failed: {exc}"

    def run_code_snippet(self, code: str, dry_run: bool = False) -> str:
        """Agent S3 extras: native code-agent loop entrypoint."""
        return self.run_code_safely(code=code, dry_run=dry_run)

    def safe_write_text_file(self, file_path: str, content: str, dry_run: bool = False) -> str:
        """Safely writes text files with backup + undo metadata."""
        target_path = Path(file_path)
        if not target_path.is_absolute():
            target_path = self.base_dir / target_path
        target_path = target_path.resolve()
        target_path.parent.mkdir(parents=True, exist_ok=True)

        old_content = target_path.read_text(encoding="utf-8") if target_path.exists() else None
        old_preview = old_content[:5000] if old_content is not None else None

        if dry_run:
            self._record_undo_entry(
                action="safe_write_text_file",
                dry_run=True,
                touched_paths=[str(target_path)],
                before_values={str(target_path): old_preview},
                notes="Write skipped by dry_run.",
            )
            return f"[dry-run] Would write text file: {target_path}"

        backup_path = self._backup_file(target_path) if target_path.exists() else None
        target_path.write_text(content, encoding="utf-8")
        self._record_undo_entry(
            action="safe_write_text_file",
            dry_run=False,
            touched_paths=[str(target_path)],
            before_values={str(target_path): old_preview},
            notes=f"Backup created at {backup_path}" if backup_path else "New file created.",
        )
        return f"Wrote file: {target_path}"

    def _run_type_and_click_from_json(self, payload: str, dry_run: bool = False) -> str:
        self.logger.info("Parsing type-and-click payload.")
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"type-and-click payload must be valid JSON: {exc}") from exc

        required = ("selector", "text", "button_selector")
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"Missing keys in type-and-click payload: {missing}")

        return self.type_and_click(
            selector=data["selector"],
            text=data["text"],
            button_selector=data["button_selector"],
            url=data.get("url"),
            dry_run=dry_run,
        )

    def _run_mouse_move_from_csv(self, payload: str, dry_run: bool = False) -> str:
        self.logger.info("Parsing mouse move payload.")
        match = re.match(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*$", payload)
        if not match:
            raise ValueError("mouse move payload must look like: x,y")
        x, y = int(match.group(1)), int(match.group(2))
        return self.move_mouse(x=x, y=y, dry_run=dry_run)

    def _run_safe_file_write_from_json(self, payload: str, dry_run: bool = False) -> str:
        self.logger.info("Parsing safe write payload.")
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"write file payload must be valid JSON: {exc}") from exc

        target = data.get("path")
        content = data.get("content")
        if not isinstance(target, str) or not isinstance(content, str):
            raise ValueError("write file payload must include string 'path' and 'content'.")
        return self.safe_write_text_file(target, content, dry_run=dry_run)

    def _backup_file(self, path: Path) -> Path:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        safe_name = path.name.replace(" ", "_")
        backup_path = self.backup_dir / f"{timestamp}_{safe_name}.bak"
        shutil.copy2(path, backup_path)
        return backup_path

    def _record_undo_entry(
        self,
        action: str,
        dry_run: bool,
        touched_paths: list[str] | None = None,
        before_values: dict[str, Any] | None = None,
        notes: str | None = None,
    ) -> None:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "action": action,
            "dry_run": dry_run,
            "touched_paths": touched_paths or [],
            "before_values": before_values or {},
            "notes": notes,
        }
        try:
            if self.undo_log_path.exists():
                raw = self.undo_log_path.read_text(encoding="utf-8").strip()
                existing = json.loads(raw) if raw else []
            else:
                existing = []
            if not isinstance(existing, list):
                existing = []
            existing.append(entry)
            self.undo_log_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        except Exception as exc:  # pragma: no cover
            self.logger.warning("Failed to write undo log entry: %s", exc)

    def _launch_browser(self, playwright: Playwright):
        launch_args: dict[str, Any] = {
            "headless": self.default_headless,
            "slow_mo": self.default_slow_mo,
        }
        if self.playwright_channel:
            launch_args["channel"] = self.playwright_channel

        try:
            return playwright.chromium.launch(**launch_args)
        except Exception as exc:
            if not self.playwright_channel:
                raise
            self.logger.warning(
                "Could not launch channel '%s' (%s). Falling back to bundled Chromium.",
                self.playwright_channel,
                exc,
            )
            launch_args.pop("channel", None)
            return playwright.chromium.launch(**launch_args)

    @staticmethod
    def _extract_url(text: str) -> str | None:
        match = re.search(r"https?://\S+", text)
        return match.group(0).rstrip(".,)") if match else None

    def _require_pyautogui(self):
        if self.pyautogui:
            return self.pyautogui

        hint = (
            "PyAutoGUI is unavailable in this runtime. For Linux test environments, install "
            "GUI dependencies (for example: python3-tk and an active display). On your Windows "
            "target machine, install pyautogui in a normal desktop session."
        )
        raise RuntimeError(hint)


# TODO(FUTURE): integrate UI-TARS-desktop vision agent here.
# TODO(FUTURE): add Langfuse / AgentOps logging here.
