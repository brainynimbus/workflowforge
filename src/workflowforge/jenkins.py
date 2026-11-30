"""Jenkins pipeline generation for WorkflowForge."""

import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .documentation import generate_workflow_readme
from .generated_header import generated_header
from .jenkins_declarative import JenkinsAgent as JenkinsAgent
from .jenkins_declarative import JenkinsAxis as JenkinsAxis
from .jenkins_declarative import JenkinsCondition as JenkinsCondition
from .jenkins_declarative import JenkinsCredential as JenkinsCredential
from .jenkins_declarative import JenkinsDiscarder as JenkinsDiscarder
from .jenkins_declarative import JenkinsDocker as JenkinsDocker
from .jenkins_declarative import JenkinsDockerfile as JenkinsDockerfile
from .jenkins_declarative import JenkinsExclude as JenkinsExclude
from .jenkins_declarative import JenkinsExcludeAxis as JenkinsExcludeAxis
from .jenkins_declarative import JenkinsInput as JenkinsInput
from .jenkins_declarative import JenkinsKubernetes as JenkinsKubernetes
from .jenkins_declarative import JenkinsMatrix as JenkinsMatrix
from .jenkins_declarative import JenkinsNode as JenkinsNode
from .jenkins_declarative import JenkinsOptions as JenkinsOptions
from .jenkins_declarative import JenkinsParameter as JenkinsParameter
from .jenkins_declarative import JenkinsStage as JenkinsStage
from .jenkins_declarative import JenkinsTimeout as JenkinsTimeout
from .jenkins_declarative import JenkinsTriggers as JenkinsTriggers
from .jenkins_declarative import JenkinsUpstream as JenkinsUpstream
from .jenkins_declarative import JenkinsWhen as JenkinsWhen
from .jenkins_declarative import (
    groovy,
)
from .jenkins_render import (
    agent_lines,
    block,
    environment_lines,
    option_lines,
    parameter_line,
    post_lines,
    stage_group,
    tools_lines,
)
from .pinning import check_library, collect_pinning_diagnostics, pinning_comments
from .pipeline_validation import ValidationResult, render_validated
from .security import security_comments
from .visualization import visualizer

logger = logging.getLogger(__name__)


class JenkinsPipeline(BaseModel):
    """Represents a complete Jenkins pipeline."""

    agent: JenkinsAgent = Field(
        default_factory=lambda: JenkinsAgent(any=True), description="Pipeline agent"
    )
    stages: list[JenkinsStage] = Field(
        default_factory=list, description="Pipeline stages"
    )
    environment: dict[str, str | JenkinsCredential] | None = Field(
        None, description="Environment variables"
    )
    tools: dict[str, str] | None = Field(None, description="Tools configuration")
    options: list[str] | JenkinsOptions | None = Field(
        None, description="Pipeline options"
    )
    triggers: list[str] | JenkinsTriggers | None = Field(
        None, description="Pipeline triggers"
    )
    post: dict[str, list[str]] | None = Field(None, description="Post actions")
    libraries: list[str] | None = Field(None, description="Shared libraries")
    parameters: list[dict[str, Any] | JenkinsParameter] | None = Field(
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

    def set_env(self, key: str, value: str | JenkinsCredential) -> "JenkinsPipeline":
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
        """Render native Declarative Pipeline syntax."""
        lines = [
            *generated_header("//"),
            *security_comments("jenkins", self.model_dump(), "//"),
            "",
        ]
        for index, library in enumerate(self.libraries or [], 1):
            with collect_pinning_diagnostics() as messages:
                check_library(library, f"Jenkins libraries[{index}]")
            lines.extend(pinning_comments(messages, "//"))
            lines.append(f"@Library({groovy(library)}) _")
        if self.libraries:
            lines.append("")
        lines.append("pipeline {")
        if self.description:
            # A job description is not a Declarative Pipeline directive.
            lines.append(f"    // description {groovy(self.description)}")
        indent = "    "
        lines.extend(agent_lines(self.agent, indent, "Jenkins agent"))
        if self.parameters:
            lines.extend(
                block(
                    "parameters",
                    [
                        f"{indent}    {parameter_line(param)}"
                        for param in self.parameters
                    ],
                    indent,
                )
            )
        if self.environment:
            lines.extend(environment_lines(self.environment, indent))
        if self.tools:
            lines.extend(tools_lines(self.tools, indent))
        if self.options:
            lines.extend(option_lines(self.options, indent))
        if self.triggers:
            entries = (
                self.triggers.render()
                if isinstance(self.triggers, JenkinsTriggers)
                else self.triggers
            )
            lines.extend(
                block("triggers", [f"{indent}    {entry}" for entry in entries], indent)
            )
        lines.extend(stage_group("stages", self.stages, indent, "Jenkins stages"))
        if self.post:
            lines.extend(post_lines(self.post, indent, "Jenkins post"))
        return "\n".join([*lines, "}"]) + "\n"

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


def agent_docker(image: str | JenkinsDocker) -> JenkinsAgent:
    """Create docker agent."""
    return JenkinsAgent(docker=image)


def agent_label(label: str) -> JenkinsAgent:
    """Create label agent."""
    return JenkinsAgent(label=label)


def agent_none() -> JenkinsAgent:
    """Create a pipeline without a global agent."""
    return JenkinsAgent(none=True)


def stage(name: str) -> JenkinsStage:
    """Create a stage."""
    return JenkinsStage(name=name)


def pipeline() -> JenkinsPipeline:
    """Create a pipeline."""
    return JenkinsPipeline()
