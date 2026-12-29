# Check and update

A locally built image that still has a tag and no known digest is not checked. An untagged image with no repo digests is compared with the registry. A `<none>` tag, including `<none>:<none>`, is untagged. The same rules apply to a Swarm service, except a pinned service digest is still checked when the manager copy has tags and no RepoDigests.

## Check

```mermaid
flowchart TD
  Start[Check] --> Local{Tagged local build?}
  Local -- yes --> Skip[Skip]
  Local -- no --> Pull{PULL_BEFORE_CHECK?}
  Pull -- yes --> DoPull[Pull]
  Pull -- no --> Digest[Read the remote digest]
  DoPull --> Digest
  Digest --> Got{Remote digest obtained?}
  Got -- no --> Keep[Keep the previous conclusion]
  Got -- yes --> Cmp{Same as the running image?}
  Cmp -- yes --> Ok[Up to date]
  Cmp -- no --> Mark[Mark update available]
```

A scheduled check covers every enabled host and every container selected for auto-check. A manual check ignores that toggle: all containers, one container, or the selected rows. A hidden container is never checked. A protected container is checked and stays visible; start, stop, and update still refuse it.

An image reference may include a registry port (`localhost:5000/app:tag`) or a digest (`repo@sha256:…`). The digest is the manifest reference, so a pinned image stays up to date while that digest is published. The tag in `repo:tag@sha256:…` is not used for the lookup.

`Config.Image` is the reference used when the container was created. Docker stores that value as given, so it can be a bare image ID (`sha256:…`) after a create or recreate by ID. The local image ID is not a registry digest. When `Config.Image` is an image ID, including a short prefix of that ID, the check inspects the running image and uses a `name:tag` from `RepoTags`. A floating channel such as `lts` or `stable` is preferred first. Variant tags `alpine`, `slim`, and `perl` rank above `latest`, and `latest` is used only when no channel or variant tag remains. A version pin is used only when no floating tag remains. If the image has no tags, the repository comes from `RepoDigests` and the default tag is `latest`. An ID with neither tags nor digests is not sent to the registry; the previous availability is kept. Update and self-update pull and recreate with that same resolved tag. Podman keeps the image name in `Config.Image`, so this fallback runs there only when that name is also an ID.

A failed registry lookup does not mark the container up to date. `result` stays empty, and the stored availability and remote digest are left as they were.

When the digests differ, the app also resolves a version and a build time for the pending image. An up-to-date container makes no extra registry request. The version comes from `org.opencontainers.image.version`, then `org.label-schema.version`. It is a publisher hint, with the same limits as [previous image](#previous-image). The build time is the image `created` field. The container card shows both. Tables keep the "Update available" tag and put the version in its tooltip.

`PULL_BEFORE_CHECK` is off by default. It pulls before the digest comparison, which matters for a registry proxy.

## Update

Containers on one host are one set. The graph comes from Compose `com.docker.compose.depends_on` (same `com.docker.compose.project` and `com.docker.compose.project.config_files`), from [`dev.quenary.tugtainer.depends_on`](CUSTOM_LABELS.md), and from a shared namespace. `NetworkMode`, `PidMode`, `IpcMode`, or `UTSMode` of `container:<id or name>` depends on that container, including when no depends-on label is set. If A depends on B, B starts before A and stops after A. Containers with no dependency are independent.

```mermaid
flowchart TD
  Graph[Build the graph] --> Filter[Drop hidden and protected always; drop stopped ones unless they share a namespace]
  Filter --> Upd[Updatable: update available, and auto-update or a manual run]
  Upd --> Aff[Affected: dependents of an updatable container]
  Aff --> Pull[Pull images for updatable containers]
  Pull --> Stop[Stop updatable and affected containers, dependents first]
  Stop --> Start[Recreate updatable containers, recreate namespace dependents, start the rest]
  Start --> Health{Updatable container healthy?}
  Health -- yes --> Done[Done]
  Health -- no --> Roll[Roll back to the previous image]
```

Stopped containers are skipped unless the setting includes them. A stopped container that shares the network, PID, IPC, or UTS namespace of a container this run recreates is the exception: it is recreated on the same image with the new container id and left stopped.

[Hidden](CUSTOM_LABELS.md) containers never enter the graph. [Protected](CUSTOM_LABELS.md) containers are skipped. The app never stops, starts, or recreates either of them, including when one shares a namespace with a container that is updated. The mode then keeps the old container id. Applying `hidden` or `protected` is what leaves that container behind.

A scheduled update runs on every enabled host for containers selected for auto-update. A manual update ignores that toggle and still stops and starts dependents. A dependent that joins a recreated container's network, PID, IPC, or UTS namespace is recreated on the same image instead of started, and the mode is set to the new container id. The recreate uses the container's image id. Podman stores the tag in `Config.Image` even when the container was created from an id, and that tag can move. Podman will not delete a container while that dependent still exists, so the dependent is removed first and created again after the new container exists. Docker accepts either order. One that was selected for an image update, but whose update does not run, is recreated on its current image so the mode still follows the new id. If its recreate config is rejected, that container stays as it is and the container it joins is not removed. Other affected containers are only started. Several selected rows are checked or updated together. The host update finishes as an error when any selected container's result is `failed` or was not recorded. A pull, pre-stop hook, pre-update hook, or stop that aborts the update is stored as `failed`.

Check and update on the same host run one at a time. Different hosts run in parallel.

Optional [hooks](HOOKS.md) run around stop, update, and rollback when both gates are on.

### Configuration preservation and preflight

Container recreation sends the Engine API create body:

- All labels, environment variables, mounts, port bindings, device requests, ulimits, and sysctls are preserved faithfully. `HostConfig.DeviceRequests` is copied as-is, including a CDI request (`driver: cdi`), an empty driver from `docker run --gpus`, and several requests on one container. `gpus` remains a lossy fallback for an older agent that does not read `device_requests`. On Podman, `CpuPeriod` and `CpuQuota` are left off the create body when `NanoCpus` is set. Inspect reports both forms of that one limit, and Podman rejects the pair. Docker still receives both. `MemorySwappiness` is left off on Podman 5 and newer. Inspect reports a value when the container never set one, and crun on cgroup v2 rejects the start. Older Podman and Docker still receive the value from inspect. An unknown Podman engine version keeps it. The container hostname is not sent again as a network alias: inspect already copies it there, and Podman adds a second copy when it is sent back. Podman compat image inspect omits `Config.Healthcheck`. Image inspect copies the Libpod `Healthcheck` onto `Config`, so a check that matches the image is still left off the create body and the new image's check applies. The socket proxy needs `LIBPOD_IMAGES=1` for that read.
- Exposed ports that match the previous image are not sent. The daemon applies the new image's own `EXPOSE`. A port added with `--expose` is sent, including UDP, on `host`, `none`, and ordinary networks. Network mode `container:<id or name>` sends no exposed ports: Docker rejects them together with that mode. Published ports are not sent for `host`, `none`, or `container:`.
- Anonymous volume identities are retained across recreations.
- Secondary networks are attached before container startup.
- **Preflight validation**: the new container config and the rollback config are both turned into engine create requests before anything is stopped or removed. That check includes unsupported fields, size and device parsing, healthcheck and mount values, and a per-runtime capability policy. Docker uses the negotiated API (image mounts and a non-zero `GwPriority` need API 1.48, `Healthcheck.StartInterval` needs API 1.44). A gateway priority of 0 is the engine default. Podman compat inspect and Docker 28 always report it, so it is treated as unset and is not sent. Podman uses its engine version, Libpod API, and compat API, and never the Docker 1.43 floor. Docker-only fields fail with a Podman reason. A static MAC address is kept on Podman 5.0 and newer, including the 5.7 (compat API 1.41) and 6.x (compat API 1.44) shapes; an older Podman engine that cannot accept it fails preflight instead of dropping the address. On Docker API 1.43 the primary MAC is sent as `Config.MacAddress`, and a secondary network is connected after create because that API accepts only one network at create. Any failure while preparing that config aborts the container's update, including a parse error that is not a `RuntimePreflightError`. The original container keeps running, and dependents are left running unless another container in the plan is still going to be recreated. A namespace dependent whose config is rejected also keeps the container it joins from being removed. The reason is stored on the job result and included in the notification.
- Recreation uses the Docker-compatible `POST /containers/create` endpoint on Docker and on Podman. A container that records a cidfile fails preflight and stays running. A container managed by systemd or Quadlet (label or environment `PODMAN_SYSTEMD_UNIT`) also fails preflight before it is stopped; use `podman auto-update` for those units. A Swarm task container (`com.docker.swarm.service.id`) fails preflight before it is stopped; update the Swarm service instead. Env files, label files, a host-env copy, pods, a pull policy, and `systemd` are not engine API fields; a create request that sets them fails before the container is replaced. The same create-request check runs again in the self-update helper before the app container is renamed.

## Update delay

`DELAY_UPDATE_FOR` (seconds, default `0`) waits after a new digest is detected before a scheduled update applies it. A per-container `delay_update_for` replaces the global value when set. The clock starts at the last digest change. A failed lookup does not restart it, and a new digest starts it even when the image could not be compared yet. If that time was never recorded, the wait is not applied. A manual update does not wait. Check notifications are not delayed. Scheduled Swarm service updates use the global value only. They have no per-service override.

## Previous image

A successful update records the image the container was running before it. The values come from the inspect the update already did.

| Field                    | Role                                                                                                                                                           |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `previous_image_digests` | Repo digests. This is what pins the image in Compose.                                                                                                          |
| `previous_image_tags`    | Local tags. Useful for a pinned tag, not for a floating tag such as `latest`.                                                                                  |
| `previous_image_version` | `org.opencontainers.image.version`, then `org.label-schema.version`. A publisher hint: it may come from a base image, be a branch name, or not exist as a tag. |

A rollback or a failure does not record a previous image: the container is still on that image. If none of the three values can be read, the stored ones stay. The app does not search the registry for a tag that matches a digest. The card and [notification templates](NOTIFICATIONS.md) show the recorded values.

## Swarm

Adding a host, and later status checks, set the Swarm flag when the agent is a manager. The host dashboard then shows Swarm services. A task container stays in the container list, is not checked against the registry, and is not marked available. The containers page does not offer check or update controls for it. Container update refuses it.

A check inspects the image on the manager first. If that yields no repo digest, a digest already pinned in the service image (`repo:tag@sha256:…`) is used, including when that manager copy has tags and no RepoDigests. If there is still none, the image is pulled only when `PULL_BEFORE_CHECK` is on; otherwise the service is skipped. When `PULL_BEFORE_CHECK` is on and the image was not pulled in that step, it is pulled again before the remote digest is read. A differing remote digest marks the service available. A failed lookup keeps the previous conclusion. Version and build time follow the container rules.

A scheduled check runs for every enabled host, then checks services on a Swarm manager when `check_enabled` is on. A scheduled update does the same for services with `update_enabled` and an available image, after `DELAY_UPDATE_FOR`. Both flags stay off by default. The services page check or update ignores those switches, and that update does not require an available image. Global "Update all" updates only services that already have an update available, and it does not wait. Container and service results for one host are one notification. If the Swarm flag is stale and the agent answers 503, the service step logs a warning and the container result is kept.

An update of a tagged service (`repo:tag` or `repo:tag@sha256:old`) asks the engine for the current registry digest (`GET /distribution/{name}/json`, with `X-Registry-Auth` when the registry has credentials) and writes `repo:tag@sha256:new`. The socket proxy needs `DISTRIBUTION=1` for that call. An unchanged digest is not submitted, and that update is reported as `not_available`. A digest-only reference is sent as it is. A registry or decode failure is reported and the service spec is left alone. The update reports `updated` only when Swarm accepts the call. Swarm applies the service's own rolling update and health configuration. The table then shows that status (`updating`, `completed`, `rollback_completed`) and the service logs. There is no app-level rollback and no previous-image record.
