from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_mock import MockerFixture

import backend.modules.containers.containers_model  # noqa: F401
import backend.modules.health.health_model  # noqa: F401
from backend.core.jobs.check.check_service import run_check_service_job
from backend.enums.job_status_enum import EJobStatus
from backend.testing import make_service, patch_async_session

base_module = "backend.core.jobs.check.check_service"


@pytest.fixture
def mock_session(mocker: MockerFixture):
    session = MagicMock()
    session.commit = AsyncMock()
    session.add = MagicMock()

    mock_execute_result = MagicMock()
    mock_execute_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=mock_execute_result)

    patch_async_session(mocker, base_module, session)
    mocker.patch(
        f"{base_module}.cache_available_image_metadata",
        AsyncMock(return_value=None),
    )
    return session


@pytest.mark.asyncio
async def test_check_service_missing_image(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    service = make_service(image="")

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    assert result.result is None
    assert result.local_digests == []
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("local_digest", "remote_digest", "expected"),
    [
        ("nginx@sha256:old_digest", "sha256:new_digest", "available"),
        ("nginx@sha256:current_digest", "sha256:current_digest", "not_available"),
    ],
)
async def test_check_service_local_image_digest_outcome(
    mocker: MockerFixture,
    mock_session: MagicMock,
    local_digest: str,
    remote_digest: str,
    expected: str,
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    service = make_service(name="web", image="nginx:alpine")

    local_img = MagicMock()
    local_img.id = "sha256:local123"
    local_img.repo_digests = [local_digest]
    client.image.inspect = AsyncMock(return_value=local_img)

    mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(
            return_value=(
                [remote_digest],
                expected == "available",
            )
        ),
    )
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    assert result.result == expected
    assert result.local_digests == [local_digest]
    assert result.remote_digests == [remote_digest]
    assert mock_session.commit.called
    added = mock_session.add.call_args.args[0]
    assert added.remote_digests_changed_at is not None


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
    ],
)
async def test_check_service_update_delay_follows_the_digest(
    mocker: MockerFixture,
    mock_session: MagicMock,
    assessments: list[tuple[list[str], bool | None]],
    expected_digests: list[str],
    delay_restarted: bool,
):
    client = MagicMock()
    local_img = MagicMock()
    local_img.id = "sha256:local123"
    local_img.repo_digests = ["nginx@sha256:local"]
    client.image.inspect = AsyncMock(return_value=local_img)
    detected = datetime(2024, 5, 1)
    s_db = SimpleNamespace(
        update_available=True,
        remote_digests=["sha256:pending"],
        remote_digests_changed_at=detected,
    )
    mock_session.execute.return_value.scalar_one_or_none.return_value = s_db
    mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(side_effect=assessments),
    )
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)

    for _ in assessments:
        await run_check_service_job(
            client,
            SimpleNamespace(id=1, name="test-host"),  # type: ignore[arg-type]
            make_service(name="web", image="nginx:alpine"),
        )

    assert s_db.remote_digests == expected_digests
    assert (s_db.remote_digests_changed_at > detected) is delay_restarted


@pytest.mark.asyncio
async def test_check_service_records_resolved_available_version(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    service = make_service(name="web", image="nginx:alpine")
    local_img = MagicMock()
    local_img.id = "sha256:local123"
    local_img.repo_digests = ["nginx@sha256:old_digest"]
    local_img.config = SimpleNamespace(
        labels={"org.opencontainers.image.version": "2.3.6"}
    )
    client.image.inspect = AsyncMock(return_value=local_img)
    mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(return_value=(["sha256:new_digest"], True)),
    )
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)
    created = datetime(2024, 5, 1)
    cache = mocker.patch(
        f"{base_module}.cache_available_image_metadata",
        AsyncMock(return_value=SimpleNamespace(version="2.3.7", created=created)),
    )

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
    )

    assert result.current_version == "2.3.6"
    assert result.available_version == "2.3.7"
    assert result.available_created == created
    cache.assert_awaited_once()


@pytest.mark.asyncio
async def test_check_service_pinned_digest_when_image_not_on_manager(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    # Image in service spec contains pinned digest from Swarm
    service = make_service(
        name="web",
        image="nginx:alpine@sha256:pinned_digest_abc",
    )

    # Manager does not have the image locally
    client.image.inspect = AsyncMock(side_effect=Exception("Image not found"))
    client.image.pull = AsyncMock()

    mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(return_value=(["sha256:new_remote_digest"], True)),
    )
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    # Should NOT have pulled image to manager
    client.image.pull.assert_not_called()
    assert result.result == "available"
    assert result.local_digests == ["sha256:pinned_digest_abc"]
    assert result.remote_digests == ["sha256:new_remote_digest"]


@pytest.mark.asyncio
async def test_check_service_queries_registry_without_repo_digests(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    service = make_service(name="web", image="local-custom-app:latest")

    local_img = MagicMock()
    local_img.id = "sha256:local123"
    local_img.repo_digests = []
    local_img.repo_tags = None
    local_img.config = None
    client.image.inspect = AsyncMock(return_value=local_img)

    assess = mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(return_value=(["sha256:same"], False)),
    )
    mocker.patch(f"{base_module}.SettingsStorage.get", return_value=0)

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    assess.assert_awaited_once()
    assert assess.await_args.args[2] == []
    assert result.result == "not_available"
    assert result.local_digests == []
    tracker.set_container.assert_called_with("web", EJobStatus.DONE, result)


@pytest.mark.asyncio
async def test_check_service_pull_before_check(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    service = make_service(name="web", image="nginx:alpine")

    # Image not cached on manager initially
    client.image.inspect = AsyncMock(side_effect=Exception("Not found"))

    # PULL_BEFORE_CHECK is enabled
    def settings_mock(key):
        if (
            str(key) == "PULL_BEFORE_CHECK"
            or getattr(key, "value", None) == "pull_before_check"
        ):
            return True
        return 0

    mocker.patch(f"{base_module}.SettingsStorage.get", side_effect=settings_mock)

    pulled_img = MagicMock()
    pulled_img.id = "sha256:pulled123"
    pulled_img.repo_digests = ["nginx@sha256:pulled_digest"]
    client.image.pull = AsyncMock(return_value=pulled_img)

    mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(return_value=(["sha256:new_remote"], True)),
    )

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    assert client.image.pull.called
    assert result.result == "available"
    assert result.local_digests == ["nginx@sha256:pulled_digest"]


@pytest.mark.asyncio
async def test_check_service_does_not_pull_tagged_local_build(
    mocker: MockerFixture, mock_session: MagicMock
):
    host = SimpleNamespace(id=1, name="test-host")
    client = MagicMock()
    tracker = MagicMock()
    service = make_service(name="web", image="app:local")

    local_img = MagicMock()
    local_img.id = "sha256:local123"
    local_img.repo_digests = []
    local_img.repo_tags = ["app:local"]
    local_img.config = None
    client.image.inspect = AsyncMock(return_value=local_img)
    client.image.pull = AsyncMock()

    def settings_mock(key: object) -> bool | int:
        if str(key) == "PULL_BEFORE_CHECK":
            return True
        return 0

    mocker.patch(f"{base_module}.SettingsStorage.get", side_effect=settings_mock)
    assess = mocker.patch(
        f"{base_module}.assess_image_update",
        AsyncMock(return_value=([], False)),
    )

    result = await run_check_service_job(
        client,
        host,  # type: ignore[arg-type]
        service,
        tracker=tracker,
    )

    client.image.pull.assert_not_called()
    assess.assert_awaited_once()
    assert result.result == "not_available"
    assert result.remote_digests == []
