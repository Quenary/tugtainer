import pytest

from backend.core.container_util.resolve_container_image_spec import (
    is_image_id,
    resolve_image_spec,
)
from shared.runtime.runtime_models import ImageInspectResult

IMAGE_ID = "sha256:61c85c01de8f04200a01a42dadf9a23ff9961ee37bb12fdb6d6634034e4cb902"
DIGEST = (
    "portainer/portainer-ce@sha256:"
    "18616fff2998f8ca0e8ebe7f028658ae1682859cf43f212f81a849c1093ad639"
)


def _image(
    tags: list[str] | None = None,
    digests: list[str] | None = None,
) -> ImageInspectResult:
    return ImageInspectResult(id=IMAGE_ID, repo_tags=tags, repo_digests=digests)


@pytest.mark.parametrize(
    ("spec", "image_id", "expected"),
    [
        (IMAGE_ID, None, True),
        (IMAGE_ID[7:], None, True),
        ("nginx:latest", None, False),
        ("portainer/portainer-ce:lts", None, False),
        ("localhost:5000/app:tag", None, False),
        (f"portainer/portainer-ce@{IMAGE_ID}", None, False),
        ("sha256:local", "sha256:local", True),
        ("custom-id", "custom-id", True),
        (IMAGE_ID[7:19], IMAGE_ID, True),
        (f"sha256:{IMAGE_ID[7:19]}", IMAGE_ID, True),
        (IMAGE_ID[7:19].upper(), IMAGE_ID, True),
        (IMAGE_ID[7:18], IMAGE_ID, False),
        ("61c85c01de8e", IMAGE_ID, False),
        (IMAGE_ID[7:19], None, False),
    ],
)
def test_is_image_id(spec: str, image_id: str | None, expected: bool) -> None:
    assert is_image_id(spec, image_id) is expected


@pytest.mark.parametrize(
    ("spec", "tags", "digests", "expected"),
    [
        (
            "nginx:latest",
            ["nginx:latest"],
            ["nginx@sha256:abc"],
            "nginx:latest",
        ),
        (
            "docker.io/library/alpine:latest",
            ["docker.io/library/alpine:latest"],
            None,
            "docker.io/library/alpine:latest",
        ),
        (
            IMAGE_ID,
            [
                "portainer/portainer-ce:latest",
                "portainer/portainer-ce:lts",
                "portainer/portainer-ce:sts",
                "portainer/portainer-ce:2.45.6",
            ],
            [DIGEST],
            "portainer/portainer-ce:lts",
        ),
        (
            IMAGE_ID,
            [
                "portainer/portainer-ce:latest",
                "portainer/portainer-ce:2.45.6",
            ],
            [DIGEST],
            "portainer/portainer-ce:latest",
        ),
        (
            IMAGE_ID,
            ["nginx:stable", "nginx:1.30.9"],
            ["nginx@sha256:abc"],
            "nginx:stable",
        ),
        (
            IMAGE_ID,
            ["portainer/portainer-ce:sts", "portainer/portainer-ce:latest"],
            [DIGEST],
            "portainer/portainer-ce:sts",
        ),
        (
            IMAGE_ID,
            ["portainer/portainer-ce:alpine"],
            [
                "portainer/portainer-ce@sha256:"
                "d4fe5776d653aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
            ],
            "portainer/portainer-ce:alpine",
        ),
        (
            IMAGE_ID,
            ["portainer/portainer-ce:latest", "portainer/portainer-ce:alpine"],
            [DIGEST],
            "portainer/portainer-ce:alpine",
        ),
        (
            IMAGE_ID[7:19],
            [
                "portainer/portainer-ce:latest",
                "portainer/portainer-ce:lts",
            ],
            [DIGEST],
            "portainer/portainer-ce:lts",
        ),
        (
            IMAGE_ID,
            None,
            [DIGEST],
            "portainer/portainer-ce",
        ),
        (
            IMAGE_ID,
            ["<none>:<none>", "<none>"],
            [DIGEST],
            "portainer/portainer-ce",
        ),
        (
            IMAGE_ID,
            [],
            [],
            None,
        ),
        (
            IMAGE_ID,
            ["ghcr.io/org/app:latest", "other/app:lts"],
            ["ghcr.io/org/app@sha256:abc"],
            "ghcr.io/org/app:latest",
        ),
        (
            IMAGE_ID,
            ["app:pre-release", "app:latest"],
            ["app@sha256:abc"],
            "app:latest",
        ),
        (
            IMAGE_ID,
            ["app:not-lts", "app:latest"],
            ["app@sha256:abc"],
            "app:latest",
        ),
    ],
)
def test_resolve_image_spec(
    spec: str,
    tags: list[str] | None,
    digests: list[str] | None,
    expected: str | None,
) -> None:
    assert resolve_image_spec(spec, _image(tags, digests), IMAGE_ID) == expected


def test_resolve_image_spec_without_inspect_keeps_named_ref() -> None:
    assert resolve_image_spec("nginx:latest", None) == "nginx:latest"


def test_resolve_image_spec_without_inspect_drops_image_id() -> None:
    assert resolve_image_spec(IMAGE_ID, None, IMAGE_ID) is None
