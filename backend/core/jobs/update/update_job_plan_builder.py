from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, cast

from sqlalchemy import select

from backend.const import (
    DOCKER_COMPOSE_DEPENDS_ON_LABEL,
    TUGTAINER_DEPENDS_ON_LABEL,
)
from backend.core.container_util.container_labels import (
    get_container_auto_update_label,
    get_container_hidden_label,
    get_container_protected_label,
)
from backend.core.container_util.get_service_name import get_service_name
from backend.core.container_util.is_running_container import is_running_container
from backend.core.container_util.swarm_managed import swarm_service_name
from backend.db.session import async_session_maker
from backend.modules.containers.containers_model import (
    ContainersModel,
)
from backend.modules.hosts.hosts_model import HostsModel
from backend.modules.settings.settings_enum import ESettingKey
from backend.modules.settings.settings_storage import SettingsStorage
from backend.util.now import now
from shared.runtime.runtime_models import (
    ContainerInspectResult,
)

from .namespace_mode import (
    build_namespace_index,
    namespace_dependency_names,
    namespace_recreate_names,
)
from .update_util import (
    get_compose_id,
    get_container_healthcheck_timeout,
    get_dependencies,
)


@dataclass
class UpdateJobPlan:
    to_update: set[str]
    affected: set[str]
    order: list[str]
    healthcheck_timeouts: dict[str, int]
    # Dependents recreated (same image) because they join a namespace of a
    # container this plan recreates. They are also in affected.
    namespace_recreate: set[str] = field(default_factory=set)


async def build_update_job_plan(
    host: HostsModel,
    containers: Sequence[ContainerInspectResult],
    manual_for: Sequence[ContainerInspectResult] | None = None,
) -> UpdateJobPlan:
    """
    Get update plan for the given containers.
    :param host: host data
    :param containers: containers to process
    :param manual_for: override updatable containers (for manual runs)
    """
    if manual_for is None:
        manual_for = []
    update_only_running: Final = SettingsStorage.get(ESettingKey.UPDATE_ONLY_RUNNING)
    global_delay: Final = SettingsStorage.get(ESettingKey.DELAY_UPDATE_FOR)
    async with async_session_maker() as session:
        containers_db: Final = {
            c.name: c
            for c in (
                await session.execute(
                    select(ContainersModel).where(ContainersModel.host_id == host.id)
                )
            )
            .scalars()
            .all()
        }

    incoming = list(containers)

    # Hidden and protected containers are never stopped or recreated.
    # A shared namespace that then keeps an old id is the operator's choice.
    def _untouchable(c: ContainerInspectResult) -> bool:
        labels = c.config.labels if c.config else None
        return (
            get_container_protected_label(c) is True
            or get_container_hidden_label(c) is True
            or swarm_service_name(labels) is not None
        )

    def _container_can_be_recreated(c: ContainerInspectResult) -> bool:
        return not _untouchable(c) and (
            is_running_container(c) or not update_only_running
        )

    containers = [c for c in incoming if _container_can_be_recreated(c)]
    manual_for = [c for c in manual_for if _container_can_be_recreated(c)]

    to_update: set[str] = set()
    if manual_for:
        for c in manual_for:
            c_name = cast(str, c.name)
            c_db = containers_db.get(c_name)
            if c_db and c_db.update_available:
                to_update.add(c_name)
    else:
        _now = now()
        for c in containers:
            c_name = cast(str, c.name)
            c_db = containers_db.get(c_name)
            lbl = get_container_auto_update_label(c)
            auto_update_enabled = (
                lbl if lbl is not None else bool(c_db and c_db.update_enabled)
            )
            if not (c_db and c_db.update_available and auto_update_enabled):
                continue
            effective_delay = (
                c_db.delay_update_for
                if c_db.delay_update_for is not None
                else global_delay
            )
            if effective_delay > 0 and c_db.remote_digests_changed_at:
                elapsed = (_now - c_db.remote_digests_changed_at).total_seconds()
                if elapsed < effective_delay:
                    continue
            to_update.add(c_name)

    # A stopped container is not updated, but a shared namespace still has to
    # point at the new id. Protected, hidden, and Swarm containers stay out.
    namespace_index = build_namespace_index(
        [c for c in incoming if not _untouchable(c)]
    )
    present = {cast(str, c.name) for c in containers}
    added = True
    while added:
        added = False
        for c in incoming:
            c_name = cast(str, c.name)
            if c_name in present or _untouchable(c):
                continue
            if namespace_dependency_names(c, namespace_index) & present:
                containers.append(c)
                present.add(c_name)
                added = True

    # region Dependency graphs
    compose_service_names: dict[
        str, dict[str, str]
    ] = {}  # Map of service name to container name per compose
    depends_on_map: dict[str, set[str]] = {}  # Container to dependencies
    dependables_map: dict[str, set[str]] = {}  # Container to dependables (reverse)

    for c in containers:
        c_name = cast(str, c.name)
        srvn = get_service_name(c)
        compose_id = get_compose_id(c)
        if srvn and compose_id:
            if not isinstance(compose_service_names.get(compose_id), dict):
                compose_service_names[compose_id] = {}
            compose_service_names[compose_id][srvn] = c_name

    for c in containers:
        c_name = cast(str, c.name)
        depends_on_map[c_name] = get_dependencies(c, TUGTAINER_DEPENDS_ON_LABEL)

        compose_id = get_compose_id(c)

        if compose_id:
            neighbors = compose_service_names.get(compose_id, {})
            for d in get_dependencies(c, DOCKER_COMPOSE_DEPENDS_ON_LABEL):
                if d_name := neighbors.get(d):
                    depends_on_map[c_name].add(d_name)

    namespace_deps: dict[str, set[str]] = {}
    for c in containers:
        c_name = cast(str, c.name)
        found = namespace_dependency_names(c, namespace_index)
        namespace_deps[c_name] = found
        depends_on_map[c_name].update(found)

    for name, deps in depends_on_map.items():
        for dep in deps:
            if not isinstance(dependables_map.get(dep), set):
                dependables_map[dep] = set()
            dependables_map[dep].add(name)
    # endregion

    # region Affected (BFS over dependables_map)
    affected: set[str] = set()
    queue: list[str] = list(to_update)

    while queue:
        node = queue.pop(0)
        if node in affected:
            continue

        if node not in to_update:
            affected.add(node)

        for dep in dependables_map.get(node, set()):
            if dep not in affected:
                queue.append(dep)
    namespace_recreate = namespace_recreate_names(to_update, namespace_deps)
    # endregion

    # region Topological sort
    visited: set[str] = set()
    order: list[str] = []

    def dfs(node: str):
        if node in visited:
            return
        visited.add(node)

        for dep in depends_on_map.get(node, set()):
            dfs(dep)

        order.append(node)

    for n in affected | to_update:
        dfs(n)
    # endregion

    # filter only existing
    all_names = {cast(str, c.name) for c in containers}
    to_update &= all_names
    affected &= all_names
    namespace_recreate &= all_names
    order = [item for item in order if item in all_names]
    healthcheck_timeouts = {
        c_name: get_container_healthcheck_timeout(host, containers_db.get(c_name))
        for c_name in all_names
    }

    return UpdateJobPlan(
        to_update=to_update,
        affected=affected,
        order=order,
        healthcheck_timeouts=healthcheck_timeouts,
        namespace_recreate=namespace_recreate,
    )
