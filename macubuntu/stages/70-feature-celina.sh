#!/usr/bin/env bash
# ============================================================================
# Stage 70: Built-In Feature — Celina AI (Siri / Apple Intelligence Subsystem)
# ============================================================================
set -Eeuo pipefail
REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck source=../core/common.sh
source "$REPO_DIR/core/common.sh"
init_defaults

section "[70] Built-In Feature: Celina AI (${CELINA_NAME} / ${CELINA_NICKNAME} | ENABLE_CELINA=$ENABLE_CELINA)"

# P0-5: ENABLE_CELINA=false must exit at TOP — zero $HOME or systemd mutations
if ! is_true "$ENABLE_CELINA"; then
    echo "    Skipping built-in Celina feature (ENABLE_CELINA=false)."
    exit 0
fi

# Stop before provisioning or model pulls if the package upgrade needs review.
# The standalone installer repeats this check; neither check is a lock.
bash "$REPO_DIR/features/celina/install.sh" --check-upgrade
init_runtime_state

# The installed Celina runtime is the only trustworthy source for the tag it is
# actually configured to use. Prints "<python>\n<app-dir>", or nothing on a
# fresh install. Supports both the legacy app/venv layout and the managed
# `current -> releases/<id>` layout.
celina_installed_paths() {
    local root="${HOME}/.local/share/celina" gen=""
    if [[ -d "$root/app/celina_pkg" && -x "$root/venv/bin/python" ]]; then
        printf '%s\n%s\n' "$root/venv/bin/python" "$root/app"
        return 0
    fi
    if [[ -L "$root/current" ]]; then
        gen="$(readlink -f "$root/current" 2>/dev/null || true)"
        if [[ -n "$gen" && -d "$gen/app/celina_pkg" && -x "$gen/venv/bin/python" ]]; then
            printf '%s\n%s\n' "$gen/venv/bin/python" "$gen/app"
            return 0
        fi
    fi
    return 1
}

# --- Hardware-scaled Celina slice + model selection (hardware.json driven) ---
if [[ -f /etc/macubuntu/hardware.json ]] && command -v jq >/dev/null 2>&1; then
    HW_TIER="$(jq -r '.tier // "balanced"' /etc/macubuntu/hardware.json)"
    HW_RAM_TIER="$(jq -r '.ram_tier // ""' /etc/macubuntu/hardware.json)"
    HW_RAM_MB="$(jq -r '.ram_mb // 0' /etc/macubuntu/hardware.json)"
    HW_VRAM_MB="$(jq -r '.vram_mb // 0' /etc/macubuntu/hardware.json)"
else
    HW_TIER="balanced"
    HW_RAM_MB="$(detect_ram_total_mb 2>/dev/null || echo 8192)"
    HW_VRAM_MB=0
fi

case "$HW_TIER" in
    lite)
        CELINA_MODEL="qwen3:1.7b"
        SLICE_HIGH="3G"; SLICE_MAX="4G"
        SLICE_CPU="40"; SLICE_IO="40"
        echo "    📋 Lite hardware — Celina model: $CELINA_MODEL (1.7B), slice: MemoryHigh=3G MemoryMax=4G"
        ;;
    balanced)
        CELINA_MODEL="qwen3:4b"
        SLICE_HIGH="7G"; SLICE_MAX="9G"
        SLICE_CPU="40"; SLICE_IO="40"
        echo "    📋 Balanced hardware — Celina model: $CELINA_MODEL (4B), slice: MemoryHigh=7G MemoryMax=9G"
        ;;
    workstation)
        CELINA_MODEL="qwen3.5:9b"
        SLICE_HIGH="16G"; SLICE_MAX="22G"
        SLICE_CPU="40"; SLICE_IO="40"
        echo "    📋 Workstation hardware — Celina model: $CELINA_MODEL (9B), slice: MemoryHigh=16G MemoryMax=22G"
        ;;
    *)
        CELINA_MODEL="qwen3:4b"
        SLICE_HIGH="7G"; SLICE_MAX="9G"
        SLICE_CPU="40"; SLICE_IO="40"
        echo "    📋 Unknown hardware — Celina model: $CELINA_MODEL (4B), slice: MemoryHigh=7G MemoryMax=9G"
        ;;
esac

# Parse profile-based slice ceilings if available; do not execute profile shell code.
# Hardware profiles are named by RAM tier (8gb/16gb/32gb), not by the legacy
# lite/balanced/workstation tier — loading by HW_TIER silently never matched
# (guest stage-24: slice written 3G/4G/40 vs profile 3500M/4200M/35).
# HW_RAM_TIER is only set by stages that load hardware.json themselves;
# fall back to reading it here so the slice gets the profile ceilings.
SLICE_PROFILE="${HW_RAM_TIER:-}"
if [[ -z "$SLICE_PROFILE" && -f /etc/macubuntu/hardware.json ]] && command -v jq >/dev/null 2>&1; then
    SLICE_PROFILE="$(jq -r '.ram_tier // empty' /etc/macubuntu/hardware.json 2>/dev/null || true)"
fi
if [[ -z "$SLICE_PROFILE" || ! -f "$REPO_DIR/profiles/${SLICE_PROFILE}.env" ]]; then
    SLICE_PROFILE="$HW_TIER"
fi
if [[ -f "$REPO_DIR/profiles/${SLICE_PROFILE}.env" ]]; then
    load_hardware_profile "$REPO_DIR/profiles/${SLICE_PROFILE}.env"
    SLICE_HIGH="${CELINA_SLICE_HIGH:-$SLICE_HIGH}"
    SLICE_MAX="${CELINA_SLICE_MAX:-$SLICE_MAX}"
    SLICE_CPU="${CELINA_CPU_WEIGHT:-$SLICE_CPU}"
    SLICE_IO="${CELINA_IO_WEIGHT:-$SLICE_IO}"
fi

# Write hardware-scaled celina-ai.slice for user systemd (Celina AI runtime guard)
if [[ "$DRY_RUN" == "1" ]]; then
    echo "  [dry-run] would write ~/.config/systemd/user/celina-ai.slice (MemoryHigh=$SLICE_HIGH MemoryMax=$SLICE_MAX)"
else
    cat <<SLICEEOF | write_user_file "${HOME}/.config/systemd/user/celina-ai.slice" 644
[Unit]
Description=Hardware-scaled Celina AI resource guard (tier=$HW_TIER)
Documentation=file:///usr/share/macubuntu/ARCHITECTURE.md

[Slice]
CPUWeight=${SLICE_CPU}
IOWeight=${SLICE_IO}
CPUQuota=200%
MemoryHigh=${SLICE_HIGH}
MemoryMax=${SLICE_MAX}
MemorySwapMax=2G
ManagedOOMMemoryPressure=kill
SLICEEOF
    if run_as_user systemctl --user daemon-reload 2>/dev/null; then
        echo "      ✅ ~/.config/systemd/user/celina-ai.slice written (tier=$HW_TIER)"
    else
        record_warn "celina-ai.slice user unit written but 'systemctl --user daemon-reload' failed — Celina tier resource limits are not active until the next session"
    fi
fi

# Generate llama-server router preset (~/.config/celina/models.ini). The
# generator existed with no installer caller (guest verify: models.ini
# never deployed); stage 70 is its designated home.
if [[ "$DRY_RUN" == "1" ]]; then
    echo "  [dry-run] would generate ~/.config/celina/models.ini (preset_generator)"
else
    run env PYTHONPATH="$REPO_DIR/features/celina" python3 -c "from celina_pkg.llm.preset_generator import generate_router_preset; generate_router_preset()" \
        || record_warn "models.ini generation failed (see output above)"
fi

# --- XDG-compliant Celina directory provisioning (hardware-adaptive, 0700 private) ---
step "Provisioning XDG-compliant Celina directories (0700 private)..."
CELINA_PRIVATE_DIRS=(
    "${HOME}/.config/celina"
    "${HOME}/.local/share/celina"
    "${HOME}/.local/share/celina/skills/verified"
    "${HOME}/.local/share/celina/skills/quarantine"
    "${HOME}/.local/share/celina/vault"
    "${HOME}/.local/state/celina/audit"
    "${HOME}/.local/state/celina/checkpoints"
    "${HOME}/.local/state/celina/logs"
    "${HOME}/.cache/celina/models"
)
if [[ "$DRY_RUN" == "1" ]]; then
    echo "      [dry-run] would create ${#CELINA_PRIVATE_DIRS[@]} private XDG directories (0700)"
    RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    echo "      [dry-run] would create $RUNTIME_DIR/celina (0700)"
else
    RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    for dir in "${CELINA_PRIVATE_DIRS[@]}"; do
        ensure_private_dir "$dir"
    done
    # Runtime dir under XDG_RUNTIME_DIR (skip if parent doesn't exist)
    if [[ -d "$RUNTIME_DIR" ]]; then
        ensure_private_dir "$RUNTIME_DIR/celina"
    fi
    # chattr +C (nodatacow) on model cache if on btrfs
    if [[ -d "${HOME}/.cache/celina/models" ]] && command -v chattr >/dev/null 2>&1; then
        chattr +C "${HOME}/.cache/celina/models" 2>/dev/null || true
    fi
    echo "      ✅ XDG directories provisioned (0700 private)"
fi

# Install the core app/venv before trying optional voice packages or model pulls.
# The standalone installer is still nontransactional; earlier stage changes
# (e.g. the slice and directories above) are not rolled back on failure.
if [[ "$DRY_RUN" == "1" ]]; then
    PYTHONPATH="$REPO_DIR/features/celina" bash "$REPO_DIR/features/celina/install.sh" --dry-run
else
    PYTHONPATH="$REPO_DIR/features/celina" bash "$REPO_DIR/features/celina/install.sh"
fi

# Use the same stable advisory lock as the standalone installer while touching
# its venv. The subshell retains the descriptor until pip exits; it releases
# automatically on ordinary exit. The gap between core install and this step is
# intentional: reacquire nonblocking, or skip the optional install with warning.
# This does not stop services or non-cooperating writers.
install_voice_dependencies_with_lock() (
    local lock_dir="$HOME/.local/share/celina" lock_file="$HOME/.local/share/celina/.install.lock"
    local lock_fd old_umask variable venv="$HOME/.local/share/celina/venv" current="$HOME/.local/share/celina/current"
    if ! command -v flock >/dev/null 2>&1; then
        echo "Voice install lock unavailable: flock not found" >&2
        return 1
    fi
    if [[ ! -d "$lock_dir" || -L "$lock_dir" || -L "$lock_file" || ( -e "$lock_file" && ! -f "$lock_file" ) ]]; then
        echo "Voice install lock path invalid: $lock_file" >&2
        return 1
    fi
    old_umask="$(umask)"
    umask 077
    if ! exec {lock_fd}>>"$lock_file"; then
        echo "Voice install lock cannot be opened: $lock_file" >&2
        return 1
    fi
    umask "$old_umask"
    if ! flock -n "$lock_fd"; then
        echo "Voice install lock is busy or unavailable: $lock_file" >&2
        return 1
    fi
    if [[ -e "$lock_dir/.install-transaction.json" || -L "$lock_dir/.install-transaction.json" ]]; then
        echo "Interrupted Celina installation requires review before voice pip" >&2
        return 1
    fi
    if [[ -e "$current" || -L "$current" ]]; then
        echo "Managed Celina layout is not supported by the voice pip installer" >&2
        return 1
    fi
    if [[ -L "$venv" || ! -d "$venv" || -L "$venv/bin" || ! -d "$venv/bin" || -L "$venv/pyvenv.cfg" || ! -f "$venv/pyvenv.cfg" || ! -x "$venv/bin/python" ]]; then
        echo "Voice install venv layout is missing or unsafe: $venv" >&2
        return 1
    fi
    # As with the standalone installer, ignore inherited pip/Python redirects.
    # This may disable custom indexes and does not make pip transactional.
    for variable in ${!PIP_@}; do unset "$variable"; done
    unset PYTHONHOME PYTHONPATH PYTHONUSERBASE VIRTUAL_ENV
    export PYTHONNOUSERSITE=1 PIP_CONFIG_FILE=/dev/null PIP_NO_INPUT=1 PIP_DISABLE_PIP_VERSION_CHECK=1
    if ! "$venv/bin/python" -I -c \
        'import os,sys; assert os.path.samefile(sys.prefix, sys.argv[1]), "incorrect venv prefix"' "$venv"; then
        echo "Voice interpreter reports an incorrect venv prefix; pip not run" >&2
        return 1
    fi
    "$venv/bin/python" -m pip install "$@"
)

# --- Voice pipeline upgrade: Kokoro-82M TTS + parakeet-rs ASR + Silero VAD ---
# Full-duplex local voice with conversational turn-taking & barge-in
# (replaces batch Whisper + Piper TTS for Jarvis-like live partner feel)
#
# PROPOSAL-ONLY: the voice extras below (kokoro-onnx openwakeword
# parakeet-rs silero-vad onnxruntime) are NOT in requirements.lock and are
# installed from PyPI without hashes. Keep this disabled until they are
# pinned and hash-locked; "installed" here does not mean "verified".
if is_true "$ENABLE_VOICE_PIPELINE_UPGRADE"; then
    step "Deploying full-duplex voice pipeline (Kokoro-82M TTS + parakeet-rs ASR + Silero VAD)..."
    if [[ "$DRY_RUN" == "1" ]]; then
        echo "      [dry-run] pip install into Celina venv: kokoro-onnx openwakeword parakeet-rs silero-vad onnxruntime"
        echo "      [dry-run] check for local Kokoro model files; no model is downloaded here"
        echo "      [dry-run] voice runtime compatibility still requires verification"
    else
        VOICE_DIR="$HOME/.local/share/celina/voice"
        ensure_private_dir "$VOICE_DIR"
        # Install voice pipeline Python dependencies into Celina venv (never bare system pip3)
        CELINA_VENV_PYTHON="$HOME/.local/share/celina/venv/bin/python"
        if [[ -x "$CELINA_VENV_PYTHON" ]]; then
            if ! install_voice_dependencies_with_lock kokoro-onnx openwakeword parakeet-rs silero-vad onnxruntime; then
                record_warn "Voice dependency installation failed or installer lock was unavailable; voice runtime is not verified"
            fi
        else
            record_warn "Celina venv interpreter not found; optional voice dependencies skipped"
        fi
        # Check local Kokoro files; this stage does not download the model.
        if [[ ! -f "$VOICE_DIR/kokoro-v0_19.onnx" ]]; then
            echo "      ℹ️  Kokoro-82M model not found — download from https://github.com/thewh1tespider/kokoro-onnx"
            echo "      ℹ️  Place kokoro-v0_19.onnx + voices/ in $VOICE_DIR/"
        else
            echo "      ✅ Kokoro-82M model already present"
        fi
        echo "      ℹ️  Voice dependencies were attempted; model and runtime readiness are not verified."
    fi
else
    echo "    ℹ️  Voice pipeline upgrade skipped (ENABLE_VOICE_PIPELINE_UPGRADE=false)"
fi

# --- Ollama model pull: explicit selection > CELINA_LOCAL_MODEL > configured > hardware ---
# Resolve the configured tag *after* install.sh has had a chance to create the
# venv/env: on a fresh install the env file (and its CELINA_LOCAL_MODEL) does not
# exist earlier, and pulling a hardware default that the runtime will never use
# is exactly the model-consistency bug this ordering avoids. The hardware table
# remains only a default when nothing is configured.
CELINA_PY=""
CELINA_APP=""
CONFIGURED_MODEL=""
if _celina_paths="$(celina_installed_paths)"; then
    CELINA_PY="$(sed -n '1p' <<< "$_celina_paths")"
    CELINA_APP="$(sed -n '2p' <<< "$_celina_paths")"
    CONFIGURED_MODEL="$(env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE \
        "$CELINA_PY" -I -c \
        'import sys; sys.path.insert(0, sys.argv[1]); from celina_pkg import config; print(config.LOCAL_MODEL)' \
        "$CELINA_APP" 2>/dev/null | tr -d '\r\n' || true)"
fi
if [[ -n "$CONFIGURED_MODEL" ]]; then
    if [[ "$CONFIGURED_MODEL" != "$CELINA_MODEL" ]]; then
        echo "    📋 Installed Celina is configured for $CONFIGURED_MODEL (hardware default: $CELINA_MODEL)"
    fi
    CELINA_MODEL="$CONFIGURED_MODEL"
fi

EXPLICIT_MODEL=""
if [[ -n "${OLLAMA_MODEL:-}" && "${OLLAMA_MODEL}" != "auto" ]]; then
    EXPLICIT_MODEL="$OLLAMA_MODEL"
fi
if [[ -n "${CELINA_LOCAL_MODEL:-}" ]]; then
    if [[ -n "$CONFIGURED_MODEL" && "$CELINA_LOCAL_MODEL" != "$CONFIGURED_MODEL" ]]; then
        record_warn "CELINA_LOCAL_MODEL=$CELINA_LOCAL_MODEL conflicts with installed config $CONFIGURED_MODEL"
    fi
    if [[ -z "$EXPLICIT_MODEL" ]]; then
        EXPLICIT_MODEL="$CELINA_LOCAL_MODEL"
    fi
fi
if [[ -n "$EXPLICIT_MODEL" && -n "$CONFIGURED_MODEL" && "$EXPLICIT_MODEL" != "$CONFIGURED_MODEL" ]]; then
    echo "    ⚠️  Requested model $EXPLICIT_MODEL differs from configured $CONFIGURED_MODEL; it is persisted only after a successful pull + digest"
fi
FINAL_OLLAMA_MODEL="${EXPLICIT_MODEL:-$CELINA_MODEL}"

if [[ "$DRY_RUN" == "1" ]]; then
    echo "  [dry-run] ollama pull ${FINAL_OLLAMA_MODEL} (configured: ${CONFIGURED_MODEL:-none}, hardware default: ${CELINA_MODEL})"
    if [[ -n "$EXPLICIT_MODEL" && "$EXPLICIT_MODEL" != "$CONFIGURED_MODEL" ]]; then
        echo "  [dry-run] would persist CELINA_LOCAL_MODEL=$EXPLICIT_MODEL only after a successful pull + digest"
    fi
elif [[ -n "$FINAL_OLLAMA_MODEL" && "$FINAL_OLLAMA_MODEL" != "auto" ]]; then
    echo "  [real] ollama pull ${FINAL_OLLAMA_MODEL}"
    # 9>&- : do not let the long-running pull inherit the installer lock fd
    # (guest stage-24: orphaned pull kept the flock, blocking the next run).
    if command -v ollama >/dev/null 2>&1 && ollama pull "${FINAL_OLLAMA_MODEL}" 9>&-; then
        # Record a digest only after a successful pull. A reported digest is not
        # independent provenance or proof that the model runs on this machine.
        DIGESTS_FILE="$HOME/.config/celina/model-digests.sha256"
        # `ollama show` has no "digest:" line in current releases; the
        # weights blob in --modelfile is the stable identity, and it is the
        # same value stage 99 re-derives when verifying.
        DIGEST="$(ollama show "${FINAL_OLLAMA_MODEL}" --modelfile 2>/dev/null \
            | grep -oE 'sha256-[0-9a-f]{64}' | head -n1 || true)"
        if [[ -n "$DIGEST" ]]; then
            ensure_private_dir "$HOME/.config/celina"
            # Replace this tag's entry, keep every other tag's record.
            {
                if [[ -f "$DIGESTS_FILE" ]]; then
                    awk -v m="$FINAL_OLLAMA_MODEL" 'NF >= 2 && $2 != m' "$DIGESTS_FILE" || true
                fi
                printf '%s  %s\n' "$DIGEST" "$FINAL_OLLAMA_MODEL"
            } | write_user_file "$DIGESTS_FILE" 600
            echo "      ✅ Recorded model digest to $DIGESTS_FILE (0600)"
            # Persist an explicit selection only now that weights and digest
            # are both known-good. A failed pull leaves the old tag active.
            if [[ -n "$EXPLICIT_MODEL" && "$EXPLICIT_MODEL" != "$CONFIGURED_MODEL" && -n "$CELINA_PY" ]]; then
                if env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE \
                    "$CELINA_PY" -I -c \
                    'import sys; sys.path.insert(0, sys.argv[1]); from celina_pkg import config; config.set_local_model(sys.argv[2])' \
                    "$CELINA_APP" "$FINAL_OLLAMA_MODEL" >/dev/null 2>&1; then
                    echo "      ✅ Active local model persisted: $FINAL_OLLAMA_MODEL"
                else
                    record_warn "Could not persist model selection $FINAL_OLLAMA_MODEL; runtime keeps its previous tag"
                fi
            fi
        else
            record_warn "Ollama pull completed but no model digest was available for ${FINAL_OLLAMA_MODEL}; previous selection left unchanged"
        fi
    else
        record_warn "Ollama model pull failed or Ollama is unavailable: ${FINAL_OLLAMA_MODEL}; previous selection left unchanged"
    fi
fi
