"""Where private data lives on disk."""

import os
from pathlib import Path


def data_dir() -> Path:
    """The private data folder. Set AGENT_CAREER_DATA_DIR to use another one."""
    return Path(os.environ.get("AGENT_CAREER_DATA_DIR", "data/private"))


def profile_path() -> Path:
    return data_dir() / "profile.json"


def applications_dir() -> Path:
    return data_dir() / "applications"


def run_log_path() -> Path:
    return data_dir() / "run_log.jsonl"
