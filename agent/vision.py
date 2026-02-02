import base64
import io
import os
from typing import Dict

import mss
from PIL import Image

from agent.utils import now_iso


class Vision:
    def __init__(self, screenshot_dir: str) -> None:
        self.screenshot_dir = screenshot_dir
        os.makedirs(self.screenshot_dir, exist_ok=True)

    def capture(self) -> Dict[str, str]:
        timestamp = now_iso().replace(":", "-")
        filename = f"screen_{timestamp}.png"
        path = os.path.join(self.screenshot_dir, filename)

        with mss.mss() as sct:
            monitor = sct.monitors[1]
            raw = sct.grab(monitor)
            image = Image.frombytes("RGB", raw.size, raw.rgb)

        image.save(path, format="PNG")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

        return {
            "path": path,
            "base64": b64,
        }
