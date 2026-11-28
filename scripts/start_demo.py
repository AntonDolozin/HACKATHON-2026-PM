#!/usr/bin/env python3
"""Start a live Compose stack with truthful immutable metadata for both images."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def source_metadata(root=ROOT):
    def git(*args): return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL, text=True).strip()
    try:
        return git("rev-parse", "HEAD"), "dirty" if git("status", "--porcelain", "--untracked-files=normal") else "clean"
    except (OSError, subprocess.CalledProcessError):
        sha = os.environ.get("BUILD_COMMIT", "unknown")
        state = os.environ.get("BUILD_SOURCE_STATE", "unknown")
        return (sha if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", sha) else "unknown",
                state if state in ("clean", "dirty") else "unknown")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="diamond-demo")
    parser.add_argument("--app-port", type=int, default=18080)
    parser.add_argument("--analytics-port", type=int, default=8001)
    parser.add_argument("--redis-port", type=int, default=6379)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.project): parser.error("Invalid Compose project name")
    for port in (args.app_port, args.analytics_port, args.redis_port):
        if not 1 <= port <= 65535: parser.error("Ports must be between 1 and 65535")
    commit, state = source_metadata()
    env = dict(os.environ, BUILD_COMMIT=commit, BUILD_SOURCE_STATE=state, ANALYTICS_MODE="live",
               ANALYTICS_ML_ENABLED="false", LLM_PROVIDER="stub", ANALYTICS_EXTRAS="none",
               APP_PORT=str(args.app_port), ANALYTICS_PORT=str(args.analytics_port), REDIS_PORT=str(args.redis_port))
    print(json.dumps({"project": args.project, "commit": commit, "sourceState": state, "mode": "live"}), flush=True)
    subprocess.run(["docker", "compose", "-p", args.project, "up", "-d", "--build", "--wait", "--wait-timeout", "180"],
                   cwd=ROOT, env=env, check=True)
    print(f"Open http://127.0.0.1:{args.app_port}/predictions")

if __name__ == "__main__": main()
