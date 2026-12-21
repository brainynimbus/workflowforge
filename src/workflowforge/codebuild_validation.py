"""Offline validation of CodeBuild buildspec extensions."""

import re
from graphlib import CycleError, TopologicalSorter
from typing import Any, Literal, get_args

ReportFormat = Literal[
    "CUCUMBERJSON",
    "JUNITXML",
    "NUNITXML",
    "NUNIT3XML",
    "TESTNGXML",
    "VISUALSTUDIOTRX",
    "CLOVERXML",
    "COBERTURAXML",
    "JACOCOXML",
    "SIMPLECOV",
]


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _strings(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(_text(v) for v in value)


def validate_codebuild_extensions(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Validate batch topology, secondary artifacts, reports and proxy fields."""
    errors: list[tuple[str, str]] = []

    def error(path: str, message: str) -> None:
        errors.append((path, message))

    legacy = str(data.get("version")) == "0.1"
    env_key = "environment_variables" if legacy else "env"
    wrong_env_key = "env" if legacy else "environment_variables"
    variables_key = "plaintext" if legacy else "variables"
    wrong_variables_key = "variables" if legacy else "plaintext"
    if wrong_env_key in data:
        error(wrong_env_key, f"Use {env_key} for this buildspec version")
    env = data.get(env_key, {})
    if not isinstance(env, dict):
        error(env_key, "Environment must be a mapping")
    else:
        if wrong_variables_key in env:
            error(
                f"{env_key}.{wrong_variables_key}",
                f"Use {variables_key} for this buildspec version",
            )
        if variables_key in env:
            variables = env[variables_key]
            if not isinstance(variables, dict) or any(
                not _text(name) or not isinstance(value, str)
                for name, value in variables.items()
            ):
                error(
                    f"{env_key}.{variables_key}",
                    "Expected a mapping of names to strings",
                )
        if "shell" in env and env["shell"] not in (
            "bash",
            "/bin/sh",
            "powershell.exe",
            "cmd.exe",
        ):
            error(f"{env_key}.shell", "Unsupported CodeBuild shell")
    for phase, config in data.get("phases", {}).items():
        path = f"phases.{phase}"
        if (phase != "install" or "commands" in config) and not _strings(
            config.get("commands")
        ):
            error(f"{path}.commands", "Phase commands must be a nonempty string list")
        if phase != "install" and "runtime-versions" in config:
            error(
                f"{path}.runtime-versions",
                "Runtime versions belong to the install phase",
            )
        if "runtime-versions" in config:
            runtimes = config["runtime-versions"]
            if not runtimes or any(
                not _text(runtime) or not _text(version)
                for runtime, version in runtimes.items()
            ):
                error(
                    f"{path}.runtime-versions",
                    "Specify at least one named runtime version",
                )
        if "on-failure" in config:
            action = config["on-failure"]
            if action.upper() not in ("ABORT", "CONTINUE", "RETRY"):
                match = re.fullmatch(r"RETRY-(.+)", action, re.IGNORECASE | re.DOTALL)
                if not match:
                    error(f"{path}.on-failure", "Unsupported phase failure action")
                else:
                    count = match.group(1).split("-", 1)[0]
                    if count.isdecimal() and (len(count) > 3 or int(count) > 100):
                        error(
                            f"{path}.on-failure",
                            "Retry count must be between 0 and 100",
                        )
    cache = data.get("cache", {})
    if "action" in cache and cache["action"] not in ("restore", "save"):
        error("cache.action", "Expected restore or save")
    if len(cache.get("fallback-keys", [])) > 5:
        error("cache.fallback-keys", "At most five fallback keys are supported")
    if "artifacts" in data and not _strings(data["artifacts"].get("files")):
        error("artifacts.files", "Artifact files must be a nonempty string list")

    for name, report in data.get("reports", {}).items():
        path = f"reports.{name}"
        if not _text(name) or not isinstance(report, dict):
            error(path, "Report group must be a named mapping")
            continue
        if set(report) - {"files", "base-directory", "discard-paths", "file-format"}:
            error(path, "Unsupported report fields")
        if not _strings(report.get("files")):
            error(f"{path}.files", "Report files must be a nonempty string list")
        if "file-format" in report and (
            not isinstance(report["file-format"], str)
            or report["file-format"].upper() not in get_args(ReportFormat)
        ):
            error(f"{path}.file-format", "Unsupported report format")
        if "base-directory" in report and not _text(report["base-directory"]):
            error(f"{path}.base-directory", "Expected a directory")
        if "discard-paths" in report and not (
            type(report["discard-paths"]) is bool
            or report["discard-paths"] in ("yes", "no")
        ):
            error(f"{path}.discard-paths", "Expected yes or no")
    if len(data.get("reports", {})) > 5:
        error("reports", "At most five report groups are supported")

    for name, artifact in (
        data.get("artifacts", {}).get("secondary-artifacts", {}).items()
    ):
        path = f"artifacts.secondary-artifacts.{name}"
        if not _text(name):
            error(path, "Artifact identifier must not be empty")
        if not _strings(artifact.get("files")):
            error(f"{path}.files", "Artifact files must be a nonempty string list")

    proxy = data.get("proxy", {})
    for key, value in proxy.items():
        if key not in ("upload-artifacts", "logs") or value not in ("yes", "no"):
            error(f"proxy.{key}", "Expected a supported proxy setting with yes or no")

    batch = data.get("batch")
    if batch is None:
        return errors
    modes = ("build-list", "build-graph", "build-matrix", "build-fanout")
    selected = [mode for mode in modes if mode in batch]
    if len(selected) != 1:
        error("batch", "Select exactly one batch mode")
    for mode in selected:
        path = f"batch.{mode}"
        config = batch[mode]
        if mode in ("build-list", "build-graph"):
            if not config:
                error(path, "At least one task is required")
            identifiers: set[str] = set()
            graph: dict[str, set[str]] = {}
            for index, task in enumerate(config):
                location = f"{path}[{index}]"
                name = task["identifier"]
                if not _text(name):
                    error(f"{location}.identifier", "Task identifier is required")
                if name in identifiers:
                    error(f"{location}.identifier", "Duplicate task identifier")
                identifiers.add(name)
                graph[name] = set(task.get("depend-on", []))
                if "buildspec" in task and not _text(task["buildspec"]):
                    error(f"{location}.buildspec", "Buildspec path is required")
                env = task.get("env", {})
                if "compute-type" in env and "fleet" in env:
                    error(f"{location}.env", "Choose compute-type or fleet")
                for field in ("compute-type", "fleet", "image", "type"):
                    if field in env and not _text(env[field]):
                        error(f"{location}.env.{field}", "Expected a nonempty value")
            if mode == "build-graph":
                for name, dependencies in graph.items():
                    if dependencies - identifiers:
                        error(f"{path}.{name}.depend-on", "Unknown task dependency")
                try:
                    tuple(TopologicalSorter(graph).static_order())
                except CycleError:
                    error(path, "Task dependencies contain a cycle")
        elif mode == "build-fanout":
            if type(config["parallelism"]) is not int or config["parallelism"] <= 0:
                error(f"{path}.parallelism", "Parallelism must be a positive integer")
        else:
            static = config.get("static", {}).get("env", {})
            if "type" in static and not _text(static["type"]):
                error(f"{path}.static.env.type", "Expected a nonempty value")
            dynamic = config["dynamic"]
            env = dynamic.get("env", {})
            axes = {}
            if "buildspec" in dynamic:
                axes["buildspec"] = dynamic["buildspec"]
            for field in ("compute-type", "image"):
                if field in env:
                    axes[f"env.{field}"] = env[field]
            for name, values in env.get("variables", {}).items():
                axes[f"env.variables.{name}"] = values
            if not axes:
                error(f"{path}.dynamic", "At least one matrix axis is required")
            for field, values in axes.items():
                valid = (
                    bool(values) and all(isinstance(v, str) for v in values)
                    if field.startswith("env.variables.")
                    else _strings(values)
                )
                if not valid:
                    error(
                        f"{path}.dynamic.{field}",
                        "Matrix axis must be a nonempty string list",
                    )
    return errors
