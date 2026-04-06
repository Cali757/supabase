"""CORE Vy-agent (chosen stack).

Extra options (UI-TARS-desktop, Langfuse, CrewAI, etc.) can be added later.
"""

from __future__ import annotations

import json
import logging
import re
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

        self.logger = self._setup_logger()
        self.config = self._load_config(self.config_path)

        agent_cfg = self.config.get("agent", {}) if isinstance(self.config, dict) else {}
        playwright_cfg = agent_cfg.get("playwright", {}) if isinstance(agent_cfg, dict) else {}
        pyautogui_cfg = agent_cfg.get("pyautogui", {}) if isinstance(agent_cfg, dict) else {}

        self.default_timeout_ms = int(playwright_cfg.get("timeout_ms", 15_000))
        self.default_headless = bool(playwright_cfg.get("headless", False))
        self.default_slow_mo = int(playwright_cfg.get("slow_mo_ms", 0))
        self.playwright_channel = playwright_cfg.get("channel")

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

    def run_task(self, task: str) -> str:
        task = task.strip()
        if not task:
            return "Task is empty. Please enter a task description."

        # Accept chat-style "Run this task: ..." input from the Tkinter panel.
        if task.lower().startswith("run this task:"):
            task = task.split(":", 1)[1].strip()

        self.logger.info("Task started: %s", task)
        try:
            lowered = task.lower()
            if lowered.startswith("open url:"):
                url = task.split(":", 1)[1].strip()
                result = self.open_chrome_and_navigate(url)
            elif "open chrome" in lowered and "navigate" in lowered:
                url = self._extract_url(task)
                if not url:
                    raise ValueError("Could not find URL in task. Use 'open url: https://...'.")
                result = self.open_chrome_and_navigate(url)
            elif lowered.startswith("type-and-click:"):
                result = self._run_type_and_click_from_json(task.split(":", 1)[1].strip())
            elif lowered.startswith("mouse move:"):
                result = self._run_mouse_move_from_csv(task.split(":", 1)[1].strip())
            elif lowered.startswith("click"):
                result = self.click()
            elif lowered.startswith("type:"):
                result = self.type_text(task.split(":", 1)[1].strip())
            elif lowered.startswith("run code:"):
                result = self.run_code_safely(task.split(":", 1)[1].strip())
            else:
                # Safe fallback: demonstrate browser + basic action without guessing unsafe desktop steps.
                result = (
                    "Task parser could not map this instruction yet. Try one of: "
                    "'open url: https://example.com', "
                    "'type: hello', "
                    "'mouse move: 300,500', "
                    "'type-and-click: {\"url\":\"...\",\"selector\":\"...\",\"text\":\"...\",\"button_selector\":\"...\"}'."
                )
                self.logger.info("Task not recognized by parser.")

            self.logger.info("Task completed successfully: %s", result)
            return result
        except Exception as exc:
            self.logger.exception("Task failed: %s", exc)
            return f"Task failed: {exc}"

    def open_chrome_and_navigate(self, url: str) -> str:
        self.logger.info("Opening Chrome (Playwright Chromium) and navigating to %s", url)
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
    ) -> str:
        self.logger.info(
            "Starting type_and_click selector='%s' button_selector='%s' url='%s'",
            selector,
            button_selector,
            url,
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

    def move_mouse(self, x: int, y: int, duration: float = 0.2) -> str:
        self.logger.info("PyAutoGUI move mouse to x=%s y=%s duration=%s", x, y, duration)
        pyautogui = self._require_pyautogui()
        pyautogui.moveTo(x, y, duration=duration)
        return f"Mouse moved to ({x}, {y})."

    def click(self, x: int | None = None, y: int | None = None) -> str:
        self.logger.info("PyAutoGUI click at x=%s y=%s", x, y)
        pyautogui = self._require_pyautogui()
        if x is not None and y is not None:
            pyautogui.click(x=x, y=y)
            return f"Clicked at ({x}, {y})."
        pyautogui.click()
        return "Clicked at current mouse position."

    def type_text(self, text: str, interval: float = 0.02) -> str:
        self.logger.info("PyAutoGUI typing text length=%s", len(text))
        pyautogui = self._require_pyautogui()
        pyautogui.write(text, interval=interval)
        return f"Typed text: {text}"

    def run_code_safely(self, code: str) -> str:
        """Optional Open Interpreter sandbox method."""
        self.logger.info("Requested optional run_code_safely.")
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

    def _run_type_and_click_from_json(self, payload: str) -> str:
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
        )

    def _run_mouse_move_from_csv(self, payload: str) -> str:
        self.logger.info("Parsing mouse move payload.")
        match = re.match(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*$", payload)
        if not match:
            raise ValueError("mouse move payload must look like: x,y")
        x, y = int(match.group(1)), int(match.group(2))
        return self.move_mouse(x=x, y=y)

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
