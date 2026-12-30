#!/bin/bash
# Backup and restore of FreePBX: an extension deleted after the backup comes back,
# and administration, user panel and modules work. On a test machine only.
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "FAIL: $*" >&2; exit 1; }
install -m 644 backup.php /usr/local/share/turnkey-pbx-test.php
install -o asterisk -g asterisk -m 600 /dev/null /run/turnkey-pbx-test-id
step() { runuser -u asterisk -- php /usr/local/share/turnkey-pbx-test.php "$1"; }
trap 'rm -f /usr/local/share/turnkey-pbx-test.php /run/turnkey-pbx-test-id' EXIT

step del >/dev/null
step make
/usr/local/lib/turnkey-pbx/reload
touch /run/turnkey-pbx-test-start
fwconsole backup --backup "$(</run/turnkey-pbx-test-id)" 2>&1 | tail -6
file=$(find /var/spool/asterisk/backup -name '*.tar.gz' -newer /run/turnkey-pbx-test-start | tail -1)
[[ -n $file ]] || fail "no backup"
before=$(step show)
step del | grep -q none || fail "extension not deleted"
/usr/local/lib/turnkey-pbx/reload

fwconsole backup --restore "$file" 2>&1 | tail -12
/usr/local/lib/turnkey-pbx/reload
[[ $(step show) == "$before" ]] || fail "extension not restored"
endpoint=$(runuser -u asterisk -- asterisk -rx 'pjsip show endpoint 4199')
grep -q 'Endpoint: *4199' <<<"$endpoint" || fail "extension not in the engine"
if fwconsole ma list | grep -E '\| (Broken|Disabled|Not Installed)'; then fail "modules"; fi
for page in admin/config.php ucp/index.php; do
    curl -fsSk -o /dev/null https://127.0.0.1/$page || fail "page $page"
done
# the server of the user panel starts again and again if it cannot sign in
panel() { ss -Hltnp 'sport = :8003' | grep -oE 'pid=[0-9]+' | head -1; }
for _ in {1..15}; do
    pid=$(panel || true)
    sleep 5
    [[ -n $pid && $(panel || true) == "$pid" ]] && break
    pid=
done
[[ -n $pid ]] || fail "server of the user panel"
echo "backup: all right"
