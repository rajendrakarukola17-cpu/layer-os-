# Configuration

Celina has one loader and one precedence order. Do not add a second config file.

## Precedence

`celina_pkg/config.py` resolves every setting in this order:

1. **Process environment** (`os.environ`, highest priority)
2. **`~/.config/celina/env`** (mode 0600; the user settings file)
3. **`~/.config/celina/neural-schema.json`** (structured policy/behaviour)
4. **Built-in defaults** (in `config.py`)

The env file is created from `macubuntu/features/celina/config/env.template`
and is never overwritten on upgrade. `neural-schema.json` ships from
`macubuntu/features/celina/config/neural-schema.json`.

## Where to change what

| Want to change | Use |
| --- | --- |
| A supported runtime setting | `python -m celina_pkg.control set KEY VALUE` (validated, atomic, 0600) |
| See every allowed key | `python -m celina_pkg.control list` |
| Check the env file for typos | `python -m celina_pkg.control validate` |
| A secret/API key | `~/.config/celina/env` or `~/.ai-env` (0600); never commit or paste into chat |
| Policy/routing tables | `~/.config/celina/neural-schema.json` |
| A new setting | add it to `control.SCHEMA` **and** `config.py`, with a default-off gate if experimental |

`control.py` is the allowlist: it rejects unknown keys, out-of-range numbers and
malformed values before anything is written.

## Defaults policy

Experimental features default **off** and are listed with their enable
settings in [`EXPERIMENTAL.md`](EXPERIMENTAL.md). The machine-readable policy
lives in `celina_pkg/feature_registry.py`, and a test enforces that no
experimental feature defaults on.

## Secrets

Secrets are read at call time from config/env and are never returned by status
commands. `control._display()` prints `(set)` for `*_API_KEY` values, and
`control export` masks them. Do not commit `.env`, `~/.config/celina/env`, or
any model/provider credential.

## Model paths

- `CELINA_MODELS_DIR` names the weight directory directly.
- Otherwise weights resolve under `<CELINA_MODEL_ROOT or repository root>/models`.

See [`MODEL_HEALTH.md`](../MODEL_HEALTH.md) and
[`PHASE1_MODEL_PATHS.md`](PHASE1_MODEL_PATHS.md).
