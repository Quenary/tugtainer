from collections.abc import Sequence
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest

from backend.const import TUGTAINER_HIDDEN_LABEL, TUGTAINER_PROTECTED_LABEL
from backend.core.container_util.container_labels import (
    get_container_protected_label as real_protected_label,
)
from backend.core.jobs.update.update_job_plan_builder import (
    build_update_job_plan,
)
from backend.modules.settings.settings_enum import ESettingKey
from backend.util.now import now
from shared.runtime.runtime_models import ContainerHostConfig

base_module = "backend.core.jobs.update.update_job_plan_builder"


class DummyContainer:
    def __init__(self, name, labels=None, container_id=None, host_config=None):
        self.name = name
        self.id = container_id
        self.host_config = host_config
        self.labels = labels or {}
        self.config = SimpleNamespace(labels=labels or {})


class DummyDB:
    def __init__(
        self,
        name,
        update_available=True,
        update_enabled=True,
        delay_update_for=None,
        remote_digests_changed_at=None,
        healthcheck_timeout=None,
    ):
        self.name = name
        self.update_available = update_available
        self.update_enabled = update_enabled
        self.delay_update_for = delay_update_for
        self.remote_digests_changed_at = remote_digests_changed_at
        self.healthcheck_timeout = healthcheck_timeout


def _patch_common(mocker, db_list, deps, *, settings=None):
    mock_result = mocker.Mock()
    mock_result.scalars.return_value.all.return_value = db_list

    async_session_mock = AsyncMock()
    async_session_mock.execute.return_value = mock_result

    async def session_ctx(*args, **kwargs):
        return async_session_mock

    async_session_ctx_mock = AsyncMock()
    async_session_ctx_mock.__aenter__ = session_ctx

    mocker.patch(
        f"{base_module}.async_session_maker",
        return_value=async_session_ctx_mock,
    )

    settings_map = {
        ESettingKey.UPDATE_ONLY_RUNNING: False,
        ESettingKey.DELAY_UPDATE_FOR: 0,
        **(settings or {}),
    }

    def get_setting(key):
        return settings_map[key]

    mocker.patch(
        f"{base_module}.SettingsStorage.get",
        side_effect=get_setting,
    )
    mocker.patch(f"{base_module}.get_container_protected_label", return_value=False)
    mocker.patch(f"{base_module}.is_running_container", return_value=True)
    mocker.patch(f"{base_module}.get_service_name", return_value=None)
    mocker.patch(f"{base_module}.get_compose_id", return_value=None)

    def get_deps(container, _label):
        return deps.get(container.name, set())

    mocker.patch(
        f"{base_module}.get_dependencies",
        side_effect=get_deps,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "containers, db_items, deps, manual_for, expected",
    [
        # Простая цепочка DB -> API -> FE (обновляем API)
        (
            ["db", "api", "fe"],
            {
                "db": DummyDB("db", False),
                "api": DummyDB("api", True),
                "fe": DummyDB("fe", False),
            },
            {
                "api": {"db"},
                "fe": {"api"},
                "db": set(),
            },
            [],
            {
                "to_update": {"api"},
                "affected": {"fe"},
                "order": ["db", "api", "fe"],
            },
        ),
        # Пересечение зависимостей (API + Worker)
        (
            ["db", "api", "worker", "fe"],
            {
                "db": DummyDB("db", False),
                "api": DummyDB("api", True),
                "worker": DummyDB("worker", True),
                "fe": DummyDB("fe", False),
            },
            {
                "api": {"db"},
                "worker": {"db"},
                "fe": {"api", "worker"},
                "db": set(),
            },
            [],
            {
                "to_update": {"api", "worker"},
                "affected": {"fe"},
                "order": ["db", "api", "worker", "fe"],
            },
        ),
        # Manual override
        (
            ["db", "api"],
            {
                "db": DummyDB("db", True),
                "api": DummyDB("api", True),
            },
            {
                "api": {"db"},
                "db": set(),
            },
            ["db"],
            {
                "to_update": {"db"},
                "affected": {"api"},
                "order": ["db", "api"],
            },
        ),
        # Большой single-compose (2 цепочки + одиночные)
        (
            [
                "db1",
                "api1",
                "fe1",  # цепочка 1
                "db2",
                "api2",
                "worker2",  # цепочка 2
                "redis",
                "nginx",
                "cron",
                "metrics",  # одиночные
            ],
            {
                "db1": DummyDB("db1", False),
                "api1": DummyDB("api1", True),  # обновляется
                "fe1": DummyDB("fe1", False),
                "db2": DummyDB("db2", False),
                "api2": DummyDB("api2", True),  # обновляется
                "worker2": DummyDB("worker2", False),
                "redis": DummyDB("redis", False),
                "nginx": DummyDB("nginx", False),
                "cron": DummyDB("cron", False),
                "metrics": DummyDB("metrics", False),
            },
            {
                # цепочка 1
                "api1": {"db1"},
                "fe1": {"api1"},
                # цепочка 2
                "api2": {"db2"},
                "worker2": {"api2"},
                # одиночные
                "db1": set(),
                "db2": set(),
                "redis": set(),
                "nginx": set(),
                "cron": set(),
                "metrics": set(),
            },
            [],
            {
                "to_update": {"api1", "api2"},
                "affected": {"fe1", "worker2"},
                # order — set, поэтому просто все задействованные + их deps
                "order": [
                    "db1",
                    "api1",
                    "fe1",
                    "db2",
                    "api2",
                    "worker2",
                ],
            },
        ),
    ],
)
async def test_build_update_job_plan(
    mocker,
    containers: Sequence[str],
    db_items,
    deps,
    manual_for,
    expected,
):
    container_objs = [DummyContainer(name=c) for c in containers]
    _patch_common(mocker, list(db_items.values()), deps)

    manual_objs = [DummyContainer(name=c) for c in manual_for]
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host,
        cast(Any, container_objs),
        cast(Any, manual_objs),
    )

    def assert_topo_order(order, deps):
        pos = {name: i for i, name in enumerate(order)}
        for node, node_deps in deps.items():
            for dep in node_deps:
                assert pos[dep] < pos[node], f"{dep} should be before {node}"

    assert plan.to_update == expected["to_update"]
    assert plan.affected == expected["affected"]
    assert plan.namespace_recreate == expected.get("namespace_recreate", set())
    assert sorted(plan.order) == sorted(expected["order"])
    assert_topo_order(plan.order, deps)


@pytest.mark.asyncio
async def test_build_update_job_plan_excludes_swarm_tasks(mocker):
    task = DummyContainer(
        name="web.1.abc",
        labels={
            "com.docker.swarm.service.id": "svc-id",
            "com.docker.swarm.service.name": "web",
        },
    )
    api = DummyContainer(name="api")
    _patch_common(
        mocker,
        [DummyDB("web.1.abc"), DummyDB("api", update_available=False)],
        {"api": {"web.1.abc"}, "web.1.abc": set()},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host,
        cast(Any, [task, api]),
        cast(Any, [task]),
    )

    assert plan.to_update == set()
    assert plan.affected == set()
    assert plan.order == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "db_kwargs, settings, manual_for, expected_to_update",
    [
        # Delay not elapsed → skip scheduled
        (
            {
                "delay_update_for": None,
                "remote_digests_changed_at": now() - timedelta(seconds=10),
            },
            {ESettingKey.DELAY_UPDATE_FOR: 3600},
            [],
            set(),
        ),
        # Delay elapsed → include
        (
            {
                "delay_update_for": None,
                "remote_digests_changed_at": now() - timedelta(seconds=7200),
            },
            {ESettingKey.DELAY_UPDATE_FOR: 3600},
            [],
            {"api"},
        ),
        # Per-container override blocks while global would allow
        (
            {
                "delay_update_for": 86400,
                "remote_digests_changed_at": now() - timedelta(seconds=7200),
            },
            {ESettingKey.DELAY_UPDATE_FOR: 0},
            [],
            set(),
        ),
        # Null timestamp grandfathered → eligible
        (
            {
                "delay_update_for": None,
                "remote_digests_changed_at": None,
            },
            {ESettingKey.DELAY_UPDATE_FOR: 3600},
            [],
            {"api"},
        ),
        # Manual bypasses delay
        (
            {
                "delay_update_for": None,
                "remote_digests_changed_at": now() - timedelta(seconds=10),
            },
            {ESettingKey.DELAY_UPDATE_FOR: 3600},
            ["api"],
            {"api"},
        ),
    ],
)
async def test_build_update_job_plan_delay_update_for(
    mocker,
    db_kwargs,
    settings,
    manual_for,
    expected_to_update,
):
    db_items = {
        "api": DummyDB("api", True, True, **db_kwargs),
    }
    deps = {"api": set()}
    _patch_common(mocker, list(db_items.values()), deps, settings=settings)

    host = mocker.Mock()
    host.id = 1
    plan = await build_update_job_plan(
        host,
        cast(Any, [DummyContainer(name="api")]),
        cast(Any, [DummyContainer(name=c) for c in manual_for]),
    )
    assert plan.to_update == expected_to_update


@pytest.mark.asyncio
async def test_build_update_job_plan_respects_auto_update_label(mocker):
    from backend.const import TUGTAINER_AUTO_UPDATE_LABEL

    containers = [
        # Label true overrides DB update_enabled=False
        DummyContainer(
            name="lbl_true_db_false",
            labels={TUGTAINER_AUTO_UPDATE_LABEL: "true"},
        ),
        # Label false overrides DB update_enabled=True
        DummyContainer(
            name="lbl_false_db_true",
            labels={TUGTAINER_AUTO_UPDATE_LABEL: "false"},
        ),
        # Label absent, DB True
        DummyContainer(
            name="no_lbl_db_true",
            labels={},
        ),
        # Label absent, DB False
        DummyContainer(
            name="no_lbl_db_false",
            labels={},
        ),
    ]

    db_items = [
        DummyDB("lbl_true_db_false", update_available=True, update_enabled=False),
        DummyDB("lbl_false_db_true", update_available=True, update_enabled=True),
        DummyDB("no_lbl_db_true", update_available=True, update_enabled=True),
        DummyDB("no_lbl_db_false", update_available=True, update_enabled=False),
    ]

    deps = {c.name: set() for c in containers}
    _patch_common(mocker, db_items, deps)

    host = mocker.Mock()
    host.id = 1

    # 1. Scheduled run (manual_for is empty)
    scheduled_plan = await build_update_job_plan(
        host,
        cast(Any, containers),
        cast(Any, []),
    )
    assert scheduled_plan.to_update == {"lbl_true_db_false", "no_lbl_db_true"}

    # 2. Manual run bypasses auto_update label (e.g. user manually triggered update on lbl_false_db_true)
    manual_plan = await build_update_job_plan(
        host,
        cast(Any, containers),
        cast(Any, [DummyContainer(name="lbl_false_db_true")]),
    )
    assert "lbl_false_db_true" in manual_plan.to_update


PARENT_ID = "959798657c96c5d9a98fbd745e5499a84922a7dd6465728df18c4eb905179120"
OTHER_ID = "438c98bbb6b74d0e8e0c1a6b9f5e2d7c0a1b3e5f7890abcd1234ef567890abcd"


def _host(mode: str | None = None, **modes: str | None) -> ContainerHostConfig:
    return ContainerHostConfig(
        network_mode=modes.get("network_mode", mode),
        pid_mode=modes.get("pid_mode"),
        ipc_mode=modes.get("ipc_mode"),
        uts_mode=modes.get("uts_mode"),
    )


def _positions(order: list[str]) -> dict[str, int]:
    return {name: index for index, name in enumerate(order)}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ref",
    [PARENT_ID, PARENT_ID[:12], "vpn", "/vpn"],
)
async def test_namespace_dependent_without_label_is_recreated(mocker, ref: str):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    client = DummyContainer(
        "client",
        container_id=OTHER_ID,
        host_config=_host(f"container:{ref}"),
    )
    _patch_common(
        mocker,
        [DummyDB("vpn", True), DummyDB("client", update_available=False)],
        {"vpn": set(), "client": set()},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(host, cast(Any, [vpn, client]), cast(Any, []))

    assert plan.to_update == {"vpn"}
    assert plan.affected == {"client"}
    assert plan.namespace_recreate == {"client"}
    pos = _positions(plan.order)
    assert pos["vpn"] < pos["client"]


@pytest.mark.asyncio
async def test_namespace_chain_recreates_each_dependent(mocker):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    mid = DummyContainer(
        "mid",
        container_id=OTHER_ID,
        host_config=_host(f"container:{PARENT_ID}"),
    )
    leaf = DummyContainer(
        "leaf",
        host_config=_host(pid_mode="container:mid"),
    )
    _patch_common(
        mocker,
        [
            DummyDB("vpn", True),
            DummyDB("mid", update_available=False),
            DummyDB("leaf", update_available=False),
        ],
        {"vpn": set(), "mid": set(), "leaf": set()},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(host, cast(Any, [leaf, mid, vpn]), cast(Any, []))

    assert plan.to_update == {"vpn"}
    assert plan.affected == {"mid", "leaf"}
    assert plan.namespace_recreate == {"mid", "leaf"}
    pos = _positions(plan.order)
    assert pos["vpn"] < pos["mid"] < pos["leaf"]


@pytest.mark.asyncio
async def test_label_dependency_is_not_namespace_recreate(mocker):
    api = DummyContainer("api", container_id=PARENT_ID)
    fe = DummyContainer("fe", container_id=OTHER_ID)
    _patch_common(
        mocker,
        [DummyDB("api", True), DummyDB("fe", update_available=False)],
        {"api": set(), "fe": {"api"}},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(host, cast(Any, [api, fe]), cast(Any, []))

    assert plan.affected == {"fe"}
    assert plan.namespace_recreate == set()


@pytest.mark.asyncio
async def test_namespace_modes_for_different_containers(mocker):
    net = DummyContainer("net", container_id=PARENT_ID)
    pid = DummyContainer("pid", container_id=OTHER_ID)
    child = DummyContainer(
        "child",
        host_config=_host(
            network_mode=f"container:{PARENT_ID}",
            pid_mode="container:pid",
            ipc_mode="container:missing",
            uts_mode="host",
        ),
    )
    _patch_common(
        mocker,
        [
            DummyDB("net", True),
            DummyDB("pid", update_available=False),
            DummyDB("child", update_available=False),
        ],
        {"net": set(), "pid": set(), "child": set()},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host, cast(Any, [net, pid, child]), cast(Any, [])
    )

    assert plan.to_update == {"net"}
    assert plan.affected == {"child"}
    assert plan.namespace_recreate == {"child"}
    assert "pid" not in plan.affected
    pos = _positions(plan.order)
    assert pos["net"] < pos["child"]
    assert pos["pid"] < pos["child"]


@pytest.mark.asyncio
async def test_unknown_namespace_ref_adds_no_edge(mocker):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    client = DummyContainer(
        "client",
        host_config=_host("container:not-on-this-host"),
    )
    _patch_common(
        mocker,
        [DummyDB("vpn", True), DummyDB("client", update_available=False)],
        {"vpn": set(), "client": set()},
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(host, cast(Any, [vpn, client]), cast(Any, []))

    assert plan.affected == set()
    assert plan.namespace_recreate == set()
    assert plan.order == ["vpn"]


@pytest.mark.asyncio
async def test_stopped_namespace_dependent_is_recreated_without_label(mocker):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    client = DummyContainer(
        "client",
        container_id=OTHER_ID,
        host_config=_host(f"container:{PARENT_ID}"),
    )
    worker = DummyContainer("worker")
    _patch_common(
        mocker,
        [
            DummyDB("vpn", True),
            DummyDB("client", update_available=False),
            DummyDB("worker", update_available=False),
        ],
        {"vpn": set(), "client": set(), "worker": {"vpn"}},
        settings={ESettingKey.UPDATE_ONLY_RUNNING: True},
    )
    mocker.patch(
        f"{base_module}.is_running_container",
        side_effect=lambda container: container.name == "vpn",
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host,
        cast(Any, [vpn, client, worker]),
        cast(Any, []),
    )

    assert plan.to_update == {"vpn"}
    assert plan.affected == {"client"}
    assert plan.namespace_recreate == {"client"}
    assert "worker" not in plan.order
    pos = _positions(plan.order)
    assert pos["vpn"] < pos["client"]


@pytest.mark.asyncio
async def test_stopped_namespace_chain_includes_the_outer_dependent(mocker):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    mid = DummyContainer(
        "mid",
        container_id=OTHER_ID,
        host_config=_host(f"container:{PARENT_ID}"),
    )
    leaf = DummyContainer("leaf", host_config=_host(pid_mode="container:mid"))
    _patch_common(
        mocker,
        [
            DummyDB("vpn", True),
            DummyDB("mid", update_available=False),
            DummyDB("leaf", update_available=False),
        ],
        {"vpn": set(), "mid": set(), "leaf": set()},
        settings={ESettingKey.UPDATE_ONLY_RUNNING: True},
    )
    mocker.patch(
        f"{base_module}.is_running_container",
        side_effect=lambda container: container.name == "vpn",
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host,
        cast(Any, [leaf, mid, vpn]),
        cast(Any, []),
    )

    assert plan.namespace_recreate == {"mid", "leaf"}
    pos = _positions(plan.order)
    assert pos["vpn"] < pos["mid"] < pos["leaf"]


@pytest.mark.asyncio
async def test_protected_and_hidden_namespace_dependents_stay_out(mocker):
    vpn = DummyContainer("vpn", container_id=PARENT_ID)
    protected = DummyContainer(
        "protected-client",
        labels={TUGTAINER_PROTECTED_LABEL: "true"},
        host_config=_host(f"container:{PARENT_ID}"),
    )
    hidden = DummyContainer(
        "hidden-client",
        labels={TUGTAINER_HIDDEN_LABEL: "true"},
        host_config=_host(f"container:{PARENT_ID}"),
    )
    _patch_common(
        mocker,
        [
            DummyDB("vpn", True),
            DummyDB("protected-client", update_available=False),
            DummyDB("hidden-client", update_available=False),
        ],
        {"vpn": set(), "protected-client": set(), "hidden-client": set()},
    )
    mocker.patch(
        f"{base_module}.get_container_protected_label",
        side_effect=real_protected_label,
    )
    host = mocker.Mock()
    host.id = 1

    plan = await build_update_job_plan(
        host,
        cast(Any, [vpn, protected, hidden]),
        cast(Any, []),
    )

    assert plan.to_update == {"vpn"}
    assert plan.affected == set()
    assert plan.namespace_recreate == set()
    assert plan.order == ["vpn"]
