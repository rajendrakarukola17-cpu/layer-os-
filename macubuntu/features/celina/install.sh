#!/usr/bin/env bash
#
# Celina v4.4 — Installer
# Installs Celina into a Python venv, creates systemd services and helper scripts.
# Usage: bash install.sh [--fail-fast] [--dry-run]
#
set -uo pipefail

CELINA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CELINA_DIR}/.."
CELINA_VENV="${HOME}/.local/share/celina/venv"
CELINA_BIN="${HOME}/.local/bin"
# shellcheck disable=SC2034  # documents the source layout; kept for operators
CELINA_PKG="${CELINA_DIR}/celina_pkg"
CELINA_APP="${HOME}/.local/share/celina/app"
CELINA_CONFIG_DIR="${HOME}/.config/celina"

FAIL_FAST=false
DRY_RUN="${DRY_RUN:-false}"
CHECK_UPGRADE_ONLY=false
RECOVER_EARLY_ONLY=false
INSPECT_INTERRUPTED_ONLY=false
FAILURES=0

for arg in "$@"; do
    case "$arg" in
        --fail-fast) FAIL_FAST=true ;;
        --dry-run) DRY_RUN=true ;;
        --check-upgrade) CHECK_UPGRADE_ONLY=true ;;
        --recover-early-upgrade) RECOVER_EARLY_ONLY=true ;;
        --inspect-interrupted-upgrade) INSPECT_INTERRUPTED_ONLY=true ;;
        --help|-h)
            echo "Usage: $0 [--fail-fast] [--dry-run] [--check-upgrade] [--recover-early-upgrade] [--inspect-interrupted-upgrade]"
            echo "  --fail-fast     Stop on first error (default: continue on error)"
            echo "  --dry-run       Preview changes without applying"
            echo "  --check-upgrade Check layout and dependency inputs without installing"
            echo "  --recover-early-upgrade Recover a bounded interrupted venv change after operator review"
            echo "  --inspect-interrupted-upgrade Report interruption state read-only (advisory)"
            exit 0
            ;;
    esac
done

log()  { echo "[celina-install] $*"; }
REQUIRED_FAILURES=()
OPTIONAL_WARNINGS=()
fail() { echo "[celina-install] ERROR: $*" >&2; FAILURES=$((FAILURES + 1)); REQUIRED_FAILURES+=("$*"); if [ "$FAIL_FAST" = true ]; then exit 1; fi; }
warn_optional() { echo "[celina-install] WARN (optional): $*" >&2; OPTIONAL_WARNINGS+=("$*"); }

# is_true() fallback for standalone mode (when not sourced from core/common.sh)
if ! declare -f is_true >/dev/null 2>&1; then
    is_true() {
        case "$1" in
            true|True|TRUE|1|yes|Yes|YES) return 0 ;;
            *) return 1 ;;
        esac
    }
fi

run() {
    if [ "$DRY_RUN" = true ]; then
        echo "[dry-run] $*"
        return 0
    fi
    "$@"
}

# Do not let inherited Python/pip settings silently redirect environment
# creation, installs or validation. This does not make an in-place update
# atomic. Custom indexes/config supplied through PIP_* are not inherited.
run_isolated_build() (
    local variable
    for variable in ${!PIP_@}; do
        unset "$variable"
    done
    unset PYTHONHOME PYTHONPATH PYTHONUSERBASE VIRTUAL_ENV
    export PYTHONNOUSERSITE=1 PIP_CONFIG_FILE=/dev/null PIP_NO_INPUT=1 PIP_DISABLE_PIP_VERSION_CHECK=1
    run "$@"
)

# Inspection opens an existing lock read-only; it does not create paths or
# invoke installer preflight. Its report is advisory, not proof of quiescence.
if [ "$INSPECT_INTERRUPTED_ONLY" = true ]; then
    if [ "$RECOVER_EARLY_ONLY" = true ] || [ "$CHECK_UPGRADE_ONLY" = true ] || is_true "$DRY_RUN"; then
        echo "[celina-install] ERROR: inspection cannot be combined with other modes" >&2
        exit 2
    fi
    if [[ ! -f "${CELINA_DIR}/install_transaction.py" || -L "${CELINA_DIR}/install_transaction.py" ]]; then
        echo "[celina-install] ERROR: inspection helper is unavailable or unsafe" >&2
        exit 1
    fi
    env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" inspect "${HOME}/.local/share/celina"
    exit $?
fi

# Explicit recovery is narrowly scoped and never infers that advisory locks
# prove all services, children or direct writers have stopped.
if [ "$RECOVER_EARLY_ONLY" = true ]; then
    if is_true "$DRY_RUN" || [ "$CHECK_UPGRADE_ONLY" = true ]; then
        echo "[celina-install] ERROR: recovery cannot be combined with dry-run or check-upgrade" >&2
        exit 2
    fi
    RECOVERY_ROOT="${HOME}/.local/share/celina"
    RECOVERY_LOCK="${RECOVERY_ROOT}/.install.lock"
    if [[ -L "$RECOVERY_ROOT" || ! -d "$RECOVERY_ROOT" || "$RECOVERY_ROOT" == *:* || ! -f "${CELINA_DIR}/install_transaction.py" || -L "${CELINA_DIR}/install_transaction.py" ]]; then
        echo "[celina-install] ERROR: recovery root or helper is invalid" >&2
        exit 1
    fi
    if [[ ! -e "${RECOVERY_ROOT}/.install-transaction.json" && ! -L "${RECOVERY_ROOT}/.install-transaction.json" ]]; then
        echo "[celina-install] ERROR: no interrupted-install record exists" >&2
        exit 1
    fi
    if ! command -v flock >/dev/null 2>&1 || [[ -L "$RECOVERY_LOCK" || ( -e "$RECOVERY_LOCK" && ! -f "$RECOVERY_LOCK" ) ]]; then
        echo "[celina-install] ERROR: recovery lock is unavailable or invalid" >&2
        exit 1
    fi
    umask 077
    if ! exec {RECOVERY_FD}>>"$RECOVERY_LOCK" || ! flock -n "$RECOVERY_FD"; then
        echo "[celina-install] ERROR: recovery lock is busy or unavailable" >&2
        exit 1
    fi
    echo "[celina-install] Recovery does not verify old services, children or direct writers; both venv trees will be retained." >&2
    env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" recover "$RECOVERY_ROOT" "$RECOVERY_FD"
    exit $?
fi

# ------------------------------------------------------------------
# 0. Validate environment and detect legacy dispatcher conflicts
# ------------------------------------------------------------------
# Preserve old/modified modules for an operator to review. Do not merge the
# new package over a legacy tools.py automatically; either path could have
# local changes. This is a preflight check, not a lock against concurrent edits.
check_legacy_dispatcher() {
    local legacy="${CELINA_APP}/celina_pkg/tools.py"
    if [[ -e "$legacy" || -L "$legacy" ]]; then
        echo "[celina-install] ERROR: legacy tools.py exists at ${legacy}; installation stopped. Preserve it and review the upgrade before proceeding." >&2
        return 1
    fi
}
check_managed_layout() {
    local current="${HOME}/.local/share/celina/current"
    if [[ -e "$current" || -L "$current" ]]; then
        echo "[celina-install] ERROR: managed release layout requires a reviewed installer; refusing legacy overlay" >&2
        return 1
    fi
}
# Test the same input selection the pip stage will use before changing an
# existing venv. Unlocked fallback remains supported for compatibility. This
# is only an existence/readability check, not a snapshot or dependency review.
check_dependency_inputs() {
    local name selected
    for name in requirements requirements-optional; do
        if [[ "$name" == requirements-optional ]] && ! is_true "${ENABLE_OPTIONAL_DEPS:-false}"; then
            continue
        fi
        if [[ -f "${CELINA_DIR}/${name}.lock" ]]; then
            selected="${CELINA_DIR}/${name}.lock"
        else
            selected="${CELINA_DIR}/${name}.txt"
        fi
        if [[ ! -f "$selected" || ! -r "$selected" ]]; then
            echo "[celina-install] ERROR: required dependency input is missing or unreadable: ${selected}" >&2
            return 1
        fi
    done
}
# Refuse unsafe config paths before changing the venv. Existing paths are
# never replaced; symlinks to regular files are preserved, while dangling
# links, directories and other non-regular entries need operator review.
check_config_root() {
    local name path
    if [[ -L "$CELINA_CONFIG_DIR" || ( -e "$CELINA_CONFIG_DIR" && ! -d "$CELINA_CONFIG_DIR" ) ]]; then
        echo "[celina-install] ERROR: Celina config root must be a non-symlink directory: ${CELINA_CONFIG_DIR}" >&2
        return 1
    fi
    for name in env neural-schema.json mcp-servers.json iot-allowlist.json; do
        path="${CELINA_CONFIG_DIR}/${name}"
        if [[ ( -e "$path" || -L "$path" ) && ! -f "$path" ]]; then
            echo "[celina-install] ERROR: Existing config path is not a regular file: ${path}; preserved for review" >&2
            return 1
        fi
    done
}
check_interrupted_install() {
    local record="${HOME}/.local/share/celina/.install-transaction.json"
    if [[ -e "$record" || -L "$record" ]]; then
        echo "[celina-install] ERROR: active or interrupted installation record exists: ${record}; review before recovery" >&2
        return 1
    fi
}
check_interrupted_install || exit 1
check_legacy_dispatcher || exit 1
check_managed_layout || exit 1
check_dependency_inputs || exit 1
check_config_root || exit 1
if [ "$CHECK_UPGRADE_ONLY" = true ]; then
    exit 0
fi

# Resolve and preflight required unit sources before changing an existing venv
# or app. The packaged layout may provide an explicit CELINA_UNIT_SRC. This
# check is not a lock: sources or destinations may still change afterwards.
UNIT_SRC_DIR="${CELINA_UNIT_SRC:-}"
if [[ -z "$UNIT_SRC_DIR" ]]; then
    for _cand in \
        "${REPO_DIR}/system/systemd" \
        "${CELINA_DIR}/../../system/systemd" \
        "${CELINA_DIR}/../system/systemd"; do
        if [[ -d "$_cand" ]]; then UNIT_SRC_DIR="$_cand"; break; fi
    done
fi
if [ "$DRY_RUN" != true ]; then
    for unit in celina celina-eventd celina-daemon celina-voice; do
        src="${UNIT_SRC_DIR}/${unit}.service"
        if [[ ! -f "$src" || ! -r "$src" ]]; then
            fail "Missing systemd unit: ${unit}.service (or not readable; looked in ${UNIT_SRC_DIR})"
            exit 1
        fi
    done
fi

# Keep cleanup restricted to private, uniquely created temporary paths.
STAGED_UNITS=""
STAGED_APP=""
UNIT_TEMP=""
WRAPPER_TEMP=""
LAUNCHER_TEMP=""
LINK_STAGE_DIR=""
CONFIG_TEMP=""
VENV_BACKUP_DIR=""
VENV_RESTORE_ELIGIBLE=false
cleanup_staging() {
    if [[ -n "$CONFIG_TEMP" ]]; then rm -f -- "$CONFIG_TEMP"; fi
    if [[ -n "$UNIT_TEMP" ]]; then rm -f -- "$UNIT_TEMP"; fi
    if [[ -n "$WRAPPER_TEMP" ]]; then rm -f -- "$WRAPPER_TEMP"; fi
    if [[ -n "$LAUNCHER_TEMP" ]]; then rm -f -- "$LAUNCHER_TEMP"; fi
    if [[ -n "$LINK_STAGE_DIR" ]]; then rm -rf -- "$LINK_STAGE_DIR"; fi
    # A surviving record may refer to the stage, including on uncertain writes.
    if [[ -n "$STAGED_APP" && ! -e "${HOME}/.local/share/celina/.install-transaction.json" && ! -L "${HOME}/.local/share/celina/.install-transaction.json" ]]; then rm -rf -- "$STAGED_APP"; fi
    if [[ -n "$STAGED_UNITS" ]]; then rm -rf -- "$STAGED_UNITS"; fi
}
on_install_exit() {
    local status=$?
    if [[ "$status" -ne 0 && "$VENV_RESTORE_ELIGIBLE" == true ]]; then
        echo "[celina-install] Attempting best-effort early venv recovery; both trees will be retained." >&2
        if env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
            /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" recover "${HOME}/.local/share/celina" "$INSTALL_LOCK_FD"; then
            echo "[celina-install] Venv snapshot restored; modified tree retained at ${VENV_BACKUP_DIR}/venv. Inspect before retrying." >&2
        else
            echo "[celina-install] Venv recovery failed or is uncertain; inspect ${CELINA_VENV} and ${VENV_BACKUP_DIR}/venv before retrying." >&2
        fi
    fi
    cleanup_staging
    return "$status"
}
if [ "$DRY_RUN" != true ]; then
    STAGED_UNITS="$(mktemp -d "${TMPDIR:-/tmp}/celina-unit-stage.XXXXXXXX")" || { fail "Failed to create unit staging directory"; exit 1; }
    trap on_install_exit EXIT
    # Render all sources before changing the app or venv; never redirect into
    # installed unit files. This is preflight, not a global transaction.
    for unit in celina celina-eventd celina-daemon celina-voice; do
        src="${UNIT_SRC_DIR}/${unit}.service"
        sed -e 's|%h/.local/share/celina/venv/bin/python3 -m celina_pkg.dbus_service|%h/.local/bin/celina-dbus|g' \
            -e 's|%h/.local/share/celina/venv/bin/python3 -m celina_pkg.os_events|%h/.local/bin/celina-eventd|g' \
            -e 's|%h/.local/share/celina/venv/bin/python3|%h/.local/share/celina/venv/bin/python|g' \
            "$src" > "${STAGED_UNITS}/${unit}.service" || { fail "Failed to render ${unit}.service"; exit 1; }
    done
fi

if ! command -v python3 >/dev/null 2>&1; then
    fail "python3 not found"
    exit 1
fi

# Serialize cooperating invocations of this installer for the same HOME.
# Keep this stable lock file: removing it would let another process lock a new
# inode while an earlier process still holds the old one. Stage 70 reacquires
# this lock for its later optional voice pip step. This does not stop running
# services or other non-cooperating writers, and the steps are not one transaction.
if [ "$DRY_RUN" != true ]; then
    if ! command -v flock >/dev/null 2>&1; then
        fail "flock is required for the Celina installer lock"
        exit 1
    fi
    CELINA_LOCK_DIR="${HOME}/.local/share/celina"
    CELINA_LOCK_FILE="${CELINA_LOCK_DIR}/.install.lock"
    if [[ -L "$CELINA_LOCK_DIR" || "$CELINA_LOCK_DIR" == *:* ]]; then
        fail "Celina root must be a non-symlink directory without ':'"
        exit 1
    fi
    mkdir -p -- "$CELINA_LOCK_DIR" || { fail "Failed to create installer lock directory"; exit 1; }
    if [[ -L "$CELINA_LOCK_FILE" || ( -e "$CELINA_LOCK_FILE" && ! -f "$CELINA_LOCK_FILE" ) ]]; then
        fail "Installer lock path is not a regular file: ${CELINA_LOCK_FILE}"
        exit 1
    fi
    OLD_UMASK="$(umask)"
    umask 077
    if ! exec {INSTALL_LOCK_FD}>>"$CELINA_LOCK_FILE"; then
        umask "$OLD_UMASK"
        fail "Unable to open installer lock: ${CELINA_LOCK_FILE}"
        exit 1
    fi
    umask "$OLD_UMASK"
    if ! flock -n "$INSTALL_LOCK_FD"; then
        fail "Installer lock is busy or unavailable: ${CELINA_LOCK_FILE}"
        echo "[celina-install] A running Celina process may hold the lock; investigate before retrying. A free lock does not prove all services and writers are stopped." >&2
        exit 1
    fi
    # The earlier preflight was outside the lock; recheck before venv changes.
    check_interrupted_install || exit 1
    check_legacy_dispatcher || exit 1
    check_managed_layout || exit 1
    check_dependency_inputs || exit 1
    check_config_root || exit 1
    if [[ ! -x /usr/bin/python3 ]]; then
        fail "System Python /usr/bin/python3 is required for the runtime launcher"
        exit 1
    fi
    if [[ ! -f "${CELINA_DIR}/runtime_launcher.py" || -L "${CELINA_DIR}/runtime_launcher.py" ]]; then
        fail "Required runtime launcher is missing or unsafe"
        exit 1
    fi
    if [[ -L "$CELINA_APP" || ( -e "$CELINA_APP" && ! -d "$CELINA_APP" ) ]]; then
        fail "Existing app must be a non-symlink directory: ${CELINA_APP}"
        exit 1
    fi
    if [[ -L "$CELINA_VENV" || ( -e "$CELINA_VENV" && ! -d "$CELINA_VENV" ) ]]; then
        fail "Existing venv must be a non-symlink directory: ${CELINA_VENV}"
        exit 1
    fi
    if [[ -L "${CELINA_VENV}/bin" || ( -e "${CELINA_VENV}/bin" && ! -d "${CELINA_VENV}/bin" ) || -L "${CELINA_VENV}/pyvenv.cfg" || ( -e "${CELINA_VENV}/pyvenv.cfg" && ! -f "${CELINA_VENV}/pyvenv.cfg" ) ]]; then
        fail "Existing venv bin or configuration path is unsafe; preserve it for review: ${CELINA_VENV}"
        exit 1
    fi
    if [[ ! -f "${CELINA_DIR}/atomic_app_publish.py" || -L "${CELINA_DIR}/atomic_app_publish.py" ]]; then
        fail "Required atomic application publisher is missing or unsafe"
        exit 1
    fi
    if [[ ! -f "${CELINA_DIR}/install_transaction.py" || -L "${CELINA_DIR}/install_transaction.py" ]]; then
        fail "Required install transaction record helper is missing or unsafe"
        exit 1
    fi
fi

# ------------------------------------------------------------------
# Stage source files before touching the existing application or venv
# ------------------------------------------------------------------
# A failed source copy now leaves the existing venv untouched. The later pip
# operations and publication remain nontransactional as a whole: a later
# failure may leave the venv, app, wrappers or units at different versions.
log "Staging Celina package before installing into ${CELINA_APP}..."
check_legacy_dispatcher || exit 1
CELINA_SHARE="${HOME}/.local/share/celina"
run mkdir -p "${CELINA_SHARE}" || { fail "Failed to create Celina data directory"; exit 1; }
if [ "$DRY_RUN" = true ]; then
    STAGED_APP="${CELINA_SHARE}/.app-stage.DRYRUN"
    log "[dry-run] would create a private application staging directory"
else
    STAGED_APP="$(mktemp -d "${CELINA_SHARE}/.app-publication.XXXXXXXX")" || { fail "Failed to create application staging directory"; exit 1; }
    # Once recorded, retain the stage while the record survives; it is evidence.
fi

run cp -r "${CELINA_DIR}/celina_pkg" "${STAGED_APP}/" || { fail "Staging celina_pkg failed"; exit 1; }
run mkdir -p "${STAGED_APP}/models" || { fail "Failed to create staged model registry directory"; exit 1; }
if [[ -f "${CELINA_APP}/models/models.yaml" ]]; then
    run cp "${CELINA_APP}/models/models.yaml" "${STAGED_APP}/models/models.yaml" || { fail "Staging existing model registry failed"; exit 1; }
else
    run cp "${CELINA_DIR}/models/models.yaml" "${STAGED_APP}/models/models.yaml" || { fail "Staging model registry failed"; exit 1; }
fi
run cp -r "${CELINA_DIR}/celina_hardware" "${STAGED_APP}/" || { fail "Staging celina_hardware failed"; exit 1; }
run cp -r "${CELINA_DIR}/config" "${STAGED_APP}/" || { fail "Staging config failed"; exit 1; }

# ------------------------------------------------------------------
# Retain a private copy of an existing venv before any in-place mutation.
# Only failures before app publication attempt an exchange back to this copy.
# The copy is not a consistent snapshot against non-cooperating writers, does
# not protect external symlink targets, and is retained even on success.
# ------------------------------------------------------------------
if [[ -d "$CELINA_VENV" && ! -L "$CELINA_VENV" ]]; then
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] would retain a private copy of the existing venv before mutation"
    else
        VENV_BACKUP_DIR="$(mktemp -d "${CELINA_SHARE}/.venv-backup.XXXXXXXX")" || { fail "Failed to create venv backup directory"; exit 1; }
        log "Copying existing venv into ${VENV_BACKUP_DIR}; this can require substantial disk space"
        if ! cp -a -- "$CELINA_VENV" "${VENV_BACKUP_DIR}/venv"; then
            fail "Venv backup copy failed; incomplete backup retained at ${VENV_BACKUP_DIR}; venv mutation not started"
            exit 1
        fi
        log "Existing venv copy retained at ${VENV_BACKUP_DIR}/venv; it is not a coordinated snapshot"
    fi
fi

# Persist a record before touching the active venv. Its mere presence makes
# updated launchers and participating installers refuse an interrupted state.
if [ "$DRY_RUN" != true ]; then
    JOURNAL_BACKUP="${VENV_BACKUP_DIR:--}"
    if ! env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" begin "$CELINA_SHARE" "$JOURNAL_BACKUP" "$STAGED_APP" "$INSTALL_LOCK_FD"; then
        fail "Could not create interrupted-install record; venv mutation not started; inspect any record before retry"
        exit 1
    fi
    if [[ -n "$VENV_BACKUP_DIR" ]]; then VENV_RESTORE_ELIGIBLE=true; fi
fi

# ------------------------------------------------------------------
# 1. Create Python venv
# ------------------------------------------------------------------
log "Creating Python venv at ${CELINA_VENV}..."
run_isolated_build python3 -m venv --system-site-packages "${CELINA_VENV}" || { fail "Failed to create venv"; exit 1; }
# Run pip through the selected interpreter only after verifying its reported
# prefix. This detects ordinary misconfigured venvs, not a malicious Python.
run_isolated_build "${CELINA_VENV}/bin/python" -I -c \
    'import os,sys; assert os.path.samefile(sys.prefix, sys.argv[1]), "incorrect venv prefix"' \
    "$CELINA_VENV" || { fail "Venv interpreter reports an incorrect prefix; pip not run"; exit 1; }

# ------------------------------------------------------------------
# 2. Install core dependencies (with hash pinning when lockfile present)
# ------------------------------------------------------------------
log "Installing core dependencies..."

PIP="${CELINA_VENV}/bin/python"
PIP_INSTALL_ARGS=()

if [[ -f "${CELINA_DIR}/requirements.lock" ]]; then
    log "Hash-pinned install detected: enforcing --require-hashes from requirements.lock"
    run_isolated_build "${PIP}" -m pip install --require-hashes -r "${CELINA_DIR}/requirements.lock" || { fail "Core requirements (locked) install failed"; exit 1; }
else
    log "No requirements.lock — installing from requirements.txt (unpinned)"
    # pip is NOT upgraded here: `pip install --upgrade pip` fetches whatever is
    # newest at install time, an unpinned remote reference (P4-D5). The venv's
    # bundled pip is used as-is; upgrade it deliberately, not silently.
    run_isolated_build "${PIP}" -m pip install -r "${CELINA_DIR}/requirements.txt" || { fail "Core requirements install failed"; exit 1; }
fi

# ------------------------------------------------------------------
# 3. Install optional dependencies (only when feature-enabled)
# ------------------------------------------------------------------
# Optional deps are intentionally NOT installed by default. They are pulled
# in by Stage 70 when the corresponding ENABLE_* flag is true. Installing
# them unconditionally would pull PyTorch (sentence-transformers), GPIO libs
# (gpiozero), and compile-from-source crates (webrtcvad, pyaudio, dbus-python,
# llama-cpp-python) that contradict the 8 GB design.
if is_true "${ENABLE_OPTIONAL_DEPS:-false}"; then
    log "Installing optional dependencies from requirements-optional.txt (ENABLE_OPTIONAL_DEPS=true)..."
    if [[ -f "${CELINA_DIR}/requirements-optional.lock" ]]; then
        PIP_INSTALL_ARGS=(--require-hashes)
        run_isolated_build "${PIP}" -m pip install -r "${CELINA_DIR}/requirements-optional.lock" "${PIP_INSTALL_ARGS[@]}" || { fail "Optional requirements (locked) install failed"; exit 1; }
    else
        run_isolated_build "${PIP}" -m pip install -r "${CELINA_DIR}/requirements-optional.txt" || { fail "Optional requirements install failed"; exit 1; }
    fi
else
    log "Skipping optional dependencies (set ENABLE_OPTIONAL_DEPS=true to install)"
fi

# ------------------------------------------------------------------
# Validate the staged app, then atomically publish its directory name.
# This does not make the venv, wrappers, units or data transactional.
# ------------------------------------------------------------------
# Test the staged tree before modifying the old app or publishing wrappers.
run_isolated_build env "PYTHONDONTWRITEBYTECODE=1" "PYTHONPATH=${STAGED_APP}" "${CELINA_VENV}/bin/python" -P -c "import celina_pkg.router; print('celina_pkg.router: OK')" || { fail "Staged import verification failed"; exit 1; }
run_isolated_build env "PYTHONDONTWRITEBYTECODE=1" "PYTHONPATH=${STAGED_APP}" "${CELINA_VENV}/bin/python" -P -c "from celina_pkg.gear0_5_smolLM import gear0_5_smolLM_available; print('gear0_5_smolLM: OK')" || { fail "Staged smolLM import verification failed"; exit 1; }

check_legacy_dispatcher || exit 1
if [ "$DRY_RUN" = true ]; then
    log "[dry-run] would atomically publish staged app and retain any previous app"
else
    # From this point an interrupted publisher may already have exchanged the
    # names. Do not let the EXIT trap delete STAGED_APP: it may contain the old
    # app, or the unconsumed candidate. Retain both paths for manual inspection.
    APP_PUBLICATION_PATH="$STAGED_APP"
    STAGED_APP=""
    # The journal transition can itself have an uncertain outcome. From here
    # do not automatically restore the old venv, even if transition fails.
    VENV_RESTORE_ELIGIBLE=false
    if ! env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" publishing "$CELINA_SHARE" "$INSTALL_LOCK_FD"; then
        fail "Could not record app publication phase; inspect the interrupted-install record"
        exit 1
    fi
    env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        "${CELINA_VENV}/bin/python" -I "${CELINA_DIR}/atomic_app_publish.py" \
        "$APP_PUBLICATION_PATH" "$CELINA_APP" || {
            fail "Atomic app publication failed or is uncertain; inspect ${CELINA_APP} and ${APP_PUBLICATION_PATH}; venv may already have changed"
            exit 1
        }
    if [[ -d "$APP_PUBLICATION_PATH" ]]; then
        log "Previous app retained at ${APP_PUBLICATION_PATH}; venv and data are not rolled back"
    fi
fi
# Staged and installed paths can behave differently. Detect basic installed
# import failures before publishing new wrappers/units; this cannot roll back.
run_isolated_build env "PYTHONDONTWRITEBYTECODE=1" "PYTHONPATH=${CELINA_APP}" "${CELINA_VENV}/bin/python" -P -c "import celina_pkg.router; print('celina_pkg.router: OK')" || { fail "Installed import verification failed; installed tree may be partial"; exit 1; }
run_isolated_build env "PYTHONDONTWRITEBYTECODE=1" "PYTHONPATH=${CELINA_APP}" "${CELINA_VENV}/bin/python" -P -c "from celina_pkg.gear0_5_smolLM import gear0_5_smolLM_available; print('gear0_5_smolLM: OK')" || { fail "Installed smolLM import verification failed; installed tree may be partial"; exit 1; }

# ------------------------------------------------------------------
# 5. Publish a standalone bootstrap, then helper scripts.
# The overall set is still not a transaction.
# ------------------------------------------------------------------
run mkdir -p "${CELINA_BIN}" || { fail "Failed to create ${CELINA_BIN}; earlier installation changes may be partial"; exit 1; }
LAUNCHER="${CELINA_SHARE}/runtime_launcher.py"
if [ "$DRY_RUN" = true ]; then
    log "[dry-run] would publish standalone runtime launcher ${LAUNCHER}"
else
    LAUNCHER_TEMP="$(mktemp "${CELINA_SHARE}/.runtime-launcher.XXXXXXXX")" || { fail "Failed to stage runtime launcher"; exit 1; }
    install -m 755 "${CELINA_DIR}/runtime_launcher.py" "$LAUNCHER_TEMP" || { fail "Failed to stage runtime launcher"; exit 1; }
    mv -fT -- "$LAUNCHER_TEMP" "$LAUNCHER" || { fail "Failed to publish runtime launcher"; exit 1; }
    LAUNCHER_TEMP=""
fi

make_wrapper() {
    local name="$1" module="$2"
    log "Creating helper script: ${name}"
    # Quote paths at installation time and override inherited PYTHONPATH.
    # -P prevents a package in the caller's working directory from shadowing Celina.
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] would write wrapper ${CELINA_BIN}/${name}"
    else
        # Publish each executable only after its content and permissions succeed.
        # The whole set, app and venv are not yet a single transaction.
        WRAPPER_TEMP="$(mktemp "${CELINA_BIN}/.${name}.wrapper.XXXXXXXX")" || { fail "Failed to stage wrapper ${name}; earlier installation changes may be partial"; exit 1; }
        printf '#!/bin/bash\nexec /usr/bin/python3 -I %q %q %q "$@"\n' \
            "$LAUNCHER" "$CELINA_SHARE" "$module" > "$WRAPPER_TEMP" || { fail "Failed to write wrapper ${name}; earlier installation changes may be partial"; exit 1; }
        chmod 755 "$WRAPPER_TEMP" || { fail "Failed to make wrapper ${name} executable; earlier installation changes may be partial"; exit 1; }
        mv -fT -- "$WRAPPER_TEMP" "${CELINA_BIN}/${name}" || { fail "Failed to publish wrapper ${name}; earlier installation changes may be partial"; exit 1; }
        WRAPPER_TEMP=""
    fi
}

make_wrapper celina-island celina_pkg.island_ui
make_wrapper celina-dbus celina_pkg.dbus_service
make_wrapper celina-eventd celina_pkg.os_events
make_wrapper celina-npu-runner celina_pkg.neural.npu_worker
make_wrapper celina-kg-promoter celina_pkg.kg_promoter
make_wrapper celina-self-improve celina_pkg.learning.self_improve
make_wrapper celina-web-watch celina_pkg.tools.web_watch
make_wrapper celina-memory celina_pkg.memory
make_wrapper celina celina_pkg
make_wrapper celina-autonomy celina_pkg.router   # autonomy subcommand handled by router
make_wrapper celina-writing-tools celina_pkg.router
make_wrapper celina-live-text celina_pkg.router

# Publish celly → celina without replacing the old link until the new one is ready.
if [ "$DRY_RUN" = true ]; then
    log "[dry-run] would publish ${CELINA_BIN}/celly"
else
    LINK_STAGE_DIR="$(mktemp -d "${CELINA_BIN}/.celly.link.XXXXXXXX")" || { fail "Failed to stage celly; earlier installation changes may be partial"; exit 1; }
    if ! ln -s celina "${LINK_STAGE_DIR}/celly" 2>/dev/null; then
        install -m 755 "${CELINA_BIN}/celina" "${LINK_STAGE_DIR}/celly" || { fail "Failed to stage celly; earlier installation changes may be partial"; exit 1; }
    fi
    mv -fT -- "${LINK_STAGE_DIR}/celly" "${CELINA_BIN}/celly" || { fail "Failed to publish celly; earlier installation changes may be partial"; exit 1; }
    rmdir -- "$LINK_STAGE_DIR" || { fail "Failed to clean staged celly directory"; exit 1; }
    LINK_STAGE_DIR=""
fi

# Missing wrappers (docs reference them)
make_wrapper celina-voice celina_pkg.voice
make_wrapper celina-spotlight celina_pkg.spotlight_index
make_wrapper celina-train celina_pkg.everyday_trainer
make_wrapper celina-proactive celina_pkg.proactive.daemon
make_wrapper celina-turbo celina_pkg.turbo_mode
make_wrapper celina-login-save celina_pkg.keychain_login

# celina-ocr: no dedicated module found; create a thin wrapper to router
make_wrapper celina-ocr celina_pkg.router

# ------------------------------------------------------------------
# 6. Create systemd user services
# ------------------------------------------------------------------
SYSTEMD_DIR="${HOME}/.config/systemd/user"
run mkdir -p "${SYSTEMD_DIR}" || { fail "Failed to create user systemd directory; earlier installation changes may be partial"; exit 1; }

log "Installing systemd user units (hardened: NoNewPrivileges, UMask=0077, seccomp)..."
for unit in celina celina-eventd celina-daemon celina-voice; do
    src="${UNIT_SRC_DIR}/${unit}.service"
    if [ "$DRY_RUN" = true ]; then
        if [[ -f "$src" ]]; then
            log "[dry-run] would render ${unit}.service from ${src}"
        else
            log "[dry-run] would install systemd unit: ${unit}.service (source missing under ${UNIT_SRC_DIR})"
        fi
    else
        # Same-directory temporary file + rename protects each old unit from
        # truncation on write failure. Earlier units/wrappers are not rolled back.
        UNIT_TEMP="$(mktemp "${SYSTEMD_DIR}/.${unit}.service.XXXXXXXX")" || { fail "Failed to stage ${unit}.service; earlier installation changes may be partial"; exit 1; }
        install -m 644 "${STAGED_UNITS}/${unit}.service" "$UNIT_TEMP" || { fail "Failed to stage ${unit}.service; earlier installation changes may be partial"; exit 1; }
        mv -fT -- "$UNIT_TEMP" "${SYSTEMD_DIR}/${unit}.service" || { fail "Failed to publish ${unit}.service; earlier installation changes may be partial"; exit 1; }
        UNIT_TEMP=""
    fi
done

# Install the cgroup slice units the services reference via Slice=
# (celina-ai.slice for the daemons, celina-sandbox.slice for bwrap children
# launched via systemd-run). Without these files systemd synthesizes the
# slices with default (unbounded) ceilings, silently losing the caps.
for slice in celina-ai celina-sandbox; do
    src="${UNIT_SRC_DIR}/${slice}.slice"
    [[ -f "$src" ]] || continue
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] would install systemd slice: ${slice}.slice from ${src}"
    else
        # Never overwrite a profile-scaled slice rendered by Stage 35 (runs
        # before Stage 70); the static file is only a fallback. A plain
        # existence check is used instead of `install -n` because uutils
        # coreutils' install does not implement --no-clobber, and `-C`
        # (compare) would overwrite whenever the contents differ.
        if [[ ! -e "${SYSTEMD_DIR}/${slice}.slice" && ! -L "${SYSTEMD_DIR}/${slice}.slice" ]]; then
            install -m 644 "$src" "${SYSTEMD_DIR}/${slice}.slice" || { fail "Failed to install ${slice}.slice; earlier installation changes may be partial"; exit 1; }
        fi
    fi
done

# System-level services (e.g. ollama.service) installed under /etc must be 0644,
# not 0600, even when the installer runs with umask 077.
run chmod 644 /etc/systemd/system/ollama.service 2>/dev/null || true

# Reload user systemd to pick up new units (non-fatal if no user bus yet),
# then ENABLE the daemons for auto-start. Without this, units installed via
# install.sh/stage 70 stay disabled and Celina is inactive after reboot
# (real-PC G4-2 finding RPC-P10-02). celina-daemon.service is deliberately
# NOT enabled: it ExecStarts the same celina-dbus daemon as celina.service
# (duplicate bus-name owner); ops feature celina-ai enables only
# celina + celina-eventd, matching default_enabled=true there.
if [ "$DRY_RUN" = true ]; then
    log "[dry-run] would systemctl --user daemon-reload"
    log "[dry-run] would systemctl --user enable celina.service celina-eventd.service"
else
    systemctl --user daemon-reload 2>/dev/null || log "Note: user systemd daemon-reload skipped (no user bus)"
    systemctl --user enable celina.service celina-eventd.service 2>/dev/null \
        || log "Note: could not enable Celina user units (no user bus?); enable manually: systemctl --user enable celina.service celina-eventd.service"
fi

# ------------------------------------------------------------------
# 6a2. Ops-layer markers (core / celina-ai) for repo-checkout installs
# ------------------------------------------------------------------
# health_check.sh/rollback.sh read ops/state/*.installed markers; installs
# done via install.sh (stage 70) wrote none, so health_check reported
# "drift" and rollback reported "nothing to roll back" for a working
# install (real-PC findings RPC-P6-03/07, RPC-P10-07, RPC-P11-03).
# Write the same marker shape ops/lib/common.sh marker_write produces,
# but only when running from a repo checkout (ops/ exists alongside).
OPS_DIR_CANDIDATE="${CELINA_DIR}/../../ops"
if [[ -d "${OPS_DIR_CANDIDATE}/state" || -d "${OPS_DIR_CANDIDATE}" ]]; then
    OPS_STATE_DIR="${OPS_DIR_CANDIDATE}/state"
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] would write ops markers: ${OPS_STATE_DIR}/core.installed, celina-ai.installed"
    else
        mkdir -p "${OPS_STATE_DIR}" || { fail "Failed to create ops state dir; earlier installation changes may be partial"; exit 1; }
        _ops_ts="$(date -u +%Y-%m-%dT%H:%M:%S+00:00)"
        _core_tmp="$(mktemp "${OPS_STATE_DIR}/.core.installed.XXXXXXXX")" || { fail "Failed to stage core marker"; exit 1; }
        printf '{"feature":"core","installed_at":"%s","version":"1","units":[],"apt":["python3","python3-pip","python3-venv"],"flatpak":[]}\n' "$_ops_ts" > "$_core_tmp"
        mv -fT "$_core_tmp" "${OPS_STATE_DIR}/core.installed" || { fail "Failed to publish core marker"; exit 1; }
        _ai_tmp="$(mktemp "${OPS_STATE_DIR}/.celina-ai.installed.XXXXXXXX")" || { fail "Failed to stage celina-ai marker"; exit 1; }
        printf '{"feature":"celina-ai","installed_at":"%s","version":"1","units":["celina.service","celina-eventd.service"],"apt":[],"flatpak":[]}\n' "$_ops_ts" > "$_ai_tmp"
        mv -fT "$_ai_tmp" "${OPS_STATE_DIR}/celina-ai.installed" || { fail "Failed to publish celina-ai marker"; exit 1; }
        log "Ops markers written: ${OPS_STATE_DIR}/core.installed, celina-ai.installed"
    fi
fi

# ------------------------------------------------------------------
# 6b. Remaining CLI wrappers are created above in make_wrapper loop
# ------------------------------------------------------------------

# ------------------------------------------------------------------
# 6c. Provision ~/.config/celina/ (0700) and private config files (0600)
#     Without clobbering existing user files on upgrade.
# ------------------------------------------------------------------
check_config_root || exit 1
run mkdir -p -m 700 "${CELINA_CONFIG_DIR}" || { fail "Failed to create Celina config directory; earlier installation changes may be partial"; exit 1; }
check_config_root || exit 1

# Publish each default only if the destination name is absent. A same-directory
# hard link is atomic and refuses a competing destination of any type, including
# dangling symlinks. Existing paths are left untouched for the operator. This
# is per-file protection, not a multi-file or power-loss-safe transaction.
publish_config_default() {
    local src="$1" dst="$2"
    [[ -f "$src" ]] || return 0
    if [[ -e "$dst" || -L "$dst" ]]; then
        if [[ ! -f "$dst" ]]; then
            echo "[celina-install] ERROR: Existing config path is not a regular file: ${dst}; preserved for review" >&2
            return 1
        fi
        log "Preserving existing config path: ${dst}"
        return 0
    fi
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] would publish default config without replacing ${dst}"
        return 0
    fi
    CONFIG_TEMP="$(mktemp "${CELINA_CONFIG_DIR}/.celina-default.XXXXXXXX")" || return 1
    install -m 600 -- "$src" "$CONFIG_TEMP" || return 1
    if ! ln -T -- "$CONFIG_TEMP" "$dst"; then
        if [[ -e "$dst" || -L "$dst" ]]; then
            if [[ ! -f "$dst" ]]; then
                echo "[celina-install] ERROR: Concurrent config path is not a regular file: ${dst}; preserved for review" >&2
                return 1
            fi
            log "Preserving concurrently created config path: ${dst}"
        else
            return 1
        fi
    fi
    rm -f -- "$CONFIG_TEMP" || return 1
    CONFIG_TEMP=""
}

publish_config_default "${CELINA_DIR}/config/env.template" "${CELINA_CONFIG_DIR}/env" || { fail "Failed to publish default config env; earlier installation changes may be partial"; exit 1; }
for cfg in neural-schema.json mcp-servers.json iot-allowlist.json; do
    publish_config_default "${CELINA_DIR}/config/${cfg}" "${CELINA_CONFIG_DIR}/${cfg}" || { fail "Failed to publish default config ${cfg}; earlier installation changes may be partial"; exit 1; }
done

# Ensure data dir exists (0700)
run mkdir -p -m 700 "${HOME}/.local/share/celina"

# ------------------------------------------------------------------
# 7. Verify installation
# ------------------------------------------------------------------
log "Verifying installation..."
run_isolated_build env "PYTHONPATH=${CELINA_APP}" "${CELINA_VENV}/bin/python" -P -c "import celina_pkg.router; print('celina_pkg.router: OK')" || fail "Import verification failed"
run_isolated_build env "PYTHONPATH=${CELINA_APP}" "${CELINA_VENV}/bin/python" -P -c "from celina_pkg.gear0_5_smolLM import gear0_5_smolLM_available; print('gear0_5_smolLM: OK')" || fail "smolLM import verification failed"

# ------------------------------------------------------------------
# 8. Exit with proper code
# ------------------------------------------------------------------
if [ "${FAILURES}" -gt 0 ]; then
    log "Celina installation completed with ${FAILURES} error(s)."
    exit 1
fi

if [ "$DRY_RUN" != true ]; then
    if ! env -u PYTHONPATH -u PYTHONHOME -u PYTHONUSERBASE PYTHONNOUSERSITE=1 \
        /usr/bin/python3 -I "${CELINA_DIR}/install_transaction.py" finish "$CELINA_SHARE" "$INSTALL_LOCK_FD"; then
        fail "Could not finalize interrupted-install record; inspect installation and record before retry"
        exit 1
    fi
fi

log "Celina installation complete."
log "Ven: ${CELINA_VENV}"
log "App: ${CELINA_APP}"
log "Services: ${SYSTEMD_DIR}/celina.service, ${SYSTEMD_DIR}/celina-eventd.service, ${SYSTEMD_DIR}/celina-daemon.service, ${SYSTEMD_DIR}/celina-voice.service"
log "Helper scripts: ${CELINA_BIN}/celina-{island,dbus,eventd,npu-runner,kg-promoter,self-improve,web-watch,memory,autonomy,writing-tools,live-text,voice,spotlight,train,turbo,login-save,ocr}, ${CELINA_BIN}/celly"
log "Config: ${CELINA_CONFIG_DIR}/ (0700), configs 0600"
log ""
if [ "${#OPTIONAL_WARNINGS[@]}" -gt 0 ]; then
    log "Optional warnings (${#OPTIONAL_WARNINGS[@]}):"
    for w in "${OPTIONAL_WARNINGS[@]}"; do
        log "  • $w"
    done
fi
if [ "$FAILURES" -gt 0 ]; then
    echo "[celina-install] FAILED (${FAILURES} required failure(s)):" >&2
    for f in "${REQUIRED_FAILURES[@]}"; do
        echo "  • $f" >&2
    done
    exit 1
fi
log "To start: systemctl --user start celina.service celina-eventd.service"
log "On upgrade: systemctl --user restart celina-eventd.service"
