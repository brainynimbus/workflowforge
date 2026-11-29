"""Offline checks for native GitHub Actions execution configuration."""

import math
import re
import shlex
from typing import Any

from .execution import TokenPermissions
from .reusable_workflows import expression_contexts, is_expression

_PERMISSION_NAMES = {
    field.alias or name for name, field in TokenPermissions.model_fields.items()
}
_JOB_CONTEXTS = {"github", "inputs", "vars", "needs", "strategy", "matrix"}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _list(value: Any, *, numeric: bool = False) -> bool:
    return isinstance(value, list) and all(
        _nonempty(item) or (numeric and type(item) is int and item > 0)
        for item in value
    )


def _env(value: Any, path: str, *, contexts: set[str]) -> list[str]:
    if not isinstance(value, dict):
        return [f"{path} must be a mapping"]
    errors = [
        f"{path}.{name} must be a finite scalar value"
        for name, item in value.items()
        if not _nonempty(name)
        or not (
            isinstance(item, (str, bool, int))
            or isinstance(item, float)
            and math.isfinite(item)
        )
    ]
    errors.extend(
        f"{path}.{name} contains an unsupported expression context"
        for name, item in value.items()
        if expression_contexts(item) - contexts
    )
    return errors


def _permissions(value: Any, path: str) -> list[str]:
    if value in ("read-all", "write-all"):
        return []
    if not isinstance(value, dict):
        return [f"{path} must be a permission mapping or read-all/write-all"]
    errors = []
    for key, access in value.items():
        allowed = {"read", "write", "none"}
        if key in ("id-token", "copilot-requests"):
            allowed.remove("read")
        elif key in ("models", "vulnerability-alerts"):
            allowed.remove("write")
        if (
            key not in _PERMISSION_NAMES
            or not isinstance(access, str)
            or access not in allowed
        ):
            errors.append(f"{path}.{key} has an unsupported permission or access level")
    return errors


def _defaults(value: Any, path: str, *, job: bool) -> list[str]:
    if not isinstance(value, dict) or set(value) != {"run"}:
        return [f"{path} must contain run defaults"]
    run = value["run"]
    if (
        not isinstance(run, dict)
        or not run
        or set(run) - {"shell", "working-directory"}
    ):
        return [f"{path}.run must define shell or working-directory"]
    errors = []
    for key, item in run.items():
        if not _nonempty(item):
            errors.append(f"{path}.run.{key} must be a nonempty string")
        elif not job and "${{" in item:
            errors.append(
                f"{path}.run.{key} cannot contain expressions at workflow level"
            )
        elif job and expression_contexts(item) - _JOB_CONTEXTS - {"env"}:
            errors.append(
                f"{path}.run.{key} contains an unsupported expression context"
            )
    return errors


def _runner(value: Any, path: str) -> list[str]:
    if _nonempty(value) or (_list(value) and value):
        runner_labels = value if isinstance(value, list) else [value]
        return [
            f"{path} contains an unsupported expression context"
            for label in runner_labels
            if expression_contexts(label) - _JOB_CONTEXTS
        ]
    if not isinstance(value, dict):
        return [f"{path} must be a runner name, nonempty list or selection mapping"]
    if not value or set(value) - {"group", "labels"}:
        return [f"{path} must contain group or labels"]
    errors = []
    if "group" in value and not _nonempty(value["group"]):
        errors.append(f"{path}.group must be a nonempty string")
    labels = value.get("labels")
    if "labels" in value and not (_nonempty(labels) or (_list(labels) and labels)):
        errors.append(f"{path}.labels must be a string or nonempty string list")
    for field in ("group", "labels"):
        item = value.get(field)
        items = item if isinstance(item, list) else [item]
        if any(expression_contexts(label) - _JOB_CONTEXTS for label in items):
            errors.append(f"{path}.{field} contains an unsupported expression context")
    return errors


def _snapshot(value: Any, path: str) -> list[str]:
    if _nonempty(value):
        return []
    if not isinstance(value, dict):
        return [f"{path} must be an image name or mapping"]
    errors = []
    if set(value) - {"image-name", "version", "if"}:
        errors.append(f"{path} contains unsupported fields")
    if not _nonempty(value.get("image-name")):
        errors.append(f"{path}.image-name must be a nonempty string")
    if "version" in value and (
        not isinstance(value["version"], str)
        or not re.fullmatch(r"[0-9]+\.\*", value["version"])
    ):
        errors.append(f"{path}.version must select a major version (for example 2.*)")
    if "if" in value and not _nonempty(value["if"]):
        errors.append(f"{path}.if must be a nonempty condition")
    return errors


def _environment(value: Any, path: str) -> list[str]:
    if _nonempty(value):
        return (
            [f"{path} contains an unsupported expression context"]
            if expression_contexts(value) - _JOB_CONTEXTS
            else []
        )
    if not isinstance(value, dict):
        return [f"{path} must be an environment name or mapping"]
    errors = []
    if set(value) - {"name", "url", "deployment"}:
        errors.append(f"{path} contains unsupported fields")
    if not _nonempty(value.get("name")):
        errors.append(f"{path}.name must be a nonempty string")
    if expression_contexts(value.get("name")) - _JOB_CONTEXTS:
        errors.append(f"{path}.name contains an unsupported expression context")
    if "url" in value:
        if not _nonempty(value["url"]):
            errors.append(f"{path}.url must be a nonempty string")
        elif (
            expression_contexts(value["url"])
            - _JOB_CONTEXTS
            - {"job", "runner", "env", "steps"}
        ):
            errors.append(f"{path}.url contains an unsupported expression context")
    if "deployment" in value:
        deployment = value["deployment"]
        if type(deployment) is not bool and not is_expression(deployment):
            errors.append(f"{path}.deployment must be a boolean or expression")
        elif expression_contexts(deployment) - _JOB_CONTEXTS:
            errors.append(
                f"{path}.deployment contains an unsupported expression context"
            )
    return errors


def _container(value: Any, path: str, *, service: bool) -> list[str]:
    if isinstance(value, str):
        if expression_contexts(value) - _JOB_CONTEXTS:
            return [f"{path}.image contains an unsupported expression context"]
        return (
            []
            if _nonempty(value) or (service and value == "")
            else [f"{path}.image must not be empty"]
        )
    if not isinstance(value, dict):
        return [f"{path} must be an image or mapping"]
    errors = []
    allowed = {"image", "credentials", "env", "ports", "volumes", "options"}
    if service:
        allowed |= {"command", "entrypoint"}
    if set(value) - allowed:
        errors.append(f"{path} contains unsupported fields")
    image = value.get("image")
    if not (_nonempty(image) or (service and image == "")):
        errors.append(f"{path}.image must be a string")
    elif expression_contexts(image) - _JOB_CONTEXTS:
        errors.append(f"{path}.image contains an unsupported expression context")
    if "credentials" in value:
        credentials = value["credentials"]
        if (
            not isinstance(credentials, dict)
            or set(credentials) != {"username", "password"}
            or not all(_nonempty(item) for item in credentials.values())
        ):
            errors.append(f"{path}.credentials requires username and password")
        elif any(
            expression_contexts(item) - _JOB_CONTEXTS - {"env", "secrets"}
            for item in credentials.values()
        ):
            errors.append(
                f"{path}.credentials contains an unsupported expression context"
            )
    if "env" in value:
        errors.extend(
            _env(
                value["env"],
                f"{path}.env",
                contexts=_JOB_CONTEXTS | {"job", "runner", "env", "secrets"},
            )
        )
    for field in ("ports", "volumes"):
        if field in value and not _list(value[field], numeric=field == "ports"):
            errors.append(f"{path}.{field} must contain valid scalar entries")
    if "options" in value:
        options = value["options"]
        if not isinstance(options, str):
            errors.append(f"{path}.options must be a string")
        else:
            try:
                tokens = shlex.split(options)
            except ValueError:
                errors.append(f"{path}.options contains invalid quoting")
            else:
                forbidden = {"--network"} if service else {"--network", "--entrypoint"}
                if any(token.split("=", 1)[0] in forbidden for token in tokens):
                    errors.append(
                        f"{path}.options contains an unsupported Docker option"
                    )
    for field in ("command", "entrypoint"):
        if field in value and not isinstance(value[field], str):
            errors.append(f"{path}.{field} must be a string")
    return errors


def validate_execution(
    config: dict[str, Any], path: str, *, job: bool = False
) -> list[str]:
    """Validate typed and legacy execution settings after serialization."""
    errors = []
    if "permissions" in config:
        errors.extend(_permissions(config["permissions"], f"{path}.permissions"))
    if "env" in config:
        errors.extend(
            _env(
                config["env"],
                f"{path}.env",
                contexts=(_JOB_CONTEXTS if job else {"github", "inputs", "vars"})
                | {"secrets"},
            )
        )
    if "defaults" in config:
        errors.extend(_defaults(config["defaults"], f"{path}.defaults", job=job))
    if job:
        for field, validator in (
            ("runs-on", _runner),
            ("snapshot", _snapshot),
            ("environment", _environment),
        ):
            if field in config:
                errors.extend(validator(config[field], f"{path}.{field}"))
        if "container" in config:
            errors.extend(
                _container(config["container"], f"{path}.container", service=False)
            )
        if "services" in config:
            services = config["services"]
            if not isinstance(services, dict):
                errors.append(f"{path}.services must be a mapping")
            else:
                for name, service in services.items():
                    errors.extend(
                        _container(service, f"{path}.services.{name}", service=True)
                    )
    return errors
