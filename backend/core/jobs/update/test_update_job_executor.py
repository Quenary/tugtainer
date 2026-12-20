from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_mock import MockerFixture

from backend.core.jobs.update.update_job_executor import execute_update_job
from backend.core.jobs.update.update_job_plan_builder import UpdateJobPlan
from backend.enums.hook_name_enum import EHookName
from shared.agent_protocol import AGENT_UPGRADE_MESSAGE, AgentProtocol
from shared.runtime.runtime_errors import RuntimePreflightError
from shared.runtime.runtime_models import (
    ContainerInspectResult,
    ImageInspectResult,
    RuntimeVersion,
)
from shared.schemas.container_schemas import CreateContainerRequestBodySchema

base_module = "backend.core.jobs.update.update_job_executor"


@pytest.mark.asyncio
async def test_pre_update_hook_failure_skips_stop(mocker: MockerFixture) -> None:
    container = SimpleNamespace(
        name="web",
        image="sha256:local",
        config=SimpleNamespace(image="nginx:latest"),
        state=SimpleNamespace(status="running", health=None),
    )
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=MagicMock(id="sha256:local"))
    client.image.pull = AsyncMock(return_value=MagicMock(id="sha256:remote"))
    client.container.inspect = AsyncMock(return_value=container)
    client.container.stop = AsyncMock()
    client.container.start = AsyncMock()
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="dev", protocol=2)
    )

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", True)
    mocker.patch(
        f"{base_module}.get_hooks_map",
        new=AsyncMock(return_value={"web": SimpleNamespace()}),
    )

    async def hooks(_client, _name, _hooks, hook_name):
        if hook_name == EHookName.PRE_UPDATE:
            return [RuntimeError("hook failed")]
        return []

    mocker.patch(f"{base_module}.run_hooks", side_effect=hooks)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(MagicMock(), []),
    )
    mocker.patch(
        f"{base_module}.diff_container_config_with_image",
        return_value=MagicMock(),
    )
    mocker.patch(f"{base_module}.build_create_request", return_value=({}, None))
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    client.container.stop.assert_not_called()
    assert results[0].result == "failed"
    assert results[0].error == "hook failed"


IMAGE_ID = "sha256:61c85c01de8f04200a01a42dadf9a23ff9961ee37bb12fdb6d6634034e4cb902"


@pytest.mark.asyncio
async def test_image_id_is_resolved_before_pull(mocker: MockerFixture) -> None:
    container = SimpleNamespace(
        name="web",
        image=IMAGE_ID,
        config=SimpleNamespace(image=IMAGE_ID),
        state=SimpleNamespace(status="running", health=None),
    )
    local_image = ImageInspectResult(
        id=IMAGE_ID,
        repo_tags=[
            "portainer/portainer-ce:latest",
            "portainer/portainer-ce:lts",
            "portainer/portainer-ce:2.45.6",
        ],
        repo_digests=[
            "portainer/portainer-ce@sha256:"
            "18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639"
        ],
    )
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=local_image)
    client.image.pull = AsyncMock(side_effect=RuntimeError("stop after pull"))
    client.container.inspect = AsyncMock(return_value=container)
    client.container.stop = AsyncMock()
    client.container.start = AsyncMock()
    client.container.exists = AsyncMock(return_value=True)
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="dev", protocol=2)
    )

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(MagicMock(), []),
    )
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    pulled = client.image.pull.await_args.args[0]
    assert pulled.image == "portainer/portainer-ce:lts"


@pytest.mark.asyncio
async def test_unresolved_image_id_does_not_pull(mocker: MockerFixture) -> None:
    container = SimpleNamespace(
        name="web",
        image=IMAGE_ID,
        config=SimpleNamespace(image=IMAGE_ID),
        state=SimpleNamespace(status="running", health=None),
    )
    client = MagicMock()
    client.image.inspect = AsyncMock(
        return_value=ImageInspectResult(id=IMAGE_ID, repo_tags=[], repo_digests=[])
    )
    client.image.pull = AsyncMock()
    client.container.inspect = AsyncMock(return_value=container)
    client.container.stop = AsyncMock()
    client.container.start = AsyncMock()
    client.container.exists = AsyncMock(return_value=True)
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="dev", protocol=2)
    )

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(MagicMock(), []),
    )
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    client.image.pull.assert_not_called()
    assert results[0].result == "failed"
    assert results[0].error is not None
    assert "Cannot resolve image ID" in results[0].error


@pytest.mark.asyncio
async def test_image_id_update_recreates_from_resolved_tag(
    mocker: MockerFixture,
) -> None:
    container = ContainerInspectResult.model_validate(
        {
            "id": "c1",
            "name": "web",
            "image": IMAGE_ID,
            "config": {"image": IMAGE_ID},
            "state": {"status": "running"},
            "host_config": {},
        }
    )
    local_image = ImageInspectResult.model_validate(
        {
            "id": IMAGE_ID,
            "repo_tags": [
                "portainer/portainer-ce:latest",
                "portainer/portainer-ce:lts",
            ],
            "repo_digests": [
                "portainer/portainer-ce@sha256:"
                "18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639"
            ],
            "config": {"labels": {}},
        }
    )
    remote_image = ImageInspectResult.model_validate(
        {
            "id": "sha256:remote",
            "repo_tags": ["portainer/portainer-ce:lts"],
            "config": {"labels": {}},
        }
    )
    client = _client()
    client.image.inspect = AsyncMock(return_value=local_image)
    client.image.pull = AsyncMock(return_value=remote_image)
    created: list[CreateContainerRequestBodySchema] = []

    async def create(body: CreateContainerRequestBodySchema) -> ContainerInspectResult:
        created.append(body)
        return ContainerInspectResult.model_validate(
            {
                "id": "c2",
                "name": "web",
                "image": remote_image.id,
                "config": {"image": body.image},
                "state": {"status": "running", "health": {"status": "healthy"}},
            }
        )

    client.container.create = AsyncMock(side_effect=create)
    client.container.inspect = AsyncMock(return_value=container)
    _patch_successful_update(mocker, client)
    mocker.patch(
        f"{base_module}.disconnect_all_networks",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],
        plan,
        docker_version=None,
    )

    assert results[0].result == "updated"
    assert created[0].image == "portainer/portainer-ce:lts"


@pytest.mark.asyncio
async def test_image_id_rollback_keeps_previous_image_id(
    mocker: MockerFixture,
) -> None:
    container = ContainerInspectResult.model_validate(
        {
            "id": "c1",
            "name": "web",
            "image": IMAGE_ID,
            "config": {"image": IMAGE_ID},
            "state": {"status": "running"},
            "host_config": {},
        }
    )
    local_image = ImageInspectResult.model_validate(
        {
            "id": IMAGE_ID,
            "repo_tags": ["portainer/portainer-ce:lts"],
            "repo_digests": [
                "portainer/portainer-ce@sha256:"
                "18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639"
            ],
            "config": {"labels": {}},
        }
    )
    remote_image = ImageInspectResult.model_validate(
        {
            "id": "sha256:remote",
            "repo_tags": ["portainer/portainer-ce:lts"],
            "config": {"labels": {}},
        }
    )
    client = _client()
    client.image.inspect = AsyncMock(return_value=local_image)
    client.image.pull = AsyncMock(return_value=remote_image)
    client.image.tag = AsyncMock(side_effect=Exception("tag failed"))
    created: list[CreateContainerRequestBodySchema] = []

    async def create(body: CreateContainerRequestBodySchema) -> ContainerInspectResult:
        created.append(body)
        return ContainerInspectResult.model_validate(
            {
                "id": "c2",
                "name": "web",
                "image": remote_image.id,
                "config": {"image": body.image},
                "state": {"status": "running", "health": {"status": "healthy"}},
            }
        )

    client.container.create = AsyncMock(side_effect=create)
    _patch_successful_update(mocker, client)
    health_checks = {"count": 0}

    async def healthy(_client, inspected, _timeout):
        health_checks["count"] += 1
        return health_checks["count"] > 1, inspected

    mocker.patch(f"{base_module}.wait_for_container_healthy", side_effect=healthy)
    mocker.patch(
        f"{base_module}.disconnect_all_networks",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],
        plan,
        docker_version=None,
    )

    assert results[0].result == "rolled_back"
    assert [body.image for body in created] == [
        "portainer/portainer-ce:lts",
        IMAGE_ID,
    ]


@pytest.mark.asyncio
async def test_image_pull_failure_is_recorded(mocker: MockerFixture) -> None:
    container = SimpleNamespace(
        name="web",
        image="sha256:local",
        config=SimpleNamespace(image="nginx:latest"),
        state=SimpleNamespace(status="running", health=None),
    )
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=MagicMock(id="sha256:local"))
    client.image.pull = AsyncMock(side_effect=RuntimeError("pull failed"))
    client.container.inspect = AsyncMock(return_value=container)
    client.container.stop = AsyncMock()
    client.container.start = AsyncMock()
    client.container.exists = AsyncMock(return_value=True)
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="dev", protocol=2)
    )

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(MagicMock(), []),
    )
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    assert results[0].result == "failed"
    assert results[0].error == "pull failed"


def _running(name: str) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        image="sha256:local",
        config=SimpleNamespace(image="nginx:latest"),
        state=SimpleNamespace(status="running", health=None),
    )


def _client() -> MagicMock:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=MagicMock(id="sha256:local"))
    client.image.pull = AsyncMock(return_value=MagicMock(id="sha256:remote"))
    client.container.inspect = AsyncMock()
    client.container.stop = AsyncMock()
    client.container.remove = AsyncMock()
    client.container.start = AsyncMock()
    client.container.exists = AsyncMock(return_value=True)
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="dev", protocol=2)
    )
    return client


@pytest.mark.asyncio
async def test_preflight_failure_leaves_container_and_dependent(
    mocker: MockerFixture,
) -> None:
    web = _running("web")
    db = _running("db")
    client = _client()
    rollback = CreateContainerRequestBodySchema(image="nginx:old", name="web")
    merged = CreateContainerRequestBodySchema(image="nginx:new", name="web")
    seen: list[CreateContainerRequestBodySchema] = []

    def build(body, *, capabilities=None):
        assert capabilities is not None
        assert capabilities.runtime_type == "docker"
        assert capabilities.api_version == "1.44"
        seen.append(body)
        if body is merged:
            raise RuntimePreflightError(
                "VolumeOptions.Subpath requires Docker API >= 1.45, "
                "but the target API is 1.44"
            )
        return {}, None

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(rollback, []),
    )
    mocker.patch(
        f"{base_module}.diff_container_config_with_image",
        return_value=merged,
    )
    mocker.patch(f"{base_module}.build_create_request", side_effect=build)
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected={"db"},
        order=["web", "db"],
        healthcheck_timeouts={"web": 1, "db": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [web, db],  # type: ignore[list-item]
        plan,
        docker_version=RuntimeVersion(negotiated_api="1.44"),
    )

    assert seen == [rollback, merged]
    client.container.stop.assert_not_called()
    client.container.remove.assert_not_called()
    client.container.start.assert_not_called()
    web_result = next(result for result in results if result.name == "web")
    assert web_result.result == "failed"
    assert web_result.error is not None
    assert "VolumeOptions.Subpath" in web_result.error


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [
        ValueError("invalid literal for int() with base 10: 'nope'"),
        TypeError("restart count must be a string"),
    ],
)
async def test_config_prepare_error_leaves_container_and_dependent(
    mocker: MockerFixture,
    exc: Exception,
) -> None:
    web = _running("web")
    db = _running("db")
    client = _client()
    rollback = CreateContainerRequestBodySchema(image="nginx:old", name="web")
    merged = CreateContainerRequestBodySchema(image="nginx:new", name="web")

    def build(body, *, capabilities=None):
        assert capabilities is not None
        if body is merged:
            raise exc
        return {}, None

    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(
        f"{base_module}.get_container_config",
        return_value=(rollback, []),
    )
    mocker.patch(
        f"{base_module}.diff_container_config_with_image",
        return_value=merged,
    )
    mocker.patch(f"{base_module}.build_create_request", side_effect=build)
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )

    plan = UpdateJobPlan(
        to_update={"web"},
        affected={"db"},
        order=["web", "db"],
        healthcheck_timeouts={"web": 1, "db": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [web, db],  # type: ignore[list-item]
        plan,
        docker_version=RuntimeVersion(negotiated_api="1.44"),
    )

    client.container.stop.assert_not_called()
    client.container.remove.assert_not_called()
    client.container.start.assert_not_called()
    web_result = next(result for result in results if result.name == "web")
    assert web_result.result == "failed"
    assert web_result.error == str(exc)


@pytest.mark.asyncio
async def test_protocol_mismatch_does_not_stop_or_remove() -> None:
    web = _running("web")
    client = _client()
    client.public.version = AsyncMock(
        return_value=AgentProtocol(version="1.0.0", protocol=1)
    )
    plan = UpdateJobPlan(
        to_update={"web"},
        affected=set(),
        order=["web"],
        healthcheck_timeouts={"web": 1},
    )

    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [web],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    client.container.stop.assert_not_called()
    client.container.remove.assert_not_called()
    client.image.pull.assert_not_called()
    assert results[0].result == "failed"
    assert results[0].error == AGENT_UPGRADE_MESSAGE


OLD_ID = "959798657c96c5d9a98fbd745e5499a84922a7dd6465728df18c4eb905179120"
NEW_ID = "438c98bbb6b74d0e8e0c1a6b9f5e2d7c0a1b3e5f7890abcd1234ef567890abcd"


def _inspectable(name: str, container_id: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        id=container_id,
        image="sha256:local",
        config=SimpleNamespace(image="nginx:latest"),
        state=SimpleNamespace(status="running", health=None),
        network_settings=None,
    )


def _patch_successful_update(mocker: MockerFixture, client: MagicMock) -> None:
    stopped: set[str] = set()

    async def inspect(name: str) -> SimpleNamespace:
        container = _inspectable(name, OLD_ID if name == "vpn" else "client-old")
        if name in stopped:
            container.state = SimpleNamespace(status="exited", health=None)
        return container

    async def stop(name: str, *_args, **_kwargs) -> None:
        stopped.add(name)

    async def start(name: str, *_args, **_kwargs) -> None:
        stopped.discard(name)

    async def healthy(_client, container, _timeout):
        return True, container

    client.container.inspect = AsyncMock(side_effect=inspect)
    client.container.stop = AsyncMock(side_effect=stop)
    client.container.start = AsyncMock(side_effect=start)
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.Config.ALLOW_HOOKS", False)
    mocker.patch(f"{base_module}.build_create_request", return_value=({}, None))
    mocker.patch(
        f"{base_module}.update_containers_data_after_execution",
        new=AsyncMock(),
    )
    mocker.patch(f"{base_module}.wait_for_container_healthy", side_effect=healthy)


@pytest.mark.asyncio
async def test_namespace_dependent_is_recreated_with_new_id(
    mocker: MockerFixture,
) -> None:
    vpn = _inspectable("vpn", OLD_ID)
    client_container = _inspectable("client", "client-old")
    client_container.host_config = SimpleNamespace(network_mode=f"container:{OLD_ID}")
    client = _client()
    created: list[CreateContainerRequestBodySchema] = []

    async def create(body: CreateContainerRequestBodySchema) -> SimpleNamespace:
        created.append(body)
        new_id = NEW_ID if body.name == "vpn" else "c" * 64
        return _inspectable(str(body.name), new_id)

    client.container.create = AsyncMock(side_effect=create)
    vpn_rollback = CreateContainerRequestBodySchema(image="vpn:old", name="vpn")
    vpn_merged = CreateContainerRequestBodySchema(image="vpn:new", name="vpn")
    dependent = CreateContainerRequestBodySchema(
        image="client:old",
        name="client",
        networks=[f"container:{OLD_ID}"],
        pid="container:untouched",
        ipc="host",
    )

    seen_images: dict[str, object] = {}

    def get_config(container, image, _version):
        seen_images[container.name] = image
        if container.name == "vpn":
            return vpn_rollback, []
        return dependent, []

    def diff(config, _image):
        assert config.name == "vpn"
        return vpn_merged

    _patch_successful_update(mocker, client)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)
    removed: list[str] = []

    async def exists(name: str) -> bool:
        return name not in removed

    async def remove(name: str) -> None:
        removed.append(name)

    client.container.exists = AsyncMock(side_effect=exists)
    client.container.remove = AsyncMock(side_effect=remove)

    plan = UpdateJobPlan(
        to_update={"vpn"},
        affected={"client"},
        order=["vpn", "client"],
        healthcheck_timeouts={"vpn": 1, "client": 1},
        namespace_recreate={"client"},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [vpn, client_container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    assert [body.name for body in created] == ["vpn", "client"]
    assert created[1].image == "sha256:local"
    assert created[1].networks == [f"container:{NEW_ID}"]
    assert created[1].pid == "container:untouched"
    assert created[1].ipc == "host"
    assert removed == ["client", "vpn"]
    client_result = next(result for result in results if result.name == "client")
    vpn_result = next(result for result in results if result.name == "vpn")
    assert vpn_result.result == "updated"
    assert client_result.result is None
    assert client.container.start.await_count == 2
    assert seen_images["client"] is not None
    assert getattr(seen_images["client"], "id", None) == "sha256:local"


@pytest.mark.asyncio
async def test_updated_container_rewrites_its_own_namespace_mode(
    mocker: MockerFixture,
) -> None:
    vpn = _inspectable("vpn", OLD_ID)
    client_container = _inspectable("client", "client-old")
    client = _client()
    created: list[CreateContainerRequestBodySchema] = []

    async def create(body: CreateContainerRequestBodySchema) -> SimpleNamespace:
        created.append(body)
        new_id = NEW_ID if body.name == "vpn" else "c" * 64
        return _inspectable(str(body.name), new_id)

    client.container.create = AsyncMock(side_effect=create)
    configs = {
        "vpn": CreateContainerRequestBodySchema(image="vpn:old", name="vpn"),
        "client": CreateContainerRequestBodySchema(
            image="client:old",
            name="client",
            networks=[f"container:{OLD_ID}"],
        ),
    }
    merged = {
        "vpn": CreateContainerRequestBodySchema(image="vpn:new", name="vpn"),
        "client": CreateContainerRequestBodySchema(
            image="client:new",
            name="client",
            networks=[f"container:{OLD_ID}"],
        ),
    }

    def get_config(container, _image, _version):
        return configs[container.name], []

    def diff(config, _image):
        return merged[str(config.name)]

    _patch_successful_update(mocker, client)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)

    plan = UpdateJobPlan(
        to_update={"vpn", "client"},
        affected=set(),
        order=["vpn", "client"],
        healthcheck_timeouts={"vpn": 1, "client": 1},
    )
    await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [vpn, client_container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    assert [body.name for body in created] == ["vpn", "client"]
    assert created[1].networks == [f"container:{NEW_ID}"]


@pytest.mark.asyncio
async def test_label_dependent_is_started_without_recreate(
    mocker: MockerFixture,
) -> None:
    web = _inspectable("web", OLD_ID)
    db = _inspectable("db", "db-old")
    other_id = "e" * 64
    other = _inspectable("other", other_id)
    db.host_config = SimpleNamespace(
        network_mode=f"container:{other_id}",
        pid_mode=None,
        ipc_mode=None,
        uts_mode=None,
    )
    client = _client()
    created: list[str | None] = []

    async def create(body: CreateContainerRequestBodySchema) -> SimpleNamespace:
        created.append(body.name)
        return _inspectable(str(body.name), NEW_ID)

    client.container.create = AsyncMock(side_effect=create)

    def get_config(container, _image, _version):
        return CreateContainerRequestBodySchema(image="old", name=container.name), []

    def diff(config, _image):
        return CreateContainerRequestBodySchema(image="new", name=config.name)

    _patch_successful_update(mocker, client)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)

    plan = UpdateJobPlan(
        to_update={"web"},
        affected={"db"},
        order=["web", "db"],
        healthcheck_timeouts={"web": 1, "db": 1},
    )
    results = await execute_update_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [web, db, other],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    db_result = next(result for result in results if result.name == "db")
    assert db_result.result is None
    assert db_result.error is None
    assert created == ["web"]
    removed = [call.args[0] for call in client.container.remove.await_args_list]
    assert removed == ["web"]
    started = [call.args[0] for call in client.container.start.await_args_list]
    assert started == ["web", "db"]


@pytest.mark.asyncio
async def test_failed_image_update_still_retargets_shared_namespace(
    mocker: MockerFixture,
) -> None:
    vpn = _inspectable("vpn", OLD_ID)
    client_container = _inspectable("client", "client-old")
    client_container.config = SimpleNamespace(image="client:old")
    runtime = _client()
    created: list[CreateContainerRequestBodySchema] = []

    async def create(body: CreateContainerRequestBodySchema) -> SimpleNamespace:
        created.append(body)
        new_id = NEW_ID if body.name == "vpn" else "c" * 64
        return _inspectable(str(body.name), new_id)

    async def pull(body):
        if body.image == "client:old":
            raise RuntimeError("registry down")
        return MagicMock(id="sha256:remote")

    runtime.container.create = AsyncMock(side_effect=create)
    runtime.image.pull = AsyncMock(side_effect=pull)

    def get_config(container, _image, _version):
        if container.name == "client":
            return (
                CreateContainerRequestBodySchema(
                    image="client:old",
                    name="client",
                    networks=[f"container:{OLD_ID}"],
                ),
                [],
            )
        return CreateContainerRequestBodySchema(image="vpn:old", name="vpn"), []

    def diff(config, _image):
        return CreateContainerRequestBodySchema(image="vpn:new", name=config.name)

    _patch_successful_update(mocker, runtime)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)

    plan = UpdateJobPlan(
        to_update={"vpn", "client"},
        affected=set(),
        order=["vpn", "client"],
        healthcheck_timeouts={"vpn": 1, "client": 1},
    )
    results = await execute_update_job(
        runtime,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [vpn, client_container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    assert [body.name for body in created] == ["vpn", "client"]
    assert created[1].networks == [f"container:{NEW_ID}"]
    client_result = next(result for result in results if result.name == "client")
    assert client_result.result == "failed"
    assert client_result.error == "registry down"
    removed = [call.args[0] for call in runtime.container.remove.await_args_list]
    assert removed == ["vpn", "client"]


@pytest.mark.asyncio
async def test_namespace_prepare_failure_keeps_both_containers(
    mocker: MockerFixture,
) -> None:
    vpn = _inspectable("vpn", OLD_ID)
    client_container = _inspectable("client", "client-old")
    client_container.host_config = SimpleNamespace(
        network_mode=f"container:{OLD_ID}",
        pid_mode=None,
        ipc_mode=None,
        uts_mode=None,
    )
    runtime = _client()

    def get_config(container, _image, _version):
        if container.name == "client":
            raise RuntimeError("uses cidfile")
        return CreateContainerRequestBodySchema(image="vpn:old", name="vpn"), []

    def diff(config, _image):
        return CreateContainerRequestBodySchema(image="vpn:new", name=config.name)

    _patch_successful_update(mocker, runtime)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)

    plan = UpdateJobPlan(
        to_update={"vpn"},
        affected={"client"},
        order=["vpn", "client"],
        healthcheck_timeouts={"vpn": 1, "client": 1},
        namespace_recreate={"client"},
    )
    results = await execute_update_job(
        runtime,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [vpn, client_container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    runtime.container.stop.assert_not_called()
    runtime.container.remove.assert_not_called()
    runtime.container.create.assert_not_called()
    vpn_result = next(result for result in results if result.name == "vpn")
    client_result = next(result for result in results if result.name == "client")
    assert client_result.result == "failed"
    assert client_result.error is not None
    assert "cidfile" in client_result.error
    assert vpn_result.result == "failed"
    assert vpn_result.error is not None
    assert "could not be recreated" in vpn_result.error


@pytest.mark.asyncio
async def test_stopped_namespace_dependent_is_recreated_without_start(
    mocker: MockerFixture,
) -> None:
    vpn = _inspectable("vpn", OLD_ID)
    client_container = _inspectable("client", "client-old")
    client_container.state = SimpleNamespace(status="exited", health=None)
    runtime = _client()
    created: list[str | None] = []

    async def create(body: CreateContainerRequestBodySchema) -> SimpleNamespace:
        created.append(body.name)
        new_id = NEW_ID if body.name == "vpn" else "c" * 64
        return _inspectable(str(body.name), new_id)

    runtime.container.create = AsyncMock(side_effect=create)

    def get_config(container, _image, _version):
        if container.name == "client":
            return (
                CreateContainerRequestBodySchema(
                    image="client:old",
                    name="client",
                    networks=[f"container:{OLD_ID}"],
                ),
                [],
            )
        return CreateContainerRequestBodySchema(image="vpn:old", name="vpn"), []

    def diff(config, _image):
        return CreateContainerRequestBodySchema(image="vpn:new", name=config.name)

    _patch_successful_update(mocker, runtime)
    mocker.patch(f"{base_module}.get_container_config", side_effect=get_config)
    mocker.patch(f"{base_module}.diff_container_config_with_image", side_effect=diff)

    plan = UpdateJobPlan(
        to_update={"vpn"},
        affected={"client"},
        order=["vpn", "client"],
        healthcheck_timeouts={"vpn": 1, "client": 1},
        namespace_recreate={"client"},
    )
    await execute_update_job(
        runtime,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        [vpn, client_container],  # type: ignore[list-item]
        plan,
        docker_version=None,
    )

    assert created == ["vpn", "client"]
    started = [call.args[0] for call in runtime.container.start.await_args_list]
    assert started == ["vpn"]
