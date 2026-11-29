"""Typed Jenkins Declarative Pipeline directives."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

Scalar = str | StrictBool | StrictInt


def groovy(value: object) -> str:
    """Render literal Groovy values, never interpolating user strings."""
    if isinstance(value, str):
        return (
            "'"
            + value.replace("\\", "\\\\")
            .replace("'", "\\'")
            .replace("\r", "\\r")
            .replace("\n", "\\n")
            + "'"
        )
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return "[" + ", ".join(groovy(item) for item in value) + "]"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    raise ValueError("Unsupported Groovy literal")


class Directive(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JenkinsCredential(Directive):
    credential_id: str


class JenkinsNode(Directive):
    label: str
    custom_workspace: str | None = None


class DockerOptions(Directive):
    label: str | None = None
    args: str | None = None
    custom_workspace: str | None = None
    reuse_node: StrictBool | None = None
    registry_url: str | None = None
    registry_credentials_id: str | None = None


class JenkinsDocker(DockerOptions):
    image: str
    always_pull: StrictBool | None = None


class JenkinsDockerfile(DockerOptions):
    filename: str | None = None
    dir: str | None = None
    additional_build_args: str | None = None


class JenkinsKubernetes(Directive):
    yaml: str | None = None
    yaml_file: str | None = None
    default_container: str | None = None


class JenkinsAgent(Directive):
    label: str | None = None
    docker: str | JenkinsDocker | None = None
    any: StrictBool | None = None
    none: StrictBool | None = None
    node: JenkinsNode | None = None
    dockerfile: JenkinsDockerfile | StrictBool | None = None
    kubernetes: JenkinsKubernetes | None = None

    def to_dict(self) -> str | dict[str, object]:
        """Return native agent mode; retain legacy shorthand."""
        if self.any:
            return "any"
        if self.none:
            return "none"
        for key in ("docker", "node", "dockerfile", "kubernetes", "label"):
            value = getattr(self, key)
            if value is not None:
                return {
                    key: (
                        value.model_dump(exclude_none=True)
                        if isinstance(value, BaseModel)
                        else value
                    )
                }
        return "any"


class JenkinsTimeout(Directive):
    time: StrictInt = Field(gt=0)
    unit: Literal[
        "NANOSECONDS",
        "MICROSECONDS",
        "MILLISECONDS",
        "SECONDS",
        "MINUTES",
        "HOURS",
        "DAYS",
    ] = "MINUTES"


class JenkinsDiscarder(Directive):
    days_to_keep: StrictInt | None = Field(None, ge=-1)
    num_to_keep: StrictInt | None = Field(None, ge=-1)
    artifact_days_to_keep: StrictInt | None = Field(None, ge=-1)
    artifact_num_to_keep: StrictInt | None = Field(None, ge=-1)


class JenkinsOptions(Directive):
    timeout: JenkinsTimeout | None = None
    retry: StrictInt | None = Field(None, gt=0)
    skip_default_checkout: StrictBool | None = None
    timestamps: StrictBool | None = None
    disable_concurrent_builds: StrictBool | None = None
    abort_previous: StrictBool | None = None
    disable_resume: StrictBool | None = None
    new_container_per_stage: StrictBool | None = None
    override_index_triggers: StrictBool | None = None
    preserve_stashes: StrictInt | None = Field(None, ge=1, le=50)
    quiet_period: StrictInt | None = Field(None, ge=0)
    skip_stages_after_unstable: StrictBool | None = None
    checkout_to_subdirectory: str | None = None
    build_discarder: JenkinsDiscarder | None = None
    parallels_always_fail_fast: StrictBool | None = None
    disable_restart_from_stage: StrictBool | None = None

    def render(self) -> list[str]:
        lines = []
        if self.timeout:
            lines.append(
                f"timeout(time: {self.timeout.time}, unit: {groovy(self.timeout.unit)})"
            )
        for field, native in (
            ("retry", "retry"),
            ("quiet_period", "quietPeriod"),
            ("override_index_triggers", "overrideIndexTriggers"),
            ("skip_default_checkout", "skipDefaultCheckout"),
            ("checkout_to_subdirectory", "checkoutToSubdirectory"),
        ):
            value = getattr(self, field)
            if value is not None:
                lines.append(f"{native}({groovy(value)})")
        for field, native in (
            ("timestamps", "timestamps"),
            ("disable_resume", "disableResume"),
            ("new_container_per_stage", "newContainerPerStage"),
            ("skip_stages_after_unstable", "skipStagesAfterUnstable"),
            ("parallels_always_fail_fast", "parallelsAlwaysFailFast"),
            ("disable_restart_from_stage", "disableRestartFromStage"),
        ):
            if getattr(self, field):
                lines.append(f"{native}()")
        if self.disable_concurrent_builds:
            suffix = (
                ""
                if self.abort_previous is None
                else f"abortPrevious: {groovy(self.abort_previous)}"
            )
            lines.append(f"disableConcurrentBuilds({suffix})")
        if self.preserve_stashes is not None:
            lines.append(f"preserveStashes(buildCount: {self.preserve_stashes})")
        if self.build_discarder:
            fields = ", ".join(
                f"{native}: {groovy(str(value))}"
                for key, native in (
                    ("days_to_keep", "daysToKeepStr"),
                    ("num_to_keep", "numToKeepStr"),
                    ("artifact_days_to_keep", "artifactDaysToKeepStr"),
                    ("artifact_num_to_keep", "artifactNumToKeepStr"),
                )
                if (value := getattr(self.build_discarder, key)) is not None
            )
            lines.append(f"buildDiscarder(logRotator({fields}))")
        return lines


class JenkinsUpstream(Directive):
    upstream_projects: str
    threshold: Literal["SUCCESS", "UNSTABLE", "FAILURE"] | None = None


class JenkinsTriggers(Directive):
    cron: str | None = None
    poll_scm: str | None = None
    upstream: JenkinsUpstream | None = None

    def render(self) -> list[str]:
        lines = []
        if self.cron is not None:
            lines.append(f"cron({groovy(self.cron)})")
        if self.poll_scm is not None:
            lines.append(f"pollSCM({groovy(self.poll_scm)})")
        if self.upstream:
            threshold = (
                ""
                if self.upstream.threshold is None
                else f", threshold: hudson.model.Result.{self.upstream.threshold}"
            )
            lines.append(
                f"upstream(upstreamProjects: {groovy(self.upstream.upstream_projects)}{threshold})"
            )
        return lines


class JenkinsParameter(Directive):
    type: Literal["string", "text", "booleanParam", "choice", "password"]
    name: str
    description: str | None = None
    default_value: Scalar | None = None
    choices: list[str] | None = None
    trim: StrictBool | None = None

    def render(self) -> str:
        parts = [f"name: {groovy(self.name)}"]
        for key, native in (
            ("default_value", "defaultValue"),
            ("choices", "choices"),
            ("description", "description"),
            ("trim", "trim"),
        ):
            value = getattr(self, key)
            if value is not None:
                parts.append(f"{native}: {groovy(value)}")
        return f"{self.type}(" + ", ".join(parts) + ")"


class JenkinsInput(Directive):
    message: str
    id: str | None = None
    ok: str | None = None
    submitter: str | None = None
    submitter_parameter: str | None = None
    parameters: list[JenkinsParameter] | None = None


class JenkinsCondition(Directive):
    kind: Literal[
        "branch",
        "buildingTag",
        "tag",
        "changelog",
        "changeset",
        "changeRequest",
        "environment",
        "equals",
        "expression",
        "triggeredBy",
        "allOf",
        "anyOf",
        "not",
    ]
    value: str | None = None
    arguments: dict[str, Scalar] | None = None
    children: list[JenkinsCondition] | None = None

    def render(self, indent: str) -> list[str]:
        if self.kind in ("allOf", "anyOf", "not"):
            return [
                f"{indent}{self.kind} {{",
                *[
                    line
                    for child in self.children or []
                    for line in child.render(indent + "    ")
                ],
                f"{indent}}}",
            ]
        if self.kind == "expression":
            return [f"{indent}expression {{ {self.value or ''} }}"]
        if self.arguments:
            args = ", ".join(
                f"{key}: {groovy(value)}" for key, value in self.arguments.items()
            )
            return [f"{indent}{self.kind} {args}"]
        return [
            f"{indent}{self.kind}"
            + (f" {groovy(self.value)}" if self.value is not None else "()")
        ]


class JenkinsWhen(Directive):
    conditions: list[JenkinsCondition]
    before_agent: StrictBool | None = None
    before_input: StrictBool | None = None
    before_options: StrictBool | None = None

    def render(self, indent: str) -> list[str]:
        lines = [f"{indent}when {{"]
        for key, native in (
            ("before_agent", "beforeAgent"),
            ("before_input", "beforeInput"),
            ("before_options", "beforeOptions"),
        ):
            value = getattr(self, key)
            if value is not None:
                lines.append(f"{indent}    {native} {groovy(value)}")
        for condition in self.conditions:
            lines.extend(condition.render(indent + "    "))
        return [*lines, f"{indent}}}"]


class JenkinsAxis(Directive):
    name: str
    values: list[str]


class JenkinsExcludeAxis(Directive):
    name: str
    values: list[str] | None = None
    not_values: list[str] | None = None


class JenkinsExclude(Directive):
    axes: list[JenkinsExcludeAxis]


class JenkinsStageDirectives(Directive):
    agent: JenkinsAgent | None = None
    environment: dict[str, str | JenkinsCredential] | None = None
    tools: dict[str, str] | None = None
    options: list[str] | JenkinsOptions | None = None
    post: dict[str, list[str]] | None = None
    when: str | JenkinsWhen | None = None
    input: JenkinsInput | None = None

    def set_when(self, condition: str | JenkinsWhen) -> Self:
        self.when = condition
        return self


class JenkinsStage(JenkinsStageDirectives):
    name: str
    steps: list[str] = Field(default_factory=list)
    parallel: dict[str, JenkinsStage] | None = None
    stages: list[JenkinsStage] | None = None
    matrix: JenkinsMatrix | None = None
    fail_fast: StrictBool | None = None

    def add_step(self, step: str) -> Self:
        self.steps.append(step)
        return self


class JenkinsMatrix(JenkinsStageDirectives):
    axes: list[JenkinsAxis]
    stages: list[JenkinsStage]
    excludes: list[JenkinsExclude] | None = None


JenkinsStage.model_rebuild()
