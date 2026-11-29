"""Offline validation for GitHub Actions reusable-workflow syntax."""

import math
import re
from typing import Any

from .expressions import validate_expression
from .reusable_workflows import (
    expression_contexts,
    is_expression,
    is_workflow_reference,
)

CALL_JOB_FIELDS = {
    "name",
    "uses",
    "with",
    "secrets",
    "strategy",
    "needs",
    "if",
    "concurrency",
    "permissions",
    "cache-mode",
}
_INPUT_TYPES: dict[str, type | tuple[type, ...]] = {
    "boolean": bool,
    "number": (int, float),
    "string": str,
}
_OUTPUT_REFERENCE = re.compile(r"\$\{\{\s*jobs\.([\w-]+)\.outputs\.([\w-]+)\s*\}\}")


def _scalar(value: Any) -> bool:
    return isinstance(value, (bool, int, str)) or (
        isinstance(value, float) and math.isfinite(value)
    )


def _input_default_matches(kind: str, value: Any) -> bool:
    return is_expression(value) or (
        _scalar(value)
        and isinstance(value, _INPUT_TYPES[kind])
        and not (kind == "number" and isinstance(value, bool))
    )


def _validate_contexts(value: Any, allowed: set[str], path: str) -> list[str]:
    forbidden = expression_contexts(value) - allowed
    if forbidden:
        return [
            f"{path} does not allow the {name} context" for name in sorted(forbidden)
        ]
    return (
        validate_expression(value, path, contexts=frozenset(allowed))
        if isinstance(value, str)
        else []
    )


def validate_call_trigger(call: Any, jobs: Any) -> list[str]:
    """Check declarations and statically identifiable job output references."""
    if call is None:
        return []
    if not isinstance(call, dict):
        return ["workflow_call must be a mapping"]
    errors = []
    if set(call) - {"inputs", "outputs", "secrets"}:
        errors.append("workflow_call contains unsupported fields")
    for section, allowed in (
        ("inputs", {"type", "description", "required", "default"}),
        ("secrets", {"description", "required"}),
        ("outputs", {"description", "value"}),
    ):
        declarations = call.get(section, {})
        if not isinstance(declarations, dict):
            errors.append(f"workflow_call.{section} must be a mapping")
            continue
        for name, declaration in declarations.items():
            path = f"workflow_call.{section}.{name}"
            if not isinstance(name, str) or not name.strip():
                errors.append(f"workflow_call.{section} requires nonempty identifiers")
            if not isinstance(declaration, dict):
                errors.append(f"{path} must be a mapping")
                continue
            if set(declaration) - allowed:
                errors.append(f"{path} contains unsupported fields")
            if "description" in declaration and not isinstance(
                declaration["description"], str
            ):
                errors.append(f"{path}.description must be a string")
            if "required" in declaration and type(declaration["required"]) is not bool:
                errors.append(f"{path}.required must be a boolean")
            if section == "inputs":
                kind = declaration.get("type")
                if not isinstance(kind, str) or kind not in _INPUT_TYPES:
                    errors.append(f"{path}.type must be boolean, number or string")
                elif "default" in declaration and not _input_default_matches(
                    kind, declaration["default"]
                ):
                    errors.append(f"{path}.default must match its input type")
                if "default" in declaration:
                    errors.extend(
                        _validate_contexts(
                            declaration["default"],
                            {"github", "inputs", "vars"},
                            f"{path}.default",
                        )
                    )
            elif section == "outputs":
                value = declaration.get("value")
                if not isinstance(value, str) or not is_expression(value):
                    errors.append(f"{path}.value must be an output expression")
                    continue
                errors.extend(
                    _validate_contexts(
                        value, {"github", "jobs", "vars", "inputs"}, f"{path}.value"
                    )
                )
                match = _OUTPUT_REFERENCE.fullmatch(value.strip())
                if match and isinstance(jobs, dict):
                    job_id, output_id = match.groups()
                    job = jobs.get(job_id)
                    if not isinstance(job, dict):
                        errors.append(f"{path}.value references an unknown job")
                    elif "uses" not in job:
                        outputs = job.get("outputs")
                        if not isinstance(outputs, dict) or output_id not in outputs:
                            errors.append(
                                f"{path}.value references an unknown job output"
                            )
    return errors


def validate_concurrency(
    config: Any, path: str, *, job_level: bool = False
) -> list[str]:
    """Validate literal concurrency groups and incompatible queue settings."""
    allowed = {"github", "inputs", "vars"}
    if job_level:
        allowed |= {"needs", "strategy", "matrix"}
    if isinstance(config, str):
        if not config.strip():
            return [f"{path} must not be empty"]
        return _validate_contexts(config, allowed, path)
    if not isinstance(config, dict):
        return [f"{path} must be a string or mapping"]
    errors = []
    if set(config) - {"group", "cancel-in-progress", "queue"}:
        errors.append(f"{path} contains unsupported fields")
    group = config.get("group")
    if not isinstance(group, str) or not group.strip():
        errors.append(f"{path}.group is required")
    errors.extend(_validate_contexts(group, allowed, f"{path}.group"))
    cancel = config.get("cancel-in-progress")
    if "cancel-in-progress" in config and not (
        type(cancel) is bool or is_expression(cancel)
    ):
        errors.append(f"{path}.cancel-in-progress must be a boolean or expression")
    errors.extend(_validate_contexts(cancel, allowed, f"{path}.cancel-in-progress"))
    if "queue" in config and config["queue"] not in ("single", "max"):
        errors.append(f"{path}.queue must be single or max")
    if config.get("queue") == "max" and cancel is True:
        errors.append(f"{path} cannot combine queue: max with cancel-in-progress: true")
    return errors


def validate_call_job(job: dict[str, Any], path: str) -> list[str]:
    """Validate call-specific keys without resolving external workflows."""
    errors = validate_cache_mode(job, path)
    if "uses" not in job:
        if "with" in job or "secrets" in job:
            errors.append(f"{path} requires uses for workflow inputs or secrets")
        return errors
    if set(job) - CALL_JOB_FIELDS:
        errors.append(
            f"{path} contains unsupported fields for a reusable workflow call"
        )
    if not is_workflow_reference(job["uses"]):
        errors.append(f"{path}.uses must be a literal reusable workflow file reference")
    if "with" in job:
        inputs = job["with"]
        if not isinstance(inputs, dict) or not all(
            isinstance(name, str) and name.strip() and _scalar(value)
            for name, value in inputs.items()
        ):
            errors.append(f"{path}.with must map input names to scalar values")
        else:
            for name, value in inputs.items():
                errors.extend(
                    _validate_contexts(
                        value,
                        {"github", "needs", "strategy", "matrix", "inputs", "vars"},
                        f"{path}.with.{name}",
                    )
                )
    if "secrets" in job:
        secrets = job["secrets"]
        if secrets != "inherit" and (
            not isinstance(secrets, dict)
            or not all(
                isinstance(name, str) and name.strip() and isinstance(value, str)
                for name, value in secrets.items()
            )
        ):
            errors.append(f"{path}.secrets must be a named string mapping or inherit")
        elif isinstance(secrets, dict):
            for name, value in secrets.items():
                errors.extend(
                    _validate_contexts(
                        value,
                        {
                            "github",
                            "needs",
                            "strategy",
                            "matrix",
                            "secrets",
                            "inputs",
                            "vars",
                        },
                        f"{path}.secrets.{name}",
                    )
                )
    return errors


def validate_cache_mode(config: dict[str, Any], path: str) -> list[str]:
    """Validate native cache-access modes on a job or workflow."""
    if "cache-mode" in config and config["cache-mode"] not in (
        "read",
        "write",
        "write-only",
        "none",
    ):
        return [f"{path}.cache-mode is invalid"]
    return []
