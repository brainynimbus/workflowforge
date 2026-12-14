"""Structural checks for the supported Azure Pipelines YAML inventory."""

import re
from graphlib import CycleError, TopologicalSorter
from typing import Any, Protocol

from .azure_structure import HOOKS, SHELL_FIELDS, STRATEGIES, lifecycle_hooks


class Checks(Protocol):
    def error(self, code: str, location: str, message: str) -> None: ...
    def nonempty(self, value: Any, location: str, message: str) -> None: ...
    def unique(self, value: str, seen: set[str], location: str) -> None: ...
    def identifier(self, value: str, pattern: str, location: str) -> None: ...


_ID = r"[A-Za-z_][A-Za-z0-9_]*"
_EXPRESSION = re.compile(r"^\s*(?:\$\{\{.+\}\}|\$\[.+\]|\$\(.+\))\s*$", re.DOTALL)


def _dynamic(value: Any) -> bool:
    return isinstance(value, str) and bool(_EXPRESSION.fullmatch(value))


def _integer(value: Any, path: str, checks: Checks, minimum: int = 0) -> None:
    if value is None or _dynamic(value):
        return
    if type(value) is not int or value < minimum:
        checks.error(
            "INVALID_VALUE", path, f"Expected an integer >= {minimum} or expression"
        )


def _pool(pool: Any, path: str, checks: Checks) -> None:
    if pool is None:
        return
    if isinstance(pool, str):
        checks.nonempty(pool, path, "Pool name is required")
    else:
        if not any(key in pool for key in ("name", "vmImage")):
            checks.error("REQUIRED", path, "Pool name or vmImage is required")
        for key in ("name", "vmImage"):
            if key in pool:
                checks.nonempty(pool[key], f"{path}.{key}", "Pool value is required")


def _steps(steps: list[dict[str, Any]], path: str, checks: Checks) -> None:
    checks.nonempty(steps, path, "At least one step is required")
    seen: set[str] = set()
    for index, step in enumerate(steps):
        location = f"{path}[{index}]"
        for field in (
            *SHELL_FIELDS,
            "task",
            "checkout",
            "publish",
            "download",
            "downloadBuild",
            "getPackage",
            "reviewApp",
            "template",
        ):
            if field in step:
                checks.nonempty(
                    step[field], f"{location}.{field}", "Step value is required"
                )
        if "name" in step:
            checks.identifier(step["name"], r"[-_A-Za-z0-9]+", f"{location}.name")
            checks.unique(step["name"], seen, f"{location}.name")
        for key in ("timeoutInMinutes", "retryCountOnTaskFailure", "fetchDepth"):
            _integer(step.get(key), f"{location}.{key}", checks)
        retries = step.get("retryCountOnTaskFailure")
        if type(retries) is int and retries > 10:
            checks.error(
                "INVALID_VALUE",
                f"{location}.retryCountOnTaskFailure",
                "At most ten retries",
            )
        if step.get("checkout") == "none" and any(
            key in step
            for key in (
                "fetchDepth",
                "fetchFilter",
                "lfs",
                "persistCredentials",
                "submodules",
                "path",
                "clean",
                "fetchTags",
                "sparseCheckoutDirectories",
                "sparseCheckoutPatterns",
                "workspaceRepo",
            )
        ):
            checks.error(
                "INVALID_VALUE",
                location,
                "Checkout none cannot specify repository options",
            )


def _variables(node: dict[str, Any], path: str, checks: Checks) -> None:
    variables = node.get("variables")
    if isinstance(variables, list):
        seen: set[str] = set()
        for index, variable in enumerate(variables):
            location = f"{path}.variables[{index}]" if path else f"variables[{index}]"
            for key in ("name", "group", "template"):
                if key in variable:
                    checks.nonempty(
                        variable[key],
                        f"{location}.{key}",
                        "Variable declaration is required",
                    )
            if "name" in variable:
                checks.unique(variable["name"], seen, f"{location}.name")


def _common(node: dict[str, Any], path: str, checks: Checks) -> None:
    prefix = f"{path}." if path else ""
    _pool(node.get("pool"), f"{prefix}pool", checks)
    _variables(node, path, checks)
    for key in ("timeoutInMinutes", "cancelTimeoutInMinutes"):
        _integer(node.get(key), f"{prefix}{key}", checks)


def _deployment(job: dict[str, Any], path: str, checks: Checks) -> None:
    environment = job.get("environment")
    if isinstance(environment, dict):
        checks.nonempty(
            environment.get("name"),
            f"{path}.environment.name",
            "Environment name is required",
        )
        _integer(
            environment.get("resourceId"), f"{path}.environment.resourceId", checks, 1
        )
        for key in ("resourceName", "tags"):
            if key in environment:
                checks.nonempty(
                    environment[key],
                    f"{path}.environment.{key}",
                    "Environment selector is required",
                )
    else:
        checks.nonempty(environment, f"{path}.environment", "Environment is required")
    strategy = job.get("strategy") or {}
    modes = [mode for mode in STRATEGIES if mode in strategy]
    if len(modes) != 1:
        checks.error(
            "STRATEGY_CONFLICT",
            f"{path}.strategy",
            "Choose exactly one deployment strategy",
        )
    for mode in modes:
        config = strategy[mode]
        location = f"{path}.strategy.{mode}"
        if not any(key in config for key in (*HOOKS, "on")):
            checks.error(
                "REQUIRED", location, "At least one lifecycle hook is required"
            )
        if mode == "rolling":
            if (
                isinstance(environment, dict)
                and environment.get("resourceType") == "Kubernetes"
            ):
                checks.error(
                    "INVALID_VALUE",
                    f"{path}.environment.resourceType",
                    "Rolling requires virtual machine resources",
                )
            value = config.get("maxParallel")
            if not _dynamic(value) and not (
                type(value) is int
                and value > 0
                or isinstance(value, str)
                and re.fullmatch(r"(?:[1-9][0-9]?|100)%", value)
            ):
                checks.error(
                    "INVALID_VALUE",
                    f"{location}.maxParallel",
                    "Expected positive batch size or percentage (1-100%)",
                )
        if mode == "canary":
            values = config.get("increments") or []
            if (
                not values
                or any(type(v) is not int or v <= 0 for v in values)
                or len(set(values)) != len(values)
            ):
                checks.error(
                    "INVALID_VALUE",
                    f"{location}.increments",
                    "Canary increments must be nonempty, positive and unique",
                )
        if "on" in config and not config["on"]:
            checks.error(
                "REQUIRED", f"{location}.on", "Success or failure hook is required"
            )
    for location, hook in lifecycle_hooks(strategy, f"{path}.strategy"):
        _common(hook, location, checks)
        _steps(hook.get("steps") or [], f"{location}.steps", checks)


def _matrix(strategy: dict[str, Any], path: str, checks: Checks) -> None:
    matrix = strategy.get("matrix")
    if matrix is not None and "parallel" in strategy:
        checks.error("STRATEGY_CONFLICT", path, "Choose matrix or parallel strategy")
    if "maxParallel" in strategy and matrix is None:
        checks.error(
            "INVALID_VALUE", f"{path}.maxParallel", "maxParallel requires a matrix"
        )
    for key in ("maxParallel", "parallel"):
        _integer(
            strategy.get(key), f"{path}.{key}", checks, 0 if key == "maxParallel" else 1
        )
    if isinstance(matrix, dict):
        checks.nonempty(matrix, f"{path}.matrix", "Matrix must not be empty")
        for name in matrix:
            checks.identifier(
                name, r"[A-Za-z][A-Za-z0-9_]{0,99}", f"{path}.matrix.{name}"
            )
    elif matrix is not None and not _dynamic(matrix):
        checks.error(
            "INVALID_VALUE", f"{path}.matrix", "Matrix string must be an expression"
        )


def _dependencies(
    nodes: list[dict[str, Any]], collection: str, path: str, checks: Checks
) -> None:
    graph: dict[str, set[str]] = {}
    concrete = [
        (
            index,
            node,
            (
                node.get("stage")
                if collection == "stages"
                else node.get("job", node.get("deployment"))
            ),
        )
        for index, node in enumerate(nodes)
        if "template" not in node
    ]
    identifiers = {name for _, _, name in concrete}
    seen: set[str] = set()
    has_templates = len(concrete) != len(nodes)
    for position, (index, node, name) in enumerate(concrete):
        location = f"{path}[{index}]"
        key = "job" if "job" in node else "deployment"
        if collection == "stages":
            key = "stage"
        if not isinstance(name, str):
            checks.error("REQUIRED", f"{location}.{key}", "Identifier is required")
            continue
        checks.identifier(name, _ID, f"{location}.{key}")
        checks.unique(name, seen, f"{location}.{key}")
        dependencies = node.get("dependsOn")
        if dependencies is None:
            dependencies = (
                [concrete[position - 1][2]]
                if collection == "stages" and position > 0 and not has_templates
                else []
            )
        if isinstance(dependencies, str):
            dependencies = [dependencies]
        graph[name] = set()
        for dependency in dependencies:
            if isinstance(dependency, str) and dependency in identifiers:
                graph[name].add(dependency)
            elif not has_templates and not _dynamic(dependency):
                checks.error(
                    "UNKNOWN_DEPENDENCY",
                    f"{location}.dependsOn",
                    "Dependency is not declared",
                )
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        checks.error("DEPENDENCY_CYCLE", path, "Dependency cycle detected")


def _jobs(jobs: list[dict[str, Any]], path: str, checks: Checks) -> None:
    checks.nonempty(jobs, path, "At least one job is required")
    _dependencies(jobs, "jobs", path, checks)
    for index, job in enumerate(jobs):
        location = f"{path}[{index}]"
        if "template" in job:
            checks.nonempty(
                job["template"], f"{location}.template", "Template path is required"
            )
            continue
        _common(job, location, checks)
        if "deployment" in job:
            if job["deployment"].lower() == "deploy":
                checks.error(
                    "INVALID_ID",
                    f"{location}.deployment",
                    "Deploy is a reserved keyword",
                )
            _deployment(job, location, checks)
        else:
            _matrix(job.get("strategy") or {}, f"{location}.strategy", checks)
            _steps(job.get("steps") or [], f"{location}.steps", checks)


def _resources(data: dict[str, Any], checks: Checks) -> None:
    resources = data.get("resources") or {}
    required = {
        "repositories": ("repository", "type", "name"),
        "pipelines": ("pipeline", "source"),
        "containers": ("container",),
        "builds": ("build", "type", "connection", "source"),
        "packages": ("package", "type", "connection", "name"),
        "webhooks": ("webhook", "connection"),
    }
    for collection, fields in required.items():
        seen: set[str] = set()
        for index, resource in enumerate(resources.get(collection) or []):
            path = f"resources.{collection}[{index}]"
            alias = resource[fields[0]]
            checks.identifier(alias, r"[-_A-Za-z0-9]+", f"{path}.{fields[0]}")
            checks.unique(alias, seen, f"{path}.{fields[0]}")
            for field in fields[1:]:
                checks.nonempty(
                    resource.get(field), f"{path}.{field}", "Resource value is required"
                )
            if collection == "containers":
                fields_to_check = (
                    ("azureSubscription", "resourceGroup", "registry", "repository")
                    if str(resource.get("type", "")).lower() == "acr"
                    else ("image",)
                )
                for field in fields_to_check:
                    checks.nonempty(
                        resource.get(field),
                        f"{path}.{field}",
                        "Container resource value is required",
                    )
            if collection == "repositories":
                kind = resource.get("type")
                if kind != "git":
                    checks.nonempty(
                        resource.get("endpoint"),
                        f"{path}.endpoint",
                        "External repository service connection is required",
                    )
                    if resource.get("trigger") not in (None, "none"):
                        checks.error(
                            "INVALID_VALUE",
                            f"{path}.trigger",
                            "Repository triggers require Azure Repos Git",
                        )
                name = resource.get("name", "")
                ref = resource.get("ref", "")
                if any(token in name for token in ("$(", "${{", "$[")):
                    checks.error(
                        "INVALID_VALUE",
                        f"{path}.name",
                        "Repository name cannot contain expressions",
                    )
                if "$(" in ref or "$[" in ref:
                    checks.error(
                        "INVALID_VALUE",
                        f"{path}.ref",
                        "Repository ref supports template expressions, not runtime variables",
                    )
            if collection == "webhooks":
                for filter_index, item in enumerate(resource.get("filters") or []):
                    checks.nonempty(
                        item.get("path"),
                        f"{path}.filters[{filter_index}].path",
                        "Webhook filter path is required",
                    )
    # Do not assume aliases in an external template are locally declared.
    if "extends" in data:
        return
    from .azure_structure import walk_nodes

    aliases = {
        key: {resource[fields[0]] for resource in resources.get(key) or []}
        for key, fields in required.items()
    }
    for path, node in walk_nodes(data):
        for index, step in enumerate(node.get("steps") or []):
            prefix = f"{path}." if path else ""
            for field, collection in (
                ("downloadBuild", "builds"),
                ("getPackage", "packages"),
            ):
                value = step.get(field)
                if value and value not in aliases[collection] and not _dynamic(value):
                    checks.error(
                        "UNKNOWN_RESOURCE",
                        f"{prefix}steps[{index}].{field}",
                        "Resource alias is not declared",
                    )


def validate_azure(data: dict[str, Any], checks: Checks) -> None:
    """Validate concrete YAML structure; do not expand remote templates."""
    _common(data, "", checks)
    _resources(data, checks)
    layouts = [key for key in ("jobs", "stages", "steps", "extends") if key in data]
    if len(layouts) != 1:
        checks.error("LAYOUT_CONFLICT", "$", "Choose jobs, stages, steps or extends")
    if "jobs" in data:
        _jobs(data["jobs"], "jobs", checks)
    if "stages" in data:
        stages = data["stages"]
        checks.nonempty(stages, "stages", "At least one stage is required")
        _dependencies(stages, "stages", "stages", checks)
        for index, stage in enumerate(stages):
            location = f"stages[{index}]"
            if "template" in stage:
                checks.nonempty(
                    stage["template"],
                    f"{location}.template",
                    "Template path is required",
                )
                continue
            _common(stage, location, checks)
            _jobs(stage.get("jobs") or [], f"{location}.jobs", checks)
    if "steps" in data:
        _steps(data["steps"], "steps", checks)
    if "extends" in data:
        checks.nonempty(
            data["extends"].get("template"),
            "extends.template",
            "Template path is required",
        )
