import re
from typing import Final

from shared.runtime.runtime_models import ImageInspectResult

_SHA256_ID: Final = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
_SHORT_ID: Final = re.compile(r"^[0-9a-f]{12,63}$")
_CHANNEL_TAGS: Final = (
    "lts",
    "stable",
    "sts",
    "mainline",
    "current",
    "release",
    "edge",
)
_VARIANT_TAGS: Final = ("alpine", "slim", "perl")
_NONE_REPOS: Final = frozenset({"<none>", "<none>:<none>"})


def is_image_id(spec: str, image_id: str | None = None) -> bool:
    """True when spec is a local image ID, not a repository reference.

    Docker keeps the create-time reference, including a short ID prefix.
    A short prefix counts only when it matches the running image ID.
    """
    if _SHA256_ID.fullmatch(spec):
        return True
    if not image_id:
        return False
    spec_id = _normalize_id(spec)
    full_id = _normalize_id(image_id)
    if spec_id == full_id:
        return True
    return bool(_SHORT_ID.fullmatch(spec_id) and full_id.startswith(spec_id))


def resolve_image_spec(
    spec: str | None,
    local_image: ImageInspectResult | None,
    image_id: str | None = None,
) -> str | None:
    """Return a pullable spec. A bare image ID is replaced from inspect metadata.

    Config.Image keeps the reference used at create time. When that value is an
    image ID, RepoTags supply a name:tag and RepoDigests supply a repository.
    """
    if not spec:
        return None
    if not is_image_id(spec, image_id):
        return spec
    if local_image is None:
        return None
    return _spec_from_image(local_image)


def _normalize_id(value: str) -> str:
    lowered = value.lower()
    if lowered.startswith("sha256:"):
        return lowered[7:]
    return lowered


def _spec_from_image(image: ImageInspectResult) -> str | None:
    tags = _usable_tags(image.repo_tags)
    digest_repos = _digest_repos(image.repo_digests)
    if digest_repos:
        matched = [tag for tag in tags if _tag_repo(tag) in digest_repos]
        if matched:
            tags = matched
    if tags:
        return _pick_tag(tags)
    if digest_repos:
        return digest_repos[0]
    return None


def _usable_tags(repo_tags: list[str] | None) -> list[str]:
    if not isinstance(repo_tags, list):
        return []
    usable: list[str] = []
    for tag in repo_tags:
        if not isinstance(tag, str) or not tag or tag in _NONE_REPOS:
            continue
        repo, name = _split_name_tag(tag)
        if not repo or repo == "<none>" or name == "<none>":
            continue
        usable.append(tag)
    return usable


def _digest_repos(repo_digests: list[str] | None) -> list[str]:
    if not isinstance(repo_digests, list):
        return []
    repos: list[str] = []
    for digest in repo_digests:
        if not isinstance(digest, str) or "@" not in digest:
            continue
        repo = digest.split("@", 1)[0]
        if repo and repo not in repos:
            repos.append(repo)
    return repos


def _split_name_tag(ref: str) -> tuple[str, str | None]:
    last_slash = ref.rfind("/")
    colon = ref.rfind(":")
    if colon > last_slash:
        return ref[:colon], ref[colon + 1 :] or None
    return ref, None


def _tag_repo(ref: str) -> str:
    repo, _tag = _split_name_tag(ref)
    return repo


def _pick_tag(tags: list[str]) -> str:
    floating = [tag for tag in tags if not _is_version_pin(_tag_name(tag))]
    pool = floating or tags
    ranked = sorted(
        enumerate(pool),
        key=lambda item: (*_tag_rank(_tag_name(item[1])), item[0]),
    )
    return ranked[0][1]


def _tag_name(ref: str) -> str:
    _repo, tag = _split_name_tag(ref)
    return tag or "latest"


def _is_version_pin(tag: str) -> bool:
    if tag[:1].isdigit():
        return True
    return len(tag) > 1 and tag[0] in {"v", "V"} and tag[1].isdigit()


def _tag_rank(tag: str) -> tuple[int, int, int]:
    channel = _channel_name(tag)
    if channel is not None:
        exact = 0 if tag == channel else 1
        return (0, _CHANNEL_TAGS.index(channel), exact)
    variant = _variant_name(tag)
    if variant is not None:
        exact = 0 if tag == variant else 1
        return (1, _VARIANT_TAGS.index(variant), exact)
    if tag == "latest":
        return (2, 0, 0)
    if _is_version_pin(tag):
        return (4, 0, 0)
    return (3, 0, 0)


def _channel_name(tag: str) -> str | None:
    for channel in _CHANNEL_TAGS:
        if tag == channel or tag.startswith(f"{channel}-"):
            return channel
        for variant in _VARIANT_TAGS:
            prefix = f"{variant}-{channel}"
            if tag == prefix or tag.startswith(f"{prefix}-"):
                return channel
    return None


def _variant_name(tag: str) -> str | None:
    for variant in _VARIANT_TAGS:
        if (
            tag == variant
            or tag.startswith(f"{variant}-")
            or tag.endswith(f"-{variant}")
            or f"-{variant}-" in tag
        ):
            return variant
    return None
