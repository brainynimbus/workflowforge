"""Clase principal para definir workflows de GitHub Actions."""

from io import StringIO
import logging
import os
from pathlib import Path
import shutil
from typing import Any, Literal

from pydantic import BaseModel, Field
from ruamel.yaml import YAML

from .documentation import generate_workflow_readme
from .job import Job
from .pinning import annotate_github_actions
from .pipeline_validation import render_validated, ValidationResult
from .security import security_comments
from .triggers import Trigger
from .visualization import visualizer

logger = logging.getLogger(__name__)


class Workflow(BaseModel):
    """Represents a complete GitHub Actions workflow."""

    name: str = Field(..., description="Nombre del workflow")
    on: dict[str, Any] | Trigger | list[Trigger] = Field(
        ..., description="Eventos que disparan el workflow", union_mode="left_to_right"
    )
    jobs: dict[str, Job] = Field(default_factory=dict, description="Jobs del workflow")
    env: dict[str, str] | None = Field(
        None, description="Variables de entorno globales"
    )
    defaults: dict[str, Any] | None = Field(
        None, description="Configuraciones por defecto"
    )
    concurrency: str | dict[str, Any] | None = Field(
        None, description="Control de concurrencia"
    )
    permissions: dict[str, str] | Literal["read-all", "write-all"] | None = Field(
        None, description="Permisos del workflow"
    )

    def add_job(self, job_id: str, job: Job) -> "Workflow":
        """Add a job to the workflow."""
        self.jobs[job_id] = job
        return self

    def set_env(self, key: str, value: str) -> "Workflow":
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

        if self.env:
            workflow_dict["env"] = self.env
        if self.defaults:
            workflow_dict["defaults"] = self.defaults
        if self.concurrency:
            workflow_dict["concurrency"] = self.concurrency
        if self.permissions:
            workflow_dict["permissions"] = self.permissions

        security = security_comments("github", workflow_dict)
        workflow_dict = annotate_github_actions(workflow_dict)

        yaml = YAML()
        yaml.default_flow_style = False
        yaml.indent(mapping=2, sequence=4, offset=2)
        yaml.width = 120
        yaml.preserve_quotes = True

        stream = StringIO()
        yaml.dump(workflow_dict, stream)
        yaml_content = stream.getvalue()

        return "\n".join(
            ["# Do not modify - Generated with WorkflowForge", *security, yaml_content]
        )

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
            # Merge multiple triggers into one mapping.
            result: dict[str, Any] = {}
            for trigger in self.on:
                if hasattr(trigger, "to_dict"):
                    trigger_dict = trigger.to_dict()
                    if isinstance(trigger_dict, dict):
                        # Merge each trigger's dictionary.
                        for key, value in trigger_dict.items():
                            if value is None or (isinstance(value, dict) and not value):
                                result[key] = None
                            else:
                                result[key] = value
                    elif isinstance(trigger_dict, str):
                        result[trigger_dict] = None
                elif isinstance(trigger, str):
                    result[trigger] = None
            return result
        elif hasattr(self.on, "to_dict"):
            return self.on.to_dict()
        return self.on
