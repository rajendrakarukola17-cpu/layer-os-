#!/usr/bin/env bash
# Legacy standalone update, cleanup and rollback are deliberately unavailable.
# This is not the separate signed .mubundle workflow.
# Prior copies of this script and already-built archives are not affected.
set -uo pipefail

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
    printf '%s\n' \
        'Legacy standalone update is disabled pending a reviewed, coordinated upgrade' \
        'and recovery mechanism. Apply, cleanup, rollback, model upgrade and dry-run' \
        'are unavailable. No installation or preview is performed by this script.' \
        'Existing downloaded bundles may contain an older unsafe script and are not' \
        'fixed by this change. See the current project README and update patch notes.'
    exit 0
fi

printf '%s\n' '[celina-update] ERROR: legacy standalone update is disabled; no apply, cleanup, rollback, model upgrade or preview was performed. Existing bundles may still contain older scripts; review the current documentation.' >&2
exit 1
