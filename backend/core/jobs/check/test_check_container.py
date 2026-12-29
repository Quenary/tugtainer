from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_mock import MockerFixture

from backend.core.jobs.check.check_container import run_check_container_job
from backend.enums.job_status_enum import EJobStatus
from backend.modules.settings.settings_enum import ESettingKey
from backend.testing import patch_async_session
from shared.runtime.runtime_models import (
    ContainerConfig,
    ContainerInspectResult,
    ImageInspectResult,
)

base_module = "backend.core.jobs.check.check_container"


def _container(image: str | None = "nginx:latest") -> ContainerInspectResult:
    config = ContainerConfig(image=image) if image is not None else None
    return ContainerInspectResult(
        id="c1",
        name="web",
        image="sha256:local",
        config=config,
    )


def _local_image(
    digests: list[str] | None,
    tags: list[str] | None = None,
) -> ImageInspectResult:
    return ImageInspectResult(
        id="sha256:local",
        repo_digests=digests,
        repo_tags=tags,
        config=ContainerConfig(labels={"org.opencontainers.image.version": "1.0.0"}),
    )


def _session(c_db: SimpleNamespace | None) -> MagicMock:
    session = MagicMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = c_db
    session.execute = AsyncMock(return_value=result)
    return session


@pytest.mark.asyncio
async def test_check_container_exits_without_image_spec(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock()
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        _container(image=None),
        tracker=tracker,
    )

    assert result.result is None
    client.image.inspect.assert_not_called()
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
async def test_check_container_skips_swarm_task(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock()
    tracker = MagicMock()
    db = SimpleNamespace(update_available=True)
    session = _session(db)
    session.commit = AsyncMock()
    patch_async_session(mocker, base_module, session)
    container = _container()
    assert container.config is not None
    container.config.labels = {
        "com.docker.swarm.service.id": "svc-id",
        "com.docker.swarm.service.name": "web",
    }

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        container,
        tracker=tracker,
    )

    assert result.result is None
    client.image.inspect.assert_not_called()
    assert db.update_available is False
    session.commit.assert_awaited()
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, None)


@pytest.mark.asyncio
async def test_check_container_queries_registry_without_repo_digests(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=_local_image([]))
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    assess = mocker.patch(
        f"{base_module}.assess_image_update",
        new=AsyncMock(return_value=(["sha256:same"], False)),
    )
    mocker.patch(f"{base_module}.insert_or_update_container", new=AsyncMock())

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        _container(),
        tracker=tracker,
    )

    assess.assert_awaited_once()
    assert result.result == "not_available"
    assert result.remote_digests == ["sha256:same"]
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
async def test_check_container_does_not_pull_tagged_local_build(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=_local_image([], tags=["app:local"]))
    client.image.pull = AsyncMock()
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))

    def settings(key: ESettingKey) -> bool | int:
        if key == ESettingKey.PULL_BEFORE_CHECK:
            return True
        return 0

    mocker.patch(f"{base_module}.SettingsStorage.get", side_effect=settings)
    insert = mocker.patch(f"{base_module}.insert_or_update_container", new=AsyncMock())

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        _container(image="app:local"),
        tracker=tracker,
    )

    client.image.pull.assert_not_called()
    assert result.result == "not_available"
    assert result.remote_digests == []
    assert insert.await_args.args[3]["update_available"] is False
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("assessment", "stored_remote", "expected", "update_available"),
    [
        ((["sha256:new"], True), None, "available", True),
        ((["sha256:local"], False), None, "not_available", False),
        ((["sha256:new"], True), ["sha256:new"], "available(notified)", True),
        (([], None), None, None, True),
    ],
)
async def test_check_container_digest_outcome(
    mocker: MockerFixture,
    assessment: tuple[list[str], bool | None],
    stored_remote: list[str] | None,
    expected: str | None,
    update_available: bool,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=_local_image(["nginx@sha256:local"]))
    tracker = MagicMock()
    c_db = SimpleNamespace(
        update_available=True,
        remote_digests=stored_remote,
    )
    patch_async_session(mocker, base_module, _session(c_db))
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(
        f"{base_module}.assess_image_update",
        new=AsyncMock(return_value=assessment),
    )
    mocker.patch(
        f"{base_module}.cache_available_image_metadata",
        new=AsyncMock(return_value=None),
    )
    insert = mocker.patch(
        f"{base_module}.insert_or_update_container",
        new=AsyncMock(),
    )

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        _container(),
        tracker=tracker,
    )

    assert result.result == expected
    assert insert.await_args.args[3]["update_available"] is update_available
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("assessments", "expected_digests", "delay_restarted"),
    [
        pytest.param(
            [([], None), (["sha256:pending"], True)],
            ["sha256:pending"],
            False,
            id="failed lookup, then the pending digest again",
        ),
        pytest.param(
            [(["sha256:new"], None)],
            ["sha256:new"],
            True,
            id="new digest whose image config could not be read",
        ),
        pytest.param(
            [(["sha256:pending"], None)],
            ["sha256:pending"],
            False,
            id="pending digest whose image config could not be read",
        ),
        pytest.param(
            [(["sha256:new"], True)],
            ["sha256:new"],
            True,
            id="new digest",
        ),
    ],
)
async def test_check_container_update_delay_follows_the_digest(
    mocker: MockerFixture,
    assessments: list[tuple[list[str], bool | None]],
    expected_digests: list[str],
    delay_restarted: bool,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=_local_image(["nginx@sha256:local"]))
    detected = datetime(2024, 5, 1)
    c_db = SimpleNamespace(
        update_available=True,
        remote_digests=["sha256:pending"],
        remote_digests_changed_at=detected,
    )
    session = _session(c_db)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    patch_async_session(mocker, base_module, session)
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    mocker.patch(
        f"{base_module}.assess_image_update",
        new=AsyncMock(side_effect=assessments),
    )
    mocker.patch(
        f"{base_module}.cache_available_image_metadata",
        new=AsyncMock(return_value=None),
    )

    for _ in assessments:
        await run_check_container_job(
            client,
            SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
            _container(),
        )

    assert c_db.remote_digests == expected_digests
    assert (c_db.remote_digests_changed_at > detected) is delay_restarted


IMAGE_ID = "sha256:61c85c01de8f04200a01a42dadf9a23ff9961ee37bb12fdb6d6634034e4cb902"
PORTAINER_DIGEST = (
    "portainer/portainer-ce@sha256:"
    "18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639"
)


@pytest.mark.asyncio
async def test_check_container_resolves_image_id_from_repo_tags(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(
        return_value=_local_image(
            [PORTAINER_DIGEST],
            tags=[
                "portainer/portainer-ce:latest",
                "portainer/portainer-ce:lts",
                "portainer/portainer-ce:sts",
                "portainer/portainer-ce:2.45.6",
            ],
        )
    )
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    assess = mocker.patch(
        f"{base_module}.assess_image_update",
        new=AsyncMock(return_value=(["sha256:same"], False)),
    )
    mocker.patch(f"{base_module}.insert_or_update_container", new=AsyncMock())
    container = _container(image=IMAGE_ID)
    container.image = IMAGE_ID

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        container,
        tracker=tracker,
    )

    assess.assert_awaited_once()
    assert assess.await_args.args[0] == "portainer/portainer-ce:lts"
    assert result.image_spec == "portainer/portainer-ce:lts"
    assert result.result == "not_available"


@pytest.mark.asyncio
async def test_check_container_pulls_resolved_tag_before_check(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    local = _local_image(
        [PORTAINER_DIGEST],
        tags=[
            "portainer/portainer-ce:latest",
            "portainer/portainer-ce:lts",
        ],
    )
    client.image.inspect = AsyncMock(return_value=local)
    client.image.pull = AsyncMock(return_value=local)
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))
    mocker.patch(f"{base_module}.asyncio.sleep", new=AsyncMock())

    def settings(key: ESettingKey) -> bool | int:
        if key == ESettingKey.PULL_BEFORE_CHECK:
            return True
        return 0

    mocker.patch(f"{base_module}.SettingsStorage.get", side_effect=settings)
    mocker.patch(
        f"{base_module}.assess_image_update",
        new=AsyncMock(return_value=(["sha256:same"], False)),
    )
    mocker.patch(f"{base_module}.insert_or_update_container", new=AsyncMock())
    container = _container(image=IMAGE_ID)
    container.image = IMAGE_ID

    await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        container,
        tracker=tracker,
    )

    pulled = client.image.pull.await_args.args[0]
    assert pulled.image == "portainer/portainer-ce:lts"


@pytest.mark.asyncio
async def test_check_container_skips_unresolved_image_id(
    mocker: MockerFixture,
) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(return_value=_local_image([]))
    client.image.pull = AsyncMock()
    tracker = MagicMock()
    db = SimpleNamespace(update_available=True, remote_digests=["sha256:old"])
    patch_async_session(mocker, base_module, _session(db))
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    assess = mocker.patch(f"{base_module}.assess_image_update", new=AsyncMock())
    insert = mocker.patch(f"{base_module}.insert_or_update_container", new=AsyncMock())
    container = _container(image=IMAGE_ID)
    container.image = IMAGE_ID

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        container,
        tracker=tracker,
    )

    assess.assert_not_called()
    client.image.pull.assert_not_called()
    assert result.result is None
    assert insert.await_args.args[3]["update_available"] is True
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
async def test_check_container_records_error_slot(mocker: MockerFixture) -> None:
    client = MagicMock()
    client.image.inspect = AsyncMock(side_effect=RuntimeError("inspect failed"))
    tracker = MagicMock()
    patch_async_session(mocker, base_module, _session(None))
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)

    result = await run_check_container_job(
        client,
        SimpleNamespace(id=1, name="host"),  # type: ignore[arg-type]
        _container(),
        tracker=tracker,
    )

    assert result.result is None
    tracker.set_container.assert_called_with("web", EJobStatus.ERROR, result)
