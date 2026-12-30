#!/bin/bash
# acceptance test of the PBX appliance, on a booted machine
set -euo pipefail

result=${TKL_TEST_RESULT:?}
export TKL_TEST_APP_PASS=${TKL_TEST_APP_PASS:?}
fail() { echo "pbx: $*" >&2; exit 1; }

for unit in freepbx apache2 php8.3-fpm mariadb fail2ban cron; do
    systemctl --quiet is-active $unit || fail "$unit not running"
    systemctl --quiet is-enabled $unit || fail "$unit not enabled"
done
systemctl --quiet is-active turnkey-pbx-cert.path || fail "certificate not watched"
for hook in 20regen-pbx-secrets 40pbx; do
    grep -q "\[$hook\] successfully completed" /var/log/inithooks.log || fail "$hook"
done
turnkey-pbx-status || fail "status"
[[ $(ps -o user= -C asterisk | sort -u) == asterisk ]] || fail "engine not running as asterisk"

# rights and secrets
grep -qF -- "$TKL_TEST_APP_PASS" /var/log/inithooks.log && fail "password in the log"
[[ $(stat -c %a /etc/freepbx.conf) == 660 ]] || fail "rights of freepbx.conf"
cmp -s <(openssl x509 -noout -pubkey -in /usr/local/share/ca-certificates/cert.crt) \
    <(openssl x509 -noout -pubkey -in /etc/asterisk/keys/integration/webserver.crt) || fail "certificate"

runuser -u nobody -- test -r /etc/asterisk/keys/turnkey.key && fail "private key readable"

# the same certificate for web, phones and browser phones
shown() {
    openssl s_client -connect 127.0.0.1:"$1" </dev/null 2>/dev/null \
        | openssl x509 -noout -fingerprint -sha256 2>/dev/null || true
}
[[ -n $(shown 443) ]] || fail "no certificate on 443"
for port in 5061 8089; do
    [[ $(shown $port) == "$(shown 443)" ]] || fail "certificate on port $port"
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

# ports: these only on this machine
listen=$(ss -Hltnu | awk '{print $1, $5}')
grep -E ':(3306|5038|8001|8088|4573)$' <<<"$listen" \
    | grep -vE ' (127\.0\.0\.[0-9]+|\[::1\]|\[::ffff:127\.0\.0\.1\]):' && fail "internal port open"
for port in 'tcp .*:80' 'tcp .*:443' 'udp 0.0.0.0:5060' 'tcp 0.0.0.0:5060' 'tcp 0.0.0.0:5061' \
        'tcp .*:8003' 'tcp .*:8089'; do
    grep -qE "^$port$" <<<"$listen" || fail "port closed: $port"
done
for port in 5060 5061 8003 8089; do
    grep -q -- "-p tcp .*--dport $port -j ACCEPT" /etc/iptables/rules.v4 || fail "firewall: $port"
done
jails=$(fail2ban-client status)
for jail in pbx-sip pbx-web sshd; do
    grep -q "$jail" <<<"$jails" || fail "jail $jail"
done

python3 "$(dirname "$0")/pbx.py"

# nothing wrong in the logs of PHP
grep -hE 'PHP (Fatal|Parse)' /var/log/apache2/error.log /var/log/php8.3-fpm.log \
    /var/log/asterisk/freepbx.log 2>/dev/null && fail "PHP errors"
echo ok >"$result"
