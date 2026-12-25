#!/usr/bin/env python3
"""Extract pending-work markers from every documentation file.

Adapted from the hardening brief: same marker set, but it skips this repo's
heavy/generated directories and writes a JSON report next to the caller.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(".")
SKIP_DIRS = {
    ".git",
    "node_modules",
    "target",
    "dist",
    "build",
    ".next",
    "coverage",
    "vendor",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".opencode",
    ".specify",
    "venv",
    ".venv",
    "models",
}

MARKERS = re.compile(
    r"\b("
    r"todo|fixme|xxx|hack|wip|tbd|pending|upcoming|future work|"
    r"not implemented|not yet implemented|coming soon|known issue|"
    r"known limitation|deferred|placeholder|stub|planned|follow[- ]up"
    r")\b",
    re.IGNORECASE,
)

DOC_EXTENSIONS = {".md", ".mdx", ".rst", ".txt", ".adoc", ".markdown"}

results = []
for path in ROOT.rglob("*"):
    if not path.is_file():
        continue
    if any(part in SKIP_DIRS for part in path.parts):
        continue
    if path.suffix.lower() not in DOC_EXTENSIONS:
        continue
    if path.name in {"pending-work-audit.txt", "pending-doc-findings.json"}:
        continue
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        results.append({"file": str(path), "error": str(exc)})
        continue
    lines = text.splitlines()
    for index, line in enumerate(lines, start=1):
        if MARKERS.search(line):
            start = max(0, index - 3)
            end = min(len(lines), index + 3)
            results.append(
                {
                    "file": str(path),
                    "line": index,
                    "text": line.strip(),
                    "context": lines[start:end],
                }
            )

Path("pending-doc-findings.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
for result in results:
    print(f"{result['file']}:{result.get('line', '?')}: {result.get('text', result.get('error'))}")
print(f"\nFound {len(results)} documentation findings.")
