import pytest

from backend.core.jobs.update.namespace_mode import (
    build_namespace_index,
    namespace_dependency_names,
    namespace_ref,
    remember_recreated_container,
    resolve_namespace_container,
    retarget_namespace_config,
)
from shared.runtime.runtime_models import (
    ContainerHostConfig,
    ContainerInspectResult,
)
from shared.schemas.container_schemas import CreateContainerRequestBodySchema

PARENT_ID = "959798657c96c5d9a98fbd745e5499a84922a7dd6465728df18c4eb905179120"
OTHER_ID = "438c98bbb6b74d0e8e0c1a6b9f5e2d7c0a1b3e5f7890abcd1234ef567890abcd"
NEW_ID = "1111111111111111111111111111111111111111111111111111111111111111"


def _container(
    name: str,
    container_id: str | None = None,
    **modes: str | None,
) -> ContainerInspectResult:
    return ContainerInspectResult(
        name=name,
        id=container_id,
        host_config=ContainerHostConfig(
            network_mode=modes.get("network_mode"),
            pid_mode=modes.get("pid_mode"),
            ipc_mode=modes.get("ipc_mode"),
            uts_mode=modes.get("uts_mode"),
        ),
    )


@pytest.mark.parametrize(
    "mode, expected",
    [
        (None, None),
        ("", None),
        ("bridge", None),
        ("host", None),
        ("container:", None),
        ("container:vpn", "vpn"),
        ("container:/vpn", "vpn"),
        ("container:  vpn  ", "vpn"),
        (f"container:{PARENT_ID}", PARENT_ID),
    ],
)
def test_namespace_ref(mode: str | None, expected: str | None):
    assert namespace_ref(mode) == expected


def test_resolve_name_full_id_and_unique_prefix():
    index = build_namespace_index(
        [
            _container("vpn", PARENT_ID),
            _container("client", OTHER_ID),
        ]
    )

    assert resolve_namespace_container("vpn", index) == "vpn"
    assert resolve_namespace_container(f"/{PARENT_ID}", index) == "vpn"
    assert resolve_namespace_container(PARENT_ID[:12], index) == "vpn"
    assert resolve_namespace_container(PARENT_ID[:11], index) is None
    assert resolve_namespace_container("missing", index) is None


def test_ambiguous_id_prefix_matches_nothing():
    shared = "a" * 12
    index = build_namespace_index(
        [
            _container("one", shared + "1"),
            _container("two", shared + "2"),
        ]
    )

    assert resolve_namespace_container(shared, index) is None
    assert resolve_namespace_container(shared + "1", index) == "one"


def test_dependencies_skip_self_and_unknown():
    vpn = _container("vpn", PARENT_ID)
    client = _container(
        "client",
        OTHER_ID,
        network_mode=f"container:{PARENT_ID}",
        pid_mode="container:client",
        ipc_mode="container:missing",
        uts_mode="container:vpn",
    )
    index = build_namespace_index([vpn, client])

    assert namespace_dependency_names(client, index) == {"vpn"}
    assert namespace_dependency_names(vpn, index) == set()


def test_retarget_rewrites_only_recreated_refs():
    config = CreateContainerRequestBodySchema(
        image="client:old",
        name="client",
        networks=[f"container:{PARENT_ID}", "extra"],
        pid="container:untouched",
        ipc="host",
        uts=f"container:{PARENT_ID[:12]}",
    )
    id_by_ref: dict[str, str] = {}
    remember_recreated_container(
        id_by_ref,
        name="vpn",
        old_id=PARENT_ID,
        new_id=NEW_ID,
    )

    retarget_namespace_config(config, id_by_ref)

    assert config.networks == [f"container:{NEW_ID}", "extra"]
    assert config.pid == "container:untouched"
    assert config.ipc == "host"
    assert config.uts == f"container:{NEW_ID}"


def test_retarget_leaves_user_network_and_unmapped_mode():
    config = CreateContainerRequestBodySchema(
        image="web:old",
        name="web",
        networks=["appnet"],
        pid="host",
    )

    retarget_namespace_config(config, {"vpn": NEW_ID})

    assert config.networks == ["appnet"]
    assert config.pid == "host"


def test_remember_records_name_full_id_and_short_id():
    id_by_ref: dict[str, str] = {}
    remember_recreated_container(
        id_by_ref,
        name="vpn",
        old_id=PARENT_ID,
        new_id=NEW_ID,
    )

    assert id_by_ref["vpn"] == NEW_ID
    assert id_by_ref[PARENT_ID] == NEW_ID
    assert id_by_ref[PARENT_ID[:12]] == NEW_ID
