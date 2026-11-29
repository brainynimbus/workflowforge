"""Jenkins pipeline generation for WorkflowForge."""

import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .documentation import generate_workflow_readme
from .generated_header import generated_header
from .pinning import (
    check_image,
    check_jenkins_step,
    check_library,
    collect_pinning_diagnostics,
    pinning_comments,
)
from .pipeline_validation import render_validated, ValidationResult
from .security import security_comments
from .visualization import visualizer

logger = logging.getLogger(__name__)


class JenkinsStage(BaseModel):
    """Represents a Jenkins pipeline stage."""

    name: str = Field(..., description="Stage name")
    steps: list[str] = Field(default_factory=list, description="Stage steps")
    when: str | None = Field(None, description="When condition")
    parallel: dict[str, "JenkinsStage"] | None = Field(
        None, description="Parallel stages"
    )

    def add_step(self, step: str) -> "JenkinsStage":
        """Add a step to the stage."""
        self.steps.append(step)
        return self

    def set_when(self, condition: str) -> "JenkinsStage":
        """Set when condition."""
        self.when = condition
        return self


class JenkinsAgent(BaseModel):
    """Represents Jenkins agent configuration."""

    label: str | None = Field(None, description="Agent label")
    docker: str | None = Field(None, description="Docker image")
    any: bool | None = Field(None, description="Any available agent")

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to Jenkinsfile format."""
        if self.any:
            return "any"
        if self.docker:
            return {"docker": self.docker}
        if self.label:
            return {"label": self.label}
        return "any"


class JenkinsPipeline(BaseModel):
    """Represents a complete Jenkins pipeline."""

    agent: JenkinsAgent = Field(
        default_factory=lambda: JenkinsAgent(any=True), description="Pipeline agent"
    )
    stages: list[JenkinsStage] = Field(
        default_factory=list, description="Pipeline stages"
    )
    environment: dict[str, str] | None = Field(
        None, description="Environment variables"
    )
    tools: dict[str, str] | None = Field(None, description="Tools configuration")
    options: list[str] | None = Field(None, description="Pipeline options")
    triggers: list[str] | None = Field(None, description="Pipeline triggers")
    post: dict[str, list[str]] | None = Field(None, description="Post actions")
    libraries: list[str] | None = Field(None, description="Shared libraries")
    parameters: list[dict[str, Any]] | None = Field(
        None, description="Pipeline parameters"
    )
    description: str | None = Field(None, description="Pipeline description")

    def add_stage(self, stage: JenkinsStage) -> "JenkinsPipeline":
        """Add a stage to the pipeline."""
        self.stages.append(stage)
        return self

    def set_agent(self, agent: JenkinsAgent) -> "JenkinsPipeline":
        """Set pipeline agent."""
        self.agent = agent
        return self

    def set_env(self, key: str, value: str) -> "JenkinsPipeline":
        """Set environment variable."""
        if self.environment is None:
            self.environment = {}
        self.environment[key] = value
        return self

    def add_tool(self, name: str, version: str) -> "JenkinsPipeline":
        """Add tool configuration."""
        if self.tools is None:
            self.tools = {}
        self.tools[name] = version
        return self

    def add_library(self, library: str) -> "JenkinsPipeline":
        """Add shared library."""
        if self.libraries is None:
            self.libraries = []
        self.libraries.append(library)
        return self

    def add_parameter(
        self, param_type: str, name: str, **kwargs: Any
    ) -> "JenkinsPipeline":
        """Add pipeline parameter."""
        if self.parameters is None:
            self.parameters = []
        param = {"type": param_type, "name": name, **kwargs}
        self.parameters.append(param)
        return self

    def add_credential(self, id: str, description: str = "") -> "JenkinsPipeline":
        """Add credential parameter."""
        return self.add_parameter("credentials", id, description=description)

    def set_description(self, description: str) -> "JenkinsPipeline":
        """Set pipeline description."""
        forge_note = "Generated with WorkflowForge"
        if description:
            self.description = f"{description} - {forge_note}"
        else:
            self.description = forge_note
        return self

    def to_jenkinsfile(self) -> str:
        """Convert to Jenkinsfile format."""
        lines = []

        # WorkflowForge comment
        lines.extend(generated_header("//"))
        lines.extend(security_comments("jenkins", self.model_dump(), "//"))
        lines.append("")

        # Libraries (before pipeline block)
        if self.libraries:
            for index, library in enumerate(self.libraries, 1):
                with collect_pinning_diagnostics() as messages:
                    check_library(library, f"Jenkins libraries[{index}]")
                lines.extend(pinning_comments(messages, "//"))
                lines.append(f"@Library('{library}') _")
            lines.append("")

        lines.append("pipeline {")

        # Description (if set)
        if self.description:
            lines.append(f"    description '{self.description}'")

        # Agent
        agent_config = self.agent.to_dict()
        if isinstance(agent_config, str):
            lines.append(f"    agent {agent_config}")
        else:
            lines.append("    agent {")
            for key, value in agent_config.items():
                if key == "docker":
                    with collect_pinning_diagnostics() as messages:
                        check_image(value, "Jenkins agent.docker")
                    lines.extend(
                        "        " + line for line in pinning_comments(messages, "//")
                    )
                lines.append(f"        {key} '{value}'")
            lines.append("    }")

        # Parameters
        if self.parameters:
            lines.append("    parameters {")
            for param in self.parameters:
                param_line = f"        {param['type']}("
                param_line += f"name: '{param['name']}'"
                for key, value in param.items():
                    if key not in ["type", "name"]:
                        if isinstance(value, str):
                            param_line += f", {key}: '{value}'"
                        else:
                            param_line += f", {key}: {value}"
                param_line += ")"
                lines.append(param_line)
            lines.append("    }")

        # Environment
        if self.environment:
            lines.append("    environment {")
            for key, value in self.environment.items():
                lines.append(f"        {key} = '{value}'")
            lines.append("    }")

        # Tools
        if self.tools:
            lines.append("    tools {")
            for name, version in self.tools.items():
                lines.append(f"        {name} '{version}'")
            lines.append("    }")

        # Options
        if self.options:
            lines.append("    options {")
            for option in self.options:
                lines.append(f"        {option}")
            lines.append("    }")

        # Triggers
        if self.triggers:
            lines.append("    triggers {")
            for trigger in self.triggers:
                lines.append(f"        {trigger}")
            lines.append("    }")

        # Stages
        lines.append("    stages {")
        for stage in self.stages:
            lines.extend(self._format_stage(stage, 2))
        lines.append("    }")

        # Post
        if self.post:
            lines.append("    post {")
            for condition, actions in self.post.items():
                lines.append(f"        {condition} {{")
                for index, action in enumerate(actions, 1):
                    with collect_pinning_diagnostics() as messages:
                        check_jenkins_step(action, f"Jenkins post.{condition}[{index}]")
                    lines.extend(
                        "            " + line
                        for line in pinning_comments(messages, "//")
                    )
                    lines.append(f"            {action}")
                lines.append("        }")
            lines.append("    }")

        lines.append("}")
        return "\n".join(lines) + "\n"

    def _format_stage(self, stage: JenkinsStage, indent: int) -> list[str]:
        """Format a stage for Jenkinsfile."""
        prefix = "    " * indent
        lines = [f"{prefix}stage('{stage.name}') {{"]

        if stage.when:
            lines.append(f"{prefix}    when {{ {stage.when} }}")

        if stage.parallel:
            lines.append(f"{prefix}    parallel {{")
            for name, parallel_stage in stage.parallel.items():
                lines.append(f"{prefix}        '{name}': {{")
                lines.append(f"{prefix}            steps {{")
                for index, step in enumerate(parallel_stage.steps, 1):
                    with collect_pinning_diagnostics() as messages:
                        check_jenkins_step(
                            step,
                            f"Jenkins stages.{stage.name}.parallel.{name}.steps[{index}]",
                        )
                    lines.extend(
                        f"{prefix}                {line}"
                        for line in pinning_comments(messages, "//")
                    )
                    lines.append(f"{prefix}                {step}")
                lines.append(f"{prefix}            }}")
                lines.append(f"{prefix}        }}")
            lines.append(f"{prefix}    }}")
        else:
            lines.append(f"{prefix}    steps {{")
            for index, step in enumerate(stage.steps, 1):
                with collect_pinning_diagnostics() as messages:
                    check_jenkins_step(
                        step, f"Jenkins stages.{stage.name}.steps[{index}]"
                    )
                lines.extend(
                    f"{prefix}        {line}"
                    for line in pinning_comments(messages, "//")
                )
                lines.append(f"{prefix}        {step}")
            lines.append(f"{prefix}    }}")

        lines.append(f"{prefix}}}")
        return lines

    def generate_readme(self) -> str:
        """Generate deterministic README documentation."""

        return generate_workflow_readme(self.to_jenkinsfile(), "jenkins")

    def generate_diagram(self, output_format: str = "png") -> str:
        """Generate visual diagram of this pipeline.

        Args:
            output_format: Output format (png, svg, pdf, dot)

        Returns:
            Path to generated diagram file
        """

        viz = visualizer(output_format=output_format)
        return viz.generate_jenkins_diagram(self)

    def _render_validated(self) -> tuple[str, ValidationResult]:
        return render_validated(
            "jenkins", self.to_jenkinsfile, model_data=self.model_dump()
        )

    def validate(self) -> ValidationResult:  # type: ignore[override]
        """Validate the pipeline without writing files or executing steps."""
        return self._render_validated()[1]

    def save(
        self,
        filepath: str = "Jenkinsfile",
        generate_readme: bool = False,
        generate_diagram: bool = True,
        *,
        strict: bool = False,
    ) -> None:
        """Save pipeline to Jenkinsfile.

        Args:
            filepath: Path to save the Jenkinsfile (default: Jenkinsfile)
                     Note: Jenkins typically expects 'Jenkinsfile' (no extension)
            generate_readme: Whether to also generate a README file
            generate_diagram: Whether to generate visual diagram
        """
        if strict:
            content, result = self._render_validated()
            result.require_valid(include_warnings=True)
        else:
            content = self.to_jenkinsfile()
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        if generate_readme:
            path = Path(filepath)
            readme_path = path.with_name(f"{path.stem}_README.md")
            readme_path.write_text(
                generate_workflow_readme(content, "jenkins"), encoding="utf-8"
            )

        if generate_diagram:
            diagram_path = self.generate_diagram()
            logger.info("Pipeline diagram saved: %s", diagram_path)


# Factory functions
def agent_any() -> JenkinsAgent:
    """Create any agent."""
    return JenkinsAgent(any=True)


def agent_docker(image: str) -> JenkinsAgent:
    """Create docker agent."""
    return JenkinsAgent(docker=image)


def agent_label(label: str) -> JenkinsAgent:
    """Create label agent."""
    return JenkinsAgent(label=label)


def stage(name: str) -> JenkinsStage:
    """Create a stage."""
    return JenkinsStage(name=name)


def pipeline() -> JenkinsPipeline:
    """Create a pipeline."""
    return JenkinsPipeline()
