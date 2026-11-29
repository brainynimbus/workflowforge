"""Typed GitHub Actions runner and execution configuration."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
)


class _NativeConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid", populate_by_name=True, allow_inf_nan=False
    )


class RunnerSelection(_NativeConfig):
    """Select a runner by group, labels, or both."""

    group: str | None = None
    labels: str | list[str] | None = None


class RunnerSnapshot(_NativeConfig):
    """Define an image snapshot on an eligible image-generation runner."""

    image_name: str = Field(alias="image-name")
    version: str | None = None
    if_condition: str | None = Field(None, alias="if")


Access = Literal["read", "write", "none"]
WriteAccess = Literal["write", "none"]
EnvValue = StrictStr | StrictBool | StrictInt | StrictFloat
Env = dict[str, EnvValue]


class TokenPermissions(_NativeConfig):
    """Granular GITHUB_TOKEN permissions, with omitted scopes disabled."""

    actions: Access | None = None
    artifact_metadata: Access | None = Field(None, alias="artifact-metadata")
    attestations: Access | None = None
    checks: Access | None = None
    code_quality: Access | None = Field(None, alias="code-quality")
    contents: Access | None = None
    copilot_requests: WriteAccess | None = Field(None, alias="copilot-requests")
    deployments: Access | None = None
    id_token: WriteAccess | None = Field(None, alias="id-token")
    issues: Access | None = None
    discussions: Access | None = None
    models: Literal["read", "none"] | None = None
    packages: Access | None = None
    pages: Access | None = None
    pull_requests: Access | None = Field(None, alias="pull-requests")
    security_events: Access | None = Field(None, alias="security-events")
    statuses: Access | None = None
    vulnerability_alerts: Literal["read", "none"] | None = Field(
        None, alias="vulnerability-alerts"
    )


class RunDefaults(_NativeConfig):
    """Defaults for shell commands."""

    shell: str | None = None
    working_directory: str | None = Field(None, alias="working-directory")


class Defaults(_NativeConfig):
    """Workflow or job default settings."""

    run: RunDefaults


class RegistryCredentials(_NativeConfig):
    """Container registry credentials; use secret references."""

    username: str
    password: str


class JobContainer(_NativeConfig):
    """Run job steps within a container."""

    image: str
    credentials: RegistryCredentials | None = None
    env: Env | None = None
    ports: list[StrictStr | StrictInt] | None = None
    volumes: list[str] | None = None
    options: str | None = None


class ServiceContainer(JobContainer):
    """Container providing a service to a job."""

    command: str | None = None
    entrypoint: str | None = None
