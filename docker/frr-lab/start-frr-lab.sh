#!/bin/bash
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true
/usr/sbin/sshd
/usr/lib/frr/frrinit.sh start
/usr/local/bin/frr_exporter --web.listen-address=":9342" >/var/log/frr_exporter.log 2>&1 &
exec /bin/bash
