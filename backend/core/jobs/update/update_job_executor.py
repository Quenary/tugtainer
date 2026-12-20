import asyncio
import logging
from typing import Final, cast

from backend.config import Config
from backend.core.agent_client import AgentClient
from backend.core.agent_protocol import agent_protocol_error
from backend.core.container_util.container_config import (
    diff_container_config_with_image,
    get_container_config,
)
from backend.core.container_util.get_container_image_spec import (
    get_container_image_spec,
)
from backend.core.container_util.is_running_container import is_running_container
from backend.core.container_util.resolve_container_image_spec import (
    is_image_id,
    resolve_image_spec,
)
from backend.core.container_util.wait_for_container_healthy import (
    wait_for_container_healthy,
)
from backend.core.jobs.jobs_results import ContainerJobResult
from backend.core.jobs.jobs_tracker import HostJobTracker
from backend.core.jobs.update.namespace_mode import (
    build_namespace_index,
    namespace_config_needs_retarget,
    namespace_dependency_names,
    remember_recreated_container,
    retarget_namespace_config,
)
from backend.core.jobs.update.update_hooks import get_hooks_map, run_hooks
from backend.core.jobs.update.update_job_plan_builder import UpdateJobPlan
from backend.core.jobs.update.update_job_plan_item import UpdateJobPlanItem
from backend.core.jobs.update.update_previous_image import (
    get_previous_image_for_result,
)
from backend.core.jobs.update.update_util import (
    disconnect_all_networks,
    update_containers_data_after_execution,
)
from backend.enums.hook_name_enum import EHookName
from backend.enums.job_status_enum import EJobStatus
from backend.modules.hosts.hosts_model import HostsModel
from backend.modules.settings.settings_enum import ESettingKey
from backend.modules.settings.settings_storage import SettingsStorage
from backend.util.jitter import jitter
from shared.runtime.capabilities import RuntimeCapabilities
from shared.runtime.container_create_payload import build_create_request
from shared.runtime.runtime_models import (
    ContainerInspectResult,
    ImageInspectResult,
)
from shared.schemas.container_schemas import (
    CreateContainerRequestBodySchema,
)
from shared.schemas.docker_version_scheme import DockerVersionScheme
from shared.schemas.image_schemas import (
    InspectImageRequestBodySchema,
    PullImageRequestBodySchema,
    TagImageRequestBodySchema,
)

logger: Final = logging.getLogger("execute_update_job")


async def execute_update_job(
    client: AgentClient,
    host: HostsModel,
    containers: list[ContainerInspectResult],
    plan: UpdateJobPlan,
    docker_version: DockerVersionScheme | None,
    tracker: HostJobTracker | None = None,
) -> list[ContainerJobResult]:
    logger.info(
        f"to_update={plan.to_update}, affected={plan.affected}, "
        f"namespace_recreate={plan.namespace_recreate}, order={plan.order}"
    )
    delay: Final = SettingsStorage.get(ESettingKey.REGISTRY_REQ_DELAY)

    if not plan.to_update:
        logger.warning("Update plan has no containers to update. Exiting.")
        return []

    def _slot(
        name: str,
        status: EJobStatus,
        result: ContainerJobResult | None = None,
    ) -> None:
        if tracker:
            tracker.set_container(name, status, result)

    items: Final = [
        UpdateJobPlanItem(
            container=c,
            image_spec=get_container_image_spec(c),
            was_running=is_running_container(c),
        )
        for c in containers
        if c.name in plan.to_update or c.name in plan.affected
    ]
    items_map: Final = {item.name: item for item in items}
    original_ids: dict[str, str | None] = {
        item.name: getattr(item.container, "id", None) for item in items
    }
    recreated_ids: dict[str, str] = {}

    def _fail_selected(item: UpdateJobPlanItem, error: Exception) -> None:
        """An abort that leaves a selected container on its old image."""
        item.errors.append(error)
        if item.name in plan.to_update and item.result is None:
            item.result = "failed"
            item.error = str(error)

    def _remember(item: UpdateJobPlanItem) -> None:
        remember_recreated_container(
            recreated_ids,
            name=item.name,
            old_id=original_ids.get(item.name),
            new_id=getattr(item.container, "id", None),
        )

    async def _create_retargeted(
        item: UpdateJobPlanItem,
        config: CreateContainerRequestBodySchema,
    ) -> None:
        retarget_namespace_config(config, recreated_ids)
        item.container = await client.container.create(config)
        _remember(item)

    mismatch = await agent_protocol_error(client)
    if mismatch:
        refused: list[ContainerJobResult] = []
        for item in items:
            if item.name not in plan.to_update:
                continue
            item.result = "failed"
            item.error = mismatch
            item_result = ContainerJobResult(
                container=item.container,
                image_spec=item.image_spec,
                result="failed",
                error=mismatch,
            )
            refused.append(item_result)
            _slot(item.name, EJobStatus.ERROR, item_result)
        return refused

    hooks_map: Final = (
        await get_hooks_map(host.id, list(items_map.keys()))
        if Config.ALLOW_HOOKS
        else {}
    )

    # Prepare updatable containers state
    # This part of code should not raise
    # We will check the state before updating
    for item in items:
        if item.name in plan.to_update:
            _slot(item.name, EJobStatus.PREPARING)
            # Get local image
            try:
                logger.info(f"Getting local image for {item.name}")
                if item.container.image:
                    local_image = await client.image.inspect(
                        InspectImageRequestBodySchema(spec_or_id=item.container.image)
                    )
                elif item.image_spec:
                    local_image = await client.image.inspect(
                        InspectImageRequestBodySchema(spec_or_id=item.image_spec)
                    )
                else:
                    raise Exception("No image id or image spec specified")
                item.local_image = local_image
                resolved_spec = resolve_image_spec(
                    item.image_spec, local_image, item.container.image
                )
                if resolved_spec:
                    item.image_spec = resolved_spec
            except Exception as e:
                logger.exception(f"Failed to get local image for {item.name}")
                _fail_selected(item, e)

            # Pull new image
            try:
                logger.info(f"Pulling image for {item.name}")
                if item.image_spec and is_image_id(
                    item.image_spec, item.container.image
                ):
                    raise Exception(
                        f"Cannot resolve image ID {item.image_spec} to a repository tag"
                    )
                remote_image = await client.image.pull(
                    PullImageRequestBodySchema(image=cast(str, item.image_spec))
                )
                item.remote_image = remote_image
            except Exception as e:
                logger.exception(f"Failed to pull image for {item.name}: {e}")
                _fail_selected(item, e)

            # Prepare config and reject it before any container is stopped.
            try:
                logger.info(f"Getting config for {item.name}")
                config, network_connects = get_container_config(
                    item.container,
                    item.local_image,
                    docker_version,
                )
                merged = None
                if item.remote_image is not None:
                    merged = diff_container_config_with_image(config, item.remote_image)
                    capabilities = RuntimeCapabilities.from_version(docker_version)
                    build_create_request(config, capabilities=capabilities)
                    build_create_request(merged, capabilities=capabilities)
                original_spec = get_container_image_spec(item.container)
                if (
                    original_spec
                    and item.image_spec
                    and merged is not None
                    and is_image_id(original_spec, item.container.image)
                ):
                    # The forward recreate follows the pulled tag. config stays
                    # on the previous image ID for rollback and for a skipped
                    # update that still has to recreate a namespace dependent.
                    merged.image = item.image_spec
                item.config = config
                item.merged_config = merged
                item.network_connects = network_connects
            except Exception as e:
                logger.exception(f"Failed to get config for {item.name}")
                item.errors.append(e)
                # Any failure while preparing the recreate config keeps the
                # container out of the stop loop, whatever the exception type.
                item.prepare_failed = True
                item.result = "failed"
                item.error = str(e)

            await asyncio.sleep(jitter(delay))
        elif item.name in plan.namespace_recreate:
            # Same image. Inspect it so overrides such as WorkingDir survive.
            # A prepare error skips the stop and keeps the joined container.
            _slot(item.name, EJobStatus.PREPARING)
            local_image = None
            try:
                logger.info(f"Getting local image for {item.name}")
                if item.container.image:
                    local_image = await client.image.inspect(
                        InspectImageRequestBodySchema(spec_or_id=item.container.image)
                    )
                elif item.image_spec:
                    local_image = await client.image.inspect(
                        InspectImageRequestBodySchema(spec_or_id=item.image_spec)
                    )
                else:
                    raise Exception("No image id or image spec specified")
                item.local_image = local_image
            except Exception as e:
                logger.exception(f"Failed to get local image for {item.name}")
                item.errors.append(e)
                item.prepare_failed = True
                item.result = "failed"
                item.error = str(e)
            if not item.prepare_failed:
                try:
                    logger.info(f"Getting config for {item.name}")
                    config, network_connects = get_container_config(
                        item.container,
                        local_image,
                        docker_version,
                    )
                    # Config.Image is the tag. Podman fills that tag even when
                    # the container was created from an image id, and the tag
                    # can move before this recreate. The image id is the image
                    # the container is running.
                    if item.container.image:
                        config.image = item.container.image
                    capabilities = RuntimeCapabilities.from_version(docker_version)
                    build_create_request(config, capabilities=capabilities)
                    item.config = config
                    item.network_connects = network_connects
                except Exception as e:
                    logger.exception(f"Failed to get config for {item.name}")
                    item.errors.append(e)
                    item.prepare_failed = True
                    item.result = "failed"
                    item.error = str(e)

    # A dependent that shares a namespace and cannot be recreated keeps the
    # container it joins. Hidden and protected containers are not in the plan.
    namespace_index = build_namespace_index(containers)
    namespace_deps = {
        item.name: namespace_dependency_names(item.container, namespace_index)
        for item in items
    }
    replaceable = plan.to_update | plan.namespace_recreate
    blocked = {
        item.name
        for item in items
        if item.name in replaceable
        and (item.prepare_failed or item.config is None)
        and namespace_deps.get(item.name)
    }
    changed = True
    while changed:
        changed = False
        for name in list(blocked):
            for dep in namespace_deps.get(name, ()):
                if (
                    dep in items_map
                    and dep not in blocked
                    and (dep in plan.to_update or dep in plan.namespace_recreate)
                ):
                    blocked.add(dep)
                    changed = True
    for name in blocked:
        blocked_item = items_map[name]
        if blocked_item.prepare_failed:
            continue
        message = (
            f"{name} was not recreated because a container sharing its "
            "namespace could not be recreated"
        )
        logger.warning(message)
        blocked_item.prepare_failed = True
        blocked_item.result = "failed"
        blocked_item.errors.append(RuntimeError(message))
        blocked_item.error = message

    def _can_update(item: UpdateJobPlanItem) -> bool:
        return bool(
            item
            and item.local_image
            and item.remote_image
            and item.config
            and item.merged_config
            and not item.errors
        )

    def _namespace_blockers(name: str, seen: set[str] | None = None) -> list[str]:
        # Podman refuses to delete a container while a namespace dependent
        # still exists. Those dependents are removed first and created again
        # after the new container id exists.
        seen = set() if seen is None else seen
        ordered: list[str] = []
        for other in plan.order:
            if (
                other in seen
                or other in blocked
                or other not in plan.namespace_recreate
            ):
                continue
            if name not in namespace_deps.get(other, ()):
                continue
            seen.add(other)
            ordered.extend(_namespace_blockers(other, seen))
            ordered.append(other)
        return ordered

    async def _remove_existing(name: str) -> None:
        if not await client.container.exists(name):
            return
        existing = await client.container.inspect(name)
        stored = items_map.get(name)
        if stored:
            stored.container = existing
        await disconnect_all_networks(client, existing, True)
        logger.info(f"Removing container {name}...")
        await client.container.remove(name)

    async def _remove_with_namespace_dependents(name: str) -> None:
        for blocker in _namespace_blockers(name):
            await _remove_existing(blocker)
        await _remove_existing(name)

    proceeding = [
        other
        for other in items
        if other.name in plan.to_update and not other.prepare_failed
    ]

    # Stopping containers in order
    # from most dependent to most dependable
    for name in reversed(plan.order):
        item = items_map.get(name)
        if item and item.prepare_failed:
            logger.warning(
                f"Skipping stop of {name} because recreate config was rejected"
            )
            continue
        if item and name not in plan.to_update and not proceeding:
            logger.warning(
                f"Skipping stop of {name} because no container will be recreated"
            )
            continue
        if item and item.was_running:
            hooks = hooks_map.get(name)
            hook_errors = await run_hooks(client, name, hooks, EHookName.PRE_STOP)
            if not hook_errors and name in plan.to_update:
                hook_errors = await run_hooks(client, name, hooks, EHookName.PRE_UPDATE)
            if hook_errors:
                item.errors.extend(hook_errors)
                if name in plan.to_update and item.result is None:
                    item.result = "failed"
                    item.error = str(hook_errors[0])
                logger.warning(
                    f"Skipping stop of {name} due to pre_stop/pre_update hook failure"
                )
                continue
            try:
                logger.info(f"Stopping container {name}")
                await client.container.stop(name)
                item.container = await client.container.inspect(name)
            except Exception as e:
                logger.exception(f"Failed to stop container {name}")
                _fail_selected(item, e)

    async def _attempt_start_with_health(item: UpdateJobPlanItem):
        """
        Try to start a container with waiting for healthchecks.
        Mutates the item's container attribute.
        """
        if not item.was_running:
            logger.info(f"{item.name} wasn't running before execution, continue...")
            return

        item.container = await client.container.inspect(item.name)
        if is_running_container(item.container):
            logger.info(f"{item.name} already running, continue...")
            return

        logger.info(f"Starting container {item.name}")
        await client.container.start(item.name)

        logger.info("Waiting for healthchecks...")
        healthy, container = await wait_for_container_healthy(
            client,
            item.container,
            plan.healthcheck_timeouts[item.name],
        )
        item.container = container
        if healthy:
            logger.info("Container is healthy!")
            return
        raise Exception(f"{item.name} is unhealthy!")

    async def _connect_secondary_networks(item: UpdateJobPlanItem):
        """Connect secondary networks before starting container"""
        for conn in item.network_connects:
            try:
                logger.info(f"Connecting {item.name} to network: {conn.network}")
                await client.network.connect(conn)
            except Exception as e:
                logger.exception(
                    f"Error while connecting {item.name} to network {conn.network}"
                )
                item.errors.append(e)

    async def _recreate_namespace_dependent(item: UpdateJobPlanItem) -> None:
        """Recreate a dependent so its container: modes follow a new id."""
        config = item.config
        if config is None:
            logger.warning(
                f"Cannot recreate {item.name} because its config was not prepared"
            )
            return

        async def _create_stopped_or_running() -> None:
            logger.info(f"Recreating {item.name} for a shared namespace...")
            await _create_retargeted(item, config)
            await _connect_secondary_networks(item)
            if not item.was_running:
                logger.info(
                    f"{item.name} recreated. It wasn't running before update, continue..."
                )
                return
            logger.info(f"Starting container {item.name}")
            await client.container.start(item.name)
            item.container = await client.container.inspect(item.name)
            healthy, container = await wait_for_container_healthy(
                client,
                item.container,
                plan.healthcheck_timeouts[item.name],
            )
            item.container = container
            if not healthy:
                raise Exception(f"{item.name} is unhealthy!")
            logger.info("Container is healthy!")

        try:
            await _remove_existing(item.name)
            await _create_stopped_or_running()
        except Exception as e:
            logger.exception(
                f"Error while recreating {item.name} for a shared namespace. Continue..."
            )
            item.errors.append(e)
            if await client.container.exists(item.name):
                return
            try:
                await _create_stopped_or_running()
            except Exception as retry_error:
                logger.exception(f"Retry failed for {item.name}")
                item.errors.append(retry_error)

    # Updating and/or starting containers in order
    # from most dependable to most dependent
    for name in plan.order:
        item = items_map.get(name)
        if item:
            _slot(name, EJobStatus.UPDATING)
            # Updating containers
            if name in plan.to_update:
                if not _can_update(item):
                    logger.warning(f"Cannot update {item.name} due to prior errors")
                    if (
                        not item.prepare_failed
                        and item.config is not None
                        and namespace_config_needs_retarget(item.config, recreated_ids)
                    ):
                        # The image update did not run, but a namespace target
                        # was replaced. Recreate on the current image.
                        await _recreate_namespace_dependent(item)
                    elif not item.prepare_failed:
                        try:
                            await _attempt_start_with_health(item)
                        except Exception as e:
                            logger.exception(
                                f"Error while starting {item.name}. Continue..."
                            )
                            _fail_selected(item, e)
                    continue

                logger.info(f"Starting update of {item.name}")
                image_spec = cast(str, item.image_spec)
                local_image = cast(ImageInspectResult, item.local_image)
                remote_image = cast(ImageInspectResult, item.remote_image)
                config = cast(CreateContainerRequestBodySchema, item.config)

                try:
                    # Refresh the attachment list when possible, but always
                    # attempt the disconnect: a force disconnect also clears
                    # endpoints left behind by an already gone container.
                    if await client.container.exists(item.name):
                        item.container = await client.container.inspect(item.name)
                    await disconnect_all_networks(client, item.container, True)

                    await _remove_with_namespace_dependents(item.name)

                    logger.info("Merging configs")
                    merged_config = (
                        item.merged_config
                        or diff_container_config_with_image(config, remote_image)
                    )

                    logger.info("Recreating container...")
                    await _create_retargeted(item, merged_config)
                    await _connect_secondary_networks(item)
                    if not item.was_running:
                        logger.info(
                            "Container recreated. It wasn't running before update, consider as success and continue..."
                        )
                        item.result = "updated"
                        continue

                    logger.info("Starting container...")
                    await client.container.start(item.name)
                    item.container = await client.container.inspect(item.name)

                    logger.info("Waiting for healthchecks...")
                    healthy, container = await wait_for_container_healthy(
                        client,
                        item.container,
                        plan.healthcheck_timeouts[item.name],
                    )
                    item.container = container
                    if healthy:
                        logger.info("Container is healthy!")
                        item.result = "updated"
                        hook_errors = await run_hooks(
                            client,
                            item.name,
                            hooks_map.get(item.name),
                            EHookName.POST_UPDATE,
                        )
                        item.errors.extend(hook_errors)
                        continue

                    logger.warning("Container is unhealthy, rolling back...")
                    hook_errors = await run_hooks(
                        client,
                        item.name,
                        hooks_map.get(item.name),
                        EHookName.PRE_ROLLBACK,
                    )
                    item.errors.extend(hook_errors)
                    await client.container.stop(item.name)
                    item.container = await client.container.inspect(item.name)
                    await disconnect_all_networks(client, item.container, True)
                    await _remove_with_namespace_dependents(item.name)
                except Exception as e:
                    logger.exception(
                        f"Failed to update {item.name}, cleanup before rollback..."
                    )
                    item.errors.append(e)
                    # Cleanup after update error
                    try:
                        if await client.container.exists(item.name):
                            existing = await client.container.inspect(item.name)
                            item.container = existing
                            if is_running_container(existing):
                                hook_errors = await run_hooks(
                                    client,
                                    item.name,
                                    hooks_map.get(item.name),
                                    EHookName.PRE_ROLLBACK,
                                )
                                item.errors.extend(hook_errors)
                            logger.warning("Removing failed container")
                            await client.container.stop(item.name)
                            existing = await client.container.inspect(item.name)
                            item.container = existing
                            await disconnect_all_networks(client, existing, True)
                            await _remove_with_namespace_dependents(item.name)
                    except Exception as e:
                        logger.exception("Cleanup error")
                        item.errors.append(e)

                # Rolling back
                try:
                    logger.warning(
                        f"Tagging previous image of {item.name} with {item.image_spec}"
                    )
                    await client.image.tag(
                        TagImageRequestBodySchema(
                            spec_or_id=str(local_image.id),
                            tag=image_spec,
                        )
                    )
                except Exception as e:
                    logger.exception("Failed to tag previous image")
                    item.errors.append(e)
                try:
                    logger.warning("Creating container with previous configuration...")
                    await _create_retargeted(item, config)
                    await _connect_secondary_networks(item)

                    logger.warning("Starting container...")
                    await client.container.start(item.name)
                    item.container = await client.container.inspect(item.name)
                    item.result = "rolled_back"
                    hook_errors = await run_hooks(
                        client,
                        item.name,
                        hooks_map.get(item.name),
                        EHookName.POST_ROLLBACK,
                    )
                    item.errors.extend(hook_errors)

                    logger.warning("Waiting for healthchecks...")
                    healthy, container = await wait_for_container_healthy(
                        client,
                        item.container,
                        plan.healthcheck_timeouts[item.name],
                    )
                    item.container = container
                    if healthy:
                        logger.warning("Container is heailthy after rolling back!")
                        continue
                    logger.error("Container is unhealthy after rolling back!")
                except Exception as e:
                    logger.exception("Error while rolling back!")
                    item.errors.append(e)
                    item.result = "failed"

            # Recreate containers that join a namespace of something this plan
            # replaced. Starting them would keep the removed container id.
            if (
                name in plan.namespace_recreate
                and proceeding
                and not item.prepare_failed
            ):
                await _recreate_namespace_dependent(item)
            elif name in plan.affected and proceeding:
                try:
                    await _attempt_start_with_health(item)
                except Exception as e:
                    logger.exception(f"Error while starting {item.name}. Continue...")
                    item.errors.append(e)

    logger.info("Finished plan execution")

    for item in items:
        if (
            item.name not in plan.to_update
            or item.result is not None
            or not item.errors
        ):
            continue
        item.result = "failed"
        item.error = item.error or str(item.errors[-1])

    errors_count = sum(len(item.errors) for item in items)
    if errors_count:
        logger.warning(f"Total errors: {errors_count} (see logs for details)")

    def _to_job_result(item: UpdateJobPlanItem) -> ContainerJobResult:
        previous = get_previous_image_for_result(item.local_image, item.result)
        return ContainerJobResult(
            container=item.container,
            local_image=item.local_image,
            remote_image=item.remote_image,
            result=item.result,
            previous_image_digests=previous.digests,
            previous_image_tags=previous.tags,
            previous_image_version=previous.version,
            error=item.error,
        )

    results = [_to_job_result(item) for item in items]

    for item, item_result in zip(items, results, strict=True):
        slot_status = (
            EJobStatus.ERROR
            if item.errors and item.result in (None, "failed")
            else EJobStatus.DONE
        )
        _slot(item.name, slot_status, item_result)

    await update_containers_data_after_execution(host.id, results)

    return results
