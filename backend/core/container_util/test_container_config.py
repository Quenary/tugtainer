import pytest

from backend.core.container_util.container_config import get_container_config
from shared.runtime.runtime_models import (
    ContainerConfig,
    ContainerDeviceRequest,
    ContainerHealthCheck,
    ContainerHostConfig,
    ContainerInspectResult,
    ImageInspectResult,
    Mount,
)
from shared.schemas.container_schemas import CreateMount


# Fields mapping generic test case
def test_get_container_config_base_mapping():
    container = ContainerInspectResult(
        name="test-container",
        config=ContainerConfig(
            image="ubuntu:latest", env=["FOO=bar"], labels={"version": "1.0"}
        ),
        host_config=ContainerHostConfig(cap_add=["NET_ADMIN"]),
    )
    res, commands = get_container_config(container, image=None, docker_version=None)

    assert res.name == "test-container"
    assert res.image == "ubuntu:latest"
    assert res.envs == {"FOO": "bar"}
    assert res.labels == {"version": "1.0"}
    assert res.cap_add == ["NET_ADMIN"]
    assert isinstance(commands, list)


# Entrypoint + cmd parametrized test
# Related to #212
@pytest.mark.parametrize(
    "case_name, c_entrypoint, c_cmd, i_entrypoint, i_cmd, expected_entrypoint, expected_cmd",
    [
        (
            "Should drop on exact match",
            ["executable", "--"],
            ["arg1", "arg2"],
            ["executable", "--"],
            ["arg1", "arg2"],
            None,
            None,
        ),
        (
            "Should drop on implicit match",
            ["executable"],
            ["arg1", "arg2"],
            "executable",
            ["arg1", "arg2"],
            None,
            None,
        ),
        (
            "Should unwrap entrypoint list to a string with extra args in cmd",
            ["executable", "--", "arg1"],
            ["arg2", "arg3"],
            None,
            None,
            "executable",
            ["--", "arg1", "arg2", "arg3"],
        ),
        (
            "Should preserve entrypoint and cmd (str, list)",
            "/bin/sh",
            ["-c", "echo 1"],
            None,
            None,
            "/bin/sh",
            ["-c", "echo 1"],
        ),
        (
            "Should preserve if entrypoint changed",
            ["executable1"],
            ["arg1"],
            ["executable2"],
            ["arg1"],
            "executable1",
            ["arg1"],
        ),
        (
            "Should preserve if cmd changed",
            ["executable1"],
            ["arg1"],
            ["executable1"],
            ["arg2"],
            "executable1",
            ["arg1"],
        ),
    ],
)
def test_entrypoint_cmd_logic(
    case_name,
    c_entrypoint,
    c_cmd,
    i_entrypoint,
    i_cmd,
    expected_entrypoint,
    expected_cmd,
):
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image", entrypoint=c_entrypoint, cmd=c_cmd)
    )
    image = ImageInspectResult(
        config=ContainerConfig(entrypoint=i_entrypoint, cmd=i_cmd)
    )

    res, _ = get_container_config(container, image=image, docker_version=None)

    assert res.entrypoint == expected_entrypoint, f"Failed on: {case_name} (entrypoint)"
    assert res.command == expected_cmd, f"Failed on: {case_name} (command)"


# Related to #226: inherit image healthcheck instead of flattening CMD to CMD-SHELL
_HC_NS = 1_000_000_000
_EXEC_HC = ContainerHealthCheck(
    test=["CMD", "/beszel", "health", "--url", "http://127.0.0.1:8090"],
    interval=30 * _HC_NS,
    timeout=5 * _HC_NS,
    retries=3,
    start_period=10 * _HC_NS,
)


def test_healthcheck_dropped_when_matching_image():
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image", healthcheck=_EXEC_HC)
    )
    image = ImageInspectResult(config=ContainerConfig(healthcheck=_EXEC_HC))

    res, _ = get_container_config(container, image=image, docker_version=None)

    assert res.healthcheck is None
    assert res.health_test is None
    assert res.health_cmd is None
    assert res.health_interval is None
    assert res.health_timeout is None
    assert res.health_retries is None
    assert res.health_start_period is None
    assert res.health_start_interval is None


def test_healthcheck_override_keeps_cmd_when_different_from_image():
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image", healthcheck=_EXEC_HC)
    )
    image = ImageInspectResult(
        config=ContainerConfig(
            healthcheck=ContainerHealthCheck(test=["CMD", "/other", "health"])
        )
    )

    res, _ = get_container_config(container, image=image, docker_version=None)

    assert res.healthcheck is True
    assert res.health_test == [
        "CMD",
        "/beszel",
        "health",
        "--url",
        "http://127.0.0.1:8090",
    ]
    assert res.health_cmd is None


# workdir parametrized test
@pytest.mark.parametrize(
    "c_workdir, i_workdir, expected_workdir",
    [
        ("/app", "/app", None),  # drop matched
        ("/app", "/root", "/app"),  # preserve changed
    ],
)
def test_workdir_logic(c_workdir, i_workdir, expected_workdir):
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image", working_dir=c_workdir)
    )
    image = ImageInspectResult(config=ContainerConfig(working_dir=i_workdir))

    res, _ = get_container_config(container, image=image, docker_version=None)

    assert res.workdir == expected_workdir


# Podman inspect returns "private" for the default UTS and user namespace.
# Omit it so the engine create body does not send an invalid mode (#220).
@pytest.mark.parametrize(
    "uts_mode, userns_mode, expected_uts, expected_userns",
    [
        ("private", "private", None, None),
        ("host", "host", "host", "host"),
        ("", "", None, None),
        (None, None, None, None),
        ("private", "host", None, "host"),
        ("host", "private", "host", None),
    ],
)
def test_uts_userns_ns_mode_normalization(
    uts_mode, userns_mode, expected_uts, expected_userns
):
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image"),
        host_config=ContainerHostConfig(uts_mode=uts_mode, userns_mode=userns_mode),
    )

    res, _ = get_container_config(container, image=None, docker_version=None)

    assert res.uts == expected_uts
    assert res.userns == expected_userns


# Related to #251: --init and --pid are dropped on recreate when unset here.
@pytest.mark.parametrize(
    "init, pid_mode, expected_init, expected_pid",
    [
        (True, "host", True, "host"),
        (True, "container:abc123", True, "container:abc123"),
        (False, "private", False, None),
        (None, None, None, None),
        (None, "", None, None),
        (True, "private", True, None),
    ],
)
def test_init_and_pid_preserved(init, pid_mode, expected_init, expected_pid):
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image"),
        host_config=ContainerHostConfig(init=init, pid_mode=pid_mode),
    )

    res, _ = get_container_config(container, image=None, docker_version=None)

    assert res.init == expected_init
    assert res.pid == expected_pid


# In direct HTTP API, all labels are preserved without CLI escaping constraints
def test_labels_all_preserved_in_direct_api():
    labels = {
        "homepage.group": "Infra",
        "pangolin.public-resources.ntfy.rules[0].action": "pass",
        "ru.название": "значение",
        "with.value": "value with spaces",
        "* Regular Improvements": "",
        "tab\tkey": "1",
        "": "no key",
    }
    container = ContainerInspectResult(
        config=ContainerConfig(
            image="test_image",
            labels=labels,
        )
    )

    res, _ = get_container_config(container, image=None, docker_version=None)

    assert res.labels == labels


# Binds created with -v should be recreated with -v,
# so they stay in HostConfig.Binds, other mounts with --mount
def test_binds_recreated_as_volumes():
    container = ContainerInspectResult(
        config=ContainerConfig(image="test_image"),
        host_config=ContainerHostConfig(binds=["/srv/app:/config:ro"]),
        mounts=[
            Mount(
                type="bind",
                source="/srv/app",
                destination="/config",
                mode="ro",
                rw=False,
                propagation="rprivate",
            ),
            Mount(
                type="bind",
                source="/srv/cache",
                destination="/cache",
                mode="",
                rw=True,
                propagation="rprivate",
            ),
        ],
    )

    res, _ = get_container_config(container, image=None, docker_version=None)

    assert res.binds == ["/srv/app:/config:ro"]
    assert res.mounts == [
        CreateMount(
            type="bind",
            target="/cache",
            source="/srv/cache",
            bind_options={"Propagation": "rprivate"},
        )
    ]


# Image defaults from the old image should not override the new image's ones
# Related to #263
def test_old_image_env_and_labels_are_not_carried_over():
    container = ContainerInspectResult(
        name="test-container",
        config=ContainerConfig(
            image="app:latest",
            env=[
                "VERSION=1.0",
                "PATH=/old/bin",
                "TZ=Europe/Berlin",
                "MY_VAR=custom",
                "EMPTY=",
            ],
            labels={
                "org.opencontainers.image.version": "1.0",
                "org.opencontainers.image.title": "My custom title",
                "com.docker.compose.project": "stack",
            },
        ),
    )
    image = ImageInspectResult(
        config=ContainerConfig(
            image="app:latest",
            env=["VERSION=1.0", "PATH=/old/bin", "TZ=UTC", "EMPTY="],
            labels={
                "org.opencontainers.image.version": "1.0",
                "org.opencontainers.image.title": "App",
            },
        )
    )

    res, _ = get_container_config(container, image=image, docker_version=None)

    # VERSION/PATH/EMPTY equal image defaults -> dropped,
    # TZ is a user override of an image variable -> kept
    assert res.envs == {"TZ": "Europe/Berlin", "MY_VAR": "custom"}
    assert res.labels == {
        "org.opencontainers.image.title": "My custom title",
        "com.docker.compose.project": "stack",
    }


def test_env_and_labels_kept_without_image():
    container = ContainerInspectResult(
        name="test-container",
        config=ContainerConfig(image="app:latest", env=["A=1"], labels={"l": "v"}),
    )
    res, _ = get_container_config(container, image=None, docker_version=None)
    assert res.envs == {"A": "1"}
    assert res.labels == {"l": "v"}


def test_preflight_rejects_image_mount_on_api_below_1_48():
    from shared.runtime.runtime_errors import RuntimePreflightError
    from shared.runtime.runtime_models import RuntimeVersion

    container = ContainerInspectResult(
        name="image-mount-container",
        config=ContainerConfig(image="app:latest"),
        mounts=[Mount(type="image", source="someimage:latest", destination="/data")],
    )
    ver = RuntimeVersion(api_version="1.47")

    with pytest.raises(RuntimePreflightError) as exc_info:
        get_container_config(container, image=None, docker_version=ver)
    assert "Image mounts requires Docker API >= 1.48" in str(exc_info.value)
    assert "1.47" in str(exc_info.value)


def test_preflight_allows_image_mount_on_api_1_48():
    from shared.runtime.runtime_models import RuntimeVersion

    container = ContainerInspectResult(
        name="image-mount-container",
        config=ContainerConfig(image="app:latest"),
        mounts=[Mount(type="image", source="someimage:latest", destination="/data")],
    )
    ver = RuntimeVersion(api_version="1.48")

    res, _ = get_container_config(container, image=None, docker_version=ver)
    assert res.name == "image-mount-container"


@pytest.mark.parametrize(
    ("labels", "env"),
    [
        ({"PODMAN_SYSTEMD_UNIT": "tugtainer.service"}, None),
        (None, ["PODMAN_SYSTEMD_UNIT=tugtainer.service"]),
    ],
)
def test_preflight_rejects_systemd_managed_container(
    labels: dict[str, str] | None,
    env: list[str] | None,
) -> None:
    from shared.runtime.runtime_errors import RuntimePreflightError

    container = ContainerInspectResult(
        name="quadlet-container",
        config=ContainerConfig(image="app:latest", labels=labels, env=env),
    )

    with pytest.raises(RuntimePreflightError, match="PODMAN_SYSTEMD_UNIT"):
        get_container_config(container, image=None, docker_version=None)
    with pytest.raises(RuntimePreflightError, match="podman auto-update"):
        get_container_config(container, image=None, docker_version=None)


def test_preflight_rejects_swarm_task_container() -> None:
    from shared.runtime.runtime_errors import RuntimePreflightError

    container = ContainerInspectResult(
        name="web.1.abc",
        config=ContainerConfig(
            image="nginx:latest",
            labels={
                "com.docker.swarm.service.id": "svc-id",
                "com.docker.swarm.service.name": "web",
            },
        ),
    )

    with pytest.raises(RuntimePreflightError, match="managed by Swarm service web"):
        get_container_config(container, image=None, docker_version=None)
    with pytest.raises(RuntimePreflightError, match="update the service instead"):
        get_container_config(container, image=None, docker_version=None)


@pytest.mark.parametrize(
    ("labels", "env"),
    [
        ({"manager": "systemd"}, None),
        ({"io.containers.quadlet.service": "app"}, None),
        ({"note": "built by quadlet"}, ["manager=systemd"]),
    ],
)
def test_preflight_allows_unrelated_systemd_labels(
    labels: dict[str, str],
    env: list[str] | None,
) -> None:
    container = ContainerInspectResult(
        name="plain-container",
        config=ContainerConfig(image="app:latest", labels=labels, env=env),
    )

    res, _ = get_container_config(container, image=None, docker_version=None)
    assert res.name == "plain-container"


def test_preflight_rejects_cidfile():
    from shared.runtime.runtime_errors import RuntimePreflightError

    container = ContainerInspectResult(
        name="cid-container",
        config=ContainerConfig(image="app:latest"),
        host_config=ContainerHostConfig(container_id_file="/tmp/cid"),
    )

    with pytest.raises(RuntimePreflightError, match="cidfile"):
        get_container_config(container, image=None, docker_version=None)


def test_podman_keeps_static_mac_on_5_7_and_6() -> None:
    from shared.runtime.capabilities import RuntimeCapabilities
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_models import NetworkSettings, RuntimeVersion

    container = ContainerInspectResult(
        name="web",
        config=ContainerConfig(image="app:latest"),
        host_config=ContainerHostConfig(network_mode="appnet"),
        network_settings=NetworkSettings.model_validate(
            {
                "networks": {
                    "appnet": {
                        "IPAMConfig": {"IPv4Address": "172.20.0.8"},
                        "MacAddress": "02:42:ac:14:00:08",
                    }
                }
            }
        ),
    )
    for ver in (
        RuntimeVersion(
            runtime_type="podman",
            api_version="1.41",
            version="5.7.0",
            libpod_api_version="5.7.0",
        ),
        RuntimeVersion(
            runtime_type="podman",
            api_version="1.44",
            version="6.0.0",
            libpod_api_version="6.0.0",
        ),
    ):
        schema, _ = get_container_config(container, image=None, docker_version=ver)
        assert schema.mac_address == "02:42:ac:14:00:08"
        payload, _ = build_create_request(
            schema, capabilities=RuntimeCapabilities.from_version(ver)
        )
        endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["appnet"]
        assert endpoint["MacAddress"] == "02:42:ac:14:00:08"


def test_old_podman_mac_fails_preflight_without_dropping_it() -> None:
    from shared.runtime.capabilities import RuntimeCapabilities
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_errors import RuntimePreflightError
    from shared.runtime.runtime_models import NetworkSettings, RuntimeVersion

    ver = RuntimeVersion(
        runtime_type="podman",
        api_version="1.40",
        version="4.9.3",
        libpod_api_version="4.9.3",
    )
    container = ContainerInspectResult(
        name="web",
        config=ContainerConfig(image="app:latest"),
        host_config=ContainerHostConfig(network_mode="appnet"),
        network_settings=NetworkSettings.model_validate(
            {
                "networks": {
                    "appnet": {
                        "IPAMConfig": {"IPv4Address": "172.20.0.8"},
                        "MacAddress": "02:42:ac:14:00:08",
                    }
                }
            }
        ),
    )

    schema, _ = get_container_config(container, image=None, docker_version=ver)
    assert schema.mac_address == "02:42:ac:14:00:08"
    with pytest.raises(RuntimePreflightError, match="Podman") as exc_info:
        build_create_request(schema, capabilities=RuntimeCapabilities.from_version(ver))
    assert "Docker API" not in str(exc_info.value)


def test_podman_default_gateway_priority_is_not_sent() -> None:
    from shared.runtime.runtime_models import RuntimeVersion

    container = ContainerInspectResult.model_validate(
        {
            "Name": "flaresolverr",
            "Config": {"Image": "flaresolverr:latest"},
            "HostConfig": {"NetworkMode": "host"},
            "NetworkSettings": {"Networks": {"host": {"GwPriority": 0}}},
        }
    )
    ver = RuntimeVersion(
        runtime_type="podman",
        api_version="1.41",
        version="5.5.2",
        libpod_api_version="5.5.2",
    )

    schema, connects = get_container_config(container, image=None, docker_version=ver)

    assert schema.gateway_priority is None
    assert connects == []


def test_podman_rejects_docker_only_gw_priority() -> None:
    from shared.runtime.runtime_errors import RuntimePreflightError
    from shared.runtime.runtime_models import (
        NetworkEndpointSettings,
        NetworkSettings,
        RuntimeVersion,
    )

    container = ContainerInspectResult(
        name="web",
        config=ContainerConfig(image="app:latest"),
        network_settings=NetworkSettings(
            networks={
                "appnet": NetworkEndpointSettings(gateway_priority=3),
            }
        ),
    )
    ver = RuntimeVersion(
        runtime_type="podman",
        api_version="1.44",
        version="6.0.0",
        libpod_api_version="6.0.0",
    )

    with pytest.raises(RuntimePreflightError, match="not supported on Podman") as exc:
        get_container_config(container, image=None, docker_version=ver)
    assert "Docker API" not in str(exc.value)


def test_docker_1_43_round_trip_uses_config_mac_and_one_network():
    from shared.runtime.capabilities import RuntimeCapabilities
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_models import (
        NetworkEndpointSettings,
        NetworkSettings,
        RuntimeVersion,
    )

    full_id = "b" * 64
    container = ContainerInspectResult(
        id=full_id,
        name="app",
        config=ContainerConfig(image="app:1", mac_address="02:42:ac:14:00:08"),
        host_config=ContainerHostConfig(network_mode="primary"),
        network_settings=NetworkSettings(
            networks={
                "extra": NetworkEndpointSettings(
                    aliases=[full_id[:12], "alt"],
                    ipam_config={"IPv4Address": "172.31.1.5"},
                    mac_address="02:42:ac:14:00:09",
                ),
                "primary": NetworkEndpointSettings(
                    aliases=[full_id[:12], "app"],
                    ipam_config={"IPv4Address": "172.31.0.5"},
                    mac_address="02:42:ac:14:00:08",
                ),
            }
        ),
    )
    version = RuntimeVersion(
        runtime_type="docker",
        api_version="1.43",
        version="24.0.9",
        negotiated_api="1.43",
    )

    schema, connects = get_container_config(
        container, image=None, docker_version=version
    )
    payload, _ = build_create_request(
        schema, capabilities=RuntimeCapabilities.from_version(version)
    )

    assert schema.mac_address == "02:42:ac:14:00:08"
    assert schema.network_aliases == ["app"]
    assert schema.networks == ["primary"]
    assert payload["MacAddress"] == "02:42:ac:14:00:08"
    endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["primary"]
    assert "MacAddress" not in endpoint
    assert [item.network for item in connects] == ["extra"]
    assert connects[0].aliases == ["alt"]
    assert connects[0].mac_address == "02:42:ac:14:00:09"
    assert connects[0].ipv4_address == "172.31.1.5"


def test_inspect_config_round_trips_into_engine_create_body():
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_models import (
        ContainerRestartPolicy,
        NetworkEndpointSettings,
        NetworkSettings,
        PortBinding,
    )

    container = ContainerInspectResult(
        name="app",
        config=ContainerConfig(
            image="app:1",
            env=["FOO=bar"],
            labels={"keep": "yes"},
            hostname="app",
            user="app",
            tty=True,
            open_stdin=True,
            exposed_ports={"80/tcp": {}},
            stop_signal="SIGTERM",
            stop_timeout=10,
        ),
        host_config=ContainerHostConfig(
            nano_cpus=500_000_000,
            memory=64 * 1024 * 1024,
            memory_reservation=32 * 1024 * 1024,
            restart_policy=ContainerRestartPolicy(
                name="on-failure", maximum_retry_count=3
            ),
            cap_add=["NET_ADMIN"],
            cap_drop=["MKNOD"],
            security_opt=["no-new-privileges"],
            readonly_rootfs=True,
            shm_size=67108864,
            pids_limit=100,
            sysctls={"net.ipv4.ip_unprivileged_port_start": "0"},
            extra_hosts=["db:10.0.0.5"],
            port_bindings={
                "80/tcp": [PortBinding(host_ip="127.0.0.1", host_port="8080")]
            },
            binds=["/srv/data:/data:ro"],
            network_mode="appnet",
        ),
        network_settings=NetworkSettings(
            networks={
                "appnet": NetworkEndpointSettings(
                    aliases=["app", "web"],
                    ipam_config={"IPv4Address": "172.20.0.8"},
                    mac_address="02:42:ac:14:00:08",
                    gateway_priority=10,
                )
            }
        ),
        mounts=[
            Mount(
                type="bind",
                source="/srv/data",
                destination="/data",
                mode="ro",
                rw=False,
            )
        ],
    )

    schema, _ = get_container_config(container, image=None, docker_version=None)
    payload, name = build_create_request(schema, api_version="1.48")

    assert name == "app"
    assert payload["Image"] == "app:1"
    assert payload["Env"] == ["FOO=bar"]
    assert payload["Labels"] == {"keep": "yes"}
    assert payload["Hostname"] == "app"
    assert payload["User"] == "app"
    assert payload["Tty"] is True
    assert payload["OpenStdin"] is True
    assert payload["ExposedPorts"] == {"80/tcp": {}}
    assert payload["StopSignal"] == "SIGTERM"
    host = payload["HostConfig"]
    assert host["NanoCpus"] == 500_000_000
    assert host["Memory"] == 64 * 1024 * 1024
    assert host["MemoryReservation"] == 32 * 1024 * 1024
    assert host["RestartPolicy"] == {"Name": "on-failure", "MaximumRetryCount": 3}
    assert host["CapAdd"] == ["NET_ADMIN"]
    assert host["CapDrop"] == ["MKNOD"]
    assert host["SecurityOpt"] == ["no-new-privileges"]
    assert host["ReadonlyRootfs"] is True
    assert host["Binds"] == ["/srv/data:/data:ro"]
    assert host["PortBindings"] == {
        "80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]
    }
    assert host["NetworkMode"] == "appnet"
    assert host["Sysctls"] == {"net.ipv4.ip_unprivileged_port_start": "0"}
    assert host["ExtraHosts"] == ["db:10.0.0.5"]
    endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["appnet"]
    # Inspect copies the hostname into Aliases. Recreate leaves that copy
    # off the create body and keeps the names the user set.
    assert endpoint["Aliases"] == ["web"]
    assert endpoint["IPAMConfig"]["IPv4Address"] == "172.20.0.8"
    assert endpoint["MacAddress"] == "02:42:ac:14:00:08"
    assert endpoint["GwPriority"] == 10


@pytest.mark.parametrize(
    ("device_requests", "expected_engine", "expected_gpus"),
    [
        (
            [
                ContainerDeviceRequest(
                    driver="cdi",
                    count=0,
                    device_ids=["nvidia.com/gpu=all"],
                    capabilities=[["gpu"]],
                )
            ],
            [
                {
                    "Driver": "cdi",
                    "Count": 0,
                    "DeviceIDs": ["nvidia.com/gpu=all"],
                    "Capabilities": [["gpu"]],
                }
            ],
            None,
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="",
                    count=-1,
                    capabilities=[["gpu"]],
                )
            ],
            [
                {
                    "Driver": "",
                    "Count": -1,
                    "Capabilities": [["gpu"]],
                }
            ],
            "all",
        ),
        (
            [
                ContainerDeviceRequest(
                    driver="",
                    count=-1,
                    capabilities=[["gpu"]],
                    options={"foo": "bar"},
                ),
                ContainerDeviceRequest(
                    driver="cdi",
                    count=0,
                    device_ids=["nvidia.com/gpu=0"],
                    capabilities=[["gpu"]],
                ),
            ],
            [
                {
                    "Driver": "",
                    "Count": -1,
                    "Capabilities": [["gpu"]],
                    "Options": {"foo": "bar"},
                },
                {
                    "Driver": "cdi",
                    "Count": 0,
                    "DeviceIDs": ["nvidia.com/gpu=0"],
                    "Capabilities": [["gpu"]],
                },
            ],
            '"device=all,capabilities=gpu,options=foo=bar"',
        ),
    ],
)
def test_device_requests_round_trip_into_engine_create_body(
    device_requests: list[ContainerDeviceRequest],
    expected_engine: list[dict],
    expected_gpus: str | None,
):
    from shared.runtime.container_create_payload import build_create_request

    container = ContainerInspectResult(
        name="gpu",
        config=ContainerConfig(image="app:1"),
        host_config=ContainerHostConfig(device_requests=device_requests),
    )

    schema, _ = get_container_config(container, image=None, docker_version=None)
    payload, _ = build_create_request(schema, api_version="1.48")

    assert schema.device_requests == device_requests
    assert schema.gpus == expected_gpus
    assert payload["HostConfig"]["DeviceRequests"] == expected_engine


def test_container_network_mode_omits_exposed_ports():
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_models import PortBinding

    ports: dict[str, dict[str, object]] = {
        "8080/tcp": {},
        "6881/udp": {},
        "9090/tcp": {},
    }
    container = ContainerInspectResult(
        name="qbittorrent",
        config=ContainerConfig(image="qbittorrent:1", exposed_ports=ports),
        host_config=ContainerHostConfig(
            network_mode="container:abc123",
            port_bindings={"8080/tcp": [PortBinding(host_ip="", host_port="8080")]},
            publish_all_ports=True,
        ),
    )
    image = ImageInspectResult(
        config=ContainerConfig(exposed_ports={"8080/tcp": {}, "6881/udp": {}})
    )

    schema, _ = get_container_config(container, image=image, docker_version=None)
    payload, _ = build_create_request(schema, api_version="1.48")

    assert schema.expose is None
    assert schema.publish in (None, [])
    assert schema.publish_all is not True
    assert "ExposedPorts" not in payload
    host = payload["HostConfig"]
    assert "PortBindings" not in host
    assert host.get("PublishAllPorts") is not True
    assert host["NetworkMode"] == "container:abc123"


@pytest.mark.parametrize("mode", ["host", "none"])
def test_host_and_none_keep_operator_expose(mode: str):
    from shared.runtime.container_create_payload import build_create_request
    from shared.runtime.runtime_models import PortBinding

    container = ContainerInspectResult(
        name="app",
        config=ContainerConfig(
            image="app:1",
            exposed_ports={"8080/tcp": {}, "9090/tcp": {}, "9/udp": {}},
        ),
        host_config=ContainerHostConfig(
            network_mode=mode,
            port_bindings={"8080/tcp": [PortBinding(host_ip="", host_port="8080")]},
            publish_all_ports=True,
        ),
    )
    image = ImageInspectResult(config=ContainerConfig(exposed_ports={"8080/tcp": {}}))

    schema, _ = get_container_config(container, image=image, docker_version=None)
    payload, _ = build_create_request(schema, api_version="1.48")

    assert schema.expose == [9090, "9/udp"]
    assert payload["ExposedPorts"] == {"9090/tcp": {}, "9/udp": {}}
    host = payload["HostConfig"]
    assert "PortBindings" not in host
    assert host.get("PublishAllPorts") is not True
    assert host["NetworkMode"] == mode


def test_image_expose_is_left_for_the_new_image_user_udp_stays():
    from shared.runtime.container_create_payload import build_create_request

    container = ContainerInspectResult(
        name="app",
        config=ContainerConfig(
            image="app:1",
            exposed_ports={"80/tcp": {}, "9/udp": {}},
        ),
        host_config=ContainerHostConfig(network_mode="bridge"),
    )
    image = ImageInspectResult(config=ContainerConfig(exposed_ports={"80/tcp": {}}))

    schema, _ = get_container_config(container, image=image, docker_version=None)
    payload, _ = build_create_request(schema, api_version="1.48")

    assert schema.expose == ["9/udp"]
    assert payload["ExposedPorts"] == {"9/udp": {}}


def test_expose_without_image_keeps_inspect_ports():
    from shared.runtime.container_create_payload import build_create_request

    container = ContainerInspectResult(
        name="app",
        config=ContainerConfig(
            image="app:1",
            exposed_ports={"80/tcp": {}, "9/udp": {}},
        ),
        host_config=ContainerHostConfig(network_mode="bridge"),
    )

    schema, _ = get_container_config(container, image=None, docker_version=None)
    payload, _ = build_create_request(schema, api_version="1.48")

    assert schema.expose == [80, "9/udp"]
    assert payload["ExposedPorts"] == {"80/tcp": {}, "9/udp": {}}


def test_anonymous_volume_identity_preserved():
    container = ContainerInspectResult(
        name="db-container",
        config=ContainerConfig(image="postgres:16"),
        host_config=ContainerHostConfig(),
        mounts=[
            Mount(
                type="volume",
                name="a1b2c3d4e5f60000000000000000000000000000000000000000000000000000",
                source="/var/lib/docker/volumes/a1b2c3.../_data",
                destination="/var/lib/postgresql/data",
                rw=True,
            )
        ],
    )
    res, _ = get_container_config(container, image=None, docker_version=None)
    assert res.mounts == [
        CreateMount(
            type="volume",
            target="/var/lib/postgresql/data",
            source="a1b2c3d4e5f60000000000000000000000000000000000000000000000000000",
        )
    ]
