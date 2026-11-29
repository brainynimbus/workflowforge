"""Traverse native Azure Pipelines structures without evaluating templates."""

from collections.abc import Iterator
from typing import Any

HOOKS = ("preDeploy", "deploy", "routeTraffic", "postRouteTraffic")
STRATEGIES = ("runOnce", "rolling", "canary")
SHELL_FIELDS = ("script", "bash", "pwsh", "powershell")
SHELL_TASKS = {"Bash", "PowerShell", "CmdLine", "AzureCLI", "AzurePowerShell"}


def lifecycle_hooks(
    strategy: dict[str, Any], path: str
) -> Iterator[tuple[str, dict[str, Any]]]:
    for mode in STRATEGIES:
        config = strategy.get(mode)
        if not isinstance(config, dict):
            continue
        prefix = f"{path}.{mode}"
        for name in HOOKS:
            hook = config.get(name)
            if isinstance(hook, dict):
                yield f"{prefix}.{name}", hook
        for name, hook in (config.get("on") or {}).items():
            if isinstance(hook, dict):
                yield f"{prefix}.on.{name}", hook


def walk_nodes(
    node: dict[str, Any], path: str = "", *, job_names: bool = False
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield pipeline, stages, jobs and lifecycle hooks with stable paths."""
    yield path, node
    prefix = f"{path}." if path else ""
    for collection in ("stages", "jobs"):
        for index, child in enumerate(node.get(collection) or []):
            key = child.get("job", child.get("deployment", child.get("stage")))
            location = (
                f"{prefix}{collection}.{key}"
                if job_names and key is not None
                else f"{prefix}{collection}[{index}]"
            )
            yield from walk_nodes(child, location, job_names=job_names)
    for location, hook in lifecycle_hooks(
        node.get("strategy") or {}, f"{prefix}strategy"
    ):
        yield location, hook


def container_entries(
    node: dict[str, Any], path: str
) -> Iterator[tuple[str, dict[str, Any], str]]:
    """Return actual image-bearing values, including resource container definitions."""
    prefix = f"{path}." if path else ""
    if isinstance(node.get("container"), dict):
        yield f"{prefix}container.image", node["container"], "image"
    elif "container" in node:
        yield f"{prefix}container", node, "container"
    for name, config in (node.get("services") or {}).items():
        if isinstance(config, dict):
            yield f"{prefix}services.{name}.image", config, "image"
        else:
            yield f"{prefix}services.{name}", node["services"], name
    for index, config in enumerate(
        (node.get("resources") or {}).get("containers") or []
    ):
        if "image" in config:
            yield f"{prefix}resources.containers[{index}].image", config, "image"


def shell_entries(
    step: dict[str, Any], path: str
) -> Iterator[tuple[str, dict[str, Any], str]]:
    for field in SHELL_FIELDS:
        if field in step:
            yield f"{path}.{field}", step, field
    if str(step.get("task", "")).split("@")[0] in SHELL_TASKS:
        inputs = step.get("inputs") or {}
        for key in ("script", "inlineScript"):
            if key in inputs:
                yield f"{path}.inputs.{key}", inputs, key
