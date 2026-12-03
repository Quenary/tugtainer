import re
from typing import Any

from shared.runtime.capabilities import RuntimeCapabilities
from shared.runtime.endpoint_settings import build_endpoint_settings
from shared.runtime.runtime_errors import RuntimePreflightError
from shared.runtime.runtime_models import ContainerDeviceRequest
from shared.schemas.container_schemas import (
    CreateContainerRequestBodySchema,
    CreateMount,
    PortMapping,
)

_BYTE_UNITS: dict[str, int] = {
    "b": 1,
    "k": 1024,
    "m": 1024**2,
    "g": 1024**3,
    "t": 1024**4,
}
_SIZE_RE = re.compile(r"^(-?\d+)\s*([kmgt])i?b?$", re.IGNORECASE)
_GPU_PART_RE = re.compile(
    r"(device|count|capabilities|options)=(.*?)(?=,(?:device|count|capabilities|options)=|$)"
)

# CLI-only fields. They never appear in an engine create body.
_UNSUPPORTED_FIELDS: tuple[str, ...] = (
    "cidfile",
    "env_files",
    "label_files",
    "env_host",
    "pod",
    "pull",
    "content_trust",
    "detach",
    "sig_proxy",
    "systemd",
    "tz",
)


def build_create_request(
    body: CreateContainerRequestBodySchema,
    *,
    api_version: str | None = None,
    capabilities: RuntimeCapabilities | None = None,
) -> tuple[dict[str, Any], str | None]:
    """Map a CLI-shaped create schema to an engine API create body and name."""
    caps = capabilities or RuntimeCapabilities.docker(api_version)
    _reject_unsupported(body)
    payload: dict[str, Any] = {"Image": body.image}
    _set(payload, "Cmd", body.command)
    if body.entrypoint:
        payload["Entrypoint"] = [body.entrypoint]
    env = _env(body.envs)
    if env:
        payload["Env"] = env
    _set(payload, "Labels", body.labels)
    exposed = _exposed_ports(body)
    if exposed:
        payload["ExposedPorts"] = exposed
    health = _healthcheck(body, caps)
    if health:
        payload["Healthcheck"] = health
    if body.stop_signal is not None:
        payload["StopSignal"] = str(body.stop_signal)
    _set(payload, "StopTimeout", body.stop_timeout)
    _set(payload, "User", body.user)
    if body.workdir is not None:
        payload["WorkingDir"] = str(body.workdir)
    _set(payload, "Hostname", body.hostname)
    _set(payload, "Domainname", body.domainname)
    _set(payload, "Tty", body.tty)
    if body.interactive:
        payload["OpenStdin"] = True
        payload["AttachStdin"] = True

    if body.mac_address and caps.docker_api_before("1.44"):
        payload["MacAddress"] = body.mac_address
    host = _host_config(body, capabilities=caps)
    if host:
        payload["HostConfig"] = host
    networking = _networking_config(body, capabilities=caps)
    if networking:
        payload["NetworkingConfig"] = networking
    return payload, body.name


def _reject_unsupported(body: CreateContainerRequestBodySchema) -> None:
    present = [name for name in _UNSUPPORTED_FIELDS if _is_set(getattr(body, name))]
    if not present:
        return
    joined = ", ".join(present)
    raise RuntimePreflightError(
        f"Cannot create container; unsupported fields: {joined}"
    )


def _is_set(value: object) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, (list, dict, tuple, set)) and len(value) == 0:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _set(target: dict[str, Any], key: str, value: Any) -> None:
    if value is None:
        return
    if isinstance(value, (list, dict, tuple)) and len(value) == 0:
        return
    target[key] = value


def _env(envs: dict[str, str] | None) -> list[str] | None:
    if not envs:
        return None
    return [f"{key}={value}" for key, value in envs.items()]


def _exposed_ports(body: CreateContainerRequestBodySchema) -> dict[str, dict]:
    ports: dict[str, dict] = {}
    for item in _expose_items(body.expose):
        ports[_expose_key(item)] = {}
    for mapping in body.publish or []:
        _, _, container_port, proto = _parse_port(mapping)
        ports[f"{container_port}/{proto}"] = {}
    return ports


def _expose_items(expose: int | str | list[int | str] | None) -> list[int | str]:
    if expose is None:
        return []
    if isinstance(expose, (int, str)):
        return [expose]
    return list(expose)


def _expose_key(item: int | str) -> str:
    """Map one expose entry to an Engine API port key. An int is TCP."""
    if isinstance(item, int):
        return f"{item}/tcp"
    text = item.strip()
    if "/" not in text:
        return f"{text}/tcp"
    return text


_HEALTH_INT_FIELDS: tuple[tuple[str, str], ...] = (
    ("health_interval", "Interval"),
    ("health_timeout", "Timeout"),
    ("health_retries", "Retries"),
    ("health_start_period", "StartPeriod"),
    ("health_start_interval", "StartInterval"),
)


def _validate_healthcheck(body: CreateContainerRequestBodySchema) -> None:
    if body.health_cmd:
        raise RuntimePreflightError(
            "Cannot represent health_cmd without changing CMD to CMD-SHELL; "
            "pass Healthcheck.Test as health_test"
        )
    if body.health_test is not None:
        if not body.health_test or any(
            not isinstance(part, str) for part in body.health_test
        ):
            raise RuntimePreflightError(
                "Healthcheck.Test must be a non-empty list of strings"
            )
    for attr, _engine in _HEALTH_INT_FIELDS:
        value = getattr(body, attr)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise RuntimePreflightError(
                f"Cannot represent {attr}; expected a non-negative integer"
            )


def _healthcheck(
    body: CreateContainerRequestBodySchema,
    capabilities: RuntimeCapabilities,
) -> dict[str, Any] | None:
    _validate_healthcheck(body)
    if body.health_test is not None:
        result: dict[str, Any] = {"Test": list(body.health_test)}
    elif body.healthcheck is False:
        return {"Test": ["NONE"]}
    else:
        result = {}
    # Zero is Docker's unset value. Podman accepts StartInterval on its own.
    if body.health_start_interval and capabilities.runtime_type != "podman":
        capabilities.require("Healthcheck.StartInterval")
    for attr, engine_key in _HEALTH_INT_FIELDS:
        _set(result, engine_key, getattr(body, attr))
    if body.healthcheck and "Test" not in result:
        return None
    return result or None


def _host_config(
    body: CreateContainerRequestBodySchema,
    *,
    capabilities: RuntimeCapabilities,
) -> dict[str, Any]:
    host: dict[str, Any] = {}
    binds = _all_binds(body)
    _set(host, "Binds", binds)
    mounts = _mounts(body.mounts, capabilities)
    _set(host, "Mounts", mounts)
    bindings = _port_bindings(body.publish)
    if bindings:
        host["PortBindings"] = bindings
    _set(host, "PublishAllPorts", body.publish_all)
    if body.restart:
        host["RestartPolicy"] = _restart(body.restart)
    if body.log_driver or body.log_options:
        host["LogConfig"] = {
            "Type": body.log_driver or "json-file",
            "Config": _pairs(body.log_options),
        }
    devices = _devices(body.devices)
    _set(host, "Devices", devices)
    requests = (
        _passthrough_device_requests(body.device_requests)
        if body.device_requests
        else _device_requests(body.gpus)
    )
    _set(host, "DeviceRequests", requests)
    ulimits = _ulimits(body.ulimit)
    _set(host, "Ulimits", ulimits)
    tmpfs = _tmpfs(body.tmpfs)
    if tmpfs:
        host["Tmpfs"] = tmpfs
    _set(host, "CapAdd", body.cap_add)
    _set(host, "CapDrop", body.cap_drop)
    _set(host, "SecurityOpt", body.security_options)
    _set(host, "Sysctls", body.sysctl)
    extra_hosts = _extra_hosts(body.add_hosts)
    _set(host, "ExtraHosts", extra_hosts)
    _set(host, "Memory", _bytes(body.memory))
    _set(host, "MemoryReservation", _bytes(body.memory_reservation))
    _set(host, "MemorySwap", _bytes(body.memory_swap))
    # Inspect reports a swappiness value even when the container never set
    # one. Podman 5 and newer pass that value to crun, which rejects it on
    # cgroup v2. Older Podman and Docker still receive the value from inspect.
    swappiness = body.memory_swappiness
    if capabilities.podman_engine_at_least("5"):
        swappiness = None
    _set(host, "MemorySwappiness", swappiness)
    _set(host, "KernelMemory", _bytes(body.kernel_memory))
    if body.cpus is not None:
        host["NanoCpus"] = round(body.cpus * 1_000_000_000)
    # Inspect echoes CpuPeriod and CpuQuota for a NanoCpus limit. Podman
    # rejects that pair on create. NanoCpus is the limit; Docker still gets both.
    period = body.cpu_period
    quota = body.cpu_quota
    if capabilities.runtime_type == "podman" and body.cpus is not None:
        period = None
        quota = None
    _set(host, "CpuPeriod", period)
    _set(host, "CpuQuota", quota)
    _set(host, "CpuRealtimePeriod", body.cpu_rt_period)
    _set(host, "CpuRealtimeRuntime", body.cpu_rt_runtime)
    _set(host, "CpuShares", body.cpu_shares)
    _set(host, "CpusetCpus", _cpu_set(body.cpuset_cpus))
    _set(host, "CpusetMems", _cpu_set(body.cpuset_mems))
    _set(host, "BlkioWeight", body.blkio_weight)
    _set(host, "BlkioWeightDevice", _blkio_devices(body.blkio_weight_device, "Weight"))
    _set(host, "BlkioDeviceReadBps", _blkio_devices(body.device_read_bps, "Rate"))
    _set(host, "BlkioDeviceReadIOps", _blkio_devices(body.device_read_iops, "Rate"))
    _set(host, "BlkioDeviceWriteBps", _blkio_devices(body.device_write_bps, "Rate"))
    _set(host, "BlkioDeviceWriteIOps", _blkio_devices(body.device_write_iops, "Rate"))
    _set(host, "PidMode", body.pid)
    _set(host, "IpcMode", body.ipc)
    _set(host, "UTSMode", body.uts)
    _set(host, "UsernsMode", body.userns)
    _set(host, "CgroupnsMode", body.cgroupns)
    if body.networks:
        host["NetworkMode"] = body.networks[0]
    _set(host, "Init", body.init)
    _set(host, "Privileged", body.privileged)
    _set(host, "ReadonlyRootfs", body.read_only)
    _set(host, "Runtime", body.runtime)
    _set(host, "ShmSize", _bytes(body.shm_size))
    storage = _storage(body.storage_options)
    if storage:
        host["StorageOpt"] = storage
    _set(host, "VolumeDriver", body.volume_driver)
    _set(host, "VolumesFrom", body.volumes_from)
    _set(host, "Isolation", body.isolation)
    if body.oom_kill is False:
        host["OomKillDisable"] = True
    elif body.oom_kill is True:
        host["OomKillDisable"] = False
    _set(host, "OomScoreAdj", body.oom_score_adj)
    _set(host, "PidsLimit", body.pids_limit)
    _set(host, "GroupAdd", body.groups_add)
    _set(host, "DeviceCgroupRules", body.device_cgroup_rules)
    _set(host, "Dns", body.dns)
    _set(host, "DnsOptions", body.dns_options)
    _set(host, "DnsSearch", body.dns_search)
    _set(host, "CgroupParent", body.cgroup_parent)
    if body.link and (not body.networks or body.networks[0] in {"bridge", "default"}):
        host["Links"] = body.link
    if body.remove:
        host["AutoRemove"] = True
    return host


def _unique_networks(body: CreateContainerRequestBodySchema) -> list[str]:
    networks: list[str] = []
    seen: set[str] = set()
    for network in body.networks or []:
        if network and network not in seen:
            seen.add(network)
            networks.append(network)
    return networks


def networks_connected_after_create(
    body: CreateContainerRequestBodySchema,
    capabilities: RuntimeCapabilities,
) -> list[str]:
    """Networks left out of the create body on Docker API < 1.44.

    That API rejects more than one EndpointsConfig entry. ``container_create``
    connects these afterwards with an empty endpoint, matching the 1.44 payload.
    """
    networks = _unique_networks(body)
    if len(networks) <= 1 or not capabilities.docker_api_before("1.44"):
        return []
    return networks[1:]


def _networking_config(
    body: CreateContainerRequestBodySchema,
    *,
    capabilities: RuntimeCapabilities,
) -> dict[str, Any] | None:
    """Attach every network. Endpoint settings stay on the first one.

    A single network with no extra settings is expressed only as NetworkMode.
    Further networks need an EndpointsConfig entry or the daemon never connects them.
    Docker API < 1.44 accepts only the first entry; the rest are connected later.
    """
    networks = _unique_networks(body)
    if capabilities.docker_api_before("1.44"):
        networks = networks[:1]
    if not networks:
        return None
    endpoint = _endpoint(body, capabilities)
    if len(networks) == 1:
        if not endpoint:
            return None
        return {"EndpointsConfig": {networks[0]: endpoint}}
    endpoints: dict[str, Any] = {}
    for index, network in enumerate(networks):
        if index == 0:
            endpoints[network] = endpoint or {}
        else:
            endpoints.setdefault(network, {})
    return {"EndpointsConfig": endpoints}


def _endpoint(
    body: CreateContainerRequestBodySchema,
    capabilities: RuntimeCapabilities,
) -> dict[str, Any]:
    links = None
    if body.link and body.networks and body.networks[0] not in {"bridge", "default"}:
        links = body.link
    return build_endpoint_settings(
        ipv4_address=body.ip,
        ipv6_address=body.ip6,
        link_local_ips=body.link_local_ip,
        aliases=body.network_aliases,
        links=links,
        mac_address=(
            None if capabilities.docker_api_before("1.44") else body.mac_address
        ),
        driver_opts=body.driver_opts,
        gateway_priority=body.gateway_priority,
        capabilities=capabilities,
    )


def _all_binds(body: CreateContainerRequestBodySchema) -> list[str] | None:
    binds = list(body.binds or [])
    for item in _binds(body.volumes) or []:
        if item not in binds:
            binds.append(item)
    return binds or None


def _binds(
    volumes: list[tuple[str | Any, str | Any] | tuple[str | Any, str | Any, str]]
    | None,
) -> list[str] | None:
    if not volumes:
        return None
    binds: list[str] = []
    for volume in volumes:
        source, target = str(volume[0]), str(volume[1])
        if len(volume) == 3:
            binds.append(f"{source}:{target}:{volume[2]}")
        else:
            binds.append(f"{source}:{target}")
    return binds


_BIND_OPTION_KEYS: dict[str, str] = {
    "propagation": "Propagation",
    "nonrecursive": "NonRecursive",
    "createmountpoint": "CreateMountpoint",
    "readonlynonrecursive": "ReadOnlyNonRecursive",
    "readonlyforcerecursive": "ReadOnlyForceRecursive",
}
_VOLUME_OPTION_KEYS: dict[str, str] = {
    "nocopy": "NoCopy",
    "labels": "Labels",
    "driverconfig": "DriverConfig",
    "subpath": "Subpath",
}
_DRIVER_CONFIG_KEYS: dict[str, str] = {"name": "Name", "options": "Options"}
_TMPFS_OPTION_KEYS: dict[str, str] = {
    "sizebytes": "SizeBytes",
    "mode": "Mode",
    "options": "Options",
}
_IMAGE_OPTION_KEYS: dict[str, str] = {"subpath": "Subpath"}


def _canonical_key(key: str, mapping: dict[str, str], label: str) -> str:
    if key in mapping.values():
        return key
    canonical = mapping.get(key.lower())
    if canonical is None:
        raise RuntimePreflightError(f"Cannot represent {label}.{key}")
    return canonical


def _normalize_options(
    options: dict[str, Any] | None,
    mapping: dict[str, str],
    label: str,
) -> dict[str, Any] | None:
    if not options:
        return None
    result: dict[str, Any] = {}
    for key, value in options.items():
        result[_canonical_key(str(key), mapping, label)] = value
    return result


def _mounts(
    mounts: list[CreateMount] | None,
    capabilities: RuntimeCapabilities,
) -> list[dict[str, Any]] | None:
    if not mounts:
        return None
    return [_engine_mount(mount, capabilities) for mount in mounts]


def _engine_mount(
    mount: CreateMount, capabilities: RuntimeCapabilities
) -> dict[str, Any]:
    if mount.type == "image" or mount.image_options:
        capabilities.require("Image mounts")
    engine: dict[str, Any] = {"Type": mount.type, "Target": mount.target}
    _set(engine, "Source", mount.source)
    if mount.read_only:
        engine["ReadOnly"] = True
    _set(engine, "Consistency", mount.consistency)
    bind = _normalize_options(mount.bind_options, _BIND_OPTION_KEYS, "BindOptions")
    if bind:
        for key in (
            "NonRecursive",
            "CreateMountpoint",
            "ReadOnlyNonRecursive",
            "ReadOnlyForceRecursive",
        ):
            if key in bind:
                capabilities.require(f"BindOptions.{key}")
        engine["BindOptions"] = bind
    volume = _normalize_options(
        mount.volume_options, _VOLUME_OPTION_KEYS, "VolumeOptions"
    )
    if volume:
        if "DriverConfig" in volume:
            if not isinstance(volume["DriverConfig"], dict):
                raise RuntimePreflightError(
                    "Cannot represent VolumeOptions.DriverConfig"
                )
            volume["DriverConfig"] = _normalize_options(
                volume["DriverConfig"],
                _DRIVER_CONFIG_KEYS,
                "VolumeOptions.DriverConfig",
            )
        if "Subpath" in volume:
            capabilities.require("VolumeOptions.Subpath")
        engine["VolumeOptions"] = volume
    tmpfs = _normalize_options(mount.tmpfs_options, _TMPFS_OPTION_KEYS, "TmpfsOptions")
    if tmpfs:
        if "Options" in tmpfs:
            if not isinstance(tmpfs["Options"], list):
                raise RuntimePreflightError("Cannot represent TmpfsOptions.Options")
            capabilities.require("TmpfsOptions.Options")
        engine["TmpfsOptions"] = tmpfs
    image = _normalize_options(mount.image_options, _IMAGE_OPTION_KEYS, "ImageOptions")
    if image:
        engine["ImageOptions"] = image
    return engine


def _port_bindings(
    publish: list[PortMapping] | None,
) -> dict[str, list[dict[str, str]]]:
    bindings: dict[str, list[dict[str, str]]] = {}
    for mapping in publish or []:
        host_ip, host_port, container_port, proto = _parse_port(mapping)
        key = f"{container_port}/{proto}"
        bindings.setdefault(key, []).append({"HostIp": host_ip, "HostPort": host_port})
    return bindings


def _parse_port(mapping: PortMapping) -> tuple[str, str, str, str]:
    if isinstance(mapping, int):
        return "", str(mapping), str(mapping), "tcp"
    if isinstance(mapping, str):
        return _parse_port_string(mapping)
    if len(mapping) == 2:
        host_ip, host_port = _split_host(str(mapping[0]))
        return host_ip, host_port, str(mapping[1]), "tcp"
    host_ip, host_port = _split_host(str(mapping[0]))
    return host_ip, host_port, str(mapping[1]), str(mapping[2] or "tcp")


def _parse_port_string(value: str) -> tuple[str, str, str, str]:
    proto = "tcp"
    text = value
    if "/" in text:
        text, proto = text.split("/", 1)
    parts = text.split(":")
    if len(parts) == 1:
        return "", parts[0], parts[0], proto
    if len(parts) == 2:
        return "", parts[0], parts[1], proto
    return parts[0], parts[1], parts[2], proto


def _split_host(host: str) -> tuple[str, str]:
    if host.startswith("["):
        end = host.find("]")
        ip = host[1:end]
        port = host[end + 2 :] if end >= 0 and host[end + 1 : end + 2] == ":" else ""
        return ip, port
    if host.count(":") == 1 and not host.split(":", 1)[0].isdigit():
        ip, port = host.split(":", 1)
        return ip, port
    return "", host


def _restart(value: str) -> dict[str, Any]:
    name, sep, count = value.partition(":")
    policy: dict[str, Any] = {"Name": name}
    if sep and count:
        policy["MaximumRetryCount"] = int(count)
    return policy


def _pairs(options: list[str] | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for option in options or []:
        key, sep, value = option.partition("=")
        if sep:
            result[key] = value
    return result


def _devices(devices: list[str] | None) -> list[dict[str, str]] | None:
    if not devices:
        return None
    result: list[dict[str, str]] = []
    for device in devices:
        parts = device.split(":")
        if len(parts) < 2:
            raise RuntimePreflightError(f"Cannot parse device: {device}")
        result.append(
            {
                "PathOnHost": parts[0],
                "PathInContainer": parts[1],
                "CgroupPermissions": parts[2] if len(parts) > 2 else "rwm",
            }
        )
    return result


def _passthrough_device_requests(
    requests: list[ContainerDeviceRequest],
) -> list[dict[str, Any]]:
    """Copy DeviceRequests into the engine create body without reinterpretation."""
    result: list[dict[str, Any]] = []
    for item in requests:
        entry: dict[str, Any] = {}
        # "" is what `docker run --gpus` stores, and 0/-1 are real counts.
        if item.driver is not None:
            entry["Driver"] = item.driver
        if item.count is not None:
            entry["Count"] = item.count
        if item.device_ids:
            entry["DeviceIDs"] = list(item.device_ids)
        if item.capabilities:
            entry["Capabilities"] = item.capabilities
        if item.options:
            entry["Options"] = dict(item.options)
        result.append(entry)
    return result


def _device_requests(gpus: int | str | None) -> list[dict[str, Any]] | None:
    if gpus is None:
        return None
    if isinstance(gpus, int):
        return [
            {
                "Driver": "nvidia",
                "Count": gpus,
                "Capabilities": [["gpu"]],
            }
        ]
    text = gpus.strip()
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    if text == "all":
        return [{"Driver": "nvidia", "Count": -1, "Capabilities": [["gpu"]]}]
    request: dict[str, Any] = {"Driver": "nvidia"}
    for key, value in _GPU_PART_RE.findall(text):
        if key == "device":
            if value == "all":
                request["Count"] = -1
            else:
                request["DeviceIDs"] = [item for item in value.split(",") if item]
        elif key == "count":
            request["Count"] = int(value)
        elif key == "capabilities":
            request["Capabilities"] = [[item for item in value.split(",") if item]]
        elif key == "options":
            request["Options"] = _pairs(value.split(","))
    request.setdefault("Capabilities", [["gpu"]])
    return [request]


def _ulimits(ulimits: list[str] | None) -> list[dict[str, Any]] | None:
    if not ulimits:
        return None
    result: list[dict[str, Any]] = []
    for item in ulimits:
        name, sep, limits = item.partition("=")
        if not sep:
            raise RuntimePreflightError(f"Cannot parse ulimit: {item}")
        soft_text, sep, hard_text = limits.partition(":")
        soft = int(soft_text)
        hard = int(hard_text) if sep else soft
        result.append({"Name": name, "Soft": soft, "Hard": hard})
    return result


def _tmpfs(entries: list[str | Any] | None) -> dict[str, str] | None:
    if not entries:
        return None
    result: dict[str, str] = {}
    for entry in entries:
        text = str(entry)
        path, sep, options = text.partition(":")
        result[path] = options if sep else ""
    return result


def _extra_hosts(hosts: list[tuple[str, str]] | None) -> list[str] | None:
    if not hosts:
        return None
    return [f"{host}:{address}" for host, address in hosts]


def _bytes(value: int | str | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    text = value.strip()
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    match = _SIZE_RE.fullmatch(text)
    if not match:
        raise RuntimePreflightError(f"Cannot parse size: {value}")
    return int(match.group(1)) * _BYTE_UNITS[match.group(2).lower()]


def _cpu_set(value: list[int] | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return ",".join(str(item) for item in value)


def _blkio_devices(
    items: list[str] | None,
    value_key: str,
) -> list[dict[str, Any]] | None:
    if not items:
        return None
    result: list[dict[str, Any]] = []
    for item in items:
        path, sep, raw = item.rpartition(":")
        if not sep:
            raise RuntimePreflightError(f"Cannot parse block device limit: {item}")
        result.append({"Path": path, value_key: int(raw)})
    return result


def _storage(options: list[str] | None) -> dict[str, str] | None:
    if not options:
        return None
    return _pairs(options)
