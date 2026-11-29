"""Step definitions for GitHub Actions jobs."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from .execution import Env


class StepOptions(BaseModel):
    """Shared step settings, separate from action input parameters."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    name: str | None = Field(None, description="Step name")
    id: str | None = Field(None, description="Unique step ID")
    if_condition: StrictBool | str | None = Field(
        None, alias="if", description="Condition to execute step"
    )
    continue_on_error: StrictBool | str | None = Field(
        None, alias="continue-on-error", description="Continue on error"
    )
    timeout_minutes: StrictInt | str | None = Field(
        None, alias="timeout-minutes", description="Timeout in minutes"
    )
    env: Env | None = Field(None, description="Step environment variables")


class Step(StepOptions, ABC):
    """Abstract base class for executable steps."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Convert step to dictionary for YAML."""


class ActionStep(Step):
    """Step that executes an action."""

    uses: str = Field(..., description="Action to use")
    with_params: dict[str, Any] | None = Field(
        None, alias="with", description="Action parameters"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert ActionStep to dictionary."""
        result: dict[str, Any] = {"uses": self.uses}

        if self.name is not None:
            result["name"] = self.name
        if self.id is not None:
            result["id"] = self.id
        if self.if_condition is not None:
            result["if"] = self.if_condition
        if self.continue_on_error is not None:
            result["continue-on-error"] = self.continue_on_error
        if self.timeout_minutes is not None:
            result["timeout-minutes"] = self.timeout_minutes
        if self.env is not None:
            result["env"] = self.env
        if self.with_params is not None:
            result["with"] = self.with_params

        return result


class RunStep(Step):
    """Step that executes shell commands."""

    run: str = Field(..., description="Command to execute")
    shell: str | None = Field(None, description="Shell to use")
    working_directory: str | None = Field(
        None, alias="working-directory", description="Working directory"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert RunStep to dictionary."""
        result: dict[str, Any] = {"run": self.run}

        if self.name is not None:
            result["name"] = self.name
        if self.id is not None:
            result["id"] = self.id
        if self.if_condition is not None:
            result["if"] = self.if_condition
        if self.continue_on_error is not None:
            result["continue-on-error"] = self.continue_on_error
        if self.timeout_minutes is not None:
            result["timeout-minutes"] = self.timeout_minutes
        if self.env is not None:
            result["env"] = self.env
        if self.shell is not None:
            result["shell"] = self.shell
        if self.working_directory is not None:
            result["working-directory"] = self.working_directory

        return result


# Factory functions for convenient step creation
def action(
    uses: str,
    name: str | None = None,
    with_: dict[str, Any] | None = None,
    *,
    step_options: StepOptions | None = None,
    **kwargs: Any,
) -> ActionStep:
    """Create an action step, keeping legacy keyword arguments as action inputs."""
    if with_ is not None and kwargs:
        raise ValueError("Use with_ or keyword action inputs, not both")
    with_params = with_ if with_ is not None else (kwargs if kwargs else None)
    fields = (
        step_options.model_dump(exclude_none=True) if step_options is not None else {}
    )
    if name is not None:
        fields["name"] = name
    return ActionStep(uses=uses, with_params=with_params, **fields)


def run(
    command: str,
    name: str | None = None,
    shell: str | None = None,
    *,
    id: str | None = None,
    if_condition: bool | str | None = None,
    env: Env | None = None,
    timeout_minutes: int | str | None = None,
    continue_on_error: bool | str | None = None,
    working_directory: str | None = None,
) -> RunStep:
    """Create a run step with native execution settings."""
    return RunStep(
        run=command,
        name=name,
        shell=shell,
        id=id,
        if_condition=if_condition,
        env=env,
        timeout_minutes=timeout_minutes,
        continue_on_error=continue_on_error,
        working_directory=working_directory,
    )  # nosec B604
