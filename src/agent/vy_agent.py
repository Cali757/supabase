"""CORE Vy-agent (chosen stack).

Extra options (UI-TARS-desktop, Langfuse, CrewAI, etc.) can be added later.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import shutil
import subprocess
import sys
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

try:
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment]

try:
    import pytesseract as _pytesseract
except Exception:  # pragma: no cover
    _pytesseract = None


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
        vision_cfg = self.config.get("vision", {}) if isinstance(self.config, dict) else {}

        self.default_timeout_ms = int(playwright_cfg.get("timeout_ms", 15_000))
        self.default_headless = bool(playwright_cfg.get("headless", False))
        self.default_slow_mo = int(playwright_cfg.get("slow_mo_ms", 0))
        self.playwright_channel = playwright_cfg.get("channel")
        self.default_dry_run = bool(safety_cfg.get("dry_run", False))
        self.vision_provider = str(vision_cfg.get("vision_provider", "openai")).strip().lower()
        self.vision_openai_api_key = str(vision_cfg.get("openai_api_key", "")).strip()
        self.vision_model = str(vision_cfg.get("vision_model", "gpt-4o")).strip() or "gpt-4o"
        self.screenshot_interval_sec = float(vision_cfg.get("screenshot_interval_sec", 2))
        self.vision_not_configured_message = (
            "Vision not configured — add your OpenAI API key to config/config.yaml"
        )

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

        # Accept chat-style wrapper with flexible whitespace/casing.
        task = re.sub(r"^\s*run\s+this\s+task\s*:\s*", "", task, flags=re.IGNORECASE).strip()
        normalized = re.sub(r"\s+", " ", task).strip()
        lowered = normalized.lower()

        effective_dry_run = dry_run if dry_run else self.default_dry_run
        self.logger.info("Task started: %s | dry_run=%s", task, effective_dry_run)
        try:
            open_url_match = re.match(r"^open\s*url\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            open_app_match = re.match(r"^open\s*app\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            type_and_click_match = re.match(r"^type-and-click\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            mouse_move_match = re.match(r"^mouse\s+move\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            type_match = re.match(r"^type\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            run_code_match = re.match(
                r"^(?:run\s+code|run\s+snippet)\s*:\s*(.+)$", task, flags=re.IGNORECASE
            )
            write_file_match = re.match(r"^write\s+file\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            press_key_match = re.match(r"^press\s+key\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            hotkey_match = re.match(r"^hotkey\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            click_match = re.match(r"^click\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            scroll_match = re.match(r"^scroll\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            run_shell_match = re.match(r"^run\s+shell\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            find_screen_match = re.match(r"^find\s+on\s+screen\s*:\s*(.+)$", task, flags=re.IGNORECASE)
            click_on_match = re.match(r"^click\s+on\s*:\s*(.+)$", task, flags=re.IGNORECASE)

            if open_app_match:
                app_name = open_app_match.group(1).strip()
                result = self.open_app(app_name, dry_run=effective_dry_run)
            elif lowered.startswith("open") and "notepad" in lowered:
                result = self.open_notepad(dry_run=effective_dry_run)
            elif open_url_match:
                url = open_url_match.group(1).strip()
                result = self.open_chrome_and_navigate(url, dry_run=effective_dry_run)
            elif lowered == "screenshot":
                result = self.take_screenshot(dry_run=effective_dry_run)
            elif lowered in {"look at screen", "what do you see", "describe screen", "screen see"}:
                result = self.describe_screen(dry_run=effective_dry_run)
            elif lowered == "read screen text":
                result = self.read_screen_text(dry_run=effective_dry_run)
            elif find_screen_match:
                result = self.find_on_screen(
                    find_screen_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif click_on_match:
                result = self.click_on_screen(
                    click_on_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif "open chrome" in lowered and "navigate" in lowered:
                url = self._extract_url(task)
                if not url:
                    raise ValueError("Could not find URL in task. Use 'open url: https://...'.")
                result = self.open_chrome_and_navigate(url, dry_run=effective_dry_run)
            elif type_and_click_match:
                result = self._run_type_and_click_from_json(
                    type_and_click_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif mouse_move_match:
                result = self._run_mouse_move_from_csv(
                    mouse_move_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif press_key_match:
                result = self.press_key(press_key_match.group(1).strip(), dry_run=effective_dry_run)
            elif hotkey_match:
                result = self.press_hotkey(
                    hotkey_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif click_match:
                result = self._run_click_from_csv(click_match.group(1).strip(), dry_run=effective_dry_run)
            elif lowered == "click":
                result = self.click(dry_run=effective_dry_run)
            elif scroll_match:
                result = self._run_scroll_from_csv(
                    scroll_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif type_match:
                result = self.type_text(type_match.group(1).strip(), dry_run=effective_dry_run)
            elif run_shell_match:
                result = self.run_shell_command(
                    run_shell_match.group(1).strip(), dry_run=effective_dry_run
                )
            elif run_code_match:
                result = self.run_code_safely(run_code_match.group(1).strip(), dry_run=effective_dry_run)
            elif write_file_match:
                result = self._run_safe_file_write_from_json(
                    write_file_match.group(1).strip(), dry_run=effective_dry_run
                )
            else:
                result = (
                    "Task parser could not map this instruction yet. Supported commands: "
                    "'open notepad', "
                    "'open url: https://example.com', "
                    "'open app: calc.exe', "
                    "'screenshot', "
                    "'look at screen' / 'describe screen' / 'what do you see' / 'screen see', "
                    "'find on screen: close button', "
                    "'click on: close button', "
                    "'read screen text', "
                    "'type: hello', "
                    "'mouse move: 300,500', "
                    "'press key: enter', "
                    "'hotkey: ctrl+s', "
                    "'click: 300,500' (or plain 'click'), "
                    "'scroll: 400,500,120', "
                    "'run shell: dir', "
                    "'run code: print(1)', "
                    "'type-and-click: {\"url\":\"...\",\"selector\":\"...\",\"text\":\"...\","
                    "\"button_selector\":\"...\"}', "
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

    def open_notepad(self, dry_run: bool = False) -> str:
        """Opens a new Notepad window on Windows."""
        cmd = ["notepad.exe"] if sys.platform.startswith("win") else ["notepad"]
        self.logger.info("Opening notepad with command=%s dry_run=%s", cmd, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="open_notepad", dry_run=True, touched_paths=[], notes=f"Would run: {cmd}"
            )
            return f"[dry-run] Would open notepad using: {cmd}"
        subprocess.Popen(cmd)
        return "Opened notepad."

    def open_app(self, app_name: str, dry_run: bool = False) -> str:
        """Opens a generic app by executable name."""
        cmd = [app_name]
        self.logger.info("Opening app command=%s dry_run=%s", cmd, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="open_app",
                dry_run=True,
                touched_paths=[],
                notes=f"Would run: {cmd}",
            )
            return f"[dry-run] Would open app: {app_name}"
        subprocess.Popen(cmd)
        return f"Opened app: {app_name}"

    def take_screenshot(self, dry_run: bool = False) -> str:
        """Captures a screenshot into logs/."""
        screenshot_path = self._new_screenshot_path()
        self.logger.info("Taking screenshot path=%s dry_run=%s", screenshot_path, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="screenshot",
                dry_run=True,
                touched_paths=[str(screenshot_path)],
                notes="Screenshot skipped in dry-run mode.",
            )
            return f"[dry-run] Would save screenshot to: {screenshot_path}"

        pyautogui = self._require_pyautogui()
        screenshot = pyautogui.screenshot()
        screenshot.save(str(screenshot_path))
        return f"Saved screenshot: {screenshot_path}"

    def capture_screen_image(self):
        """Captures a screenshot and returns a PIL image object."""
        pyautogui = self._require_pyautogui()
        return pyautogui.screenshot()

    def describe_screen(self, dry_run: bool = False) -> str:
        if dry_run:
            return "[dry-run] Would capture the screen and ask vision model for a description."
        vision_error = self._vision_not_configured_message()
        if vision_error:
            return vision_error
        image_path = self._capture_screen_to_file(prefix="vision_describe")
        prompt = (
            "Describe exactly what is visible on this computer screenshot. "
            "Mention app windows, controls, and notable UI state in concise bullet points."
        )
        return self._vision_completion(prompt=prompt, image_path=image_path)

    def find_on_screen(self, description: str, dry_run: bool = False) -> str:
        if dry_run:
            return f"[dry-run] Would find on screen: {description}"
        vision_error = self._vision_not_configured_message()
        if vision_error:
            return vision_error
        coords = self._find_on_screen_coords(description)
        return f"Found '{description}' at coordinates ({coords[0]}, {coords[1]})."

    def click_on_screen(self, description: str, dry_run: bool = False) -> str:
        if dry_run:
            return f"[dry-run] Would find and click on: {description}"
        vision_error = self._vision_not_configured_message()
        if vision_error:
            return vision_error
        x, y = self._find_on_screen_coords(description)
        click_result = self.click(x=x, y=y, dry_run=False)
        return f"Found '{description}' at ({x}, {y}). {click_result}"

    def read_screen_text(self, dry_run: bool = False) -> str:
        if dry_run:
            return "[dry-run] Would capture the screen and extract text."
        vision_error = self._vision_not_configured_message()
        if vision_error and _pytesseract is None:
            return vision_error
        image_path = self._capture_screen_to_file(prefix="vision_text")

        # Prefer local OCR if available, then fall back to vision model.
        if _pytesseract is not None:
            try:
                image = self.capture_screen_image()
                extracted = _pytesseract.image_to_string(image).strip()
                if extracted:
                    return f"Screen text (OCR):\n{extracted[:8000]}"
            except Exception as exc:  # pragma: no cover
                self.logger.warning("pytesseract OCR failed, falling back to vision API: %s", exc)

        prompt = (
            "Extract all visible text from this screenshot exactly as it appears. "
            "Preserve line breaks where possible."
        )
        return self._vision_completion(prompt=prompt, image_path=image_path)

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

    def press_key(self, key: str, dry_run: bool = False) -> str:
        self.logger.info("PyAutoGUI press key='%s' dry_run=%s", key, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="press_key", dry_run=True, touched_paths=[], notes=f"Would press key: {key}"
            )
            return f"[dry-run] Would press key: {key}"
        pyautogui = self._require_pyautogui()
        pyautogui.press(key)
        return f"Pressed key: {key}"

    def press_hotkey(self, hotkey_spec: str, dry_run: bool = False) -> str:
        keys = [part.strip() for part in hotkey_spec.split("+") if part.strip()]
        if len(keys) < 2:
            raise ValueError("hotkey requires at least 2 keys, for example: ctrl+s")
        self.logger.info("PyAutoGUI hotkey keys=%s dry_run=%s", keys, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="hotkey",
                dry_run=True,
                touched_paths=[],
                notes=f"Would press hotkey: {keys}",
            )
            return f"[dry-run] Would press hotkey: {'+'.join(keys)}"
        pyautogui = self._require_pyautogui()
        pyautogui.hotkey(*keys)
        return f"Pressed hotkey: {'+'.join(keys)}"

    def scroll_at(self, x: int, y: int, amount: int, dry_run: bool = False) -> str:
        self.logger.info("PyAutoGUI scroll amount=%s at x=%s y=%s dry_run=%s", amount, x, y, dry_run)
        if dry_run:
            self._record_undo_entry(
                action="scroll",
                dry_run=True,
                touched_paths=[],
                notes=f"Would scroll {amount} at ({x}, {y})",
            )
            return f"[dry-run] Would scroll {amount} at ({x}, {y})."
        pyautogui = self._require_pyautogui()
        pyautogui.scroll(amount, x=x, y=y)
        return f"Scrolled {amount} at ({x}, {y})."

    def run_shell_command(self, command: str, dry_run: bool = False) -> str:
        self.logger.info("Running shell command dry_run=%s command=%s", dry_run, command)
        if dry_run:
            self._record_undo_entry(
                action="run_shell",
                dry_run=True,
                touched_paths=[],
                notes=f"Would run shell command: {command}",
            )
            return f"[dry-run] Would run shell: {command}"

        completed = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            check=False,
        )
        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        summary = f"Shell exit={completed.returncode}"
        if stdout:
            summary += f" | stdout: {stdout[:500]}"
        if stderr:
            summary += f" | stderr: {stderr[:500]}"
        return summary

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

    def _run_click_from_csv(self, payload: str, dry_run: bool = False) -> str:
        self.logger.info("Parsing click payload.")
        match = re.match(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*$", payload)
        if not match:
            raise ValueError("click payload must look like: x,y")
        x, y = int(match.group(1)), int(match.group(2))
        return self.click(x=x, y=y, dry_run=dry_run)

    def _run_scroll_from_csv(self, payload: str, dry_run: bool = False) -> str:
        self.logger.info("Parsing scroll payload.")
        match = re.match(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*$", payload)
        if not match:
            raise ValueError("scroll payload must look like: x,y,amount")
        x, y, amount = int(match.group(1)), int(match.group(2)), int(match.group(3))
        return self.scroll_at(x=x, y=y, amount=amount, dry_run=dry_run)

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

    def _find_on_screen_coords(self, description: str) -> tuple[int, int]:
        vision_error = self._vision_not_configured_message()
        if vision_error:
            raise RuntimeError(vision_error)
        image_path = self._capture_screen_to_file(prefix="vision_find")
        prompt = (
            "Find the screen coordinates of this UI element description: "
            f"'{description}'.\n"
            "Return STRICT JSON only in this format: "
            '{"x": 123, "y": 456, "confidence": 0.0, "reason": "short text"}'
        )
        response_text = self._vision_completion(prompt=prompt, image_path=image_path)
        parsed = self._extract_json_object(response_text)
        if "x" not in parsed or "y" not in parsed:
            raise ValueError(
                f"Vision model did not return coordinates for '{description}'. Raw: {response_text}"
            )
        return int(parsed["x"]), int(parsed["y"])

    def _capture_screen_to_file(self, prefix: str) -> Path:
        image = self.capture_screen_image()
        path = self._new_screenshot_path(prefix=prefix)
        image.save(str(path))
        return path

    def _new_screenshot_path(self, prefix: str = "screenshot") -> Path:
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        return self.base_dir / "logs" / f"{prefix}_{ts}.png"

    def _vision_completion(self, prompt: str, image_path: Path) -> str:
        if self.vision_provider == "openai":
            if not self.vision_openai_api_key:
                return self.vision_not_configured_message
            if OpenAI is None:
                return "Vision provider unavailable — install openai package to use OpenAI vision."

            try:
                client = OpenAI(api_key=self.vision_openai_api_key)
                data_url = self._image_path_to_data_url(image_path)
                response = client.chat.completions.create(
                    model=self.vision_model,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        }
                    ],
                    max_tokens=700,
                )
                content = response.choices[0].message.content
                if isinstance(content, str):
                    return content.strip()
                if isinstance(content, list):
                    text_chunks: list[str] = []
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            text_chunks.append(str(item.get("text", "")))
                    return "\n".join(part for part in text_chunks if part).strip()
                return str(content)
            except Exception as exc:  # pragma: no cover
                self.logger.exception("Vision API request failed: %s", exc)
                return f"Vision analysis failed: {exc}"

        return "Vision not configured for provider. Set vision_provider to 'openai'."

    def _vision_not_configured_message(self) -> str | None:
        if self.vision_provider == "openai" and not self.vision_openai_api_key:
            return self.vision_not_configured_message
        return None

    @staticmethod
    def _image_path_to_data_url(image_path: Path) -> str:
        data = image_path.read_bytes()
        encoded = base64.b64encode(data).decode("ascii")
        return f"data:image/png;base64,{encoded}"

    @staticmethod
    def _extract_json_object(text: str) -> dict[str, Any]:
        text = text.strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise ValueError("No JSON object found in vision response.")
        parsed = json.loads(match.group(0))
        if not isinstance(parsed, dict):
            raise ValueError("Vision JSON response is not an object.")
        return parsed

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
