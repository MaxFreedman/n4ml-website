#!/usr/bin/env bash
set -euo pipefail

if [[ $(id -u) != 0 ]]; then
  echo "Usage: sudo bash deploy/setup-wrtc2030.sh" >&2
  exit 1
fi

repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ! -d "$repo_root/services/wrtc2030" ]]; then
  echo "Missing services/wrtc2030 directory in $repo_root" >&2
  exit 1
fi

if ! id n4ml-wrtc2030 >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /var/lib/n4ml-wrtc2030 --shell /usr/sbin/nologin n4ml-wrtc2030
fi

install -d -m 0755 /usr/local/lib/n4ml-wrtc2030
cp "$repo_root"/services/wrtc2030/*.py /usr/local/lib/n4ml-wrtc2030/
chmod 0644 /usr/local/lib/n4ml-wrtc2030/*.py
install -d -m 0755 /usr/local/lib/n4ml-wrtc2030/data
install -m 0644 "$repo_root"/services/wrtc2030/data/* /usr/local/lib/n4ml-wrtc2030/data/
install -d -m 0750 -o n4ml-wrtc2030 -g n4ml-wrtc2030 /var/lib/n4ml-wrtc2030
install -m 0644 "$repo_root/deploy/n4ml-wrtc2030.service" /etc/systemd/system/n4ml-wrtc2030.service

install -d -m 0700 /etc/n4ml-wrtc2030
if [[ ! -s /etc/n4ml-wrtc2030/admin-token ]]; then
  (umask 077; python3 -c 'import secrets; print(secrets.token_hex(32))' > /etc/n4ml-wrtc2030/admin-token)
fi
systemctl daemon-reload
systemctl enable n4ml-wrtc2030
systemctl restart n4ml-wrtc2030
echo "WRTC 2030 API service installed and started on 127.0.0.1:8787."
