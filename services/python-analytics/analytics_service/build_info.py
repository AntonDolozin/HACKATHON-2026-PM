"""Immutable build metadata; missing values remain unknown in unpackaged checkouts."""
import json
import re
from pathlib import Path

CONTRACT_VERSION = "0.1"
VERSION = "0.1.0"

def load_build(path=None):
    try:
        value = json.loads((path or Path(__file__).with_name("_build.json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        value = {}
    if not isinstance(value, dict): value = {}
    commit = value.get("commit")
    state = value.get("sourceState")
    return {"version": VERSION,
            "commit": commit.lower() if isinstance(commit, str) and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", commit) else "unknown",
            "sourceState": state if state in ("clean", "dirty") else "unknown"}

BUILD = load_build()
