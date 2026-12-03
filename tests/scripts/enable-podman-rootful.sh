#!/usr/bin/env bash
# Enable the rootful Podman API socket for the application suite.
# Leaves Docker and /var/run/docker.sock alone. Does not install packages
# and does not install podman-docker.
#
# The registries drop-in replaces unqualified-search-registries with
# docker.io and marks the local test registries as insecure.
#
#   sudo apt-get install -y podman
#   sudo bash tests/scripts/enable-podman-rootful.sh
set -euo pipefail

socket=/run/podman/podman.sock
registries=/etc/containers/registries.conf.d/99-tugtainer.conf
socket_dropin=/etc/systemd/system/podman.socket.d/tugtainer.conf
tmpfiles=/etc/tmpfiles.d/tugtainer-podman.conf

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root: sudo bash $0" >&2
  exit 1
fi

if ! command -v podman >/dev/null 2>&1; then
  echo "podman is not installed. Install the podman package, not podman-docker." >&2
  exit 1
fi

if ! getent group docker >/dev/null; then
  echo "group docker does not exist; refusing to open the Podman socket another way" >&2
  exit 1
fi

if [[ ! -d /run/systemd/system ]]; then
  echo "systemd is not running; podman.socket cannot be enabled" >&2
  exit 1
fi

if ! systemctl cat podman.socket >/dev/null 2>&1; then
  echo "podman.socket unit is not installed" >&2
  exit 1
fi

install -d -m 0755 /etc/containers/registries.conf.d
cat >"$registries" <<'EOF'
unqualified-search-registries = ["docker.io"]

[[registry]]
location = "localhost:5000"
insecure = true

[[registry]]
location = "localhost:5001"
insecure = true

[[registry]]
location = "localhost:5002"
insecure = true

[[registry]]
location = "127.0.0.1:5000"
insecure = true

[[registry]]
location = "127.0.0.1:5001"
insecure = true

[[registry]]
location = "127.0.0.1:5002"
insecure = true
EOF

install -d -m 0755 /etc/systemd/system/podman.socket.d
cat >"$socket_dropin" <<'EOF'
[Socket]
SocketMode=0660
SocketGroup=docker
DirectoryMode=0755
EOF

cat >"$tmpfiles" <<'EOF'
d /run/podman 0755 root root -
EOF
systemd-tmpfiles --create "$tmpfiles"

systemctl daemon-reload
systemctl enable podman.socket
systemctl restart podman.socket
chmod 755 /run/podman

if [[ ! -S "$socket" ]]; then
  echo "podman.socket did not create $socket" >&2
  systemctl status podman.socket --no-pager >&2 || true
  exit 1
fi

sock_group=$(stat -c '%G' "$socket")
if [[ "$sock_group" != docker ]]; then
  echo "socket group is ${sock_group}, expected docker" >&2
  exit 1
fi

podman --url "unix://${socket}" version >/dev/null

if [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]]; then
  if ! sudo -u "$SUDO_USER" -- podman --url "unix://${socket}" version >/dev/null; then
    echo "user ${SUDO_USER} cannot connect to ${socket}" >&2
    exit 1
  fi
fi

echo "Rootful Podman socket is listening at ${socket}"
