# Model diagnostics (initial control-centre foundation)

Run `./install.sh --doctor --models-fast` from `macubuntu/`, or
`ops/bin/health_check.sh --models-fast` for the ops gate. For JSON, use
`PYTHONPATH=features/celina python3 -m celina_pkg.model_health --json`
(or `python3 -m celina_pkg model-health --json` from an installed runtime).
Check a single inventory entry with a repeatable `--model NAME`
(`--model NAME --model OTHER`).

Weights are resolved under `CELINA_MODELS_DIR` when it is set. Otherwise the
directory is `<CELINA_MODEL_ROOT or repository root>/models`; set
`CELINA_MODEL_ROOT` to override the repository root containing `models/`.
`SHA256SUMS.gear0` is read from the same weight directory. The check reads
complete files and can take considerable time for large models.

The inventory covers specialist model paths, Main Brain tiers, Gear 0.5
workers and downloader manifest entries. Entries without a file of their own
are omitted; several roles may refer to the same file. Approximate download
sizes are not exact file sizes, so only non-empty size is checked. An absent
expected hash is reported as unverified, not healthy. A matching local
`SHA256SUMS.gear0` detects drift but is not authenticated; signed manifest
entries or pinned download hashes are distinguished from local records. The
existing model loader's fail-closed signature verification remains unchanged.
The production signing key is not currently provisioned.

`--benchmark` requests a load/inference check, but benchmarking and SQLite
caching are **not implemented**; it reports that limitation and fails rather
than claiming a load succeeded. Integrity and inference are separate results:
a healthy file check says nothing about whether the model loads or answers, so
`load_ok` stays empty and a requested benchmark fails closed. No GGUF parser is
run by the fast check.

`celina_pkg.events` is a bounded, best-effort in-process event bus. It
emits selected router stages, route metadata and completions; events can be
dropped when subscribers are slow. A background writer mirrors events to a
rotating JSONL file for cross-process `celina tail -f` (or
`python -m celina_pkg tail -f`). It is not an SSE endpoint or a guaranteed
audit log. Consumers of the in-process queue must subscribe from a running
asyncio loop and call `unsubscribe` on disconnect. Not every router return
path emits a completion yet. External changes to a service manager's
environment do not modify an already-running process; the existing
per-request environment reads alone do not provide remote configuration reload.
