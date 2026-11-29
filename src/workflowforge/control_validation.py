"""Validate job and step execution controls using native expression contexts."""

import math
from typing import Any

from .expressions import (
    EARLY_CONTEXTS,
    JOB_CONTEXTS,
    STATUS_FUNCTIONS,
    STEP_CONTEXTS,
    validate_expression,
)

_HASH = frozenset({"hashfiles"})


def _boolean(
    value: Any, path: str, contexts: frozenset[str], functions: frozenset[str]
) -> list[str]:
    if type(value) is bool:
        return []
    return validate_expression(
        value, path, contexts=contexts, functions=functions, mode="expression"
    )


def _integer(
    value: Any,
    path: str,
    contexts: frozenset[str],
    functions: frozenset[str],
    *,
    maximum: int | None = None,
) -> list[str]:
    if type(value) is int:
        if value <= 0 or (maximum is not None and value > maximum):
            limit = (
                f" between 1 and {maximum}"
                if maximum is not None
                else " greater than zero"
            )
            return [f"{path} must be an integer{limit}"]
        return []
    if not isinstance(value, str):
        return [f"{path} must be a positive integer or expression"]
    return validate_expression(
        value, path, contexts=contexts, functions=functions, mode="expression"
    )


def _scalar_mapping(value: Any, path: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{path} must be a scalar mapping"]
    errors = []
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip():
            errors.append(f"{path} requires nonempty string keys")
        elif isinstance(item, str):
            errors.extend(
                validate_expression(
                    item, f"{path}.{key}", contexts=STEP_CONTEXTS, functions=_HASH
                )
            )
        elif type(item) not in (int, bool) and not (
            type(item) is float and math.isfinite(item)
        ):
            errors.append(f"{path}.{key} must be a finite scalar")
    return errors


def validate_job_controls(job: dict[str, Any], path: str) -> list[str]:
    """Check execution conditions and controls before scheduling a job."""
    errors = []
    if "if" in job:
        errors.extend(
            validate_expression(
                job["if"],
                f"{path}.if",
                contexts=EARLY_CONTEXTS,
                functions=STATUS_FUNCTIONS,
                mode="condition",
            )
        )
    if "continue-on-error" in job:
        errors.extend(
            _boolean(
                job["continue-on-error"],
                f"{path}.continue-on-error",
                JOB_CONTEXTS,
                frozenset(),
            )
        )
    if "timeout-minutes" in job:
        # The actual job execution limit is runner-dependent; 360 is the default,
        # not a universal maximum for self-hosted runners.
        errors.extend(
            _integer(
                job["timeout-minutes"],
                f"{path}.timeout-minutes",
                JOB_CONTEXTS,
                frozenset(),
            )
        )
    if "strategy" in job:
        strategy = job["strategy"]
        if not isinstance(strategy, dict):
            errors.append(f"{path}.strategy must be a mapping")
        else:
            if set(strategy) - {"matrix", "fail-fast", "max-parallel"}:
                errors.append(f"{path}.strategy contains unsupported fields")
            if "matrix" in strategy:
                matrix = strategy["matrix"]
                if isinstance(matrix, str):
                    findings = validate_expression(
                        matrix,
                        f"{path}.strategy.matrix",
                        contexts=EARLY_CONTEXTS,
                        mode="expression",
                    )
                    if findings:
                        errors.append(
                            f"{path}.strategy.matrix must be a mapping or valid expression"
                        )
                        errors.extend(findings)
                elif not isinstance(matrix, dict):
                    errors.append(
                        f"{path}.strategy.matrix must be a mapping or expression"
                    )
            if "fail-fast" in strategy:
                errors.extend(
                    _boolean(
                        strategy["fail-fast"],
                        f"{path}.strategy.fail-fast",
                        EARLY_CONTEXTS,
                        frozenset(),
                    )
                )
            if "max-parallel" in strategy:
                errors.extend(
                    _integer(
                        strategy["max-parallel"],
                        f"{path}.strategy.max-parallel",
                        EARLY_CONTEXTS,
                        frozenset(),
                    )
                )
    return errors


def validate_step_controls(step: dict[str, Any], path: str) -> list[str]:
    """Validate native step controls and documented field-specific contexts."""
    errors = []
    if "if" in step:
        errors.extend(
            validate_expression(
                step["if"],
                f"{path}.if",
                contexts=STEP_CONTEXTS - {"secrets"},
                functions=STATUS_FUNCTIONS | _HASH,
                mode="condition",
            )
        )
    if "continue-on-error" in step:
        errors.extend(
            _boolean(
                step["continue-on-error"],
                f"{path}.continue-on-error",
                STEP_CONTEXTS,
                _HASH,
            )
        )
    if "timeout-minutes" in step:
        errors.extend(
            _integer(
                step["timeout-minutes"],
                f"{path}.timeout-minutes",
                STEP_CONTEXTS,
                _HASH,
                maximum=360,
            )
        )
    if "run" in step and "uses" in step:
        errors.append(f"{path} cannot combine run and uses")
    if "uses" in step:
        uses = step["uses"]
        if not isinstance(uses, str) or not uses.strip() or "${{" in uses:
            errors.append(f"{path}.uses must be a literal action reference")
        if {"shell", "working-directory"} & step.keys():
            errors.append(f"{path} run-only settings cannot be used with an action")
    if "with" in step and "uses" not in step:
        errors.append(f"{path}.with requires an action reference")
    for field in ("run", "name", "working-directory"):
        if field in step:
            errors.extend(
                validate_expression(
                    step[field],
                    f"{path}.{field}",
                    contexts=STEP_CONTEXTS,
                    functions=_HASH,
                )
            )
    for field in ("env", "with"):
        if field in step:
            errors.extend(_scalar_mapping(step[field], f"{path}.{field}"))
    if "shell" in step and (
        not isinstance(step["shell"], str)
        or not step["shell"].strip()
        or "${{" in step["shell"]
    ):
        errors.append(f"{path}.shell must be a nonempty literal string")
    return errors
