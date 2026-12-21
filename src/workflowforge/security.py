"""Conservative offline checks for insecure pipeline configuration."""

import re
import shlex
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from .azure_structure import shell_entries, walk_nodes
from .reusable_workflows import expression_contexts


class SecurityWarning(UserWarning):
    """An advisory finding from the preventive security checks."""


@dataclass(frozen=True)
class SecurityFinding:
    code: str
    location: str
    message: str

    def __str__(self) -> str:
        return f"{self.code} {self.location}: {self.message}"


_captured: ContextVar[list[SecurityFinding] | None] = ContextVar(
    "captured_security_diagnostics", default=None
)

_MESSAGES = {
    "SEC001": "Broad write permissions; grant only the permissions required.",
    "SEC002": "pull_request_target checks out potentially untrusted pull request code.",
    "SEC003": "Untrusted input is interpolated into executable code; pass it as data instead.",
    "SEC004": "Possible literal credential; use a secret or credential reference.",
    "SEC005": "Privileged container execution; use the least privileges required.",
    "SEC006": "Remote content is piped directly into a shell; verify it before execution.",
    "SEC007": "TLS certificate verification appears disabled; verify peer certificates.",
    "SEC008": "Write-capable cache access may bypass low-trust cache restrictions; prefer read-only access.",
}

_SECRET_KEY = re.compile(
    r"(?:^|[_-])(?:password|passwd|pwd|token|secret|api[_-]?key|"
    r"access[_-]?key|private[_-]?key|client[_-]?secret)(?:$|[_-])",
    re.IGNORECASE,
)
_REFERENCE = re.compile(
    r"""(?:\$\{\{[^\n]+\}\}|\$\([A-Za-z_][\w.]*\)|"""
    r"""\$\{[A-Za-z_][\w.]*\}|\$[A-Za-z_][\w]*|"""
    r"""credentials\(['"][^'"]+['"]\))"""
)
_RUNTIME_REFERENCE = re.compile(
    r"\$\([^()\n]+\)|\$\{[A-Za-z_][\w.]*\}|\$[A-Za-z_][\w]*"
)
# Preserve raw word spelling alongside the decoded shell argument.
_SHELL_WORD = re.compile(
    r"""(?P<continuation>\\\n)|(?P<space>[^\S\n]+)|(?P<comment>\#.*)|(?P<heredoc><<-?(?!<))|(?P<redirect><<<|<)|(?P<operator>[|&;]+|\n)|"""
    r"""(?P<word>(?:\$?\(\((?:[^()]|\([^()]*\))*\)\)|\$\{\{[^\n]*?\}\}|'[^']*'|"(?:\\.|[^"\\])*"|\\.|"""
    r"""\$\([^()\n]*\)|[^\s'"\\|&;<])+ )""",
    re.VERBOSE,
)


def _has_runtime_reference(raw: str) -> bool:
    quote = ""
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if char in ("'", '"') and (not quote or quote == char):
            quote = "" if quote else char
        elif char == "$" and quote != "'" and _RUNTIME_REFERENCE.match(raw, index):
            return True
        index += 1
    return False


_GITHUB_INPUT = re.compile(
    r"\$\{\{\s*(?:github\.head_ref\b|github\.event\.(?:"
    r"(?:pull_request|issue|comment|review|review_comment)\."
    r"(?:title|body|head\.(?:ref|label)|user\.login)|"
    r"(?:head_commit|commits\[\d+\])\.message)|"
    r"(?:inputs|github\.event\.inputs)\.[\w-]+)[^}]*\}\}"
)
_AZURE_INPUT = re.compile(
    r"\$\((?:System\.PullRequest\.(?:SourceBranch|SourceRepositoryURI)|"
    r"Build\.(?:SourceBranchName|SourceVersionMessage|SourceBranch))\)|"
    r"\$\{\{\s*parameters\.[\w-]+[^}]*\}\}",
    re.IGNORECASE,
)
_JENKINS_INPUT = re.compile(
    r"\$(?:\{\s*)?(?:params\.[\w]+|env\.(?:CHANGE_BRANCH|CHANGE_TITLE|BRANCH_NAME))"
)
_JENKINS_SH = re.compile(
    r"""^\s*sh\s*\(?\s*(?:script\s*:\s*)?(['"])(.*)\1\s*\)?\s*$""", re.DOTALL
)
_JENKINS_DOCKER = re.compile(r"""\.inside\(\s*(['"])(.*?)\1""", re.DOTALL)
_ASSIGNMENT = re.compile(r"^([A-Za-z_][\w]*)=(.*)$", re.DOTALL)
_PRIVILEGED = {"--privileged", "--privileged=true"}
_TLS_ENV = {
    "GIT_SSL_NO_VERIFY": {"1", "true", "yes", "on"},
    "NODE_TLS_REJECT_UNAUTHORIZED": {"0"},
    "PYTHONHTTPSVERIFY": {"0"},
}
_SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
_DOWNLOADERS = {"curl", "wget"}


@contextmanager
def capture_security_diagnostics() -> Iterator[list[SecurityFinding]]:
    """Collect findings without emitting Python warnings."""
    findings: list[SecurityFinding] = []
    marker = _captured.set(findings)
    try:
        yield findings
    finally:
        _captured.reset(marker)


def _reads_shell_stdin(parts: list[tuple[str, str]]) -> bool:
    words = [part[0] for part in parts]
    while words and (
        _ASSIGNMENT.fullmatch(words[0]) or words[0] in ("env", "sudo", "command")
    ):
        words.pop(0)
    if not words or words.pop(0).rsplit("/", 1)[-1] not in _SHELLS:
        return False
    stdin = False
    while words:
        arg = words.pop(0)
        if arg == "--":
            break
        if not arg.startswith("-") or arg == "-":
            return stdin
        if arg in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            if words:
                words.pop(0)
        elif not arg.startswith("--"):
            if "c" in arg[1:]:
                return False
            stdin = stdin or "s" in arg[1:]
    return stdin or not words


class _Scan:
    def __init__(self) -> None:
        self.findings: list[SecurityFinding] = []

    def add(self, code: str, location: str) -> None:
        safe = "".join(c if c.isprintable() else ascii(c)[1:-1] for c in location)
        self.findings.append(SecurityFinding(code, safe, _MESSAGES[code]))

    def credential(
        self,
        key: str,
        value: Any,
        location: str,
        *,
        runtime_assignment: bool | None = None,
    ) -> None:
        # Include common camelCase credential input names.
        normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key)
        if not _SECRET_KEY.search(normalized):
            return
        if re.search(
            r"(?:^|[_-])(?:id|name|ref|reference|file|path|type)(?:$|[_-])",
            normalized,
            re.IGNORECASE,
        ):
            return
        if (
            isinstance(value, str)
            and value.strip()
            and not (
                _REFERENCE.fullmatch(value.strip())
                if runtime_assignment is None
                else runtime_assignment
            )
        ):
            self.add("SEC004", location)

    def variables(
        self, values: Any, location: str, *, runtime_assignment: bool | None = None
    ) -> None:
        if not isinstance(values, dict):
            return
        for key, value in values.items():
            if not isinstance(key, str):
                continue
            self.credential(
                key, value, f"{location}.{key}", runtime_assignment=runtime_assignment
            )
            if str(value).lower() in _TLS_ENV.get(key, set()):
                self.add("SEC007", f"{location}.{key}")

    def options(self, value: Any, location: str) -> None:
        if isinstance(value, str) and _PRIVILEGED.intersection(value.split()):
            self.add("SEC005", location)

    def permissions(self, value: Any, location: str) -> None:
        if value == "write-all" or (
            isinstance(value, dict)
            and sum(v == "write" for k, v in value.items() if k != "id-token") >= 3
        ):
            self.add("SEC001", location)

    def command(self, script: Any, location: str, provider: str) -> None:
        if not isinstance(script, str):
            return
        if provider == "github" and _GITHUB_INPUT.search(script):
            self.add("SEC003", location)
        if provider == "azure" and _AZURE_INPUT.search(script):
            self.add("SEC003", location)
        if provider == "jenkins":
            match = _JENKINS_SH.fullmatch(script)
            if match:
                if match[1] == '"' and _JENKINS_INPUT.search(match[2]):
                    self.add("SEC003", location)
                script = match[2]
            for docker in _JENKINS_DOCKER.finditer(script):
                self.options(docker[2], location)
        # Split simple shell statements without evaluating them. Quoted pipes remain data.
        previous = ""
        segment: list[tuple[str, str]] = []
        position = 0
        heredocs: list[tuple[str, bool, bool, bool]] = []
        pending: list[tuple[str, bool, bool]] = []
        delimiter: bool | None = None
        piped_heredocs: list[int] = []
        while position < len(script):
            match = _SHELL_WORD.match(script, position)
            if match is None:
                return
            position = match.end()
            if match.lastgroup == "comment":
                continue
            if match.lastgroup == "heredoc":
                delimiter = match.group() == "<<-"
                continue
            if match.lastgroup == "operator":
                operator = match.group()
                reads_script = _reads_shell_stdin(segment)
                command = self._shell_segment(segment, location, provider)
                if reads_script:
                    for index in piped_heredocs:
                        end, tabs, quoted, _ = heredocs[index]
                        heredocs[index] = (end, tabs, quoted, True)
                start = len(heredocs)
                heredocs.extend(
                    (end, tabs, quoted, reads_script) for end, tabs, quoted in pending
                )
                piped_heredocs = (
                    list(range(start, len(heredocs)))
                    if operator == "|" and command == "cat"
                    else []
                )
                pending.clear()
                if previous in _DOWNLOADERS and command in _SHELLS:
                    self.add("SEC006", location)
                previous = command if operator == "|" else ""
                segment = []
                if operator == "\n" and heredocs:
                    for end, strip_tabs, quoted, executable in heredocs:
                        body: list[str] = []
                        logical = ""
                        while position < len(script):
                            line_end = script.find("\n", position)
                            if line_end < 0:
                                line_end = len(script)
                            line = script[position:line_end]
                            position = min(line_end + 1, len(script))
                            line = line.lstrip("\t") if strip_tabs else line
                            logical += line
                            if (
                                not quoted
                                and (len(logical) - len(logical.rstrip(chr(92)))) % 2
                            ):
                                logical = logical[:-1]
                                continue
                            if logical == end:
                                break
                            body.append(logical)
                            logical = ""
                        else:
                            return
                        if executable:
                            self.command("\n".join(body), location, provider)
                    heredocs.clear()
            elif match.lastgroup == "word":
                raw = match.group()
                try:
                    decoded = " ".join(shlex.split(raw))
                except ValueError:
                    return
                if delimiter is not None:
                    pending.append((decoded, delimiter, raw != decoded))
                    delimiter = None
                else:
                    segment.append((decoded, raw))
        command = self._shell_segment(segment, location, provider)
        if previous in _DOWNLOADERS and command in _SHELLS:
            self.add("SEC006", location)

    def _shell_segment(
        self, parts: list[tuple[str, str]], location: str, provider: str
    ) -> str:
        def assignment(part: tuple[str, str]) -> bool:
            match = _ASSIGNMENT.fullmatch(part[0])
            if match is None:
                return False
            self.variables(
                {match[1]: match[2]},
                location,
                runtime_assignment=_has_runtime_reference(part[1])
                or (
                    provider in ("github", "azure")
                    and re.search(r"\$\{\{[^\n]+?\}\}", part[1]) is not None
                ),
            )
            return True

        while parts and assignment(parts[0]):
            parts.pop(0)
        if not parts:
            return ""
        if parts[0][0] in ("sudo", "command", "env"):
            return self._shell_segment(parts[1:], location, provider)
        name = parts[0][0].rsplit("/", 1)[-1]
        args = [part[0] for part in parts[1:]]
        if name == "export":
            for part in parts[1:]:
                assignment(part)
        if name in ("docker", "podman") and args and args[0] in ("run", "create"):
            if _PRIVILEGED.intersection(args):
                self.add("SEC005", location)
        if name == "curl" and (
            "--insecure" in args
            or any(re.fullmatch(r"-[a-zA-Z]*k[a-zA-Z]*", arg) for arg in args)
        ):
            self.add("SEC007", location)
        if name == "wget" and "--no-check-certificate" in args:
            self.add("SEC007", location)
        if name == "git" and (
            "http.sslverify=false" in [arg.lower() for arg in args]
            or ("http.sslverify" in [arg.lower() for arg in args] and "false" in args)
        ):
            self.add("SEC007", location)
        return name


def _github(data: dict[str, Any], scan: _Scan) -> None:
    scan.permissions(data.get("permissions"), "permissions")
    scan.variables(data.get("env"), "env")
    events = data.get("on") or []
    target = events == "pull_request_target" or (
        isinstance(events, (dict, list)) and "pull_request_target" in events
    )
    event_names = [events] if isinstance(events, str) else events
    # A reusable workflow may inherit a low-trust event from its caller.
    low_trust = any(
        event
        not in {
            "push",
            "workflow_dispatch",
            "repository_dispatch",
            "delete",
            "registry_package",
            "page_build",
            "schedule",
            "pull_request",
        }
        for event in event_names
    )
    if isinstance(events, dict):
        for event in ("workflow_call", "workflow_dispatch"):
            config = events.get(event)
            declarations = config.get("inputs") if isinstance(config, dict) else None
            if not isinstance(declarations, dict):
                continue
            for name, declaration in declarations.items():
                if isinstance(name, str) and isinstance(declaration, dict):
                    path = f"on.{event}.inputs.{name}"
                    scan.credential(name, declaration.get("default"), f"{path}.default")
                    options = declaration.get("options")
                    if event == "workflow_dispatch" and isinstance(options, list):
                        for index, value in enumerate(options):
                            scan.credential(name, value, f"{path}.options[{index}]")
    for name, job in data.get("jobs", {}).items():
        path = f"jobs.{name}"
        if low_trust and job.get("cache-mode", data.get("cache-mode")) in (
            "write",
            "write-only",
        ):
            location = f"{path}.cache-mode" if "cache-mode" in job else "cache-mode"
            scan.add("SEC008", location)
        if "uses" in job:
            scan.variables(job.get("with"), f"{path}.with")
            secrets = job.get("secrets")
            if isinstance(secrets, dict):
                for name, value in secrets.items():
                    if (
                        isinstance(value, str)
                        and value.strip()
                        and not expression_contexts(value)
                    ):
                        scan.add("SEC004", f"{path}.secrets.{name}")
        scan.permissions(job.get("permissions"), f"{path}.permissions")
        scan.variables(job.get("env"), f"{path}.env")
        containers = {
            "container": job.get("container"),
            **{
                f"services.{key}": value
                for key, value in (job.get("services") or {}).items()
            },
        }
        for label, container in containers.items():
            if isinstance(container, dict):
                scan.options(container.get("options"), f"{path}.{label}.options")
                scan.variables(container.get("env"), f"{path}.{label}.env")
                scan.variables(
                    container.get("credentials"), f"{path}.{label}.credentials"
                )
                if label.startswith("services."):
                    for field in ("command", "entrypoint"):
                        scan.command(
                            container.get(field), f"{path}.{label}.{field}", "github"
                        )
        for index, step in enumerate(job.get("steps") or []):
            location = f"{path}.steps[{index}]"
            inputs = step.get("with") or {}
            scan.variables(inputs, f"{location}.with")
            scan.variables(step.get("env"), f"{location}.env")
            scan.command(step.get("run"), f"{location}.run", "github")
            if target and str(step.get("uses", "")).split("@")[0] == "actions/checkout":
                if any(
                    isinstance(inputs.get(key), str)
                    and (
                        "github.event.pull_request.head" in inputs[key]
                        or "github.head_ref" in inputs[key]
                    )
                    for key in ("ref", "repository")
                ):
                    scan.add("SEC002", f"{location}.with")


def _azure(data: dict[str, Any], scan: _Scan) -> None:
    for path, node in walk_nodes(data):
        prefix = f"{path}." if path else ""
        variables = node.get("variables")
        if isinstance(variables, list):
            for index, variable in enumerate(variables):
                if "name" in variable:
                    scan.variables(
                        {variable["name"]: variable.get("value")},
                        f"{prefix}variables[{index}]",
                    )
                scan.variables(
                    variable.get("parameters"), f"{prefix}variables[{index}].parameters"
                )
        else:
            scan.variables(variables, f"{prefix}variables")
        matrix = (node.get("strategy") or {}).get("matrix")
        if isinstance(matrix, dict):
            for name, values in matrix.items():
                scan.variables(values, f"{prefix}strategy.matrix.{name}")
        parameters = node.get("parameters")
        for index, parameter in enumerate(
            parameters if isinstance(parameters, list) else []
        ):
            if isinstance(parameter, dict):
                name = parameter.get("name", "")
                scan.credential(
                    name,
                    parameter.get("default"),
                    f"{prefix}parameters[{index}].default",
                )
                for value_index, value in enumerate(parameter.get("values") or []):
                    scan.credential(
                        name,
                        value,
                        f"{prefix}parameters[{index}].values[{value_index}]",
                    )
        scan.variables(node.get("parameters"), f"{prefix}parameters")
        scan.variables(
            (node.get("extends") or {}).get("parameters"), f"{prefix}extends.parameters"
        )
        containers = {
            "container": node.get("container"),
            **{
                f"services.{key}": value
                for key, value in (node.get("services") or {}).items()
            },
        }
        containers.update(
            {
                f"resources.containers[{index}]": config
                for index, config in enumerate(
                    (node.get("resources") or {}).get("containers") or []
                )
            }
        )
        for name, container in containers.items():
            if isinstance(container, dict):
                scan.options(container.get("options"), f"{prefix}{name}.options")
                if container.get("mapDockerSocket") is True:
                    scan.add("SEC005", f"{prefix}{name}.mapDockerSocket")
                scan.variables(container.get("env"), f"{prefix}{name}.env")
        for step_index, step in enumerate(node.get("steps") or []):
            location = f"{prefix}steps[{step_index}]"
            for key in ("inputs", "env", "parameters"):
                scan.variables(step.get(key), f"{location}.{key}")
            for field_path, mapping, key in shell_entries(step, location):
                scan.command(mapping[key], field_path, "azure")


def _codebuild(data: dict[str, Any], scan: _Scan) -> None:
    scan.variables((data.get("env") or {}).get("variables"), "env.variables")
    scan.variables(
        (data.get("environment_variables") or {}).get("plaintext"),
        "environment_variables.plaintext",
    )
    batch = data.get("batch", {})
    for mode in ("build-list", "build-graph"):
        for index, task in enumerate(batch.get(mode, [])):
            path = f"batch.{mode}[{index}].env"
            env = task.get("env", {})
            scan.variables(env.get("variables"), f"{path}.variables")
            if env.get("privileged-mode") is True:
                scan.add("SEC005", f"{path}.privileged-mode")
    matrix = batch.get("build-matrix", {})
    static = matrix.get("static", {}).get("env", {})
    if static.get("privileged-mode") is True:
        scan.add("SEC005", "batch.build-matrix.static.env.privileged-mode")
    variables = matrix.get("dynamic", {}).get("env", {}).get("variables", {})
    for name, values in variables.items():
        for index, value in enumerate(values):
            scan.credential(
                name, value, f"batch.build-matrix.dynamic.env.variables.{name}[{index}]"
            )
            if str(value).lower() in _TLS_ENV.get(name, set()):
                scan.add(
                    "SEC007",
                    f"batch.build-matrix.dynamic.env.variables.{name}[{index}]",
                )
    for phase, config in data.get("phases", {}).items():
        for field in ("commands", "finally"):
            for index, command in enumerate(config.get(field, [])):
                scan.command(command, f"phases.{phase}.{field}[{index}]", "codebuild")


def _jenkins(data: dict[str, Any], scan: _Scan) -> None:
    def parameters(values: list[dict[str, Any]], path: str) -> None:
        for index, parameter in enumerate(values):
            if parameter.get("type") == "password":
                scan.credential(
                    "password",
                    parameter.get("default_value", parameter.get("defaultValue")),
                    f"{path}[{index}].defaultValue",
                )

    def directives(node: dict[str, Any], path: str) -> None:
        prefix = f"{path}." if path else ""
        scan.variables(node.get("environment"), f"{prefix}environment")
        parameters(node.get("parameters") or [], f"{prefix}parameters")
        parameters(
            (node.get("input") or {}).get("parameters") or [],
            f"{prefix}input.parameters",
        )
        agent = node.get("agent") or {}
        for kind in ("docker", "dockerfile"):
            config = agent.get(kind)
            if isinstance(config, dict):
                scan.options(config.get("args"), f"{prefix}agent.{kind}.args")
        for index, step in enumerate(node.get("steps") or []):
            scan.command(step, f"{prefix}steps[{index}]", "jenkins")
        for condition, steps in (node.get("post") or {}).items():
            for index, step in enumerate(steps):
                scan.command(step, f"{prefix}post.{condition}[{index}]", "jenkins")
        for index, child in enumerate(node.get("stages") or []):
            directives(child, f"{prefix}stages[{index}]")
        for name, child in (node.get("parallel") or {}).items():
            directives(child, f"{prefix}parallel.{name}")
        if node.get("matrix") is not None:
            directives(node["matrix"], f"{prefix}matrix")

    directives(data, "")


def security_comments(
    provider: str, data: dict[str, Any], prefix: str = "#"
) -> list[str]:
    """Scan once and return safe header comments with precise field locations."""
    scan = _Scan()
    scanners = {
        "github": _github,
        "azure": _azure,
        "codebuild": _codebuild,
        "jenkins": _jenkins,
    }
    scanners[provider](data, scan)
    captured = _captured.get()
    comments = []
    for finding in dict.fromkeys(scan.findings):
        if captured is None:
            warnings.warn(str(finding), SecurityWarning, stacklevel=3)
        else:
            captured.append(finding)
        comments.append(f"{prefix} WARNING (WorkflowForge security): {finding}")
    return comments
