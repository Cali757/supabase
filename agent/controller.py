import time
from typing import Any, Dict, List, Tuple

import pyautogui


class Controller:
    def __init__(self, action_delay: float = 0.4) -> None:
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = action_delay
        self.action_delay = action_delay

    def position(self) -> Tuple[int, int]:
        return pyautogui.position()

    def execute_actions(self, actions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results = []
        for action in actions:
            success, error = self.execute_action(action)
            results.append(
                {
                    "action": action,
                    "success": success,
                    "error": error,
                }
            )
        return results

    def execute_action(self, action: Dict[str, Any]) -> Tuple[bool, str]:
        action_type = action.get("type", "").lower()
        try:
            if action_type == "move":
                x, y = int(action.get("x", 0)), int(action.get("y", 0))
                duration = float(action.get("duration", 0.2))
                pyautogui.moveTo(x, y, duration=duration)
            elif action_type == "click":
                x, y = int(action.get("x", 0)), int(action.get("y", 0))
                button = action.get("button", "left")
                pyautogui.click(x=x, y=y, button=button)
            elif action_type == "double_click":
                x, y = int(action.get("x", 0)), int(action.get("y", 0))
                button = action.get("button", "left")
                pyautogui.doubleClick(x=x, y=y, button=button)
            elif action_type == "right_click":
                x, y = int(action.get("x", 0)), int(action.get("y", 0))
                pyautogui.click(x=x, y=y, button="right")
            elif action_type == "scroll":
                amount = int(action.get("amount", -300))
                pyautogui.scroll(amount)
            elif action_type == "type":
                text = action.get("text", "")
                interval = float(action.get("interval", 0.02))
                pyautogui.write(text, interval=interval)
            elif action_type == "hotkey":
                keys = action.get("keys", [])
                if isinstance(keys, str):
                    keys = [keys]
                pyautogui.hotkey(*keys)
            elif action_type == "press":
                key = action.get("key", "")
                if key:
                    pyautogui.press(key)
            elif action_type == "wait":
                seconds = float(action.get("seconds", 0.5))
                time.sleep(seconds)
            else:
                return False, f"Unknown action type: {action_type}"
        except Exception as exc:
            return False, str(exc)

        return True, ""
