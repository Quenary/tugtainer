import os
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_mock import MockerFixture

from backend.core.jobs.jobs_coordinator import HostJobCoordinator, HostJobRuntime
from backend.exception import TugSelfUpdateError
from backend.modules.self_update import self_update_util
from backend.modules.self_update.self_update_util import (
    SelfUpdateStorage,
    cleanup_stale_old_container,
    get_data_mount,
    get_helper_config,
    get_helper_networks,
    get_sqlite_db_path,
    start_self_update,
    watch_self_update_result,
)
from backend.testing import patch_async_session
from shared.agent_protocol import AGENT_UPGRADE_MESSAGE, AgentProtocol
from shared.runtime.runtime_errors import RuntimePreflightError
from shared.runtime.runtime_models import (
    ContainerInspectResult,
    ImageInspectResult,
)
from shared.self_update.self_update_files import read_state, write_state
from shared.self_update.self_update_schemas import (
    SELF_UPDATE_PLAN_FILE,
    SELF_UPDATE_PLAN_VERSION,
    SELF_UPDATE_STATE_FILE,
    ESelfUpdateStatus,
    SelfUpdatePlan,
    SelfUpdateState,
)

base_module = "backend.modules.self_update.self_update_util"

SELF_ID = "a" * 64
OLD_IMAGE = "sha256:old"
NEW_IMAGE = "sha256:new"


def _container(
    network_mode: str = "tugtainer",
    networks: list[str] | None = None,
    mounts: list[dict] | None = None,
) -> ContainerInspectResult:
    return ContainerInspectResult.model_validate(
        {
            "id": SELF_ID,
            "name": "tugtainer",
            "image": OLD_IMAGE,
            "config": {"image": "ghcr.io/quenary/tugtainer:1", "labels": {}},
            "host_config": {"network_mode": network_mode},
            "network_settings": {
                "networks": {n: {} for n in (networks or ["tugtainer"])}
            },
            "mounts": mounts
            if mounts is not None
            else [
                {
                    "type": "volume",
                    "name": "tugtainer_data",
                    "source": "/var/lib/docker/volumes/tugtainer_data/_data",
                    "destination": "/tugtainer",
                }
            ],
        }
    )


def _state(**kwargs) -> SelfUpdateState:
    return SelfUpdateState(
        **{
            "status": ESelfUpdateStatus.PENDING,
            "container_name": "tugtainer",
            "old_container_id": SELF_ID,
            "helper_container_name": "tugtainer-self-update",
            "old_image_id": OLD_IMAGE,
            "new_image_id": NEW_IMAGE,
            **kwargs,
        }
    )


@pytest.fixture
def work_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    path = tmp_path / "self_update"
    mocker.patch(f"{base_module}.SELF_UPDATE_DIR", str(path))
    return path


@pytest.fixture(autouse=True)
def reset_storage():
    SelfUpdateStorage.last_result = None
    SelfUpdateStorage.watch_task = None
    yield
    SelfUpdateStorage.last_result = None
    SelfUpdateStorage.watch_task = None


class TestGetHelperNetworks:
    @pytest.mark.parametrize("mode", ["host", "none", "container:abc"])
    def test_keeps_special_modes(self, mode: str) -> None:
        container = _container(network_mode=mode, networks=[])

        assert get_helper_networks(container) == [mode]

    def test_puts_primary_network_first(self) -> None:
        container = _container(network_mode="main", networks=["extra", "main"])

        assert get_helper_networks(container) == ["main", "extra"]


class TestGetHelperConfig:
    def test_only_docker_access_and_data_volume(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DOCKER_HOST", "tcp://socket-proxy:2375")
        monkeypatch.delenv("DOCKER_TLS_VERIFY", raising=False)
        container = _container(
            mounts=[
                {
                    "type": "volume",
                    "name": "tugtainer_data",
                    "destination": "/tugtainer",
                },
                {
                    "type": "bind",
                    "source": "/var/run/docker.sock",
                    "destination": "/var/run/docker.sock",
                },
                {"type": "bind", "source": "/srv/other", "destination": "/other"},
            ]
        )

        config = get_helper_config(
            container,
            get_data_mount(container),
            NEW_IMAGE,
            "tugtainer-self-update",
            "/tugtainer/self_update/plan.json",
        )

        assert config.model_dump(exclude_unset=True) == {
            "image": NEW_IMAGE,
            "name": "tugtainer-self-update",
            "entrypoint": "python",
            "command": [
                "-m",
                "shared.self_update",
                "/tugtainer/self_update/plan.json",
            ],
            "workdir": "/app",
            "volumes": [
                ("tugtainer_data", "/tugtainer"),
                ("/var/run/docker.sock", "/var/run/docker.sock"),
            ],
            "envs": {"DOCKER_HOST": "tcp://socket-proxy:2375"},
            "networks": ["tugtainer"],
            "labels": {"dev.quenary.tugtainer.protected": "true"},
            "healthcheck": False,
            "remove": True,
        }

    def test_without_docker_host(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DOCKER_HOST", raising=False)
        monkeypatch.delenv("DOCKER_TLS_VERIFY", raising=False)
        container = _container()

        config = get_helper_config(
            container, get_data_mount(container), NEW_IMAGE, "h", "/p"
        )

        assert config.envs is None

    def test_passes_tls_certificate_mount(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DOCKER_HOST", "tcp://daemon:2376")
        monkeypatch.setenv("DOCKER_TLS_VERIFY", "1")
        monkeypatch.setenv("DOCKER_CERT_PATH", "/certs")
        container = _container(
            mounts=[
                {
                    "type": "volume",
                    "name": "tugtainer_data",
                    "destination": "/tugtainer",
                },
                {
                    "type": "bind",
                    "source": "/host/certs",
                    "destination": "/certs",
                },
            ]
        )

        config = get_helper_config(
            container, get_data_mount(container), NEW_IMAGE, "h", "/p"
        )

        assert config.envs == {
            "DOCKER_HOST": "tcp://daemon:2376",
            "DOCKER_TLS_VERIFY": "1",
            "DOCKER_CERT_PATH": "/certs",
        }
        assert ("/host/certs", "/certs", "ro") in (config.volumes or [])

    def test_refuses_tls_when_cert_directory_is_not_mounted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DOCKER_HOST", "tcp://daemon:2376")
        monkeypatch.setenv("DOCKER_TLS_VERIFY", "1")
        monkeypatch.setenv("DOCKER_CERT_PATH", "/certs")
        container = _container()

        with pytest.raises(TugSelfUpdateError, match="DOCKER_TLS_VERIFY"):
            get_helper_config(
                container, get_data_mount(container), NEW_IMAGE, "h", "/p"
            )

    @pytest.mark.parametrize(
        "docker_host",
        ["unix:///var/run/docker.sock", None],
    )
    def test_socket_host_ignores_tls_verify(
        self, monkeypatch: pytest.MonkeyPatch, docker_host: str | None
    ) -> None:
        if docker_host is None:
            monkeypatch.delenv("DOCKER_HOST", raising=False)
        else:
            monkeypatch.setenv("DOCKER_HOST", docker_host)
        monkeypatch.setenv("DOCKER_TLS_VERIFY", "1")
        monkeypatch.setenv("DOCKER_CERT_PATH", "/certs")
        container = _container()

        config = get_helper_config(
            container, get_data_mount(container), NEW_IMAGE, "h", "/p"
        )

        envs = config.envs or {}
        assert "DOCKER_TLS_VERIFY" not in envs
        assert "DOCKER_CERT_PATH" not in envs
        assert all("/certs" not in str(volume) for volume in config.volumes or [])


def test_get_data_mount_requires_volume() -> None:
    with pytest.raises(TugSelfUpdateError, match="not a volume"):
        get_data_mount(_container(mounts=[]))


@pytest.mark.parametrize(
    ("db_url", "expected"),
    [
        ("sqlite+aiosqlite:////tugtainer/tugtainer.db", "/tugtainer/tugtainer.db"),
        ("sqlite:////tugtainer/db/../tugtainer.db", "/tugtainer/tugtainer.db"),
        ("postgresql+psycopg2://u:p@db/tugtainer", None),
    ],
)
def test_get_sqlite_db_path(
    mocker: MockerFixture, db_url: str, expected: str | None
) -> None:
    mocker.patch(f"{base_module}.Config.DB_URL", db_url)

    assert get_sqlite_db_path() == expected


def test_get_sqlite_db_path_outside_data_dir(mocker: MockerFixture) -> None:
    mocker.patch(f"{base_module}.Config.DB_URL", "sqlite:////data/tugtainer.db")

    with pytest.raises(TugSelfUpdateError, match="outside"):
        get_sqlite_db_path()


class TestCleanupStaleOldContainer:
    @pytest.mark.parametrize(
        ("status", "old_id", "removed"),
        [
            (ESelfUpdateStatus.SUCCEEDED, SELF_ID, True),
            (ESelfUpdateStatus.SUCCEEDED, "b" * 64, False),
            (ESelfUpdateStatus.FAILED, SELF_ID, False),
            (ESelfUpdateStatus.RUNNING, SELF_ID, False),
        ],
    )
    @pytest.mark.asyncio
    async def test_removes_only_recorded_old(
        self,
        work_dir: Path,
        status: ESelfUpdateStatus,
        old_id: str,
        removed: bool,
    ) -> None:
        write_state(work_dir / SELF_UPDATE_STATE_FILE, _state(status=status))
        client = AsyncMock()
        client.container.exists = AsyncMock(return_value=True)
        client.container.inspect = AsyncMock(return_value=SimpleNamespace(id=old_id))

        await cleanup_stale_old_container(client, "tugtainer")

        assert client.container.remove.await_count == int(removed)

    @pytest.mark.asyncio
    async def test_noop_without_state(self, work_dir: Path) -> None:
        client = AsyncMock()

        await cleanup_stale_old_container(client, "tugtainer")

        client.container.exists.assert_not_called()


class TestStartSelfUpdate:
    @pytest.fixture
    def coordinator(self, mocker: MockerFixture) -> HostJobCoordinator:
        coordinator = HostJobCoordinator()
        mocker.patch(f"{base_module}.host_job_coordinator", coordinator)
        return coordinator

    @pytest.fixture
    def client(
        self, mocker: MockerFixture, work_dir: Path, coordinator: HostJobCoordinator
    ) -> AsyncMock:
        mocker.patch(f"{base_module}.Config.ALLOW_SELF_UPDATE", True)
        mocker.patch(
            f"{base_module}.Config.DB_URL",
            "sqlite+aiosqlite:////tugtainer/tugtainer.db",
        )
        mocker.patch(f"{base_module}.read_app_version", return_value="1.0.0")
        mocker.patch(f"{base_module}.start_self_update_watcher")
        session = patch_async_session(mocker, base_module)
        session.execute = AsyncMock(
            return_value=MagicMock(
                scalars=MagicMock(
                    return_value=MagicMock(first=MagicMock(return_value=None))
                )
            )
        )
        client = AsyncMock()
        client.container.exists = AsyncMock(return_value=False)
        client.image.inspect = AsyncMock(
            return_value=ImageInspectResult.model_validate(
                {"id": OLD_IMAGE, "config": {}}
            )
        )
        client.image.pull = AsyncMock(
            return_value=ImageInspectResult.model_validate(
                {
                    "id": NEW_IMAGE,
                    "config": {"labels": {"org.opencontainers.image.version": "1.1.0"}},
                }
            )
        )
        client.common.version = AsyncMock(return_value=None)
        client.public.version = AsyncMock(
            return_value=AgentProtocol(version="dev", protocol=2)
        )
        host = SimpleNamespace(id=1, name="local", container_hc_timeout=90)
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(host, client, _container())),
        )
        return client

    @pytest.mark.asyncio
    async def test_writes_plan_and_starts_helper(
        self, client: AsyncMock, work_dir: Path
    ) -> None:
        state = await start_self_update()

        assert state.status == ESelfUpdateStatus.PENDING
        assert state.new_version == "1.1.0"
        assert read_state(work_dir / SELF_UPDATE_STATE_FILE) == state

        plan_path = work_dir / SELF_UPDATE_PLAN_FILE
        assert stat.S_IMODE(os.stat(plan_path).st_mode) == 0o600
        plan = SelfUpdatePlan.model_validate_json(plan_path.read_text())
        assert plan.version == SELF_UPDATE_PLAN_VERSION
        assert plan.container_id == SELF_ID
        assert plan.new_image_id == NEW_IMAGE
        assert plan.create.name == "tugtainer"
        assert plan.create.image == "ghcr.io/quenary/tugtainer:1"
        # Raised to the self-update minimum
        assert plan.healthcheck_timeout == 120
        assert plan.db_path == "/tugtainer/tugtainer.db"

        assert plan.api_version is None

        helper = client.container.create.await_args.args[0]
        assert helper.name == "tugtainer-self-update"
        assert helper.image == NEW_IMAGE
        client.container.start.assert_awaited_once_with("tugtainer-self-update")

    @pytest.mark.asyncio
    async def test_resolves_image_id_before_pull(
        self, client: AsyncMock, mocker: MockerFixture, work_dir: Path
    ) -> None:
        image_id = (
            "sha256:61c85c01de8f04200a01a42dadf9a23ff9961ee37bb12fdb6d6634034e4cb902"
        )
        container = _container()
        container.image = image_id
        assert container.config is not None
        container.config.image = image_id
        client.image.inspect = AsyncMock(
            return_value=ImageInspectResult.model_validate(
                {
                    "id": image_id,
                    "repo_tags": [
                        "ghcr.io/quenary/tugtainer:latest",
                        "ghcr.io/quenary/tugtainer:1",
                    ],
                    "repo_digests": [
                        "ghcr.io/quenary/tugtainer@sha256:"
                        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                    ],
                    "config": {},
                }
            )
        )
        host = SimpleNamespace(id=1, name="local", container_hc_timeout=90)
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(host, client, container)),
        )

        await start_self_update()

        pulled = client.image.pull.await_args.args[0]
        assert pulled.image == "ghcr.io/quenary/tugtainer:latest"
        plan = SelfUpdatePlan.model_validate_json(
            (work_dir / SELF_UPDATE_PLAN_FILE).read_text()
        )
        assert plan.create.image == "ghcr.io/quenary/tugtainer:latest"

    @pytest.mark.asyncio
    async def test_refuses_unresolved_image_id(
        self, client: AsyncMock, mocker: MockerFixture
    ) -> None:
        image_id = (
            "sha256:61c85c01de8f04200a01a42dadf9a23ff9961ee37bb12fdb6d6634034e4cb902"
        )
        container = _container()
        container.image = image_id
        assert container.config is not None
        container.config.image = image_id
        client.image.inspect = AsyncMock(
            return_value=ImageInspectResult.model_validate(
                {"id": image_id, "repo_tags": [], "repo_digests": [], "config": {}}
            )
        )
        host = SimpleNamespace(id=1, name="local", container_hc_timeout=90)
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(host, client, container)),
        )

        with pytest.raises(TugSelfUpdateError, match="Cannot get the image"):
            await start_self_update()

        client.image.pull.assert_not_called()

    @pytest.mark.asyncio
    async def test_helper_connects_secondary_networks_before_start(
        self, client: AsyncMock, mocker: MockerFixture
    ) -> None:
        host = SimpleNamespace(id=1, name="local", container_hc_timeout=90)
        container = _container(network_mode="main", networks=["extra", "main"])
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(host, client, container)),
        )
        order: list[str] = []
        client.container.create.side_effect = lambda *_args, **_kwargs: order.append(
            "create"
        )
        client.network.connect.side_effect = lambda *_args, **_kwargs: order.append(
            "connect"
        )
        client.container.start.side_effect = lambda *_args, **_kwargs: order.append(
            "start"
        )

        await start_self_update()

        helper = client.container.create.await_args.args[0]
        assert helper.networks == ["main"]
        connected = client.network.connect.await_args.args[0]
        assert connected.network == "extra"
        assert connected.container == "tugtainer-self-update"
        assert order == ["create", "connect", "start"]

    @pytest.mark.asyncio
    async def test_protocol_mismatch_does_not_start_helper(
        self, client: AsyncMock
    ) -> None:
        client.public.version = AsyncMock(
            return_value=AgentProtocol(version="1.0.0", protocol=1)
        )

        with pytest.raises(TugSelfUpdateError, match=AGENT_UPGRADE_MESSAGE):
            await start_self_update()

        client.container.create.assert_not_called()
        client.container.rename.assert_not_called()

    @pytest.mark.asyncio
    async def test_preflight_failure_does_not_start_helper(
        self, client: AsyncMock, mocker: MockerFixture
    ) -> None:
        mocker.patch(
            f"{base_module}.build_create_request",
            side_effect=RuntimePreflightError(
                "Image mounts require Docker API >= 1.48"
            ),
        )

        with pytest.raises(TugSelfUpdateError, match="Image mounts"):
            await start_self_update()

        client.container.create.assert_not_called()
        client.container.start.assert_not_called()

    @pytest.mark.asyncio
    async def test_keeps_longer_healthcheck_timeout(
        self, client: AsyncMock, mocker: MockerFixture, work_dir: Path
    ) -> None:
        mocker.patch(
            f"{base_module}.get_container_healthcheck_timeout", return_value=300
        )

        await start_self_update()

        plan_path = work_dir / SELF_UPDATE_PLAN_FILE
        plan = SelfUpdatePlan.model_validate_json(plan_path.read_text())
        assert plan.healthcheck_timeout == 300

    @pytest.mark.asyncio
    async def test_holds_jobs_until_result(
        self, client: AsyncMock, mocker: MockerFixture, coordinator: HostJobCoordinator
    ) -> None:
        watcher = mocker.patch(f"{base_module}.start_self_update_watcher")

        await start_self_update()

        assert not coordinator.hold()
        watcher.assert_called_once_with(release_jobs=True)

    @pytest.mark.asyncio
    async def test_refuses_while_jobs_running(
        self, client: AsyncMock, coordinator: HostJobCoordinator
    ) -> None:
        coordinator._queues[1] = [
            HostJobRuntime(kind="update", names=None, manual=True)
        ]

        with pytest.raises(TugSelfUpdateError, match="jobs are running"):
            await start_self_update()

        client.image.pull.assert_not_called()

    @pytest.mark.asyncio
    async def test_refuses_quadlet_container(
        self, client: AsyncMock, mocker: MockerFixture, work_dir: Path
    ) -> None:
        container = _container()
        if container.config:
            container.config.labels = {"PODMAN_SYSTEMD_UNIT": "tugtainer.service"}
        host = SimpleNamespace(id=1, name="local", container_hc_timeout=90)
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(host, client, container)),
        )

        with pytest.raises(TugSelfUpdateError, match="PODMAN_SYSTEMD_UNIT"):
            await start_self_update()

        assert not (work_dir / SELF_UPDATE_PLAN_FILE).exists()
        client.container.create.assert_not_called()

    @pytest.mark.asyncio
    async def test_refuses_same_image(
        self, client: AsyncMock, work_dir: Path, coordinator: HostJobCoordinator
    ) -> None:
        client.image.pull.return_value = ImageInspectResult.model_validate(
            {"id": OLD_IMAGE}
        )

        with pytest.raises(TugSelfUpdateError, match="No newer image"):
            await start_self_update()

        # Released for other jobs
        assert coordinator.hold()

        assert not (work_dir / SELF_UPDATE_PLAN_FILE).exists()
        client.container.create.assert_not_called()

    @pytest.mark.asyncio
    async def test_refuses_while_in_progress(
        self, client: AsyncMock, work_dir: Path
    ) -> None:
        write_state(
            work_dir / SELF_UPDATE_STATE_FILE,
            _state(status=ESelfUpdateStatus.RUNNING),
        )

        with pytest.raises(TugSelfUpdateError, match="in progress"):
            await start_self_update()

    @pytest.mark.asyncio
    async def test_refuses_existing_old_container(self, client: AsyncMock) -> None:
        client.container.exists = AsyncMock(
            side_effect=lambda name: name == "tugtainer-old"
        )

        with pytest.raises(TugSelfUpdateError, match="tugtainer-old already exists"):
            await start_self_update()

        client.image.pull.assert_not_called()

    @pytest.mark.asyncio
    async def test_cleans_up_when_helper_fails(
        self, client: AsyncMock, work_dir: Path
    ) -> None:
        client.container.start = AsyncMock(side_effect=Exception("boom"))
        client.container.exists = AsyncMock(
            side_effect=lambda name: (
                name == "tugtainer-self-update"
                and client.container.create.await_count > 0
            )
        )

        with pytest.raises(Exception, match="boom"):
            await start_self_update()

        assert not (work_dir / SELF_UPDATE_PLAN_FILE).exists()
        assert not (work_dir / SELF_UPDATE_STATE_FILE).exists()
        client.container.remove.assert_awaited_once_with("tugtainer-self-update")

    @pytest.mark.asyncio
    async def test_disabled(self, mocker: MockerFixture) -> None:
        mocker.patch(f"{base_module}.Config.ALLOW_SELF_UPDATE", False)

        with pytest.raises(TugSelfUpdateError, match="disabled"):
            await start_self_update()


class TestWatchSelfUpdateResult:
    @pytest.mark.asyncio
    async def test_reports_final_result_once(
        self, mocker: MockerFixture, work_dir: Path
    ) -> None:
        state = _state(status=ESelfUpdateStatus.ROLLED_BACK, error="unhealthy")
        write_state(work_dir / SELF_UPDATE_STATE_FILE, state)
        report = mocker.patch(f"{base_module}._report_result", new=AsyncMock())

        await watch_self_update_result()

        report.assert_awaited_once_with(state)
        assert SelfUpdateStorage.last_result == state
        assert not (work_dir / SELF_UPDATE_STATE_FILE).exists()
        assert self_update_util.get_current_state() == state

    @pytest.mark.asyncio
    async def test_waits_for_running_helper(
        self, mocker: MockerFixture, work_dir: Path
    ) -> None:
        path = work_dir / SELF_UPDATE_STATE_FILE
        write_state(path, _state(status=ESelfUpdateStatus.RUNNING))
        final = _state(status=ESelfUpdateStatus.SUCCEEDED)

        async def _finish(_):
            write_state(path, final)

        mocker.patch(f"{base_module}._is_helper_running", return_value=True)
        mocker.patch(f"{base_module}.asyncio.sleep", side_effect=_finish)
        report = mocker.patch(f"{base_module}._report_result", new=AsyncMock())
        cleanup = mocker.patch(
            f"{base_module}.cleanup_stale_old_container", new=AsyncMock()
        )
        mocker.patch(
            f"{base_module}.find_self",
            new=AsyncMock(return_value=(None, AsyncMock(), None)),
        )

        await watch_self_update_result()

        report.assert_awaited_once_with(final)
        cleanup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_marks_interrupted_when_helper_gone(
        self, mocker: MockerFixture, work_dir: Path
    ) -> None:
        write_state(
            work_dir / SELF_UPDATE_STATE_FILE,
            _state(status=ESelfUpdateStatus.RUNNING),
        )
        mocker.patch(f"{base_module}._is_helper_running", return_value=False)
        report = mocker.patch(f"{base_module}._report_result", new=AsyncMock())

        await watch_self_update_result()

        reported = report.await_args.args[0]
        assert reported.status == ESelfUpdateStatus.INTERRUPTED
        assert reported.finished_at is not None

    @pytest.mark.asyncio
    async def test_noop_without_state(
        self, mocker: MockerFixture, work_dir: Path
    ) -> None:
        report = mocker.patch(f"{base_module}._report_result", new=AsyncMock())

        await watch_self_update_result()

        report.assert_not_called()

    @pytest.mark.asyncio
    async def test_releases_jobs_after_abort(
        self, mocker: MockerFixture, work_dir: Path
    ) -> None:
        coordinator = HostJobCoordinator()
        mocker.patch(f"{base_module}.host_job_coordinator", coordinator)
        mocker.patch(f"{base_module}._report_result", new=AsyncMock())
        write_state(
            work_dir / SELF_UPDATE_STATE_FILE,
            _state(status=ESelfUpdateStatus.ABORTED, error="changed"),
        )
        assert coordinator.hold()

        self_update_util.start_self_update_watcher(release_jobs=True)
        assert SelfUpdateStorage.watch_task is not None
        await SelfUpdateStorage.watch_task

        assert coordinator.hold()


def test_format_result_mentions_versions_and_error() -> None:
    title, body = self_update_util._format_result(
        _state(
            status=ESelfUpdateStatus.ROLLED_BACK,
            old_version="1.0.0",
            new_version="1.1.0",
            error="tugtainer is unhealthy",
        )
    )

    assert title == "Tugtainer self-update rolled back"
    assert "tugtainer: 1.0.0 -> 1.1.0" in body
    assert "Error: tugtainer is unhealthy" in body
