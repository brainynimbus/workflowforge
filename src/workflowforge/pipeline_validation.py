"""Common offline validation contracts and provider-specific checks."""

from collections.abc import Callable
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import re
from typing import Any, Literal

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .codebuild_validation import validate_codebuild_extensions
from .pinning import capture_pinning_diagnostics
from .schema_validation import validate_github_actions_schema
from .security import capture_security_diagnostics
from .validation import ValidationError

Severity = Literal["error", "warning"]
Provider = Literal["github", "azure", "codebuild", "jenkins"]


@dataclass(frozen=True)
class Diagnostic:
    """A machine-readable validation finding."""

    code: str
    severity: Severity
    location: str
    message: str

    def __str__(self) -> str:
        return f"{self.code} [{self.severity}] {self.location}: {self.message}"


@dataclass(frozen=True)
class ValidationResult:
    """Validation errors and advisory findings for one pipeline."""

    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(item for item in self.diagnostics if item.severity == "error")

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(item for item in self.diagnostics if item.severity == "warning")

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def require_valid(self, *, include_warnings: bool = False) -> None:
        """Raise before writing output if the selected policy fails."""
        findings = self.diagnostics if include_warnings else self.errors
        if findings:
            raise ValidationError("\n".join(map(str, findings)))


class _Checks:
    def __init__(self) -> None:
        self.items: list[Diagnostic] = []

    def error(self, code: str, location: str, message: str) -> None:
        self.items.append(Diagnostic(code, "error", location, message))

    def nonempty(self, value: Any, location: str, message: str) -> None:
        if not value or isinstance(value, str) and not value.strip():
            self.error("REQUIRED", location, message)

    def unique(self, value: str, seen: set[str], location: str) -> None:
        if value in seen:
            self.error("DUPLICATE_ID", location, "Identifier must be unique")
        seen.add(value)

    def identifier(self, value: str, pattern: str, location: str) -> None:
        if not re.fullmatch(pattern, value):
            self.error("INVALID_ID", location, "Invalid identifier")

    def positive(self, value: Any, location: str) -> None:
        # String expressions are validated by the provider schema. Retain the
        # existing structured location for invalid literal numeric controls.
        if (
            value is not None
            and not isinstance(value, str)
            and (type(value) is not int or value <= 0)
        ):
            self.error("INVALID_VALUE", location, "Value must be a positive integer")


def _github(data: dict[str, Any], checks: _Checks) -> None:
    for error in validate_github_actions_schema(data):
        checks.error("GITHUB_SCHEMA", "$", error)
    checks.nonempty(data.get("name"), "name", "Workflow name is required")
    checks.nonempty(data.get("on"), "on", "At least one trigger is required")
    jobs = data.get("jobs", {})
    if not isinstance(jobs, dict):
        return
    checks.nonempty(jobs, "jobs", "At least one job is required")
    graph: dict[str, set[str]] = {}
    for name, job in jobs.items():
        path = f"jobs.{name}"
        checks.identifier(name, r"[A-Za-z_][A-Za-z0-9_-]*", path)
        if not isinstance(job, dict):
            continue
        graph[name] = set()
        dependencies = job.get("needs") or []
        if isinstance(dependencies, str):
            dependencies = [dependencies]
        for dependency in dependencies:
            if dependency not in jobs:
                checks.error(
                    "UNKNOWN_DEPENDENCY", f"{path}.needs", f"Unknown job: {dependency}"
                )
            else:
                graph[name].add(dependency)
        checks.positive(job.get("timeout-minutes"), f"{path}.timeout-minutes")
        checks.positive(
            (job.get("strategy") or {}).get("max-parallel"),
            f"{path}.strategy.max-parallel",
        )
        if "uses" not in job:
            checks.nonempty(job.get("runs-on"), f"{path}.runs-on", "Runner is required")
            checks.nonempty(
                job.get("steps"), f"{path}.steps", "At least one step is required"
            )
        seen: set[str] = set()
        for index, step in enumerate(job.get("steps") or []):
            if not isinstance(step, dict):
                continue
            location = f"{path}.steps[{index}]"
            if "id" in step:
                checks.identifier(
                    step["id"], r"[A-Za-z_][A-Za-z0-9_-]*", f"{location}.id"
                )
                checks.unique(step["id"], seen, f"{location}.id")
            for field in ("run", "uses"):
                if field in step:
                    checks.nonempty(
                        step[field], f"{location}.{field}", "Step value is required"
                    )
            checks.positive(step.get("timeout-minutes"), f"{location}.timeout-minutes")
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        checks.error("DEPENDENCY_CYCLE", "jobs", " -> ".join(error.args[1]))


def _azure(data: dict[str, Any], checks: _Checks) -> None:
    jobs = data.get("jobs", [])
    checks.nonempty(jobs, "jobs", "At least one job is required")
    names: set[str] = set()
    for index, job in enumerate(jobs):
        path = f"jobs[{index}]"
        checks.identifier(job["job"], r"[A-Za-z_][A-Za-z0-9_]*", f"{path}.job")
        checks.unique(job["job"], names, f"{path}.job")
        checks.nonempty(
            job["pool"]["vmImage"], f"{path}.pool.vmImage", "VM image is required"
        )
        for name in (job.get("strategy") or {}).get("matrix", {}):
            checks.identifier(
                name, r"[A-Za-z][A-Za-z0-9_]{0,99}", f"{path}.strategy.matrix.{name}"
            )
        checks.nonempty(job["steps"], f"{path}.steps", "At least one step is required")
        for step_index, step in enumerate(job["steps"]):
            location = f"{path}.steps[{step_index}]"
            for field in ("script", "task"):
                if field in step:
                    checks.nonempty(
                        step[field], f"{location}.{field}", "Step value is required"
                    )


def _codebuild(data: dict[str, Any], checks: _Checks) -> None:
    for location, message in validate_codebuild_extensions(data):
        checks.error("CODEBUILD_SCHEMA", location, message)
    if str(data.get("version")) not in ("0.1", "0.2"):
        checks.error(
            "INVALID_VERSION", "version", "Expected buildspec version 0.1 or 0.2"
        )
    phases = data.get("phases", {})
    checks.nonempty(phases, "phases", "At least one nonempty phase is required")
    for phase, config in phases.items():
        for field in ("commands", "finally"):
            for index, command in enumerate(config.get(field, [])):
                checks.nonempty(
                    command,
                    f"phases.{phase}.{field}[{index}]",
                    "Command must not be empty",
                )
    if "artifacts" in data:
        checks.nonempty(
            data["artifacts"].get("files"),
            "artifacts.files",
            "Artifact files are required",
        )
    if "cache" in data:
        checks.nonempty(
            data["cache"].get("paths"), "cache.paths", "Cache paths are required"
        )


def _jenkins(data: dict[str, Any], checks: _Checks) -> None:
    agent = data["agent"]
    if sum(bool(agent.get(key)) for key in ("any", "label", "docker")) > 1:
        checks.error("AGENT_CONFLICT", "agent", "Choose one agent configuration")
    stages = data["stages"]
    checks.nonempty(stages, "stages", "At least one stage is required")
    seen: set[str] = set()
    for index, stage in enumerate(stages):
        path = f"stages[{index}]"
        checks.nonempty(stage["name"], f"{path}.name", "Stage name is required")
        checks.unique(stage["name"], seen, f"{path}.name")
        if stage.get("parallel"):
            if stage.get("steps"):
                checks.error("STAGE_CONFLICT", path, "Choose steps or parallel stages")
            for name, child in stage["parallel"].items():
                location = f"{path}.parallel.{name}"
                checks.nonempty(name, location, "Parallel stage name is required")
                if child.get("parallel") or child.get("when"):
                    checks.error(
                        "UNSUPPORTED_STAGE",
                        location,
                        "Nested parallel stages and parallel when conditions are not rendered",
                    )
                checks.nonempty(
                    child["steps"], f"{location}.steps", "At least one step is required"
                )
                for step_index, step in enumerate(child["steps"]):
                    checks.nonempty(
                        step,
                        f"{location}.steps[{step_index}]",
                        "Step must not be empty",
                    )
        else:
            checks.nonempty(
                stage["steps"], f"{path}.steps", "At least one step is required"
            )
            for step_index, step in enumerate(stage["steps"]):
                checks.nonempty(
                    step, f"{path}.steps[{step_index}]", "Step must not be empty"
                )
    seen.clear()
    for index, parameter in enumerate(data.get("parameters") or []):
        location = f"parameters[{index}]"
        for field in ("name", "type"):
            value = parameter.get(field)
            if not isinstance(value, str) or not value.strip():
                checks.error(
                    "REQUIRED", f"{location}.{field}", "Parameter field is required"
                )
        name = parameter.get("name")
        if isinstance(name, str):
            checks.unique(name, seen, f"{location}.name")


def render_validated(
    provider: Provider,
    renderer: Callable[[], str],
    *,
    model_data: dict[str, Any] | None = None,
) -> tuple[str, ValidationResult]:
    """Render once, collect pinning diagnostics, and check provider structure."""
    checks = _Checks()
    # Jenkins validation needs the model because Jenkinsfile is not YAML.
    if provider == "jenkins":
        _jenkins(model_data or {}, checks)
    try:
        with (
            capture_pinning_diagnostics() as pinning,
            capture_security_diagnostics() as security,
        ):
            content = renderer()
    except (KeyError, ValueError, TypeError, YAMLError) as error:
        checks.error(
            "RENDER_ERROR", "$", f"Unable to render pipeline ({type(error).__name__})"
        )
        return "", ValidationResult(tuple(checks.items))
    for location, message in dict.fromkeys(pinning):
        checks.items.append(
            Diagnostic("UNPINNED_REFERENCE", "warning", location, message)
        )
    for finding in security:
        checks.items.append(
            Diagnostic(finding.code, "warning", finding.location, finding.message)
        )
    if provider != "jenkins":
        try:
            data = YAML(typ="safe").load(content)
        except YAMLError:
            checks.error("YAML_SYNTAX", "$", "Generated YAML cannot be parsed")
        else:
            if not isinstance(data, dict):
                checks.error("YAML_STRUCTURE", "$", "Expected a YAML mapping")
            else:
                validators = {
                    "github": _github,
                    "azure": _azure,
                    "codebuild": _codebuild,
                }
                validators[provider](data, checks)
    return content, ValidationResult(tuple(checks.items))
