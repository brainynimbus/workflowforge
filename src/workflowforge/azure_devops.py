"""Typed Azure DevOps Pipelines configuration."""

from __future__ import annotations

import logging
import os
import shutil
from io import StringIO
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny, StrictBool, StrictInt
from pydantic.alias_generators import to_camel
from ruamel.yaml import YAML

from .generated_header import generated_header
from .pinning import annotate_azure_devops
from .pipeline_validation import ValidationResult, render_validated
from .security import security_comments

logger = logging.getLogger(__name__)


class ADOModel(BaseModel):
    """Preserve Azure's native camelCase keys and explicit false/zero values."""

    model_config = ConfigDict(
        extra="forbid", populate_by_name=True, alias_generator=to_camel
    )

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, exclude_none=True)


class ADOFilter(ADOModel):
    include: list[str] | None = None
    exclude: list[str] | None = None


class ADOCITrigger(ADOModel):
    batch: StrictBool | None = None
    branches: ADOFilter | None = None
    paths: ADOFilter | None = None
    tags: ADOFilter | None = None


class ADOPRTrigger(ADOModel):
    auto_cancel: StrictBool | None = None
    branches: ADOFilter | None = None
    paths: ADOFilter | None = None
    drafts: StrictBool | None = None


class ADOSchedule(ADOModel):
    cron: str
    display_name: str | None = None
    branches: ADOFilter | None = None
    always: StrictBool | None = None
    batch: StrictBool | None = None


class ADOPool(ADOModel):
    name: str | None = None
    vm_image: str | None = None
    demands: str | list[str] | None = None


class ADOContainerSettings(ADOModel):
    endpoint: str | None = None
    options: str | None = None
    env: dict[str, str] | None = None
    ports: list[str] | None = None
    volumes: list[str] | None = None
    map_docker_socket: StrictBool | None = None
    mount_read_only: ADOMountReadOnly | None = None


class ADOContainer(ADOContainerSettings):
    image: str


class ADOMountReadOnly(ADOModel):
    work: StrictBool | None = None
    externals: StrictBool | None = None
    tools: StrictBool | None = None
    tasks: StrictBool | None = None


class ADORepositoryTrigger(ADOModel):
    branches: ADOFilter | None = None
    paths: ADOFilter | None = None
    tags: ADOFilter | None = None


class ADORepositoryResource(ADOModel):
    repository: str
    type: Literal["git", "github", "githubenterprise", "bitbucket"]
    name: str
    endpoint: str | None = None
    ref: str | None = None
    trigger: Literal["none"] | list[str] | ADORepositoryTrigger | None = None


class ADOPipelineResourceTrigger(ADOModel):
    enabled: StrictBool | None = None
    branches: list[str] | ADOFilter | None = None
    stages: list[str] | None = None
    tags: list[str] | None = None


class ADOPipelineResource(ADOModel):
    pipeline: str
    source: str
    project: str | None = None
    version: str | None = None
    branch: str | None = None
    tags: list[str] | None = None
    trigger: Literal["none", True] | ADOPipelineResourceTrigger | None = None


class ADOContainerResourceTrigger(ADOModel):
    enabled: StrictBool | None = None
    tags: ADOFilter | Literal["none", True] | None = None


class ADOContainerResource(ADOContainerSettings):
    container: str
    image: str | None = None
    type: str | None = None
    trigger: Literal["none", True] | ADOContainerResourceTrigger | None = None
    azure_subscription: str | None = None
    resource_group: str | None = None
    registry: str | None = None
    repository: str | None = None
    local_image: StrictBool | None = None

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        return {"container": data.pop("container"), **data}


class ADOBuildResource(ADOModel):
    build: str
    type: str
    connection: str
    source: str
    version: str | None = None
    branch: str | None = None
    trigger: Literal["none", True] | None = None


class ADOPackageResource(ADOModel):
    package: str
    type: Literal["npm", "NuGet"]
    connection: str
    name: str
    version: str | None = None
    tag: str | None = None
    trigger: Literal["none", True] | None = None


class ADOWebhookFilter(ADOModel):
    path: str
    value: str


class ADOWebhookResource(ADOModel):
    webhook: str
    connection: str
    type: str | None = None
    filters: list[ADOWebhookFilter] | None = None


class ADOResources(ADOModel):
    repositories: list[ADORepositoryResource] | None = None
    pipelines: list[ADOPipelineResource] | None = None
    containers: list[ADOContainerResource] | None = None
    builds: list[ADOBuildResource] | None = None
    packages: list[ADOPackageResource] | None = None
    webhooks: list[ADOWebhookResource] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            key: [resource.to_dict() for resource in entries]
            for key in (
                "repositories",
                "pipelines",
                "containers",
                "builds",
                "packages",
                "webhooks",
            )
            if (entries := getattr(self, key)) is not None
        }


class ADOVariable(ADOModel):
    name: str
    value: str
    readonly: StrictBool | None = None


class ADOVariableGroup(ADOModel):
    group: str


class ADOTemplate(ADOModel):
    template: str
    parameters: dict[str, Any] | None = None


ADOVariables = dict[str, Any] | list[ADOVariable | ADOVariableGroup | ADOTemplate]
ADOTrigger = list[str] | Literal["none"] | ADOCITrigger
ADOPullRequest = list[str] | Literal["none"] | ADOPRTrigger


class ADOParameter(ADOModel):
    name: str
    type: Literal[
        "string",
        "number",
        "boolean",
        "object",
        "step",
        "stepList",
        "job",
        "jobList",
        "deployment",
        "deploymentList",
        "stage",
        "stageList",
    ]
    display_name: str | None = None
    default: Any = None
    values: list[Any] | None = None


class ADOStep(ADOModel):
    """Base for executable Azure Pipelines steps."""

    def to_dict(self) -> dict[str, Any]:
        if type(self) is ADOStep:
            raise ValueError("A concrete Azure step is required")
        return super().to_dict()


class ADOStepTarget(ADOModel):
    container: str | None = None
    commands: Literal["any", "restricted"] | None = None
    settable_variables: list[str] | Literal["none"] | None = None


class ADOExecutableStep(ADOStep):
    """Controls shared by native task and script shortcuts."""

    # Preserve the legacy public attribute and constructor spelling.
    displayName: str | None = Field(None, alias="displayName")
    name: str | None = None
    condition: str | None = None
    continue_on_error: StrictBool | None = None
    enabled: StrictBool | None = None
    env: dict[str, str] | None = None
    timeout_in_minutes: StrictInt | str | None = None
    retry_count_on_task_failure: StrictInt | str | None = None
    target: str | ADOStepTarget | None = None

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        # The native discriminator must be the first key.
        kind = next(
            key
            for key in (
                "task",
                "script",
                "bash",
                "pwsh",
                "powershell",
                "checkout",
                "publish",
                "download",
                "downloadBuild",
                "getPackage",
                "reviewApp",
            )
            if key in data
        )
        return {kind: data.pop(kind), **data}


class ADOTaskStep(ADOExecutableStep):
    task: str
    inputs: dict[str, Any] | None = None


class ADOShellStep(ADOExecutableStep):
    working_directory: str | None = None
    fail_on_stderr: StrictBool | None = Field(None, alias="failOnStderr")


class ADOScriptStep(ADOShellStep):
    script: str


class ADOBashStep(ADOShellStep):
    bash: str


class ADOPowerShellControls(ADOShellStep):
    error_action_preference: Literal["stop", "continue", "silentlyContinue"] | None = (
        None
    )
    ignore_last_exit_code: StrictBool | None = Field(None, alias="ignoreLASTEXITCODE")


class ADOPwshStep(ADOPowerShellControls):
    pwsh: str


class ADOPowerShellStep(ADOPowerShellControls):
    powershell: str


class ADOCheckoutStep(ADOExecutableStep):
    checkout: str
    clean: StrictBool | None = None
    fetch_depth: StrictInt | str | None = None
    fetch_filter: str | None = None
    fetch_tags: StrictBool | None = None
    lfs: StrictBool | None = None
    persist_credentials: StrictBool | None = None
    submodules: StrictBool | Literal["recursive"] | None = None
    path: str | None = None
    sparse_checkout_directories: str | None = None
    sparse_checkout_patterns: str | None = None
    workspace_repo: StrictBool | None = None


class ADOPublishStep(ADOExecutableStep):
    publish: str
    artifact: str | None = None


class ADODownloadStep(ADOExecutableStep):
    download: str
    artifact: str | None = None
    patterns: str | None = None


class ADODownloadBuildStep(ADOExecutableStep):
    download_build: str
    artifact: str | None = None
    path: str | None = None
    patterns: str | None = None


class ADOGetPackageStep(ADOExecutableStep):
    get_package: str
    path: str | None = None


class ADOReviewAppStep(ADOExecutableStep):
    review_app: str


ADOPipelineStep = (
    ADOTaskStep
    | ADOScriptStep
    | ADOBashStep
    | ADOPwshStep
    | ADOPowerShellStep
    | ADOCheckoutStep
    | ADOPublishStep
    | ADODownloadStep
    | ADODownloadBuildStep
    | ADOGetPackageStep
    | ADOReviewAppStep
    | ADOTemplate
    | ADOStep
)


def task(
    task_spec: str,
    inputs: dict[str, Any] | None = None,
    name: str | None = None,
    **controls: Any,
) -> ADOTaskStep:
    """Create a native task step."""
    return ADOTaskStep(task=task_spec, inputs=inputs, displayName=name, **controls)


def script(cmd: str, name: str | None = None, **controls: Any) -> ADOScriptStep:
    """Create an inline command-line step."""
    return ADOScriptStep(script=cmd, displayName=name, **controls)


class ADOStrategy(ADOModel):
    matrix: dict[str, dict[str, Any]] | str | None = None
    max_parallel: StrictInt | str | None = None
    parallel: StrictInt | str | None = None


def strategy(
    matrix: dict[str, dict[str, Any]] | str | None = None,
    *,
    max_parallel: int | str | None = None,
    parallel: int | str | None = None,
) -> ADOStrategy:
    return ADOStrategy(matrix=matrix, max_parallel=max_parallel, parallel=parallel)


class ADOWorkspace(ADOModel):
    clean: Literal["outputs", "resources", "all"]


class ADOJobUses(ADOModel):
    repositories: list[str] | None = None
    pools: list[str] | None = None


class ADOJob(ADOModel):
    name: str
    vm_image: str | None = "ubuntu-latest"
    strategy: ADOStrategy | None = None
    variables: ADOVariables | None = None
    steps: list[SerializeAsAny[ADOPipelineStep]] = Field(default_factory=list)
    display_name: str | None = None
    depends_on: str | list[str] | None = None
    condition: str | None = None
    continue_on_error: StrictBool | str | None = None
    timeout_in_minutes: StrictInt | str | None = None
    cancel_timeout_in_minutes: StrictInt | str | None = None
    pool: str | ADOPool | None = None
    container: str | ADOContainer | None = None
    services: dict[str, str | ADOContainer] | None = None
    workspace: ADOWorkspace | None = None
    uses: ADOJobUses | None = None

    template_context: dict[str, Any] | None = None

    def add_step(self, step: ADOPipelineStep) -> Self:
        self.steps.append(step)
        return self

    def to_dict(self, *, inherited_pool: bool = False) -> dict[str, Any]:
        data = self.model_dump(
            by_alias=True, exclude_none=True, exclude={"name", "vm_image", "steps"}
        )
        if (
            self.pool is None
            and self.vm_image is not None
            and (not inherited_pool or "vm_image" in self.model_fields_set)
        ):
            data["pool"] = {"vmImage": self.vm_image}
        if data.get("strategy") == {}:
            data.pop("strategy")
        return {"job": self.name, **data, "steps": [s.to_dict() for s in self.steps]}


def job(
    name: str,
    vm_image: str | None = "ubuntu-latest",
    strategy: ADOStrategy | None = None,
    variables: ADOVariables | None = None,
    **controls: Any,
) -> ADOJob:
    return ADOJob(
        name=name, vm_image=vm_image, strategy=strategy, variables=variables, **controls
    )


class ADOEnvironment(ADOModel):
    """Deployment environment or a specific resource within it."""

    name: str
    resource_name: str | None = None
    resource_id: StrictInt | None = None
    resource_type: Literal["virtualMachine", "Kubernetes"] | None = None
    tags: str | None = None


class ADOLifecycleHook(ADOModel):
    """Steps and optional agent pool for a deployment lifecycle hook."""

    steps: list[SerializeAsAny[ADOPipelineStep]] = Field(default_factory=list)
    pool: str | ADOPool | None = None

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump(by_alias=True, exclude_none=True, exclude={"steps"})
        return {**data, "steps": [step.to_dict() for step in self.steps]}


class ADODeploymentOutcome(ADOModel):
    success: ADOLifecycleHook | None = None
    failure: ADOLifecycleHook | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            key: hook.to_dict()
            for key in ("success", "failure")
            if (hook := getattr(self, key)) is not None
        }


class ADODeploymentLifecycle(ADOModel):
    pre_deploy: ADOLifecycleHook | None = None
    deploy: ADOLifecycleHook | None = None
    route_traffic: ADOLifecycleHook | None = None
    post_route_traffic: ADOLifecycleHook | None = None
    on: ADODeploymentOutcome | None = None

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump(
            by_alias=True,
            exclude_none=True,
            exclude={
                "pre_deploy",
                "deploy",
                "route_traffic",
                "post_route_traffic",
                "on",
            },
        )
        for field, key in (
            ("pre_deploy", "preDeploy"),
            ("deploy", "deploy"),
            ("route_traffic", "routeTraffic"),
            ("post_route_traffic", "postRouteTraffic"),
            ("on", "on"),
        ):
            hook = getattr(self, field)
            if hook is not None:
                data[key] = hook.to_dict()
        return data


class ADORunOnce(ADODeploymentLifecycle):
    """Run the deployment lifecycle once."""


class ADORolling(ADODeploymentLifecycle):
    """Deploy to virtual-machine resources in batches."""

    max_parallel: StrictInt | str


class ADOCanary(ADODeploymentLifecycle):
    """Deploy in incremental batches."""

    increments: list[StrictInt]


class ADODeploymentStrategy(ADOModel):
    run_once: ADORunOnce | None = None
    rolling: ADORolling | None = None
    canary: ADOCanary | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            native: value.to_dict()
            for field, native in (
                ("run_once", "runOnce"),
                ("rolling", "rolling"),
                ("canary", "canary"),
            )
            if (value := getattr(self, field)) is not None
        }


class ADODeployment(ADOModel):
    """A native deployment job, not an agent job with a matrix."""

    deployment: str
    environment: str | ADOEnvironment
    strategy: ADODeploymentStrategy
    display_name: str | None = None
    depends_on: str | list[str] | None = None
    condition: str | None = None
    pool: str | ADOPool | None = None
    variables: ADOVariables | None = None
    timeout_in_minutes: StrictInt | str | None = None
    cancel_timeout_in_minutes: StrictInt | str | None = None
    continue_on_error: StrictBool | str | None = None
    workspace: ADOWorkspace | None = None
    uses: ADOJobUses | None = None
    container: str | ADOContainer | None = None
    services: dict[str, str | ADOContainer] | None = None

    template_context: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump(by_alias=True, exclude_none=True, exclude={"strategy"})
        return {**data, "strategy": self.strategy.to_dict()}


class ADOStage(ADOModel):
    stage: str
    jobs: list[ADOJob | ADODeployment | ADOTemplate] = Field(default_factory=list)
    display_name: str | None = None
    depends_on: str | list[str] | None = None
    condition: str | None = None
    pool: str | ADOPool | None = None
    variables: ADOVariables | None = None
    lock_behavior: Literal["sequential", "runLatest"] | None = None
    trigger: Literal["manual", "automatic"] | None = None
    is_skippable: StrictBool | None = None

    template_context: dict[str, Any] | None = None

    def add_job(self, job: ADOJob | ADODeployment | ADOTemplate) -> Self:
        self.jobs.append(job)
        return self

    def to_dict(self, *, inherited_pool: bool = False) -> dict[str, Any]:
        data = self.model_dump(by_alias=True, exclude_none=True, exclude={"jobs"})
        return {
            **data,
            "jobs": [
                (
                    j.to_dict(inherited_pool=inherited_pool or self.pool is not None)
                    if isinstance(j, ADOJob)
                    else j.to_dict()
                )
                for j in self.jobs
            ],
        }


class ADOPipeline(ADOModel):
    """Top-level pipeline with one native layout: stages, jobs, steps or extends."""

    name: str | None = None
    trigger: ADOTrigger | None = None
    pr: ADOPullRequest | None = None
    variables: ADOVariables | None = None
    jobs: list[ADOJob | ADODeployment | ADOTemplate] = Field(default_factory=list)
    stages: list[ADOStage | ADOTemplate] = Field(default_factory=list)
    steps: list[SerializeAsAny[ADOPipelineStep]] = Field(default_factory=list)
    extends: ADOTemplate | None = None
    pool: str | ADOPool | None = None
    schedules: list[ADOSchedule] | None = None
    resources: ADOResources | None = None
    parameters: list[ADOParameter] | None = None
    append_commit_message_to_run_name: StrictBool | None = None
    lock_behavior: Literal["sequential", "runLatest"] | None = None

    def add_job(self, j: ADOJob | ADODeployment | ADOTemplate) -> Self:
        self.jobs.append(j)
        return self

    def add_stage(self, stage: ADOStage | ADOTemplate) -> Self:
        self.stages.append(stage)
        return self

    def add_step(self, step: ADOPipelineStep) -> Self:
        self.steps.append(step)
        return self

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump(
            by_alias=True,
            exclude_none=True,
            exclude={"jobs", "stages", "steps", "resources"},
        )
        if self.resources is not None:
            data["resources"] = self.resources.to_dict()
        for name in ("jobs", "stages", "steps"):
            entries = getattr(self, name)
            if entries:
                data[name] = [
                    (
                        item.to_dict(inherited_pool=self.pool is not None)
                        if isinstance(item, (ADOJob, ADOStage))
                        else item.to_dict()
                    )
                    for item in entries
                ]
        if not any(key in data for key in ("jobs", "stages", "steps", "extends")):
            data["jobs"] = []
        return data

    def to_yaml(self) -> str:
        data = self.to_dict()
        security = security_comments("azure", data)
        data = annotate_azure_devops(data)

        yaml = YAML()
        yaml.default_flow_style = False
        yaml.indent(mapping=2, sequence=4, offset=2)
        yaml.width = 120
        yaml.preserve_quotes = True

        stream = StringIO()
        yaml.dump(data, stream)
        content = stream.getvalue()
        return "\n".join([*generated_header(), *security, content])

    def _render_validated(self) -> tuple[str, ValidationResult]:
        return render_validated("azure", self.to_yaml)

    def validate(self) -> ValidationResult:  # type: ignore[override]
        """Validate the pipeline without writing files or executing steps."""
        return self._render_validated()[1]

    def save(
        self,
        filepath: str = "azure-pipelines.yml",
        scan_with_checkov: bool = False,
        *,
        strict: bool = False,
    ) -> None:
        if strict:
            content, result = self._render_validated()
            result.require_valid(include_warnings=True)
        else:
            content = self.to_yaml()
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        if scan_with_checkov:
            try:
                import subprocess  # nosec B404

                checkov_path = shutil.which("checkov")
                if checkov_path is None:
                    logger.warning("Checkov not found; skipping scan.")
                    return
                target = Path(filepath).resolve()
                cwd = Path(os.getcwd()).resolve()
                try:
                    target.relative_to(cwd)
                except ValueError:
                    logger.warning(
                        "Skipping Checkov: target path is outside workspace."
                    )
                    return
                if not target.is_file():
                    logger.warning("Skipping Checkov: target file does not exist.")
                    return
                cmd = [
                    checkov_path,
                    "--framework",
                    "azure_pipelines",
                    "--file",
                    str(target),
                ]
                subprocess.run(cmd, check=False)  # nosec B603
            except Exception:
                logger.warning("Checkov scan encountered an error; continuing.")


def pipeline(
    name: str | None = None,
    trigger: ADOTrigger | None = None,
    pr: ADOPullRequest | None = None,
    variables: ADOVariables | None = None,
    **controls: Any,
) -> ADOPipeline:
    return ADOPipeline(
        name=name, trigger=trigger, pr=pr, variables=variables, **controls
    )


# Templates


def python_ci_template_azure(
    python_versions: list[str] | None = None,
    branches: list[str] | None = None,
    os_list: list[str] | None = None,
    use_cache: bool = True,
) -> ADOPipeline:
    """Create a Python CI matrix pipeline for Azure Pipelines.

    Defaults follow WorkflowForge's N-2 policy. Pass python_versions explicitly
    to preserve downstream interpreter coverage, including older versions
    supported by the CI runner.

    - Uses UsePythonVersion@0 for each matrix entry
    - Installs dev dependencies and runs lint/type/tests similar to GitHub Actions
    """

    if python_versions is None:
        python_versions = ["3.13", "3.14", "3.15"]
    if branches is None:
        branches = ["main"]
    if os_list is None:
        os_list = ["ubuntu-latest", "windows-latest", "macOS-latest"]

    # Combine Python versions and operating systems.
    matrix_map: dict[str, dict[str, str]] = {}
    for v in python_versions:
        for os_name in os_list:
            key = f"Py{v.replace('.', '')}_{os_name.replace('-', '').replace('.', '')}"
            matrix_map[key] = {"python.version": v, "vmImage": os_name}

    pl = pipeline(name="Python CI", trigger=branches, pr=branches)

    test_job = job(
        name="Test",
        vm_image="$(vmImage)",
        strategy=strategy(matrix=matrix_map),
        variables=(
            {"PIP_CACHE_DIR": "$(Pipeline.Workspace)/.pip"} if use_cache else None
        ),
    )
    test_job.add_step(
        task(
            "UsePythonVersion@0",
            inputs={"versionSpec": "$(python.version)"},
            name="Use Python",
        )
    )
    if use_cache:
        test_job.add_step(
            task(
                "Cache@2",
                inputs={
                    "key": "pip | $(Agent.OS) | $(python.version) | pyproject.toml",
                    "restoreKeys": "pip | $(Agent.OS) | $(python.version)",
                    "path": "$(PIP_CACHE_DIR)",
                },
                name="Cache pip",
            )
        )
    test_job.add_step(script("python -m pip install --upgrade pip", name="Upgrade pip"))
    test_job.add_step(script("pip install -e .[dev]", name="Install deps"))
    test_job.add_step(script("black --check src/ tests/", name="Black"))
    test_job.add_step(script("isort --check-only src/ tests/", name="Isort"))
    test_job.add_step(script("flake8 src/ tests/ examples/", name="Flake8"))
    test_job.add_step(
        script("mypy --install-types --non-interactive src/", name="Mypy")
    )
    test_job.add_step(script("pytest -q", name="Pytest"))

    pl.add_job(test_job)
    return pl


# Public aliases
azure_pipeline = pipeline


def hello_world_template_azure(
    name: str = "Hello ADO",
    message: str = "Hello from WorkflowForge!",
    vm_image: str = "ubuntu-latest",
    branches: list[str] | None = None,
) -> ADOPipeline:
    """Create a minimal Azure Pipelines pipeline that prints a message.

    Args:
        name: Pipeline display name.
        message: Text to echo during the job.
        vm_image: Hosted image for the job.
        branches: CI trigger branches (default: ['main']).
    """
    if branches is None:
        branches = ["main"]

    pl = pipeline(name=name, trigger=branches, pr=branches)
    j = job(name="hello", vm_image=vm_image)
    j.add_step(script(f"echo {message}", name="Say hello"))
    pl.add_job(j)
    return pl
