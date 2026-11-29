"""Offline structural checks for Declarative Pipeline configuration."""

from typing import Any, Protocol


class Checks(Protocol):
    def error(self, code: str, location: str, message: str) -> None: ...
    def nonempty(self, value: Any, location: str, message: str) -> None: ...
    def unique(self, value: str, seen: set[str], location: str) -> None: ...
    def identifier(self, value: str, pattern: str, location: str) -> None: ...


_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_POST = {
    "always",
    "changed",
    "fixed",
    "regression",
    "aborted",
    "failure",
    "success",
    "unstable",
    "unsuccessful",
    "cleanup",
}
_STAGE_OPTIONS = {"timeout", "retry", "skip_default_checkout", "timestamps"}
_CONDITIONS: dict[str, tuple[set[str], set[str]]] = {
    "branch": ({"pattern"}, {"comparator"}),
    "tag": ({"pattern"}, {"comparator"}),
    "changelog": ({"pattern"}, set()),
    "changeset": ({"pattern"}, {"comparator", "caseSensitive"}),
    "changeRequest": (
        set(),
        {
            "id",
            "target",
            "branch",
            "fork",
            "url",
            "title",
            "author",
            "authorDisplayName",
            "authorEmail",
            "comparator",
        },
    ),
    "environment": ({"name", "value"}, set()),
    "equals": ({"expected", "actual"}, set()),
    "triggeredBy": ({"cause"}, {"detail"}),
    "buildingTag": (set(), set()),
}


def _agent(agent: dict[str, Any], path: str, checks: Checks, stage: bool) -> None:
    modes = [
        key
        for key in (
            "any",
            "none",
            "node",
            "docker",
            "label",
            "dockerfile",
            "kubernetes",
        )
        if agent.get(key) is not None and agent[key] is not False
    ]
    if len(modes) > 1:
        checks.error("AGENT_CONFLICT", path, "Choose one agent configuration")
    for key in ("label", "docker"):
        if isinstance(agent.get(key), str):
            checks.nonempty(agent[key], f"{path}.{key}", "Agent value is required")
    for key, required in (("node", "label"), ("docker", "image")):
        config = agent.get(key)
        if isinstance(config, dict):
            checks.nonempty(
                config.get(required),
                f"{path}.{key}.{required}",
                "Agent value is required",
            )
    for key in ("docker", "dockerfile"):
        config = agent.get(key)
        if isinstance(config, dict) and config.get("reuse_node") and not stage:
            checks.error(
                "INVALID_VALUE",
                f"{path}.{key}.reuse_node",
                "reuseNode is only effective at stage level",
            )
    if agent.get("dockerfile") is False:
        checks.error(
            "INVALID_VALUE",
            f"{path}.dockerfile",
            "Use dockerfile true or a configuration",
        )
    config = agent.get("kubernetes")
    if isinstance(config, dict):
        if sum(config.get(key) is not None for key in ("yaml", "yaml_file")) != 1:
            checks.error(
                "AGENT_CONFLICT", f"{path}.kubernetes", "Choose one pod YAML source"
            )
        for key in ("yaml", "yaml_file"):
            if config.get(key) is not None:
                checks.nonempty(
                    config[key],
                    f"{path}.kubernetes.{key}",
                    "Pod YAML source is required",
                )


def _parameters(parameters: list[dict[str, Any]], path: str, checks: Checks) -> None:
    seen: set[str] = set()
    for index, parameter in enumerate(parameters):
        location = f"{path}[{index}]"
        for field in ("name", "type"):
            value = parameter.get(field)
            if not isinstance(value, str) or not value.strip():
                checks.error(
                    "REQUIRED", f"{location}.{field}", "Parameter field is required"
                )
        name = parameter.get("name")
        if isinstance(name, str):
            checks.unique(name, seen, f"{location}.name")
        kind = parameter.get("type")
        if isinstance(kind, str):
            checks.identifier(kind, _IDENTIFIER, f"{location}.type")
        for key in parameter:
            checks.identifier(key, _IDENTIFIER, location)
        value = parameter.get("default_value", parameter.get("defaultValue"))
        choices = parameter.get("choices")
        if kind == "choice":
            if (
                not isinstance(choices, list)
                or not choices
                or any(not isinstance(c, str) for c in choices)
            ):
                checks.error(
                    "INVALID_VALUE",
                    f"{location}.choices",
                    "Choice requires a nonempty list of strings",
                )
            if value is not None:
                checks.error(
                    "INVALID_VALUE",
                    f"{location}.default_value",
                    "Choice defaults to its first entry",
                )
        elif choices is not None:
            checks.error(
                "INVALID_VALUE",
                f"{location}.choices",
                "Choices are only valid for choice parameters",
            )
        if kind == "booleanParam" and value is not None and type(value) is not bool:
            checks.error(
                "INVALID_VALUE",
                f"{location}.default_value",
                "Boolean default must be boolean",
            )
        if (
            kind in ("string", "text", "password")
            and value is not None
            and not isinstance(value, str)
        ):
            checks.error(
                "INVALID_VALUE", f"{location}.default_value", "Default must be a string"
            )
        if parameter.get("trim") is not None and kind != "string":
            checks.error(
                "INVALID_VALUE",
                f"{location}.trim",
                "Trim is only valid for string parameters",
            )


def _condition(condition: dict[str, Any], path: str, checks: Checks) -> None:
    kind = condition["kind"]
    children = condition.get("children")
    args = condition.get("arguments")
    value = condition.get("value")
    if kind in ("allOf", "anyOf", "not"):
        if not children or (kind == "not" and len(children) != 1):
            checks.error(
                "INVALID_VALUE", path, "Composite condition has an invalid child count"
            )
        if args is not None or value is not None:
            checks.error(
                "INVALID_VALUE", path, "Composite condition accepts only children"
            )
        for index, child in enumerate(children or []):
            _condition(child, f"{path}.children[{index}]", checks)
        return
    if children is not None:
        checks.error("INVALID_VALUE", path, "Leaf condition cannot contain children")
    if args is not None and value is not None:
        checks.error("INVALID_VALUE", path, "Choose a literal value or named arguments")
    if kind == "expression":
        checks.nonempty(value, path, "Expression must not be empty")
        if args is not None:
            checks.error(
                "INVALID_VALUE", path, "Expression does not accept named arguments"
            )
        return
    required, optional = _CONDITIONS[kind]
    if args is not None:
        if not required <= args.keys() or not args.keys() <= required | optional:
            checks.error("INVALID_VALUE", path, "Invalid named condition arguments")
        if args.get("comparator") not in (None, "EQUALS", "GLOB", "REGEXP"):
            checks.error("INVALID_VALUE", f"{path}.comparator", "Unknown comparator")
    elif kind in ("branch", "changelog", "changeset", "triggeredBy"):
        checks.nonempty(value, path, "Condition value is required")
    elif kind == "tag":
        if value is None:
            checks.error(
                "INVALID_VALUE",
                path,
                "Tag pattern is required; an empty string matches any tag",
            )
    elif value is not None or required:
        checks.error(
            "INVALID_VALUE", path, "Condition requires its native argument form"
        )


def _steps(steps: list[str], path: str, checks: Checks) -> None:
    checks.nonempty(steps, path, "At least one step is required")
    for index, step in enumerate(steps):
        checks.nonempty(step, f"{path}[{index}]", "Step must not be empty")


def _directives(data: dict[str, Any], path: str, checks: Checks, stage: bool) -> None:
    prefix = f"{path}." if path else ""
    if data.get("agent") is not None:
        _agent(data["agent"], f"{prefix}agent", checks, stage)
    for key in data.get("environment") or {}:
        checks.identifier(key, _IDENTIFIER, f"{prefix}environment")
    for key in data.get("tools") or {}:
        checks.identifier(key, _IDENTIFIER, f"{prefix}tools")
    for condition, steps in (data.get("post") or {}).items():
        if condition not in _POST:
            checks.error("INVALID_VALUE", f"{prefix}post", "Unknown post condition")
        _steps(steps, f"{prefix}post.{condition}", checks)
    options = data.get("options")
    if isinstance(options, dict):
        if stage and any(
            value is not None
            for key, value in options.items()
            if key not in _STAGE_OPTIONS
        ):
            checks.error(
                "INVALID_VALUE",
                f"{prefix}options",
                "Pipeline-only option used at stage level",
            )
        if options.get("abort_previous") is not None and not options.get(
            "disable_concurrent_builds"
        ):
            checks.error(
                "INVALID_VALUE",
                f"{prefix}options.abort_previous",
                "Requires disableConcurrentBuilds",
            )
    when = data.get("when")
    if isinstance(when, dict):
        conditions = when.get("conditions") or []
        checks.nonempty(
            conditions, f"{prefix}when", "At least one condition is required"
        )
        for index, condition in enumerate(conditions):
            _condition(condition, f"{prefix}when.conditions[{index}]", checks)
    elif when is not None:
        checks.nonempty(when, f"{prefix}when", "Condition is required")
    if data.get("input") is not None:
        checks.nonempty(
            data["input"].get("message"),
            f"{prefix}input.message",
            "Input message is required",
        )
        _parameters(
            data["input"].get("parameters") or [], f"{prefix}input.parameters", checks
        )


def _matrix(matrix: dict[str, Any], path: str, checks: Checks) -> None:
    _directives(matrix, path, checks, True)
    axes: dict[str, set[str]] = {}
    checks.nonempty(matrix["axes"], f"{path}.axes", "At least one axis is required")
    seen: set[str] = set()
    for index, axis in enumerate(matrix["axes"]):
        location = f"{path}.axes[{index}]"
        name, values = axis["name"], axis["values"]
        checks.identifier(name, _IDENTIFIER, f"{location}.name")
        checks.unique(name, seen, f"{location}.name")
        checks.nonempty(values, f"{location}.values", "Axis values are required")
        if len(set(values)) != len(values):
            checks.error(
                "DUPLICATE_ID", f"{location}.values", "Axis values must be unique"
            )
        axes[name] = set(values)
    for index, exclude in enumerate(matrix.get("excludes") or []):
        location = f"{path}.excludes[{index}]"
        checks.nonempty(exclude["axes"], location, "Exclusion requires an axis")
        names: set[str] = set()
        for axis in exclude["axes"]:
            name = axis["name"]
            checks.unique(name, names, location)
            values, not_values = axis.get("values"), axis.get("not_values")
            if (values is None) == (not_values is None):
                checks.error("INVALID_VALUE", location, "Choose values or notValues")
            selected = values if values is not None else not_values
            if name not in axes or not selected or not set(selected) <= axes[name]:
                checks.error(
                    "INVALID_VALUE",
                    location,
                    "Exclusion must reference declared axis values",
                )
    _stages(matrix["stages"], f"{path}.stages", checks, True)


def _stage(
    stage: dict[str, Any], path: str, checks: Checks, nested_parallel: bool
) -> None:
    _directives(stage, path, checks, True)
    modes = [
        key for key in ("stages", "parallel", "matrix") if stage.get(key) is not None
    ]
    if stage.get("steps"):
        modes.append("steps")
    if len(modes) > 1:
        checks.error("STAGE_CONFLICT", path, "Choose exactly one stage body")
    if nested_parallel and any(key in modes for key in ("parallel", "matrix")):
        checks.error(
            "UNSUPPORTED_STAGE",
            path,
            "Parallel or matrix blocks cannot be nested inside parallel or matrix",
        )
    if stage.get("fail_fast") is not None and not any(
        key in modes for key in ("parallel", "matrix")
    ):
        checks.error(
            "INVALID_VALUE", f"{path}.fail_fast", "failFast requires parallel or matrix"
        )
    if stage.get("steps") or not modes:
        _steps(stage.get("steps") or [], f"{path}.steps", checks)
    if stage.get("stages") is not None:
        _stages(stage["stages"], f"{path}.stages", checks, nested_parallel)
    if stage.get("parallel") is not None:
        checks.nonempty(
            stage["parallel"],
            f"{path}.parallel",
            "At least one parallel stage is required",
        )
        for name, child in stage["parallel"].items():
            location = f"{path}.parallel.{name}"
            checks.nonempty(name, location, "Parallel stage name is required")
            _stage(child, location, checks, True)
    if stage.get("matrix") is not None:
        _matrix(stage["matrix"], f"{path}.matrix", checks)


def _stages(
    stages: list[dict[str, Any]],
    path: str,
    checks: Checks,
    nested_parallel: bool = False,
) -> None:
    checks.nonempty(stages, path, "At least one stage is required")
    seen: set[str] = set()
    for index, stage in enumerate(stages):
        location = f"{path}[{index}]"
        checks.nonempty(stage["name"], f"{location}.name", "Stage name is required")
        checks.unique(stage["name"], seen, f"{location}.name")
        _stage(stage, location, checks, nested_parallel)


def validate_jenkins(data: dict[str, Any], checks: Checks) -> None:
    """Check all supported stage shapes without executing Groovy."""
    _directives(data, "", checks, False)
    _stages(data["stages"], "stages", checks)
    _parameters(data.get("parameters") or [], "parameters", checks)
