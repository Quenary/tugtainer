from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_mock import MockerFixture

from backend.const import TUGTAINER_HIDDEN_LABEL
from backend.core.jobs.jobs_results import ContainerJobOutcome, ContainerJobResult
from backend.core.jobs.update.update_host import run_update_host_job
from shared.runtime.runtime_models import (
    ContainerConfig,
    ContainerInspectResult,
)

base_module = "backend.core.jobs.update.update_host"


@pytest.mark.asyncio
async def test_run_update_host_job_skips_hidden(mocker: MockerFixture):
    host = SimpleNamespace(id=1, name="host", prune=False)
    client = MagicMock()
    client.common.version = AsyncMock(return_value=None)
    visible = ContainerInspectResult(id="a", name="visible")
    hidden = ContainerInspectResult(
        id="b",
        name="hidden",
        config=ContainerConfig(labels={TUGTAINER_HIDDEN_LABEL: "yes"}),
    )
    client.container.list = AsyncMock(return_value=[visible, hidden])

    seen: dict[str, list[str]] = {}

    async def fake_plan(_host, containers, manual_for):
        seen["containers"] = [c.name for c in containers]
        seen["manual"] = [c.name for c in manual_for]
        return SimpleNamespace()

    mocker.patch(f"{base_module}.build_update_job_plan", side_effect=fake_plan)
    mocker.patch(f"{base_module}.execute_update_job", AsyncMock(return_value=[]))

    ok = await run_update_host_job(
        host,  # type: ignore[arg-type]
        client,
        manual=True,
    )

    assert ok is True
    assert seen["containers"] == ["visible"]
    assert seen["manual"] == ["visible"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("container_name", "outcome", "expected"),
    [
        ("web", "failed", False),
        ("web", None, False),
        ("web", "updated", True),
        ("web", "rolled_back", True),
        ("sidecar", "failed", True),
    ],
)
async def test_run_update_host_job_follows_selected_container_result(
    mocker: MockerFixture,
    container_name: str,
    outcome: ContainerJobOutcome,
    expected: bool,
) -> None:
    host = SimpleNamespace(id=1, name="host", prune=False)
    client = MagicMock()
    client.common.version = AsyncMock(return_value=None)
    client.container.list = AsyncMock(return_value=[])
    mocker.patch(
        f"{base_module}.build_update_job_plan",
        AsyncMock(return_value=SimpleNamespace(to_update={"web"})),
    )
    mocker.patch(
        f"{base_module}.execute_update_job",
        AsyncMock(
            return_value=[
                ContainerJobResult(
                    container=ContainerInspectResult(name=container_name),
                    result=outcome,
                )
            ]
        ),
    )

    ok = await run_update_host_job(
        host,  # type: ignore[arg-type]
        client,
        manual=True,
    )

    assert ok is expected
