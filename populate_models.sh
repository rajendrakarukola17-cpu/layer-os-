#!/usr/bin/env bash
set -euo pipefail
# Run on a networked host (sandbox cannot reach huggingface.co).
# Requires: git-lfs installed, HF access.
#
# Honest verification status: every manifest entry is currently UNPINNED
# (no trusted SHA-256 recorded), so the default --all --verify-sha run
# FAILS CLOSED and downloads nothing. That is deliberate. To fetch anyway
# and merely record the computed hashes for later pinning, pass the
# explicit opt-in, e.g.:
#   ./populate_models.sh --all --verify-sha --allow-unpinned
# Any arguments you pass are forwarded verbatim to download_models
# (--gear0 / --main-brain / --specialists / --all / --only NAME ...).
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"
export PYTHONPATH="$REPO_ROOT/macubuntu/features/celina${PYTHONPATH:+:$PYTHONPATH}"
if [[ $# -eq 0 ]]; then
  echo "populate_models: defaulting to --all --verify-sha (fails closed while hashes are unpinned;" >&2
  echo "populate_models: pass --allow-unpinned explicitly to accept unverified hashes)." >&2
  python3 -m celina_pkg.download_models --all --verify-sha
else
  python3 -m celina_pkg.download_models "$@"
fi
echo "Model downloader finished; the destination may be set by --models-dir or CELINA_MODELS_DIR."
echo "Model presence alone does not prove provenance or runtime readiness."
echo "Check model integrity and runtime compatibility before relying on a backend."
