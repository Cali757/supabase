"""Entry point for the CORE Vy-agent (chosen stack)."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from src.ui.main_ui import start_app


def _load_global_config() -> dict:
    config_path = Path(__file__).resolve().parent / "config" / "config.yaml"
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        loaded = yaml.safe_load(fh) or {}
    return loaded if isinstance(loaded, dict) else {}


def _setup_basic_logging() -> None:
    log_dir = Path(__file__).resolve().parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "task_log.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def main() -> None:
    _setup_basic_logging()
    _ = _load_global_config()
    start_app()


if __name__ == "__main__":
    main()
