from typing import Any, Dict

from anthropic import Anthropic

from agent.utils import safe_json_loads, strip_code_fences


SYSTEM_PROMPT = (
    "You are a macOS desktop automation agent. "
    "You receive a user instruction and a screenshot of the current screen. "
    "Return ONLY valid JSON with a high-level plan and concrete GUI actions. "
    "Actions must be cautious, minimal, and safe."
)


USER_PROMPT_TEMPLATE = """
Instruction:
{instruction}

Return JSON with this schema:
{{
  "summary": "short summary of what you see and intend to do",
  "plan": ["step 1", "step 2", "..."],
  "actions": [
    {{"type": "move", "x": 123, "y": 456, "duration": 0.2}},
    {{"type": "click", "x": 123, "y": 456, "button": "left"}},
    {{"type": "type", "text": "hello", "interval": 0.02}},
    {{"type": "hotkey", "keys": ["command", "space"]}},
    {{"type": "wait", "seconds": 1.0}}
  ]
}}

If the screen is unclear or you need confirmation, return an empty actions list and
explain what is needed in the summary.
"""


class Planner:
    def __init__(self, api_key: str, model: str, max_tokens: int, temperature: float) -> None:
        self.client = Anthropic(api_key=api_key) if api_key else Anthropic()
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

    def plan(self, instruction: str, screenshot_base64: str) -> Dict[str, Any]:
        message = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": USER_PROMPT_TEMPLATE.format(instruction=instruction)},
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": screenshot_base64,
                            },
                        },
                    ],
                }
            ],
        )

        raw_text = ""
        for block in message.content:
            if block.type == "text":
                raw_text += block.text

        raw_text = strip_code_fences(raw_text)
        result = safe_json_loads(raw_text, default={})

        if "plan" not in result:
            result["plan"] = []
        if "actions" not in result:
            result["actions"] = []
        if "summary" not in result:
            result["summary"] = raw_text.strip()[:400]

        return result
from typing import Any, Dict

from anthropic import Anthropic

from agent.utils import safe_json_loads


class Planner:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_tokens: int = 1200,
        temperature: float = 0.2,
    ) -> None:
        if api_key:
            self.client = Anthropic(api_key=api_key)
        else:
            self.client = Anthropic()
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

    def plan(self, instruction: str, screenshot_b64: str) -> Dict[str, Any]:
        prompt = (
            "You are a macOS desktop automation agent. "
            "Given the user instruction and the current screenshot, "
            "produce a JSON object with keys: "
            "`summary` (short screen summary), "
            "`plan` (ordered list of steps), "
            "`actions` (list of UI actions). "
            "Actions must be conservative and use this schema: "
            "{type: move|click|double_click|right_click|scroll|type|hotkey|press|wait, "
            "x, y, button, amount, text, interval, keys, key, seconds}. "
            "Return JSON only."
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Instruction: {instruction}\n\n{prompt}"},
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": screenshot_b64,
                            },
                        },
                    ],
                }
            ],
        )

        text_blocks = [block.text for block in response.content if hasattr(block, "text")]
        text = "\n".join(text_blocks)
        parsed = safe_json_loads(text, default={})

        return {
            "summary": parsed.get("summary", ""),
            "plan": parsed.get("plan", []),
            "actions": parsed.get("actions", []),
            "raw": text,
        }
