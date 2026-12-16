#!/usr/bin/env bash
# The legacy standalone tar.gz update format is not a validated upgrade path.
# This does not affect the separate signed .mubundle builder.
set -uo pipefail

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
    printf '%s\n' \
        'Legacy standalone update bundle building is disabled pending a reviewed,' \
        'coordinated upgrade and recovery mechanism. No archive or preview is created.' \
        'Existing archives are unchanged and may contain older unsafe update scripts.' \
        'See the current project README and update patch notes.'
    exit 0
fi

printf '%s\n' '[celina-update] ERROR: legacy standalone update bundle building is disabled; no archive was created or modified. Existing archives may still contain older scripts; review the current documentation.' >&2
exit 1
