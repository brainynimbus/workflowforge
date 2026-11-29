"""Azure DevOps Pipelines support for WorkflowForge.

Minimal, type-safe models to generate Azure Pipelines YAML for
Python CI matrices and common steps.
"""

from __future__ import annotations

from io import StringIO
import logging
import os
from pathlib import Path
import shutil
from typing import Any

from pydantic import BaseModel, Field
from ruamel.yaml import YAML

from .pinning import annotate_azure_devops
from .pipeline_validation import render_validated, ValidationResult
from .security import security_comments

logger = logging.getLogger(__name__)


# Steps


class ADOStep(BaseModel):
    """Abstract base for Azure Pipelines steps."""

    def to_dict(self) -> dict[str, Any]:  # pragma: no cover - implemented by subclasses
        raise NotImplementedError


class ADOTaskStep(ADOStep):
    """Represents a `- task:` step.

    Example:
    - task: UsePythonVersion@0
      inputs:
        versionSpec: '3.13'
      displayName: Use Python 3.13
    """

    task: str = Field(..., description="Task spec, e.g., UsePythonVersion@0")
    inputs: dict[str, Any] | None = Field(
        default=None, description="Task inputs under 'inputs' key"
    )
    displayName: str | None = Field(default=None, description="Friendly step name")

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"task": self.task}
        if self.inputs:
            result["inputs"] = self.inputs
        if self.displayName:
            result["displayName"] = self.displayName
        return result


class ADOScriptStep(ADOStep):
    """Represents a `- script:` step."""

    script: str = Field(..., description="Inline script to execute")
    displayName: str | None = Field(default=None, description="Friendly step name")

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"script": self.script}
        if self.displayName:
            result["displayName"] = self.displayName
        return result


def task(
    task_spec: str, inputs: dict[str, Any] | None = None, name: str | None = None
) -> ADOTaskStep:
    """Factory to create a task step."""
    return ADOTaskStep(task=task_spec, inputs=inputs, displayName=name)


def script(cmd: str, name: str | None = None) -> ADOScriptStep:
    """Factory to create a script step."""
    return ADOScriptStep(script=cmd, displayName=name)


# Jobs and strategies


class ADOStrategy(BaseModel):
    """Strategy with matrix support."""

    matrix: dict[str, dict[str, Any]] | None = Field(
        default=None, description="Matrix entries (name -> variables map)"
    )

    def to_dict(self) -> dict[str, Any]:
        return {"matrix": self.matrix} if self.matrix else {}


def strategy(matrix: dict[str, dict[str, Any]] | None = None) -> ADOStrategy:
    return ADOStrategy(matrix=matrix)


class ADOJob(BaseModel):
    """Represents a job entry with steps and optional matrix strategy."""

    name: str = Field(..., description="Job name identifier")
    vm_image: str = Field("ubuntu-latest", description="Microsoft-hosted image")
    strategy: ADOStrategy | None = Field(None, description="Job strategy")
    variables: dict[str, Any] | None = Field(
        default=None, description="Job-level variables"
    )
    steps: list[ADOStep] = Field(default_factory=list, description="Job steps")

    def add_step(self, step: ADOStep) -> ADOJob:
        self.steps.append(step)
        return self

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "job": self.name,
            "pool": {"vmImage": self.vm_image},
            "steps": [s.to_dict() for s in self.steps],
        }
        if self.variables:
            data["variables"] = self.variables
        if self.strategy:
            strat = self.strategy.to_dict()
            if strat:
                data["strategy"] = strat
        return data


def job(
    name: str,
    vm_image: str = "ubuntu-latest",
    strategy: ADOStrategy | None = None,
    variables: dict[str, Any] | None = None,
) -> ADOJob:
    return ADOJob(name=name, vm_image=vm_image, strategy=strategy, variables=variables)


# Pipeline


class ADOPipeline(BaseModel):
    """Top-level Azure Pipelines YAML structure (minimal)."""

    name: str | None = Field(None, description="Pipeline name")
    trigger: list[str] | None = Field(
        default=None, description="CI trigger branches (shorthand list)"
    )
    pr: list[str] | None = Field(
        default=None, description="PR trigger branches (shorthand list)"
    )
    variables: dict[str, Any] | None = Field(
        default=None, description="Root variables map"
    )
    jobs: list[ADOJob] = Field(default_factory=list, description="Pipeline jobs")

    def add_job(self, j: ADOJob) -> ADOPipeline:
        self.jobs.append(j)
        return self

    def to_yaml(self) -> str:
        data: dict[str, Any] = {}
        if self.name:
            data["name"] = self.name
        if self.trigger is not None:
            data["trigger"] = self.trigger
        if self.pr is not None:
            data["pr"] = self.pr
        if self.variables:
            data["variables"] = self.variables
        data["jobs"] = [j.to_dict() for j in self.jobs]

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
        return "\n".join(
            ["# Do not modify - Generated with WorkflowForge", *security, content]
        )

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
    trigger: list[str] | None = None,
    pr: list[str] | None = None,
    variables: dict[str, Any] | None = None,
) -> ADOPipeline:
    return ADOPipeline(name=name, trigger=trigger, pr=pr, variables=variables)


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
