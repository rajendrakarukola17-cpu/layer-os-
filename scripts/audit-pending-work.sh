#!/usr/bin/env bash
# Repository-wide pending-work scan (adapted from the hardening brief).
set -euo pipefail

PRUNE=(-path './.git' -o -path './node_modules' -o -path './target' -o
       -path '*/__pycache__' -o -path '*/.mypy_cache' -o -path '*/.pytest_cache' -o
       -path '*/venv' -o -path '*/.venv' -o -path './models')

echo "=== Repository files ==="
find . \( "${PRUNE[@]}" \) -prune -o -type f -print | sort

echo
echo "=== TODO/FIXME/XXX/HACK markers ==="
grep -RInE \
  --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=target \
  --exclude-dir=__pycache__ --exclude-dir=.mypy_cache --exclude-dir=.pytest_cache \
  --exclude='*.lock' \
  -E 'TODO|FIXME|XXX|HACK|WIP|TBD|TO[[:space:]]*DO|not implemented|not yet implemented|coming soon|future work|pending|upcoming work|known issue|known limitation|deferred|placeholder|stub' \
  . || true

echo
echo "=== Documentation files ==="
find . \( "${PRUNE[@]}" \) -prune -o -type f \( \
    -iname '*.md' -o -iname '*.mdx' -o -iname '*.rst' -o -iname '*.txt' -o \
    -iname 'CHANGELOG*' -o -iname 'ROADMAP*' \) -print | sort

echo
echo "=== Empty or suspicious implementation files ==="
find . \( "${PRUNE[@]}" \) -prune -o -type f \( \
    -name '*.py' -o -name '*.sh' -o -name '*.rs' -o -name '*.c' -o -name '*.h' \) \
    -size -1k -print

echo
echo "=== Test files ==="
find . \( "${PRUNE[@]}" \) -prune -o -type f \( -iname '*test*' -o -iname '*spec*' \) -print | sort

echo
echo "=== Build and project configuration ==="
find . \( "${PRUNE[@]}" \) -prune -o -type f \( \
    -name 'pyproject.toml' -o -name 'requirements*.txt' -o -name 'Cargo.toml' -o \
    -name 'Makefile' -o -name 'Dockerfile' -o -name '*.service' -o \
    -name '*.slice' -o -name 'features.registry.json' \) -print | sort
