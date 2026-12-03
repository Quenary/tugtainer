"""Shared container namespaces (network, PID, IPC, UTS).

Docker stores ``container:<id or name>`` on HostConfig. After the target is
recreated that id no longer exists, so the dependent has to be recreated too.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from shared.runtime.runtime_models import ContainerInspectResult
from shared.schemas.container_schemas import CreateContainerRequestBodySchema

_PREFIX = "container:"
_MIN_ID_PREFIX = 12


def namespace_ref(mode: str | None) -> str | None:
    """Return the container id or name inside a ``container:`` mode."""
    if not mode or not mode.startswith(_PREFIX):
        return None
    ref = mode[len(_PREFIX) :].strip().lstrip("/")
    return ref or None


@dataclass(frozen=True)
class NamespaceIndex:
    by_name: dict[str, str]
    by_id: dict[str, str]


def build_namespace_index(
    containers: Sequence[ContainerInspectResult],
) -> NamespaceIndex:
    by_name: dict[str, str] = {}
    by_id: dict[str, str] = {}
    for container in containers:
        name = container.name
        if not name:
            continue
        by_name[name] = name
        container_id = getattr(container, "id", None)
        if container_id:
            by_id[container_id.lower()] = name
    return NamespaceIndex(by_name=by_name, by_id=by_id)


def resolve_namespace_container(ref: str, index: NamespaceIndex) -> str | None:
    """Match a namespace ref to a container name on this host.

    A ref is a container name, a full id, or a unique id prefix of at least
    12 characters. An ambiguous prefix matches nothing.
    """
    token = ref.strip().lstrip("/")
    if not token:
        return None
    if token in index.by_name:
        return index.by_name[token]
    lowered = token.lower()
    if lowered in index.by_id:
        return index.by_id[lowered]
    if len(lowered) < _MIN_ID_PREFIX:
        return None
    matches = {
        name
        for container_id, name in index.by_id.items()
        if container_id.startswith(lowered)
    }
    if len(matches) == 1:
        return next(iter(matches))
    return None


def _host_modes(container: ContainerInspectResult) -> tuple[str | None, ...]:
    host = getattr(container, "host_config", None)
    if host is None:
        return ()
    return (
        getattr(host, "network_mode", None),
        getattr(host, "pid_mode", None),
        getattr(host, "ipc_mode", None),
        getattr(host, "uts_mode", None),
    )


def namespace_dependency_names(
    container: ContainerInspectResult,
    index: NamespaceIndex,
) -> set[str]:
    """Containers whose namespace this container joins."""
    deps: set[str] = set()
    for mode in _host_modes(container):
        ref = namespace_ref(mode)
        if ref is None:
            continue
        resolved = resolve_namespace_container(ref, index)
        if resolved and resolved != container.name:
            deps.add(resolved)
    return deps


def namespace_recreate_names(
    to_update: set[str],
    namespace_deps: Mapping[str, set[str]],
) -> set[str]:
    """Dependents that must be recreated because a namespace target is updated.

    Containers that are themselves updated are left out: their recreate path
    rewrites the mode. The walk is transitive, so a container that joins an
    intermediate dependent is included.
    """
    reverse: dict[str, set[str]] = {}
    for name, deps in namespace_deps.items():
        for dep in deps:
            reverse.setdefault(dep, set()).add(name)

    recreate: set[str] = set()
    seen: set[str] = set()
    queue = list(to_update)
    while queue:
        node = queue.pop(0)
        if node in seen:
            continue
        seen.add(node)
        for child in reverse.get(node, ()):
            if child not in to_update:
                recreate.add(child)
            queue.append(child)
    return recreate


def _lookup_new_id(ref: str, id_by_ref: Mapping[str, str]) -> str | None:
    token = ref.strip().lstrip("/")
    if not token:
        return None
    if token in id_by_ref:
        return id_by_ref[token]
    lowered = token.lower()
    if lowered in id_by_ref:
        return id_by_ref[lowered]
    return None


def namespace_config_needs_retarget(
    config: CreateContainerRequestBodySchema,
    id_by_ref: Mapping[str, str],
) -> bool:
    """True when a create body still points at a container recreated earlier."""
    if config.networks:
        updated = retarget_mode(config.networks[0], id_by_ref)
        if updated != config.networks[0]:
            return True
    for mode in (config.pid, config.ipc, config.uts):
        if retarget_mode(mode, id_by_ref) != mode:
            return True
    return False


def retarget_mode(mode: str | None, id_by_ref: Mapping[str, str]) -> str | None:
    """Point a ``container:`` mode at the new id, or leave it unchanged."""
    ref = namespace_ref(mode)
    if ref is None:
        return mode
    new_id = _lookup_new_id(ref, id_by_ref)
    if not new_id:
        return mode
    return f"container:{new_id}"


def retarget_namespace_config(
    config: CreateContainerRequestBodySchema,
    id_by_ref: Mapping[str, str],
) -> None:
    """Rewrite namespace modes in a create body to containers recreated earlier."""
    if config.networks:
        current = config.networks[0]
        updated = retarget_mode(current, id_by_ref)
        if updated is not None and updated != current:
            config.networks = [updated, *config.networks[1:]]
    config.pid = retarget_mode(config.pid, id_by_ref)
    config.ipc = retarget_mode(config.ipc, id_by_ref)
    config.uts = retarget_mode(config.uts, id_by_ref)


def remember_recreated_container(
    id_by_ref: dict[str, str],
    *,
    name: str,
    old_id: str | None,
    new_id: str | None,
) -> None:
    """Record names and ids that later namespace modes may still point at."""
    if not new_id:
        return
    id_by_ref[name] = new_id
    if not old_id:
        return
    id_by_ref[old_id] = new_id
    id_by_ref[old_id.lower()] = new_id
    if len(old_id) >= _MIN_ID_PREFIX:
        short = old_id[:_MIN_ID_PREFIX]
        id_by_ref[short] = new_id
        id_by_ref[short.lower()] = new_id
