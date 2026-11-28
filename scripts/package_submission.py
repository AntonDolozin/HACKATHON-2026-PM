#!/usr/bin/env python3
"""Create a source ZIP from tracked and non-ignored working files (standard library only)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fnmatch import fnmatch
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import zipfile


MAX_BYTES = 35_000_000  # Decimal MB: stricter than 35 MiB.
MANIFEST = "SUBMISSION_MANIFEST.json"
EXCLUDED_DIRS = {
    ".git", ".idea", ".vscode", ".codex", ".agents", ".aws", ".ssh",
    ".venv", "venv", "env", "__pycache__", ".uv-cache", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "node_modules", "target", "build", "dist",
    "coverage", ".gradle", ".tox", ".nox", ".next",
}
EXCLUDED_FILES = {
    ".ds_store", "thumbs.db", ".npmrc", ".pypirc", ".netrc", "_netrc",
    "credentials", "credentials.json", "secrets.json", "secrets.yaml",
    "secrets.yml", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
}
EXCLUDED_PATTERNS = (
    "*.pyc", "*.pyo", "*.class", "*.jar", "*.war", "*.egg-info",
    "*.log", "*.zip", "*.7z", "*.tar", "*.gz", "*.bundle",
    "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "*.iml", "*.mp4", "*.webm",
)
# Refuse obvious embedded credentials too. Never include the matched value in errors.
SECRET = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    rb"|\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b"
    rb"|\bAKIA[A-Z0-9]{16}\b"
    rb"|\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}\b"
)


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.stdout.decode("utf-8")


def excluded(name: str) -> bool:
    parts = PurePosixPath(name).parts
    if not parts or ".." in parts or PurePosixPath(name).is_absolute():
        return True
    if "datasets" in parts and "analytics_service" in parts:
        return True  # Unused datasets have no established provenance in this synthetic-only submission.
    lower = [part.lower() for part in parts]
    if any(part in EXCLUDED_DIRS or part.endswith(".egg-info") for part in lower[:-1]):
        return True
    filename = lower[-1]
    if filename == ".env" or (filename.startswith(".env.") and filename != ".env.example"):
        return True
    return filename in EXCLUDED_FILES or any(fnmatch(filename, pattern) for pattern in EXCLUDED_PATTERNS)


def package_project(root: Path, output: Path, max_bytes: int = MAX_BYTES) -> dict:
    root, output = root.resolve(), output.resolve()
    if output.suffix.lower() != ".zip":
        raise ValueError("Output must have a .zip extension")
    if max_bytes <= 0:
        raise ValueError("Size limit must be positive")
    # Confirm the root before collecting files; do not silently package a parent repo.
    if Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve() != root:
        raise ValueError("Source directory must be the Git repository root")
    commit = git(root, "rev-parse", "HEAD").strip()
    dirty = bool(git(root, "status", "--porcelain", "--untracked-files=normal").strip())
    candidates = sorted(set(git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""})
    files = []
    for name in candidates:
        if excluded(name) or name == MANIFEST:
            continue
        path = root / name
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != root):
            raise ValueError(f"Symbolic links are not packaged: {name}")
        if not path.exists():  # Locally deleted tracked files.
            continue
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Unsupported source entry: {name}")
        files.append((name, path))
    if not files:
        raise ValueError("No source files to package")
    manifest = {
        "sourceCommit": commit,
        "workingTreeDirty": dirty,
        "source": "working tree (tracked and non-ignored files)",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "fileCount": len(files),
        "maxBytes": max_bytes,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, path in files:
                content = path.read_bytes()
                if SECRET.search(content):
                    raise ValueError(f"Possible embedded credential; inspect before packaging: {name}")
                archive.writestr(name, content)
            archive.writestr(MANIFEST, json.dumps(manifest, indent=2) + "\n")
        size = temporary.stat().st_size
        if size > max_bytes:
            raise ValueError(f"Archive is {size:,} bytes; limit is {max_bytes:,} bytes. No ZIP published.")
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None or len(archive.namelist()) != len(files) + 1:
                raise ValueError("ZIP integrity verification failed")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return {**manifest, "archive": str(output), "sizeBytes": size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("dist/diamond-dogs-source.zip"))
    args = parser.parse_args()
    try:
        result = package_project(Path(__file__).resolve().parents[1], args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Packaging failed: {exc}\n")
    print(f"ZIP: {result['archive']}")
    print(f"Size: {result['sizeBytes']:,} / {MAX_BYTES:,} bytes ({result['sizeBytes'] / 1_000_000:.2f} MB)")
    print(f"Source commit: {result['sourceCommit']}")
    print(f"Uncommitted changes included: {result['workingTreeDirty']}")
    print("ZIP integrity: verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
