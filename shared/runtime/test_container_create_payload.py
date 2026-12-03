import pytest

from shared.runtime.capabilities import RuntimeCapabilities
from shared.runtime.container_create_payload import (
    build_create_request,
    networks_connected_after_create,
)
from shared.runtime.runtime_errors import RuntimePreflightError
from shared.schemas.container_schemas import CreateContainerRequestBodySchema


def _body(**kwargs: object) -> CreateContainerRequestBodySchema:
    return CreateContainerRequestBodySchema.model_validate({"image": "nginx", **kwargs})


def _host(payload: dict) -> dict:
    return payload["HostConfig"]


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"command": ["nginx", "-g"]}, {"Cmd": ["nginx", "-g"]}),
        ({"entrypoint": "/entry"}, {"Entrypoint": ["/entry"]}),
        ({"envs": {"FOO": "bar"}}, {"Env": ["FOO=bar"]}),
        ({"labels": {"app": "web"}}, {"Labels": {"app": "web"}}),
        ({"user": "app"}, {"User": "app"}),
        ({"workdir": "/srv"}, {"WorkingDir": "/srv"}),
        ({"hostname": "web"}, {"Hostname": "web"}),
        ({"domainname": "internal"}, {"Domainname": "internal"}),
        ({"tty": True}, {"Tty": True}),
        ({"stop_signal": "SIGTERM"}, {"StopSignal": "SIGTERM"}),
        ({"stop_timeout": 15}, {"StopTimeout": 15}),
        ({"expose": [80, 443]}, {"ExposedPorts": {"80/tcp": {}, "443/tcp": {}}}),
        ({"expose": "6881/udp"}, {"ExposedPorts": {"6881/udp": {}}}),
        (
            {"expose": [80, "6881/udp"]},
            {"ExposedPorts": {"80/tcp": {}, "6881/udp": {}}},
        ),
        (
            {"healthcheck": False},
            {"Healthcheck": {"Test": ["NONE"]}},
        ),
        (
            {
                "health_test": ["CMD", "echo", "hello world"],
                "health_interval": 500_000_000,
                "health_retries": 3,
            },
            {
                "Healthcheck": {
                    "Test": ["CMD", "echo", "hello world"],
                    "Interval": 500_000_000,
                    "Retries": 3,
                }
            },
        ),
        (
            {"health_test": ["NONE"]},
            {"Healthcheck": {"Test": ["NONE"]}},
        ),
    ],
)
def test_create_payload_top_level_fields(kwargs: dict, expected: dict) -> None:
    payload, _ = build_create_request(_body(**kwargs))
    for key, value in expected.items():
        assert payload[key] == value


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"volumes": [("/src", "/dst", "ro")]},
            {"Binds": ["/src:/dst:ro"]},
        ),
        (
            {
                "mounts": [
                    {"type": "tmpfs", "target": "/run", "read_only": True},
                ]
            },
            {"Mounts": [{"Type": "tmpfs", "Target": "/run", "ReadOnly": True}]},
        ),
        (
            {"publish": [("127.0.0.1:8080", "80", "tcp")]},
            {"PortBindings": {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}},
        ),
        ({"publish_all": True}, {"PublishAllPorts": True}),
        (
            {"restart": "on-failure:3"},
            {"RestartPolicy": {"Name": "on-failure", "MaximumRetryCount": 3}},
        ),
        (
            {"log_driver": "json-file", "log_options": ["max-size=10m"]},
            {"LogConfig": {"Type": "json-file", "Config": {"max-size": "10m"}}},
        ),
        (
            {"devices": ["/dev/sda:/dev/sda:rw"]},
            {
                "Devices": [
                    {
                        "PathOnHost": "/dev/sda",
                        "PathInContainer": "/dev/sda",
                        "CgroupPermissions": "rw",
                    }
                ]
            },
        ),
        (
            {"gpus": "all"},
            {
                "DeviceRequests": [
                    {"Driver": "nvidia", "Count": -1, "Capabilities": [["gpu"]]}
                ]
            },
        ),
        (
            {"ulimit": ["nofile=1024:2048"]},
            {"Ulimits": [{"Name": "nofile", "Soft": 1024, "Hard": 2048}]},
        ),
        ({"tmpfs": ["/run:rw,noexec"]}, {"Tmpfs": {"/run": "rw,noexec"}}),
        ({"cap_add": ["NET_ADMIN"]}, {"CapAdd": ["NET_ADMIN"]}),
        ({"cap_drop": ["MKNOD"]}, {"CapDrop": ["MKNOD"]}),
        (
            {"security_options": ["no-new-privileges"]},
            {"SecurityOpt": ["no-new-privileges"]},
        ),
        (
            {"sysctl": {"net.ipv4.ip_forward": "1"}},
            {"Sysctls": {"net.ipv4.ip_forward": "1"}},
        ),
        ({"add_hosts": [("db", "10.0.0.5")]}, {"ExtraHosts": ["db:10.0.0.5"]}),
        ({"memory": "512m"}, {"Memory": 512 * 1024 * 1024}),
        ({"memory_reservation": 1024}, {"MemoryReservation": 1024}),
        ({"memory_swap": "1g"}, {"MemorySwap": 1024**3}),
        ({"cpus": 1.5}, {"NanoCpus": 1_500_000_000}),
        ({"cpu_shares": 512}, {"CpuShares": 512}),
        ({"cpuset_cpus": "0-1"}, {"CpusetCpus": "0-1"}),
        ({"blkio_weight": 200}, {"BlkioWeight": 200}),
        (
            {"blkio_weight_device": ["/dev/sda:100"]},
            {"BlkioWeightDevice": [{"Path": "/dev/sda", "Weight": 100}]},
        ),
        (
            {"device_read_bps": ["/dev/sda:1048576"]},
            {"BlkioDeviceReadBps": [{"Path": "/dev/sda", "Rate": 1048576}]},
        ),
        ({"pid": "host"}, {"PidMode": "host"}),
        ({"ipc": "private"}, {"IpcMode": "private"}),
        ({"uts": "host"}, {"UTSMode": "host"}),
        ({"userns": "host"}, {"UsernsMode": "host"}),
        ({"cgroupns": "host"}, {"CgroupnsMode": "host"}),
        ({"networks": ["appnet"]}, {"NetworkMode": "appnet"}),
        ({"init": True}, {"Init": True}),
        ({"privileged": True}, {"Privileged": True}),
        ({"read_only": True}, {"ReadonlyRootfs": True}),
        ({"runtime": "runc"}, {"Runtime": "runc"}),
        ({"shm_size": "64m"}, {"ShmSize": 64 * 1024 * 1024}),
        ({"storage_options": ["size=1G"]}, {"StorageOpt": {"size": "1G"}}),
        ({"volume_driver": "local"}, {"VolumeDriver": "local"}),
        ({"volumes_from": ["other"]}, {"VolumesFrom": ["other"]}),
        ({"isolation": "default"}, {"Isolation": "default"}),
        ({"oom_kill": False}, {"OomKillDisable": True}),
        ({"oom_score_adj": 100}, {"OomScoreAdj": 100}),
        ({"pids_limit": 64}, {"PidsLimit": 64}),
        ({"groups_add": ["audio"]}, {"GroupAdd": ["audio"]}),
        ({"device_cgroup_rules": ["c 1:3 r"]}, {"DeviceCgroupRules": ["c 1:3 r"]}),
        ({"dns": ["1.1.1.1"]}, {"Dns": ["1.1.1.1"]}),
        ({"dns_search": ["example"]}, {"DnsSearch": ["example"]}),
        ({"cgroup_parent": "/app"}, {"CgroupParent": "/app"}),
    ],
)
def test_create_payload_host_config_fields(kwargs: dict, expected: dict) -> None:
    payload, _ = build_create_request(_body(**kwargs))
    host = _host(payload)
    for key, value in expected.items():
        assert host[key] == value


def test_create_payload_primary_network_endpoint() -> None:
    payload, name = build_create_request(
        _body(
            name="web",
            networks=["appnet"],
            network_aliases=["web"],
            ip="172.20.0.8",
            ip6="fd00::8",
            mac_address="02:42:ac:14:00:08",
            gateway_priority=5,
            link=["db"],
            driver_opts={"com.docker.network.endpoint.ifname": "eth0"},
            link_local_ip=["169.254.1.1"],
        ),
        api_version="1.48",
    )

    assert name == "web"
    endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["appnet"]
    assert endpoint["Aliases"] == ["web"]
    assert endpoint["IPAMConfig"] == {
        "IPv4Address": "172.20.0.8",
        "IPv6Address": "fd00::8",
        "LinkLocalIPs": ["169.254.1.1"],
    }
    assert endpoint["MacAddress"] == "02:42:ac:14:00:08"
    assert endpoint["GwPriority"] == 5
    assert endpoint["Links"] == ["db"]
    assert endpoint["DriverOpts"] == {"com.docker.network.endpoint.ifname": "eth0"}
    assert endpoint["IPAMConfig"]["LinkLocalIPs"] == ["169.254.1.1"]


def test_create_payload_docker_1_43_puts_mac_on_config() -> None:
    payload, _ = build_create_request(
        _body(
            networks=["appnet"],
            ip="172.20.0.8",
            mac_address="02:42:ac:14:00:08",
            network_aliases=["web"],
        ),
        api_version="1.43",
    )

    assert payload["MacAddress"] == "02:42:ac:14:00:08"
    endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["appnet"]
    assert "MacAddress" not in endpoint
    assert endpoint["IPAMConfig"]["IPv4Address"] == "172.20.0.8"
    assert endpoint["Aliases"] == ["web"]


def test_create_payload_docker_1_44_keeps_mac_on_endpoint() -> None:
    payload, _ = build_create_request(
        _body(networks=["appnet"], mac_address="02:42:ac:14:00:08"),
        api_version="1.44",
    )

    assert "MacAddress" not in payload
    endpoint = payload["NetworkingConfig"]["EndpointsConfig"]["appnet"]
    assert endpoint["MacAddress"] == "02:42:ac:14:00:08"


@pytest.mark.parametrize("swappiness", [0, -1, 10])
def test_podman_5_omits_memory_swappiness(swappiness: int) -> None:
    payload, _ = build_create_request(
        _body(memory_swappiness=swappiness),
        capabilities=RuntimeCapabilities(
            runtime_type="podman",
            api_version="1.41",
            engine_version="5.7.0",
        ),
    )
    assert "MemorySwappiness" not in payload.get("HostConfig", {})


@pytest.mark.parametrize("swappiness", [0, 10])
def test_podman_4_keeps_memory_swappiness(swappiness: int) -> None:
    payload, _ = build_create_request(
        _body(memory_swappiness=swappiness),
        capabilities=RuntimeCapabilities(
            runtime_type="podman",
            api_version="1.40",
            engine_version="4.9.3",
        ),
    )
    assert _host(payload)["MemorySwappiness"] == swappiness


def test_podman_without_engine_version_keeps_memory_swappiness() -> None:
    payload, _ = build_create_request(
        _body(memory_swappiness=10),
        capabilities=RuntimeCapabilities(runtime_type="podman", api_version="1.41"),
    )
    assert _host(payload)["MemorySwappiness"] == 10


def test_docker_keeps_memory_swappiness() -> None:
    payload, _ = build_create_request(_body(memory_swappiness=10))
    assert _host(payload)["MemorySwappiness"] == 10


def test_podman_keeps_nano_cpus_without_the_derived_quota() -> None:
    body = _body(cpus=0.5, cpu_period=100_000, cpu_quota=50_000)
    payload, _ = build_create_request(
        body,
        capabilities=RuntimeCapabilities(
            runtime_type="podman",
            api_version="1.41",
            engine_version="4.9.3",
        ),
    )
    host = _host(payload)
    assert host["NanoCpus"] == 500_000_000
    assert "CpuPeriod" not in host
    assert "CpuQuota" not in host


def test_docker_keeps_nano_cpus_with_period_and_quota() -> None:
    payload, _ = build_create_request(
        _body(cpus=0.5, cpu_period=100_000, cpu_quota=50_000),
        capabilities=RuntimeCapabilities.docker("1.48"),
    )
    host = _host(payload)
    assert host["NanoCpus"] == 500_000_000
    assert host["CpuPeriod"] == 100_000
    assert host["CpuQuota"] == 50_000


def test_create_payload_docker_1_43_defers_extra_networks() -> None:
    body = _body(
        networks=["main", "extra", "main"],
        ip="172.20.0.8",
        network_aliases=["web"],
    )
    caps = RuntimeCapabilities.docker("1.43")
    payload, _ = build_create_request(body, capabilities=caps)

    assert payload["HostConfig"]["NetworkMode"] == "main"
    endpoints = payload["NetworkingConfig"]["EndpointsConfig"]
    assert list(endpoints) == ["main"]
    assert endpoints["main"]["Aliases"] == ["web"]
    assert networks_connected_after_create(body, caps) == ["extra"]


def test_create_payload_rejects_start_interval_before_1_44() -> None:
    body = _body(
        health_test=["CMD", "true"],
        health_start_interval=250_000_000,
    )
    with pytest.raises(RuntimePreflightError, match="Healthcheck.StartInterval"):
        build_create_request(body, api_version="1.43")
    with pytest.raises(RuntimePreflightError, match="Healthcheck.StartInterval"):
        build_create_request(body)

    payload, _ = build_create_request(body, api_version="1.44")
    assert payload["Healthcheck"]["StartInterval"] == 250_000_000


def test_create_payload_single_network_has_no_empty_endpoint() -> None:
    payload, _ = build_create_request(_body(networks=["appnet"]))

    assert payload["HostConfig"]["NetworkMode"] == "appnet"
    assert "NetworkingConfig" not in payload


def test_create_payload_attaches_every_network() -> None:
    payload, _ = build_create_request(
        _body(
            networks=["main", "extra", "main"],
            ip="172.20.0.8",
            network_aliases=["web"],
        )
    )

    assert payload["HostConfig"]["NetworkMode"] == "main"
    endpoints = payload["NetworkingConfig"]["EndpointsConfig"]
    assert list(endpoints) == ["main", "extra"]
    assert endpoints["main"]["IPAMConfig"]["IPv4Address"] == "172.20.0.8"
    assert endpoints["main"]["Aliases"] == ["web"]
    assert endpoints["extra"] == {}


def test_create_payload_quoted_gpu_request() -> None:
    payload, _ = build_create_request(
        _body(gpus='"device=gpu0,capabilities=gpu,compute"')
    )

    request = _host(payload)["DeviceRequests"][0]
    assert request["DeviceIDs"] == ["gpu0"]
    assert request["Capabilities"] == [["gpu", "compute"]]


def test_device_requests_override_gpus() -> None:
    payload, _ = build_create_request(
        _body(
            gpus="all",
            device_requests=[
                {
                    "driver": "cdi",
                    "count": 0,
                    "device_ids": ["nvidia.com/gpu=all"],
                    "capabilities": [["gpu"]],
                }
            ],
        )
    )

    assert _host(payload)["DeviceRequests"] == [
        {
            "Driver": "cdi",
            "Count": 0,
            "DeviceIDs": ["nvidia.com/gpu=all"],
            "Capabilities": [["gpu"]],
        }
    ]


@pytest.mark.parametrize(
    "field",
    [
        "cidfile",
        "env_files",
        "label_files",
        "env_host",
        "pod",
        "pull",
        "systemd",
        "tz",
    ],
)
def test_create_payload_rejects_unsupported_fields(field: str) -> None:
    values: dict[str, object] = {
        "env_host": True,
        "label_files": ["labels.txt"],
        "env_files": ["env.txt"],
        "systemd": "always",
    }
    with pytest.raises(RuntimePreflightError, match=field):
        build_create_request(_body(**{field: values.get(field, "value")}))


def test_create_payload_rejects_health_cmd() -> None:
    with pytest.raises(RuntimePreflightError, match="health_cmd"):
        build_create_request(_body(health_cmd="true"))


def test_create_payload_rejects_negative_health_duration() -> None:
    with pytest.raises(RuntimePreflightError, match="health_interval"):
        build_create_request(_body(health_interval=-1))


def _mount(**kwargs: object) -> dict[str, object]:
    return {"type": "bind", "target": "/dst", "source": "/src", **kwargs}


@pytest.mark.parametrize(
    ("mount", "api_version", "match"),
    [
        (
            _mount(bind_options={"ReadOnlyNonRecursive": True}),
            "1.43",
            "BindOptions.ReadOnlyNonRecursive",
        ),
        (
            _mount(bind_options={"ReadOnlyForceRecursive": True}),
            None,
            "BindOptions.ReadOnlyForceRecursive",
        ),
        (
            {
                "type": "volume",
                "target": "/data",
                "source": "data",
                "volume_options": {"Subpath": "pg"},
            },
            "1.44",
            "VolumeOptions.Subpath",
        ),
        (
            {
                "type": "tmpfs",
                "target": "/run",
                "tmpfs_options": {"Options": ["noexec"]},
            },
            "1.45",
            "TmpfsOptions.Options",
        ),
        (
            {"type": "image", "target": "/opt", "source": "app:1"},
            "1.47",
            "Image mounts",
        ),
        (
            {
                "type": "image",
                "target": "/opt",
                "source": "app:1",
                "image_options": {"Subpath": "bin"},
            },
            None,
            "Image mounts",
        ),
    ],
)
def test_create_payload_rejects_mounts_below_their_api_gate(
    mount: dict, api_version: str | None, match: str
) -> None:
    with pytest.raises(RuntimePreflightError, match=match):
        build_create_request(_body(mounts=[mount]), api_version=api_version)


def test_create_payload_preserves_mount_options_at_their_api_gate() -> None:
    payload, _ = build_create_request(
        _body(
            binds=["/srv:/config:ro,z"],
            mounts=[
                {
                    "type": "bind",
                    "target": "/dst",
                    "source": "/src",
                    "consistency": "cached",
                    "read_only": True,
                    "bind_options": {
                        "Propagation": "rshared",
                        "NonRecursive": True,
                        "CreateMountpoint": True,
                        "ReadOnlyNonRecursive": True,
                        "ReadOnlyForceRecursive": False,
                    },
                },
                {
                    "type": "volume",
                    "target": "/data",
                    "source": "data",
                    "volume_options": {
                        "NoCopy": True,
                        "Labels": {"backup": "daily"},
                        "DriverConfig": {"Name": "rexray", "Options": {"size": "10"}},
                        "Subpath": "pg",
                    },
                },
                {
                    "type": "tmpfs",
                    "target": "/run",
                    "tmpfs_options": {
                        "SizeBytes": 4096,
                        "Mode": 493,
                        "Options": ["noexec"],
                    },
                },
                {
                    "type": "image",
                    "target": "/opt",
                    "source": "app:1",
                    "image_options": {"Subpath": "bin"},
                },
            ],
        ),
        api_version="1.48",
    )
    host = _host(payload)
    assert host["Binds"] == ["/srv:/config:ro,z"]
    assert host["Mounts"] == [
        {
            "Type": "bind",
            "Target": "/dst",
            "Source": "/src",
            "ReadOnly": True,
            "Consistency": "cached",
            "BindOptions": {
                "Propagation": "rshared",
                "NonRecursive": True,
                "CreateMountpoint": True,
                "ReadOnlyNonRecursive": True,
                "ReadOnlyForceRecursive": False,
            },
        },
        {
            "Type": "volume",
            "Target": "/data",
            "Source": "data",
            "VolumeOptions": {
                "NoCopy": True,
                "Labels": {"backup": "daily"},
                "DriverConfig": {"Name": "rexray", "Options": {"size": "10"}},
                "Subpath": "pg",
            },
        },
        {
            "Type": "tmpfs",
            "Target": "/run",
            "TmpfsOptions": {"SizeBytes": 4096, "Mode": 493, "Options": ["noexec"]},
        },
        {
            "Type": "image",
            "Target": "/opt",
            "Source": "app:1",
            "ImageOptions": {"Subpath": "bin"},
        },
    ]


def test_create_payload_rejects_unknown_mount_option() -> None:
    with pytest.raises(RuntimePreflightError, match="BindOptions.Foo"):
        build_create_request(
            _body(mounts=[_mount(bind_options={"Foo": True})]),
            api_version="1.48",
        )


def test_create_payload_rejects_non_string_health_test() -> None:
    body = CreateContainerRequestBodySchema.model_construct(
        image="nginx",
        health_test=["CMD", 1],
    )
    with pytest.raises(RuntimePreflightError, match="Healthcheck.Test"):
        build_create_request(body)
