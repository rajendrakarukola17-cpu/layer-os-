#!/bin/bash
# P1-9 live integration test: approval broker daemon + systemd socket activation.
#
# Exercises the default-off Tier-2 broker units by hand (the installer never
# enables them): stages celina-approval-broker.socket/-.service for the current
# user, proves the service is NOT started before the first connection, that the
# first client connection activates it via LISTEN_FDS, that sockets are 0600,
# that a request is denied fail-closed with zero registered actions, and that
# revoke_all is accepted ONLY on the trusted UI channel (and audited).
#
# Requirements: Ubuntu 26.04 with a running user systemd manager, Celina
# installed for this user (venv + ~/.local/share/celina/app). Run as the
# desktop user, NOT root. Cleans up its units at the end.
#
# Usage: bash macubuntu/tools/broker-socket-activation-test.sh
set -u

HOME_DIR="$HOME"
VENV="$HOME_DIR/.local/share/celina/venv"
APP="$HOME_DIR/.local/share/celina/app"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_UNITS="$(cd "$SCRIPT_DIR/../system/systemd" && pwd)"
UD="$HOME_DIR/.config/systemd/user"
STATE="$HOME_DIR/.local/state/celina"
PASS=0; FAIL=0
export PYTHONPATH="$APP"  # same module path the service unit uses
ck() { if eval "$2"; then echo "PASS: $1"; PASS=$((PASS+1)); else echo "FAIL: $1"; FAIL=$((FAIL+1)); fi; }

if [ "$(id -u)" -eq 0 ]; then
    echo "Refusing to run as root: the broker is a per-user service." >&2
    exit 2
fi
if [ ! -x "$VENV/bin/python" ]; then
    echo "Celina venv missing at $VENV (install Celina first)." >&2
    exit 2
fi

mkdir -p "$UD" "$STATE" "$HOME_DIR/.config/celina"

# 1. launcher env (0600) with a fresh UI secret
printf 'CELINA_BROKER_UI_SECRET=%s\n' "$(openssl rand -hex 32)" > "$HOME_DIR/.config/celina/approval-broker.env"
chmod 600 "$HOME_DIR/.config/celina/approval-broker.env"

# 2. stage units: real socket unit; service unit with the UID placeholder
#    filled and a 5s decision timeout so the deny path is quick.
cp "$SRC_UNITS/celina-approval-broker.socket" "$UD/"
sed -e "s/SUBSTITUTE_SESSION_UID/$(id -u)/" -e "s/--decision-timeout 60/--decision-timeout 5/" \
    "$SRC_UNITS/celina-approval-broker.service" > "$UD/celina-approval-broker.service"

systemctl --user daemon-reload
systemctl --user stop celina-approval-broker.socket celina-approval-broker.service 2>/dev/null
systemctl --user start celina-approval-broker.socket
sleep 1

ck "socket unit active" "systemctl --user is-active --quiet celina-approval-broker.socket"
ck "service NOT started before first connection" "! systemctl --user is-active --quiet celina-approval-broker.service"
ck "cmd socket exists" "[ -S '$STATE/approval-broker-cmd.sock' ]"
ck "ui socket exists" "[ -S '$STATE/approval-broker-ui.sock' ]"
MODE=$(stat -c %a "$STATE/approval-broker-cmd.sock")
ck "cmd socket mode 0600 (got $MODE)" "[ '$MODE' = 600 ]"

# 3. first connection triggers activation; health proves LISTEN_FDS adoption
OUT=$("$VENV/bin/python" - <<'PY'
from celina_pkg.approval_broker_client import BrokerCommandClient
with BrokerCommandClient() as c:
    r = c.health()
    print('HEALTH_OK' if r and r.get('ok') else f'HEALTH_FAIL {r}')
PY
)
echo "  -> $OUT"
ck "health reply via socket-activated daemon" "grep -q HEALTH_OK <<< '$OUT'"
sleep 1
ck "service active after activation" "systemctl --user is-active --quiet celina-approval-broker.service"

# 4. deny-all: zero registered actions means every request is refused
OUT2=$("$VENV/bin/python" - <<'PY'
from celina_pkg.approval_broker_client import BrokerCommandClient
with BrokerCommandClient() as c:
    r = c.request('run_shell', {'cmd': 'echo p1-9'})
    print('DENIED' if r is None else f'APPROVED {r}')
PY
)
echo "  -> $OUT2"
ck "request denied fail-closed" "grep -q DENIED <<< '$OUT2'"

# 5. revoke_all is a trusted-UI panic path: the command channel must refuse it,
#    the UI channel (with the UI secret) must accept it and audit it.
SECRET=$(sed -n 's/^CELINA_BROKER_UI_SECRET=//p' "$HOME_DIR/.config/celina/approval-broker.env")
export SECRET
CMDOUT=$("$VENV/bin/python" - <<'PY'
from celina_pkg.approval_broker_client import BrokerCommandClient
with BrokerCommandClient() as c:
    r = c._roundtrip({'op': 'revoke_all'})
    print('CMD_REFUSED' if not (r and r.get('ok')) else 'CMD_ACCEPTED')
PY
)
echo "  -> command channel: $CMDOUT"
ck "revoke_all refused on command channel" "grep -q CMD_REFUSED <<< '$CMDOUT'"
OUT3=$("$VENV/bin/python" - <<'PY'
import os, socket
from celina_pkg.approval_transport import read_message, send_message
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(10)
s.connect(os.path.join(os.environ['HOME'], '.local/state/celina/approval-broker-ui.sock'))
send_message(s, {'op': 'ui_hello', 'secret': os.environ['SECRET']})
send_message(s, {'op': 'revoke_all'})
r = read_message(s)
s.close()
print('REVOKE_OK' if r and r.get('ok') and r.get('revoked') else f'REVOKE_FAIL {r}')
PY
)
echo "  -> ui channel: $OUT3"
ck "revoke_all accepted over trusted UI channel" "grep -q REVOKE_OK <<< '$OUT3'"
ck "audit log records revoke" "grep -qi revoke '$STATE/approval-audit.jsonl'"

# 6. cleanup
systemctl --user stop celina-approval-broker.socket celina-approval-broker.service
rm -f "$UD/celina-approval-broker.socket" "$UD/celina-approval-broker.service"
systemctl --user daemon-reload
ck "cleanup: socket inactive and units removed" "! systemctl --user is-active --quiet celina-approval-broker.socket"

echo "RESULT: $PASS passed, $FAIL failed"
exit $((FAIL > 0))
