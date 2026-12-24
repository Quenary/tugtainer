import pytest

from backend.core.container_util.get_container_net_kwargs import (
    get_container_net_kwargs,
)
from shared.runtime.runtime_models import (
    ContainerConfig,
    ContainerEndpointIPAMConfig,
    ContainerHostConfig,
    ContainerInspectResult,
    NetworkInspectResult,
    NetworkSettings,
)
from shared.schemas.network_schemas import NetworkConnectBodySchema


def _container(
    networks: dict[str, NetworkInspectResult],
    network_mode: str | None = None,
    links: list[str] | None = None,
) -> ContainerInspectResult:
    return ContainerInspectResult(
        name="app",
        host_config=ContainerHostConfig(network_mode=network_mode, links=links),
        network_settings=NetworkSettings(networks=networks),
    )


# Docker lists attachments sorted by name, so the alphabetically first one
# is not necessarily the primary network of the container.
def test_container_network_mode_ignores_endpoint_map():
    container = _container(
        networks={"bridge": NetworkInspectResult(aliases=["app"])},
        network_mode="container:959798657c96",
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["networks"] == ["container:959798657c96"]
    assert kwargs["publish"] == []
    assert connects == []


def test_primary_network_taken_from_network_mode():
    container = _container(
        networks={
            "a_secondary": NetworkInspectResult(aliases=["alt"]),
            "z_primary": NetworkInspectResult(aliases=["main"]),
        },
        network_mode="z_primary",
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["networks"] == ["z_primary"]
    assert kwargs["network_aliases"] == ["main"]
    assert connects == [
        NetworkConnectBodySchema(
            network="a_secondary",
            container="app",
            aliases=["alt"],
        )
    ]


def test_primary_network_falls_back_to_first_when_mode_not_attached():
    container = _container(
        networks={
            "bridge": NetworkInspectResult(aliases=["only"]),
        },
        network_mode="default",
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["networks"] == ["bridge"]
    assert connects == []


def test_primary_network_static_ip_follows_network_mode():
    container = _container(
        networks={
            "a_secondary": NetworkInspectResult(
                ipam_config=ContainerEndpointIPAMConfig(ipv4_address="172.31.1.5"),
            ),
            "z_primary": NetworkInspectResult(
                ipam_config=ContainerEndpointIPAMConfig(ipv4_address="172.31.0.5"),
            ),
        },
        network_mode="z_primary",
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["ip"] == "172.31.0.5"
    assert connects == [
        NetworkConnectBodySchema(
            network="a_secondary",
            container="app",
            ipv4_address="172.31.1.5",
        )
    ]


# Links of user-defined networks are stored per endpoint,
# HostConfig.Links stays empty there.
def test_primary_endpoint_links_are_preserved():
    container = _container(
        networks={"mynet": NetworkInspectResult(links=["db:database"])},
        network_mode="mynet",
    )

    kwargs, _ = get_container_net_kwargs(container)

    assert kwargs["link"] == ["db:database"]


def test_secondary_endpoint_links_are_preserved_as_connect_args():
    container = _container(
        networks={
            "primary": NetworkInspectResult(),
            "secondary": NetworkInspectResult(
                aliases=["svc"], links=["db:database", "cache:redis"]
            ),
        },
        network_mode="primary",
    )

    _, connects = get_container_net_kwargs(container)

    assert connects == [
        NetworkConnectBodySchema(
            network="secondary",
            container="app",
            aliases=["svc"],
            links=["db:database", "cache:redis"],
        )
    ]


def test_hostname_alias_is_not_sent_again():
    container = _container(
        networks={
            "primary": NetworkInspectResult(aliases=["web", "app", "app"]),
            "extra": NetworkInspectResult(aliases=["alt", "app"]),
        },
        network_mode="primary",
    )
    container.config = ContainerConfig(hostname="app")

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["network_aliases"] == ["web"]
    assert connects[0].aliases == ["alt"]


def test_container_id_aliases_are_not_recreated():
    full_id = "a" * 64
    short_id = full_id[:12]
    container = ContainerInspectResult(
        id=full_id,
        name="app",
        host_config=ContainerHostConfig(network_mode="primary"),
        network_settings=NetworkSettings(
            networks={
                "primary": NetworkInspectResult(
                    aliases=["web", short_id, full_id, "WEB"],
                ),
                "extra": NetworkInspectResult(aliases=[short_id.upper(), "alt"]),
            }
        ),
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["network_aliases"] == ["web", "WEB"]
    assert connects == [
        NetworkConnectBodySchema(
            network="extra",
            container="app",
            aliases=["alt"],
        )
    ]


def test_static_ip_keeps_mac_on_primary_and_secondary():
    container = _container(
        networks={
            "primary": NetworkInspectResult(
                ipam_config=ContainerEndpointIPAMConfig(ipv4_address="172.31.0.5"),
                mac_address="02:42:ac:14:00:05",
            ),
            "extra": NetworkInspectResult(
                ipam_config=ContainerEndpointIPAMConfig(ipv4_address="172.31.1.5"),
                mac_address="02:42:ac:14:00:06",
            ),
        },
        network_mode="primary",
    )

    kwargs, connects = get_container_net_kwargs(container)

    assert kwargs["mac_address"] == "02:42:ac:14:00:05"
    assert kwargs["networks"] == ["primary"]
    assert connects == [
        NetworkConnectBodySchema(
            network="extra",
            container="app",
            ipv4_address="172.31.1.5",
            mac_address="02:42:ac:14:00:06",
        )
    ]


def test_legacy_host_config_links_still_used_without_endpoint_links():
    container = _container(
        networks={"bridge": NetworkInspectResult()},
        network_mode="bridge",
        links=["/db:/app/database"],
    )

    kwargs, _ = get_container_net_kwargs(container)

    assert kwargs["link"] == ["/db:/app/database"]


@pytest.mark.parametrize(
    ("hostname", "expected"),
    [
        ("0db4cafe1234", None),
        ("0db4cafe1234" + "0" * 52, None),
        ("db", "db"),
        ("cafe", "cafe"),
        ("0db4", "0db4"),
    ],
)
def test_only_the_generated_hostname_is_dropped(hostname: str, expected: str | None):
    container = _container(networks={"app_net": NetworkInspectResult()})
    container.id = "0db4cafe1234" + "0" * 52
    container.config = ContainerConfig(hostname=hostname)

    kwargs, _ = get_container_net_kwargs(container)

    assert kwargs["hostname"] == expected
