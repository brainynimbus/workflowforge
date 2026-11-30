"""Offline, advisory checks for immutable pipeline dependency references."""

import re
import shlex
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .azure_structure import container_entries, shell_entries, walk_nodes
from .reusable_workflows import is_local_workflow_reference

_COMMIT_SHA = re.compile(r"[0-9a-fA-F]{40}")
_IMAGE_DIGEST = re.compile(r"[^\s@$]+@sha256:[0-9a-fA-F]{64}")
_DYNAMIC = re.compile(r"\$|\{\{|\$\(")


class PinningWarning(UserWarning):
    """A dependency reference is mutable or cannot be verified statically."""


_diagnostics: ContextVar[list[str] | None] = ContextVar(
    "pinning_diagnostics", default=None
)


@contextmanager
def collect_pinning_diagnostics() -> Iterator[list[str]]:
    """Collect messages independently of warning visibility."""
    messages: list[str] = []
    context_token = _diagnostics.set(messages)
    try:
        yield messages
    finally:
        _diagnostics.reset(context_token)


_captured: ContextVar[list[tuple[str, str]] | None] = ContextVar(
    "captured_pinning_diagnostics", default=None
)


@contextmanager
def capture_pinning_diagnostics() -> Iterator[list[tuple[str, str]]]:
    """Collect structured pinning warnings without emitting Python warnings."""
    findings: list[tuple[str, str]] = []
    context_token = _captured.set(findings)
    try:
        yield findings
    finally:
        _captured.reset(context_token)


def pinning_comments(messages: list[str], prefix: str = "#") -> list[str]:
    """Render safe single-line comments, even for unusual model identifiers."""
    return [
        f"{prefix} WARNING (WorkflowForge pinning): {message}"
        for message in dict.fromkeys(messages)
    ]


def _warn(location: str, reference: str, requirement: str) -> None:
    reason = (
        "cannot verify dynamic reference"
        if _DYNAMIC.search(reference)
        else "mutable or invalid reference"
    )
    # Do not print potentially sensitive values interpolated into references.
    # Escape control characters and Unicode line separators before rendering
    # diagnostics as source comments. Never include the raw dependency value.
    safe_location = "".join(
        char if char.isprintable() else ascii(char)[1:-1] for char in location
    )
    message = f"{safe_location}: {reason}; pin to {requirement}."
    messages = _diagnostics.get()
    if messages is not None:
        messages.append(message)
    captured = _captured.get()
    if captured is not None:
        captured.append((safe_location, f"{reason}; pin to {requirement}."))
        return
    warnings.warn(
        message,
        PinningWarning,
        stacklevel=3,
    )


def check_image(reference: Any, location: str) -> None:
    """Check a literal OCI image reference, without querying a registry."""
    if isinstance(reference, dict):
        reference = reference.get("image")
    if not isinstance(reference, str):
        return
    if not _IMAGE_DIGEST.fullmatch(reference):
        _warn(location, reference, "an image digest (@sha256:<64 hex characters>)")


def check_action(reference: Any, location: str) -> None:
    """Check a GitHub action or reusable workflow's immutable reference."""
    if not isinstance(reference, str):
        return
    if reference.startswith("./"):
        return
    if reference.startswith("docker://"):
        check_image(reference.removeprefix("docker://"), location)
        return
    repository, separator, revision = reference.rpartition("@")
    if not separator or not repository or not _COMMIT_SHA.fullmatch(revision):
        _warn(location, reference, "a full Git commit SHA (40 hex characters)")


def check_workflow_reference(reference: Any, location: str) -> None:
    """Check a reusable workflow, including the native same-commit syntax."""
    if not is_local_workflow_reference(reference):
        check_action(reference, location)


def check_git_revision(reference: str, location: str) -> None:
    """Require a full commit identity for an external Git dependency."""
    if not _COMMIT_SHA.fullmatch(reference):
        _warn(location, reference, "a full Git commit SHA (40 hex characters)")


def check_library(reference: str, location: str) -> None:
    """Check a Jenkins Git-backed shared library revision."""
    _, separator, revision = reference.rpartition("@")
    check_git_revision(revision if separator else "", location)


def _check_checkout(step: dict[str, Any], location: str) -> None:
    """Check an explicit checkout ref; the triggering repository is exempt."""
    uses = step.get("uses", "")
    if not isinstance(uses, str) or uses.split("@")[0] != "actions/checkout":
        return
    inputs = step.get("with") or {}
    ref = inputs.get("ref")
    repository = inputs.get("repository")
    if isinstance(ref, str):
        # The immutable triggering commit is an explicitly supported expression.
        if ref.strip() != "${{ github.sha }}":
            check_git_revision(ref, f"{location}.with.ref")
    elif repository and repository != "${{ github.repository }}":
        check_git_revision("", f"{location}.with.ref")


def _check_git_command(tokens: list[str], location: str) -> None:
    """Check direct Git clone commands and explicit VCS package references."""
    if len(tokens) >= 2 and tokens[:2] == ["git", "clone"]:
        if not any(
            "://" in argument or re.match(r"[^@\s]+@[^:\s]+:", argument)
            for argument in tokens[2:]
        ):
            return
        revision = ""
        for index, argument in enumerate(tokens[2:], 2):
            if argument == "--revision" and index + 1 < len(tokens):
                revision = tokens[index + 1]
            elif argument.startswith("--revision="):
                revision = argument.partition("=")[2]
        # --branch selects a mutable branch/tag, not an immutable commit.
        check_git_revision(revision, location)
    elif tokens and (
        tokens[0] in {"pip", "pip3", "uv", "npm", "pnpm", "yarn"}
        or (tokens[0].startswith("python") and tokens[1:3] == ["-m", "pip"])
    ):
        if not any(argument in {"install", "add"} for argument in tokens[1:]):
            return
        for argument in tokens:
            if "git+" not in argument:
                continue
            reference, _, fragment = argument.split("git+", 1)[1].partition("#")
            if tokens[0] in {"npm", "pnpm", "yarn"}:
                check_git_revision(fragment, location)
                continue
            # Do not mistake user@host in a repository URL for a revision.
            _, separator, revision = reference.rpartition("@")
            if not separator or "/" in revision or ":" in revision:
                revision = ""
            check_git_revision(revision, location)


# Parse direct Docker/Podman commands only; skip shell evaluation,
# substitutions, aliases and wrapper scripts.
_VALUE_FLAGS = {
    "-e",
    "-v",
    "-p",
    "-w",
    "-u",
    "-l",
    "-h",
    "-m",
    "--name",
    "--env",
    "--env-file",
    "--volume",
    "--mount",
    "--publish",
    "--workdir",
    "--user",
    "--label",
    "--hostname",
    "--memory",
    "--platform",
    "--network",
    "--entrypoint",
    "--pull",
    "--restart",
    "--cpus",
    "--security-opt",
    "--add-host",
    "--device",
    "--cap-add",
    "--cap-drop",
}
_BOOLEAN_FLAGS = {
    "--rm",
    "--detach",
    "--interactive",
    "--tty",
    "--privileged",
    "--read-only",
    "--init",
    "--quiet",
    "--all-tags",
    "--no-healthcheck",
    "-a",
    "-q",
    "-d",
    "-i",
    "-t",
    "-it",
    "-ti",
    "-dit",
    "-itd",
}


def _command_image(command: str) -> str | None:
    try:
        tokens = shlex.split(command, comments=True)
    except ValueError:
        return None
    if not tokens or tokens[0] not in {"docker", "podman"}:
        return None
    tokens = tokens[1:]
    if tokens and tokens[0] in {"image", "container"}:
        tokens = tokens[1:]
    if not tokens or tokens[0] not in {"pull", "run", "create"}:
        return None
    index = 1
    while index < len(tokens):
        argument = tokens[index]
        if argument == "--":
            index += 1
            return tokens[index] if index < len(tokens) else None
        if not argument.startswith("-"):
            return argument
        flag, equal, _ = argument.partition("=")
        if flag in _BOOLEAN_FLAGS:
            index += 1
        elif flag in _VALUE_FLAGS:
            index += 1 if equal else 2
        else:
            # An unknown option may take an argument; don't guess the image.
            return None
    return None


def check_shell_dependencies(command: Any, location: str) -> None:
    """Warn for recognizable image and Git dependencies in inline scripts."""
    if not isinstance(command, str):
        return
    for index, line in enumerate(command.replace("\\\n", " ").splitlines(), 1):
        try:
            tokens = shlex.split(line, comments=False)
            for index_of_argument, argument in enumerate(tokens):
                if argument.startswith("#"):
                    tokens = tokens[:index_of_argument]
                    break
        except ValueError:
            continue
        _check_git_command(tokens, f"{location}, line {index}")
        image = _command_image(line)
        if image is not None:
            check_image(image, f"{location}, line {index}")


def _commented(value: Any) -> Any:
    """Convert plain serialized containers without mutating model data."""
    if isinstance(value, dict):
        return CommentedMap({key: _commented(item) for key, item in value.items()})
    if isinstance(value, list):
        return CommentedSeq([_commented(item) for item in value])
    return value


def _annotate(container: Any, key: Any, messages: list[str]) -> None:
    """Attach diagnostics to a YAML node, outside its scalar value."""
    if messages:
        comment = " | ".join(
            line.removeprefix("# ") for line in pinning_comments(messages)
        )
        container.yaml_add_eol_comment(comment, key=key)


def annotate_github_actions(workflow: dict[str, Any]) -> Any:
    """Check and annotate GitHub Actions references at their YAML fields."""
    data = _commented(workflow)
    for job_id, job in data.get("jobs", {}).items():
        location = f"GitHub Actions jobs.{job_id}"
        for field, check in (
            ("uses", check_workflow_reference),
            ("container", check_image),
        ):
            if field in job:
                with collect_pinning_diagnostics() as messages:
                    check(job[field], f"{location}.{field}")
                target = job[field]
                if (
                    field == "container"
                    and isinstance(target, dict)
                    and "image" in target
                ):
                    _annotate(target, "image", messages)
                else:
                    _annotate(job, field, messages)
        for name, service in (job.get("services") or {}).items():
            with collect_pinning_diagnostics() as messages:
                if service != "" and not (
                    isinstance(service, dict) and service.get("image") == ""
                ):
                    check_image(service, f"{location}.services.{name}")
            if isinstance(service, dict) and "image" in service:
                _annotate(service, "image", messages)
                for field in ("command", "entrypoint"):
                    if isinstance(service.get(field), str):
                        with collect_pinning_diagnostics() as command_messages:
                            check_shell_dependencies(
                                service[field], f"{location}.services.{name}.{field}"
                            )
                        _annotate(service, field, command_messages)
            else:
                _annotate(job["services"], name, messages)
        for index, step in enumerate(job.get("steps") or [], 1):
            step_path = f"{location}.steps[{index}]"
            if "uses" in step:
                with collect_pinning_diagnostics() as messages:
                    check_action(step["uses"], f"{step_path}.uses")
                _annotate(step, "uses", messages)
                with collect_pinning_diagnostics() as messages:
                    _check_checkout(step, step_path)
                inputs = step.get("with") or {}
                if "ref" in inputs:
                    _annotate(inputs, "ref", messages)
                elif "repository" in inputs:
                    _annotate(inputs, "repository", messages)
            if "run" in step:
                with collect_pinning_diagnostics() as messages:
                    check_shell_dependencies(step["run"], f"{step_path}.run")
                _annotate(step, "run", messages)
    return data


def annotate_azure_devops(pipeline: dict[str, Any]) -> Any:
    """Annotate image and script fields in all concrete pipeline scopes."""
    data = _commented(pipeline)
    aliases = {
        container.get("container")
        for container in (data.get("resources") or {}).get("containers") or []
    }
    for path, node in walk_nodes(data, job_names=True):
        prefix = f"Azure DevOps {path}." if path else "Azure DevOps "
        for location, mapping, key in container_entries(node, path):
            reference = mapping[key]
            if (
                isinstance(reference, str)
                and reference in aliases
                and not location.endswith(".image")
            ):
                continue
            with collect_pinning_diagnostics() as messages:
                check_image(reference, f"Azure DevOps {location}")
            _annotate(mapping, key, messages)
        for index, step in enumerate(node.get("steps") or [], 1):
            for location, mapping, key in shell_entries(
                step, f"{prefix}steps[{index}]"
            ):
                with collect_pinning_diagnostics() as messages:
                    check_shell_dependencies(mapping[key], location)
                _annotate(mapping, key, messages)
    return data


def annotate_codebuild(buildspec: dict[str, Any]) -> Any:
    """Annotate individual CodeBuild commands."""
    data = _commented(buildspec)
    batch = data.get("batch", {})
    for mode in ("build-list", "build-graph"):
        for index, task in enumerate(batch.get(mode, [])):
            env = task.get("env", {})
            if "image" in env:
                with collect_pinning_diagnostics() as messages:
                    check_image(
                        env["image"], f"CodeBuild batch.{mode}[{index}].env.image"
                    )
                _annotate(env, "image", messages)
    images = (
        batch.get("build-matrix", {}).get("dynamic", {}).get("env", {}).get("image", [])
    )
    for index, image in enumerate(images):
        with collect_pinning_diagnostics() as messages:
            check_image(
                image, f"CodeBuild batch.build-matrix.dynamic.env.image[{index}]"
            )
        _annotate(images, index, messages)
    for phase, config in data.get("phases", {}).items():
        for key in ("commands", "finally"):
            for index, command in enumerate(config.get(key, [])):
                with collect_pinning_diagnostics() as messages:
                    check_shell_dependencies(
                        command, f"CodeBuild phases.{phase}.{key}[{index + 1}]"
                    )
                _annotate(config[key], index, messages)
    return data


def check_github_actions(workflow: dict[str, Any]) -> None:
    """Inspect GitHub Actions dependencies."""
    annotate_github_actions(workflow)


def check_azure_devops(pipeline: dict[str, Any]) -> None:
    """Inspect Azure inline scripts."""
    annotate_azure_devops(pipeline)


def check_codebuild(buildspec: dict[str, Any]) -> None:
    """Inspect BuildSpec commands."""
    annotate_codebuild(buildspec)


_DOCKER_IMAGE = re.compile(r"""\bdocker\.image\(\s*(['"])([^'"]+)\1\s*\)""")
_JENKINS_GIT_SCM = re.compile(r"""branches:\s*\[\[\s*name:\s*(['"])([^'"]+)\1""")
_JENKINS_LIBRARY = re.compile(r"""^\s*library\s*\(?\s*(['"])([^'"]+)\1""")
_JENKINS_SHELL = re.compile(r"""^\s*sh\s*\(?\s*(['"])(.*?)\1\s*\)?\s*$""")


def check_jenkins_step(step: str, location: str) -> None:
    """Check literal Docker Pipeline calls and simple Jenkins shell steps."""
    for match in _DOCKER_IMAGE.finditer(step):
        check_image(match.group(2), location)
    if "GitSCM" in step and "checkout" in step:
        scm_match = _JENKINS_GIT_SCM.search(step)
        if scm_match:
            check_git_revision(scm_match.group(2), location)
    library = _JENKINS_LIBRARY.match(step)
    if library:
        check_library(library.group(2), location)
    shell = _JENKINS_SHELL.fullmatch(step)
    if shell:
        check_shell_dependencies(shell.group(2), location)
    else:
        check_shell_dependencies(step, location)


def check_jenkins(pipeline: dict[str, Any]) -> None:
    """Check Jenkins agent images and generated stage/post steps."""
    for index, library in enumerate(pipeline.get("libraries") or [], 1):
        check_library(library, f"Jenkins libraries[{index}]")
    agent = pipeline.get("agent") or {}
    if not agent.get("any") and agent.get("docker"):
        check_image(agent["docker"], "Jenkins agent.docker")

    def check_stage(stage: dict[str, Any], location: str) -> None:
        parallel = stage.get("parallel")
        if parallel:
            for name, child in parallel.items():
                check_stage(child, f"{location}.parallel.{name}")
        else:
            for index, step in enumerate(stage.get("steps", []), 1):
                check_jenkins_step(step, f"{location}.steps[{index}]")

    for stage in pipeline.get("stages", []):
        check_stage(stage, f"Jenkins stages.{stage['name']}")
    for condition, steps in (pipeline.get("post") or {}).items():
        for index, step in enumerate(steps, 1):
            check_jenkins_step(step, f"Jenkins post.{condition}[{index}]")
