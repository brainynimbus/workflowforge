"""Define GitHub Actions workflows."""

import logging
import os
import shutil
from io import StringIO
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from .documentation import generate_workflow_readme
from .execution import Defaults, Env, EnvValue, TokenPermissions
from .generated_header import generated_header
from .job import Job
from .pinning import annotate_github_actions
from .pipeline_validation import ValidationResult, render_validated
from .reusable_workflows import CacheMode, Concurrency, ReusableWorkflowJob
from .security import security_comments
from .triggers import Trigger
from .visualization import visualizer

logger = logging.getLogger(__name__)


class Workflow(BaseModel):
    """Represents a complete GitHub Actions workflow."""

    name: str = Field(..., description="Workflow name")
    run_name: str | None = None
    cache_mode: CacheMode | None = None
    on: dict[str, Any] | Trigger | list[Trigger] = Field(
        ..., description="Workflow triggers", union_mode="left_to_right"
    )
    jobs: dict[str, Job | ReusableWorkflowJob] = Field(
        default_factory=dict, description="Workflow jobs"
    )
    env: Env | None = Field(None, description="Workflow environment variables")
    defaults: Defaults | dict[str, Any] | None = Field(
        None, description="Default settings"
    )
    concurrency: str | Concurrency | dict[str, Any] | None = Field(
        None, description="Concurrency control"
    )
    permissions: (
        TokenPermissions | dict[str, str] | Literal["read-all", "write-all"] | None
    ) = Field(None, description="Workflow permissions")

    @field_validator("jobs", mode="before")
    @classmethod
    def _parse_call_jobs(cls, value: Any) -> Any:
        # Do not silently discard call-only keys through the legacy Job model.
        if not isinstance(value, dict):
            return value
        return {
            key: (
                ReusableWorkflowJob.model_validate(job)
                if isinstance(job, dict)
                and {"uses", "with", "with_", "secrets"} & job.keys()
                else job
            )
            for key, job in value.items()
        }

    def add_job(self, job_id: str, job: Job | ReusableWorkflowJob) -> "Workflow":
        """Add a job to the workflow."""
        self.jobs[job_id] = job
        return self

    def set_env(self, key: str, value: EnvValue) -> "Workflow":
        """Set a global environment variable."""
        if self.env is None:
            self.env = {}
        self.env[key] = value
        return self

    def to_yaml(self) -> str:
        """Convert workflow to YAML format."""
        workflow_dict = {
            "name": self.name,
            "on": self._serialize_triggers(),
            "jobs": {
                job_id: job.model_dump(exclude_none=True)
                for job_id, job in self.jobs.items()
            },
        }

        if self.run_name is not None:
            workflow_dict["run-name"] = self.run_name
        if self.cache_mode is not None:
            workflow_dict["cache-mode"] = self.cache_mode
        if self.env is not None:
            workflow_dict["env"] = self.env
        if self.defaults is not None:
            workflow_dict["defaults"] = (
                self.defaults.model_dump(by_alias=True, exclude_none=True)
                if isinstance(self.defaults, Defaults)
                else self.defaults
            )
        if self.concurrency is not None:
            workflow_dict["concurrency"] = (
                self.concurrency.model_dump(by_alias=True, exclude_none=True)
                if isinstance(self.concurrency, Concurrency)
                else self.concurrency
            )
        if self.permissions is not None:
            workflow_dict["permissions"] = (
                self.permissions.model_dump(by_alias=True, exclude_none=True)
                if isinstance(self.permissions, TokenPermissions)
                else self.permissions
            )

        security = security_comments("github", workflow_dict)
        workflow_dict = annotate_github_actions(workflow_dict)

        # Quote long commands before dumping to avoid plain-scalar folding
        # introducing trailing spaces without changing the command itself.
        for job in workflow_dict["jobs"].values():
            for step in job.get("steps") or []:
                for field in (
                    "run",
                    "if",
                    "name",
                    "working-directory",
                    "timeout-minutes",
                    "continue-on-error",
                ):
                    value = step.get(field)
                    if isinstance(value, str) and len(value) > 100:
                        step[field] = DoubleQuotedScalarString(value)

        yaml = YAML()
        yaml.default_flow_style = False
        yaml.indent(mapping=2, sequence=4, offset=2)
        yaml.width = 120
        yaml.preserve_quotes = True

        stream = StringIO()
        yaml.dump(workflow_dict, stream)
        yaml_content = stream.getvalue()

        return "\n".join([*generated_header(), *security, yaml_content])

    def generate_readme(self) -> str:
        """Generate deterministic README documentation."""

        return generate_workflow_readme(self.to_yaml(), "github")

    def generate_diagram(self, output_format: str = "png") -> str:
        """Generate visual diagram of this workflow.

        Args:
            output_format: Output format (png, svg, pdf, dot)

        Returns:
            Path to generated diagram file
        """

        viz = visualizer(output_format=output_format)
        return viz.generate_github_diagram(self)

    def _render_validated(self) -> tuple[str, ValidationResult]:
        return render_validated("github", self.to_yaml)

    def validate(self) -> ValidationResult:  # type: ignore[override]
        """Validate the pipeline without writing files or executing steps."""
        return self._render_validated()[1]

    def save(
        self,
        filepath: str | None = None,
        generate_readme: bool = False,
        generate_diagram: bool = True,
        scan_with_checkov: bool = False,
        *,
        strict: bool = False,
    ) -> None:
        """Save workflow to YAML file.

        Args:
            filepath: Path to save the workflow YAML (default: workflow name + .yml)
            generate_readme: Whether to also generate a README file
            generate_diagram: Whether to generate visual diagram
        """
        if filepath is None:
            # Generate filename from workflow name
            safe_name = self.name.lower().replace(" ", "-").replace("_", "-")
            filepath = f"{safe_name}.yml"

        if strict:
            content, result = self._render_validated()
            result.require_valid(include_warnings=True)
        else:
            content = self.to_yaml()
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        if generate_readme:
            path = Path(filepath)
            readme_path = path.with_name(f"{path.stem}_README.md")
            readme_path.write_text(
                generate_workflow_readme(content, "github"), encoding="utf-8"
            )

        if generate_diagram:
            diagram_path = self.generate_diagram()
            logger.info("Workflow diagram saved: %s", diagram_path)

        if scan_with_checkov:
            # Optionally scan the generated workflow with Checkov.
            try:
                import subprocess  # nosec B404

                checkov_path = shutil.which("checkov")
                if checkov_path is None:
                    logger.warning("Checkov not found; skipping scan.")
                    return

                target = Path(filepath).resolve()
                cwd = Path(os.getcwd()).resolve()
                # Restrict scanning to files inside the workspace.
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
                    "github_actions",
                    "--file",
                    str(target),
                ]
                subprocess.run(cmd, check=False)  # nosec B603
            except Exception:
                # Keep optional scan failures non-blocking.
                logger.warning("Checkov scan encountered an error; continuing.")

    def _serialize_triggers(self) -> str | list[str] | dict[str, Any]:
        """Serialize triggers for YAML output."""
        if isinstance(self.on, list):
            result: dict[str, Any] = {}
            for trigger in self.on:
                definition = (
                    trigger.to_dict() if isinstance(trigger, Trigger) else trigger
                )
                items = (
                    definition if isinstance(definition, dict) else {definition: None}
                )
                for event, config in items.items():
                    if event in result:
                        if event == "schedule" and isinstance(config, list):
                            result[event].extend(config)
                            continue
                        raise ValueError(
                            "Duplicate workflow trigger; use one definition per event"
                        )
                    result[event] = config or None
            return result
        if hasattr(self.on, "to_dict"):
            return self.on.to_dict()
        return self.on
