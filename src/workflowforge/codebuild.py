"""AWS CodeBuild BuildSpec generation for WorkflowForge."""

from io import StringIO
import logging
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator
from ruamel.yaml import YAML

from .codebuild_batch import BatchEnvironment as BatchEnvironment
from .codebuild_batch import BatchFanout as BatchFanout
from .codebuild_batch import BatchGraphTask as BatchGraphTask
from .codebuild_batch import BatchMatrix as BatchMatrix
from .codebuild_batch import BatchMatrixDynamic as BatchMatrixDynamic
from .codebuild_batch import (
    BatchMatrixDynamicEnvironment as BatchMatrixDynamicEnvironment,
)
from .codebuild_batch import BatchMatrixStatic as BatchMatrixStatic
from .codebuild_batch import (
    BatchMatrixStaticEnvironment as BatchMatrixStaticEnvironment,
)
from .codebuild_batch import BatchTask as BatchTask
from .codebuild_batch import BuildBatch as BuildBatch
from .codebuild_validation import ReportFormat as ReportFormat
from .documentation import generate_workflow_readme
from .generated_header import generated_header
from .pinning import annotate_codebuild
from .pipeline_validation import render_validated, ValidationResult
from .security import security_comments
from .visualization import visualizer

logger = logging.getLogger(__name__)


class BuildPhase(BaseModel):
    """Represents a CodeBuild phase."""

    run_as: str | None = Field(None, description="Linux user to run commands")
    on_failure: str | None = Field(None, description="Action on failure")
    runtime_versions: dict[str, str] | None = Field(
        None, description="Runtime versions"
    )
    commands: list[str] = Field(default_factory=list, description="Commands to execute")
    finally_commands: list[str] | None = Field(None, description="Finally commands")

    def add_command(self, command: str) -> "BuildPhase":
        """Add a command to the phase."""
        self.commands.append(command)
        return self

    def add_runtime(self, runtime: str, version: str) -> "BuildPhase":
        """Add runtime version."""
        if self.runtime_versions is None:
            self.runtime_versions = {}
        self.runtime_versions[runtime] = version
        return self

    def set_on_failure(self, action: str) -> "BuildPhase":
        """Set on-failure action."""
        self.on_failure = action
        return self


class BuildEnvironment(BaseModel):
    """Represents CodeBuild environment configuration."""

    shell: str | None = Field(None, description="Shell to use")
    variables: dict[str, str] | None = Field(None, description="Environment variables")
    parameter_store: dict[str, str] | None = Field(
        None, description="Parameter Store variables"
    )
    secrets_manager: dict[str, str] | None = Field(
        None, description="Secrets Manager variables"
    )
    exported_variables: list[str] | None = Field(None, description="Exported variables")
    git_credential_helper: bool | None = Field(
        None, description="Git credential helper"
    )

    def add_variable(self, key: str, value: str) -> "BuildEnvironment":
        """Add environment variable."""
        if self.variables is None:
            self.variables = {}
        self.variables[key] = value
        return self

    def add_parameter_store(self, key: str, parameter: str) -> "BuildEnvironment":
        """Add Parameter Store variable."""
        if self.parameter_store is None:
            self.parameter_store = {}
        self.parameter_store[key] = parameter
        return self

    def add_secret(self, key: str, secret: str) -> "BuildEnvironment":
        """Add Secrets Manager variable."""
        if self.secrets_manager is None:
            self.secrets_manager = {}
        self.secrets_manager[key] = secret
        return self


class BuildArtifact(BaseModel):
    """Represents CodeBuild artifacts configuration."""

    files: list[str] = Field(..., description="Files to include")
    name: str | None = Field(None, description="Artifact name")
    discard_paths: bool | None = Field(None, description="Discard paths")
    base_directory: str | None = Field(None, description="Base directory")
    exclude_paths: list[str] | None = Field(None, description="Paths to exclude")
    enable_symlinks: bool | None = Field(None, description="Enable symlinks")
    s3_prefix: str | None = Field(None, description="S3 prefix")

    def add_file(self, file_pattern: str) -> Self:
        """Add file pattern."""
        self.files.append(file_pattern)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Serialize native artifact keys and yes/no flags."""
        result = self.model_dump(exclude_none=True, exclude={"secondary_artifacts"})
        for key in ("name", "base_directory", "exclude_paths", "s3_prefix"):
            if not result.get(key):
                result.pop(key, None)
        for key in ("discard_paths", "enable_symlinks"):
            if key in result:
                result[key] = "yes" if result[key] else "no"
        return {key.replace("_", "-"): value for key, value in result.items()}


class BuildArtifacts(BuildArtifact):
    """Primary and secondary project artifact definitions."""

    secondary_artifacts: dict[str, BuildArtifact] | None = None

    def add_secondary(self, identifier: str, artifact: BuildArtifact) -> Self:
        """Add a named secondary artifact."""
        if self.secondary_artifacts is None:
            self.secondary_artifacts = {}
        self.secondary_artifacts[identifier] = artifact
        return self

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        if self.secondary_artifacts is not None:
            data["secondary-artifacts"] = {
                name: artifact.to_dict()
                for name, artifact in self.secondary_artifacts.items()
            }
        return data


class BuildReport(BaseModel):
    """CodeBuild test or coverage report group configuration."""

    model_config = ConfigDict(extra="forbid")
    files: list[str]
    base_directory: str | None = None
    discard_paths: bool | None = None
    file_format: ReportFormat | None = None

    @field_validator("file_format", mode="before")
    @classmethod
    def normalize_format(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump(exclude_none=True)
        if self.discard_paths is not None:
            data["discard_paths"] = "yes" if self.discard_paths else "no"
        return {key.replace("_", "-"): value for key, value in data.items()}


class BuildProxy(BaseModel):
    """Artifact and log upload settings for explicit proxy servers."""

    model_config = ConfigDict(extra="forbid")
    upload_artifacts: bool | None = None
    logs: bool | None = None

    def to_dict(self) -> dict[str, str]:
        return {
            key.replace("_", "-"): "yes" if value else "no"
            for key, value in self.model_dump(exclude_none=True).items()
        }


class BuildCache(BaseModel):
    """Represents CodeBuild cache configuration."""

    key: str | None = Field(None, description="Cache key")
    fallback_keys: list[str] | None = Field(None, description="Fallback keys")
    action: str | None = Field(None, description="Cache action")
    paths: list[str] = Field(default_factory=list, description="Paths to cache")

    def add_path(self, path: str) -> "BuildCache":
        """Add cache path."""
        self.paths.append(path)
        return self


class BuildSpec(BaseModel):
    """Represents a complete AWS CodeBuild BuildSpec."""

    version: str = Field(default="0.2", description="BuildSpec version")
    run_as: str | None = Field(None, description="Global run-as user")
    env: BuildEnvironment | None = Field(None, description="Environment configuration")
    install: BuildPhase | None = Field(None, description="Install phase")
    pre_build: BuildPhase | None = Field(None, description="Pre-build phase")
    build: BuildPhase | None = Field(None, description="Build phase")
    post_build: BuildPhase | None = Field(None, description="Post-build phase")
    artifacts: BuildArtifacts | None = Field(
        None, description="Artifacts configuration"
    )
    cache: BuildCache | None = Field(None, description="Cache configuration")
    reports: dict[str, dict[str, Any] | BuildReport] | None = Field(
        None, description="Reports configuration"
    )

    proxy: BuildProxy | None = None
    batch: BuildBatch | None = None

    def set_proxy(self, proxy: BuildProxy) -> "BuildSpec":
        """Set explicit proxy upload and logging options."""
        self.proxy = proxy
        return self

    def set_batch(self, batch: BuildBatch) -> "BuildSpec":
        """Set native batch topology and execution options."""
        self.batch = batch
        return self

    def add_report(self, name: str, report: BuildReport) -> "BuildSpec":
        """Add a report group by name, ARN or environment reference."""
        if self.reports is None:
            self.reports = {}
        self.reports[name] = report
        return self

    def set_env(self, env: BuildEnvironment) -> "BuildSpec":
        """Set environment configuration."""
        self.env = env
        return self

    def set_install_phase(self, phase: BuildPhase) -> "BuildSpec":
        """Set install phase."""
        self.install = phase
        return self

    def set_pre_build_phase(self, phase: BuildPhase) -> "BuildSpec":
        """Set pre-build phase."""
        self.pre_build = phase
        return self

    def set_build_phase(self, phase: BuildPhase) -> "BuildSpec":
        """Set build phase."""
        self.build = phase
        return self

    def set_post_build_phase(self, phase: BuildPhase) -> "BuildSpec":
        """Set post-build phase."""
        self.post_build = phase
        return self

    def set_artifacts(self, artifacts: BuildArtifacts) -> "BuildSpec":
        """Set artifacts configuration."""
        self.artifacts = artifacts
        return self

    def set_cache(self, cache: BuildCache) -> "BuildSpec":
        """Set cache configuration."""
        self.cache = cache
        return self

    def to_yaml(self) -> str:
        """Convert to BuildSpec YAML format."""
        data: dict[str, Any] = {"version": self.version}

        if self.run_as:
            data["run-as"] = self.run_as

        # AWS renamed both environment keys in buildspec 0.2.
        legacy_environment = str(self.version) == "0.1"
        if self.env:
            env_data: dict[str, Any] = {}
            if self.env.shell:
                env_data["shell"] = self.env.shell
            if self.env.variables:
                env_data["plaintext" if legacy_environment else "variables"] = (
                    self.env.variables
                )
            if self.env.parameter_store:
                env_data["parameter-store"] = self.env.parameter_store
            if self.env.secrets_manager:
                env_data["secrets-manager"] = self.env.secrets_manager
            if self.env.exported_variables:
                env_data["exported-variables"] = self.env.exported_variables
            if self.env.git_credential_helper is not None:
                env_data["git-credential-helper"] = (
                    "yes" if self.env.git_credential_helper else "no"
                )
            if env_data:
                data["environment_variables" if legacy_environment else "env"] = (
                    env_data
                )

        if self.proxy is not None:
            data["proxy"] = self.proxy.to_dict()
        if self.batch is not None:
            data["batch"] = self.batch.to_dict()

        # Phases
        phases: dict[str, Any] = {}
        for phase_name, phase in [
            ("install", self.install),
            ("pre_build", self.pre_build),
            ("build", self.build),
            ("post_build", self.post_build),
        ]:
            if phase:
                phase_data: dict[str, Any] = {}
                if phase.run_as:
                    phase_data["run-as"] = phase.run_as
                if phase.on_failure:
                    phase_data["on-failure"] = phase.on_failure
                if phase.runtime_versions is not None:
                    phase_data["runtime-versions"] = phase.runtime_versions
                if phase.commands:
                    phase_data["commands"] = phase.commands
                if phase.finally_commands:
                    phase_data["finally"] = phase.finally_commands
                phases[phase_name] = phase_data

        if phases:
            data["phases"] = phases

        # Artifacts
        if self.artifacts:
            data["artifacts"] = self.artifacts.to_dict()

        # Cache
        if self.cache:
            cache_data: dict[str, Any] = {}
            if self.cache.key:
                cache_data["key"] = self.cache.key
            if self.cache.fallback_keys:
                cache_data["fallback-keys"] = self.cache.fallback_keys
            if self.cache.action:
                cache_data["action"] = self.cache.action
            cache_data["paths"] = self.cache.paths
            data["cache"] = cache_data

        # Reports
        if self.reports:
            data["reports"] = {
                name: report.to_dict() if isinstance(report, BuildReport) else report
                for name, report in self.reports.items()
            }

        security = security_comments("codebuild", data)
        data = annotate_codebuild(data)

        yaml = YAML()
        yaml.default_flow_style = False
        yaml.indent(mapping=2, sequence=4, offset=2)
        yaml.width = 120
        yaml.preserve_quotes = True

        stream = StringIO()
        yaml.dump(data, stream)
        yaml_content = stream.getvalue()

        return "\n".join([*generated_header(), *security, yaml_content])

    def generate_readme(self) -> str:
        """Generate deterministic README documentation."""

        return generate_workflow_readme(self.to_yaml(), "codebuild")

    def generate_diagram(self, output_format: str = "png") -> str:
        """Generate visual diagram of this BuildSpec.

        Args:
            output_format: Output format (png, svg, pdf, dot)

        Returns:
            Path to generated diagram file
        """

        viz = visualizer(output_format=output_format)
        return viz.generate_codebuild_diagram(self)

    def _render_validated(self) -> tuple[str, ValidationResult]:
        return render_validated("codebuild", self.to_yaml)

    def validate(self) -> ValidationResult:  # type: ignore[override]
        """Validate the pipeline without writing files or executing steps."""
        return self._render_validated()[1]

    def save(
        self,
        filepath: str = "buildspec.yml",
        generate_readme: bool = False,
        generate_diagram: bool = True,
        *,
        strict: bool = False,
    ) -> None:
        """Save BuildSpec to file.

        Args:
            filepath: Path to save the buildspec YAML (default: buildspec.yml)
                     Can be customized (e.g., buildspec_debug.yml, config/buildspec.yml)
            generate_readme: Whether to also generate a README file
            generate_diagram: Whether to generate visual diagram
        """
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
                generate_workflow_readme(content, "codebuild"), encoding="utf-8"
            )

        if generate_diagram:
            diagram_path = self.generate_diagram()
            logger.info("BuildSpec diagram saved: %s", diagram_path)


# Factory functions
def buildspec() -> BuildSpec:
    """Create a new BuildSpec."""
    return BuildSpec()


def phase() -> BuildPhase:
    """Create a new BuildPhase."""
    return BuildPhase()


def environment() -> BuildEnvironment:
    """Create a new BuildEnvironment."""
    return BuildEnvironment()


def artifacts(files: list[str]) -> BuildArtifacts:
    """Create BuildArtifacts."""
    return BuildArtifacts(files=files)


def cache(paths: list[str]) -> BuildCache:
    """Create BuildCache."""
    return BuildCache(paths=paths)
