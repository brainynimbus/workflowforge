"""Define execution jobs for GitHub Actions workflows."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from .environment import Environment
from .execution import (
    Defaults,
    Env,
    EnvValue,
    JobContainer,
    RunnerSelection,
    RunnerSnapshot,
    ServiceContainer,
    TokenPermissions,
)
from .reusable_workflows import CacheMode, Concurrency
from .step import Step
from .strategy import Strategy


class Job(BaseModel):
    """Represents a job in a GitHub Actions workflow."""

    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    concurrency: str | Concurrency | None = None
    cache_mode: CacheMode | None = Field(None, alias="cache-mode")
    runs_on: str | list[str] | RunnerSelection = Field(
        ..., alias="runs-on", description="Job runner"
    )
    snapshot: str | RunnerSnapshot | None = None
    steps: list[Step] = Field(default_factory=list, description="Job steps")
    needs: str | list[str] | None = Field(None, description="Job dependencies")
    if_condition: StrictBool | str | None = Field(
        None, alias="if", description="Job execution condition"
    )
    strategy: Strategy | None = Field(None, description="Matrix strategy")
    environment: str | Environment | None = Field(
        None, description="Deployment environment"
    )
    env: Env | None = Field(None, description="Job environment variables")
    defaults: Defaults | dict[str, Any] | None = Field(
        None, description="Default settings"
    )
    timeout_minutes: StrictInt | str | None = Field(
        None, description="Timeout in minutes"
    )
    continue_on_error: StrictBool | str | None = Field(
        None, description="Continue on error"
    )
    container: str | JobContainer | dict[str, Any] | None = Field(
        None, description="Job container"
    )
    services: dict[str, ServiceContainer | dict[str, Any] | str] | None = Field(
        None, description="Job services"
    )
    outputs: dict[str, str] | None = Field(None, description="Job outputs")
    permissions: (
        TokenPermissions | dict[str, str] | Literal["read-all", "write-all"] | None
    ) = Field(None, description="Job permissions")

    def add_step(self, step: Step) -> "Job":
        """Add a step to the job."""
        self.steps.append(step)
        return self

    def set_env(self, key: str, value: EnvValue) -> "Job":
        """Set an environment variable."""
        if self.env is None:
            self.env = {}
        self.env[key] = value
        return self

    def set_needs(self, *job_ids: str) -> "Job":
        """Set job dependencies."""
        if len(job_ids) == 1:
            self.needs = job_ids[0]
        else:
            self.needs = list(job_ids)
        return self

    def set_condition(self, condition: bool | str) -> "Job":
        """Set condition for job execution."""
        self.if_condition = condition
        return self

    def set_timeout(self, minutes: int | str) -> "Job":
        """Set job timeout."""
        self.timeout_minutes = minutes
        return self

    def set_output(self, key: str, value: str) -> "Job":
        """Set job output."""
        if self.outputs is None:
            self.outputs = {}
        self.outputs[key] = value
        return self

    def set_permissions(
        self,
        permissions: (
            TokenPermissions | dict[str, str] | Literal["read-all", "write-all"]
        ),
    ) -> "Job":
        """Set job permissions."""
        self.permissions = permissions
        return self

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Serialize job to dictionary, converting steps correctly."""
        kwargs.setdefault("by_alias", True)
        data = super().model_dump(**kwargs)

        # Serialize steps using to_dict().
        if "steps" in data and data["steps"]:
            data["steps"] = [step.to_dict() for step in self.steps]

        # Serialize environment objects.
        if "environment" in data and hasattr(data["environment"], "model_dump"):
            data["environment"] = data["environment"].model_dump()

        # Map if_condition to the workflow key.
        if "if_condition" in data:
            data["if"] = data["if_condition"]
            del data["if_condition"]

        # Map runs_on to the workflow key.
        if "runs_on" in data:
            data["runs-on"] = data["runs_on"]
            del data["runs_on"]

        for field in ("timeout_minutes", "continue_on_error", "cache_mode"):
            if field in data:
                data[field.replace("_", "-")] = data.pop(field)
        if isinstance(self.concurrency, Concurrency) and "concurrency" in data:
            data["concurrency"] = self.concurrency.model_dump(
                by_alias=True, exclude_none=True
            )
        if self.strategy is not None and "strategy" in data:
            data["strategy"] = self.strategy.model_dump(**kwargs)
        return data
