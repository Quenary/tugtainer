#!/usr/bin/env bash
# One suite against the host engine, a nested Docker 24 daemon, or rootful Podman.
# TUGTAINER_ENGINE=24 starts that daemon and leaves the host engine alone.
# TUGTAINER_ENGINE=podman points Compose at the rootful Podman socket and does
# not init Swarm. TUGTAINER_SOCKET overrides that host socket path.
# TUGTAINER_SWARM=1 inits Swarm on the target daemon when it is not already a
# node, and leaves only when this run performed the init.
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tests_dir=$(cd "$script_dir/.." && pwd)
root=$(cd "$tests_dir/.." && pwd)
cd "$tests_dir"

engine=${TUGTAINER_ENGINE:-host}
dind_name=tugtainer-docker24
api_port=23754
app_port=9414
swarm_inited=0
podman_docker_config=
podman_app_config=

host_docker() {
  docker -H unix:///var/run/docker.sock "$@"
}

compose_app() {
  local -a files=(-f "$tests_dir/docker-compose.app.yml")
  if [[ "$engine" == podman ]]; then
    files+=(-f "$tests_dir/docker-compose.podman.yml")
  fi
  docker compose -p tugtainer-tests-app "${files[@]}" "$@"
}

compose_runner() {
  local -a files=(-f "$tests_dir/docker-compose.test.yml")
  if [[ "$engine" == podman ]]; then
    files+=(-f "$tests_dir/docker-compose.podman-test.yml")
  fi
  docker compose -p tugtainer-tests-runner "${files[@]}" "$@"
}

cleanup() {
  local status=$?
  compose_app down -v || true
  if [[ "$swarm_inited" -eq 1 ]]; then
    docker swarm leave --force || true
  fi
  if [[ "$engine" == 24 ]]; then
    # The dind image declares VOLUME /var/lib/docker. -v drops that anonymous
    # volume; otherwise each run leaves the Engine 24 graph on the host.
    host_docker rm -fv "$dind_name" >/dev/null 2>&1 || true
  fi
  if [[ -n "$podman_docker_config" ]]; then
    rm -rf "$podman_docker_config"
  fi
  if [[ -n "$podman_app_config" ]]; then
    rm -rf "$podman_app_config"
  fi
  exit "$status"
}
trap cleanup EXIT

socket=${TUGTAINER_SOCKET:-}
if [[ -z "$socket" ]]; then
  if [[ "$engine" == podman ]]; then
    socket=/run/podman/podman.sock
  else
    socket=/var/run/docker.sock
  fi
fi
export TUGTAINER_SOCKET=$socket

if [[ "$engine" == podman ]]; then
  # Bake would build with Buildx on Docker, then Compose would run that image
  # on Podman. The classic builder talks to the compat API on this socket.
  export DOCKER_HOST="unix://${socket}"
  export DOCKER_BUILDKIT=0
  export COMPOSE_BAKE=false
  export TUGTAINER_SWARM=0
  # Compose forwards ~/.docker/config.json into the build request. Podman
  # rejects Docker Hub credential blobs that Docker accepts. This suite pulls
  # public images and its own localhost registries, so the run gets an empty
  # config and leaves the caller's file in place.
  podman_docker_config=$(mktemp -d)
  printf '{}\n' >"$podman_docker_config/config.json"
  export DOCKER_CONFIG=$podman_docker_config
  # Manifest checks use the app's own registry client, not the engine login.
  # Compose keeps the empty config above: Podman rejects the credential blob
  # on build. Playwright does not use DOCKER_CONFIG either. It reads this
  # directory only to authenticate Docker Hub pulls. The app gets the
  # private-registry fixture plus the caller's Docker Hub entry, when present.
  podman_app_config=$(mktemp -d)
  python3 - "$tests_dir/fixtures/private-registry/config.json" \
    "${HOME}/.docker/config.json" \
    "$podman_app_config/config.json" <<'PY'
import json
import sys
from pathlib import Path

fixture, source, dest = sys.argv[1:]
base = json.loads(Path(fixture).read_text())
auths = base.setdefault("auths", {})
hub_key = "https://index.docker.io/v1/"
found = False
src = Path(source)
if src.is_file():
    data = json.loads(src.read_text())
    entry = (data.get("auths") or {}).get(hub_key)
    if (
        isinstance(entry, dict)
        and isinstance(entry.get("auth"), str)
        and entry["auth"].strip()
    ):
        auths[hub_key] = {"auth": entry["auth"]}
        found = True
Path(dest).write_text(json.dumps(base) + "\n")
if not found:
    print(
        "Docker Hub login was not found; registry checks stay anonymous",
        file=sys.stderr,
    )
PY
  chmod 600 "$podman_app_config/config.json"
  export TUGTAINER_APP_DOCKER_CONFIG=$podman_app_config/config.json
  export TUGTAINER_APP_DOCKER_CONFIG_DIR=$podman_app_config
fi

if [[ "$engine" == 24 ]]; then
  export DOCKER_HOST="tcp://127.0.0.1:${api_port}"
  # Playwright's npm cache is a bind mount. The nested daemon only sees the
  # repo mount, so the cache has to live inside it.
  cache=${TUGTAINER_NPM_CACHE:-}
  if [[ -z "$cache" || ( "$cache" != "$root" && "$cache" != "$root"/* ) ]]; then
    cache=$root/.npm
  fi
  mkdir -p "$cache"
  export TUGTAINER_NPM_CACHE=$cache

  host_docker rm -fv "$dind_name" >/dev/null 2>&1 || true
  host_docker run -d --name "$dind_name" --privileged \
    -v "$root:$root" \
    -p "127.0.0.1:${api_port}:2375" \
    -p "127.0.0.1:${app_port}:9412" \
    -p "127.0.0.1:5000:5000" \
    docker:24.0.9-dind \
    dockerd \
      --host=unix:///var/run/docker.sock \
      --host=tcp://0.0.0.0:2375 \
      --tls=false \
      --insecure-registry=localhost:5000 \
      --insecure-registry=localhost:5001 \
      --insecure-registry=localhost:5002

  ready=0
  for _ in $(seq 1 60); do
    if docker version >/dev/null 2>&1; then
      ready=1
      break
    fi
    sleep 1
  done
  if [[ "$ready" -ne 1 ]]; then
    echo "Docker 24 daemon did not become ready" >&2
    host_docker logs "$dind_name" >&2 || true
    exit 1
  fi
fi

if [[ "${TUGTAINER_SWARM:-}" == 1 ]]; then
  state=$(docker info --format '{{.Swarm.LocalNodeState}}')
  if [[ "$state" != active ]]; then
    if docker swarm init --advertise-addr 127.0.0.1; then
      swarm_inited=1
    else
      echo "Swarm init failed, Swarm specs will be skipped" >&2
      export TUGTAINER_SWARM=0
    fi
  else
    echo "Docker is already a Swarm node; this script will not leave the swarm."
  fi
fi

compose_app up -d --build --wait
if [[ "$engine" == 24 ]]; then
  # The build cache is not needed once the containers are up. Dropping it
  # leaves room in the dind volume for the self-update pull.
  docker builder prune -af >/dev/null
fi

# On the app network, talking to app.tugtainer.test. The published port on the
# host goes through two proxies, and a request on a reused connection is reset
# after the self-update spec attaches a network.
status=0
compose_runner run --rm playwright || status=$?
if [[ "$status" -ne 0 ]]; then
  echo '--- containers ---' >&2
  docker ps -a >&2 || true
  echo '--- app logs ---' >&2
  docker logs tests-tugtainer --tail 200 >&2 || true
  echo '--- helper logs ---' >&2
  docker logs tests-tugtainer-self-update --tail 200 >&2 || true
fi
exit "$status"
