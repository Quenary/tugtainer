import pytest

from backend.core.container_util.map_device_requests_to_gpus import (
    map_device_requests_to_gpus,
)
from shared.runtime.runtime_models import (
    ContainerDeviceRequest,
)


@pytest.mark.parametrize(
    "device_requests, expected_result",
    [
        # Empty inputs
        (None, None),
        ([], None),
        # Not valid inputs
        (
            [ContainerDeviceRequest(driver="cdi", count=-1, capabilities=[["gpu"]])],
            None,
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="cdi",
                    device_ids=["vendor.com/gpu=all"],
                    capabilities=[["vendor.com/gpu=all"]],
                )
            ],
            None,
        ),
        # Nvidia cases
        ([ContainerDeviceRequest(driver="nvidia", count=-1)], "all"),
        (
            [ContainerDeviceRequest(driver="nvidia", device_ids=["0", "1"])],
            '"device=0,1"',
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="nvidia", count=2, capabilities=[["compute", "utility"]]
                )
            ],
            '"count=2,capabilities=compute,utility"',
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="nvidia",
                    count=-1,
                    capabilities=[
                        ["compute"],
                        ["video", "compute"],
                    ],  # Nested and duplicated
                    options={"foo": "bar"},
                )
            ],
            '"device=all,capabilities=compute,video,options=foo=bar"',
        ),
        # docker run --gpus stores a blank driver
        (
            [ContainerDeviceRequest(driver="", count=-1, capabilities=[["gpu"]])],
            "all",
        ),
        (
            [ContainerDeviceRequest(driver=None, count=-1, capabilities=[["gpu"]])],
            "all",
        ),
        (
            [ContainerDeviceRequest(driver="  ", count=-1, capabilities=[["gpu"]])],
            "all",
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="",
                    device_ids=["0", "1"],
                    options={"foo": "bar"},
                )
            ],
            '"device=0,1,options=foo=bar"',
        ),
        # First blank or nvidia request; CDI is skipped
        (
            [
                ContainerDeviceRequest(
                    driver="cdi",
                    device_ids=["nvidia.com/gpu=all"],
                    capabilities=[["gpu"]],
                ),
                ContainerDeviceRequest(driver="", count=-1, capabilities=[["gpu"]]),
                ContainerDeviceRequest(driver="nvidia", count=2),
            ],
            "all",
        ),
        (
            [
                ContainerDeviceRequest(driver="nvidia", device_ids=["0"]),
                ContainerDeviceRequest(driver="", count=2, capabilities=[["compute"]]),
            ],
            '"device=0"',
        ),
    ],
)
def test_map_device_requests_to_gpus(
    device_requests: list[ContainerDeviceRequest] | None,
    expected_result: str | None,
):
    assert map_device_requests_to_gpus(device_requests) == expected_result
