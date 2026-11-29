"""GitHub Actions workflow trigger definitions."""

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
)


class Trigger(BaseModel, ABC):
    """Abstract base class for triggers."""

    @abstractmethod
    def to_dict(self) -> str | dict[str, Any]:
        """Convert trigger to YAML format."""


class PushTrigger(Trigger):
    """Trigger for push events."""

    branches: list[str] | None = Field(None, description="Branches that trigger")
    branches_ignore: list[str] | None = Field(None, description="Branches to ignore")
    tags: list[str] | None = Field(None, description="Tags that trigger")
    tags_ignore: list[str] | None = Field(None, description="Tags to ignore")
    paths: list[str] | None = Field(None, description="Paths that trigger")
    paths_ignore: list[str] | None = Field(None, description="Paths to ignore")

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        if self.branches is not None:
            result["branches"] = self.branches
        if self.branches_ignore is not None:
            result["branches-ignore"] = self.branches_ignore
        if self.tags is not None:
            result["tags"] = self.tags
        if self.tags_ignore is not None:
            result["tags-ignore"] = self.tags_ignore
        if self.paths is not None:
            result["paths"] = self.paths
        if self.paths_ignore is not None:
            result["paths-ignore"] = self.paths_ignore

        return {"push": result} if result else "push"


class PullRequestTrigger(Trigger):
    """Trigger for pull request events."""

    types: list[str] | None = Field(None, description="PR event types")
    branches: list[str] | None = Field(None, description="Target branches")
    branches_ignore: list[str] | None = Field(None, description="Branches to ignore")
    paths: list[str] | None = Field(None, description="Paths that trigger")
    paths_ignore: list[str] | None = Field(None, description="Paths to ignore")

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        if self.types is not None:
            result["types"] = self.types
        if self.branches is not None:
            result["branches"] = self.branches
        if self.branches_ignore is not None:
            result["branches-ignore"] = self.branches_ignore
        if self.paths is not None:
            result["paths"] = self.paths
        if self.paths_ignore is not None:
            result["paths-ignore"] = self.paths_ignore

        return {"pull_request": result} if result else "pull_request"


class PullRequestTargetTrigger(PullRequestTrigger):
    """Pull request events in the base repository security context."""

    def to_dict(self) -> str | dict[str, Any]:
        result = super().to_dict()
        return (
            {"pull_request_target": result["pull_request"]}
            if isinstance(result, dict)
            else "pull_request_target"
        )


class MergeGroupTrigger(Trigger):
    """Merge queue events with target branch filters."""

    types: list[Literal["checks_requested"]] | None = None
    branches: list[str] | None = None
    branches_ignore: list[str] | None = None

    def to_dict(self) -> str | dict[str, Any]:
        return {
            "merge_group": {
                k.replace("_", "-"): v
                for k, v in self.model_dump(exclude_none=True).items()
            }
        }


class WorkflowRunTrigger(Trigger):
    """Trigger from activity on named workflows."""

    workflows: list[str]
    types: list[Literal["requested", "in_progress", "completed"]] | None = None
    branches: list[str] | None = None
    branches_ignore: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_run": {
                k.replace("_", "-"): v
                for k, v in self.model_dump(exclude_none=True).items()
            }
        }


ActivityEvent = Literal[
    "branch_protection_rule",
    "check_run",
    "check_suite",
    "create",
    "delete",
    "deployment",
    "deployment_status",
    "discussion",
    "discussion_comment",
    "fork",
    "gollum",
    "issues",
    "issue_comment",
    "label",
    "milestone",
    "page_build",
    "public",
    "pull_request_review",
    "pull_request_review_comment",
    "registry_package",
    "repository_dispatch",
    "status",
    "watch",
]


class ActivityTrigger(Trigger):
    """Other repository events, optionally filtered by activity type."""

    event: ActivityEvent
    types: list[str] | None = None

    def to_dict(self) -> str | dict[str, Any]:
        return (
            {self.event: {"types": self.types}}
            if self.types is not None
            else self.event
        )


class ImageVersionTrigger(Trigger):
    """Trigger on newly available custom runner image versions."""

    model_config = ConfigDict(extra="forbid")
    names: list[str] | None = None
    versions: list[str] | None = None

    def to_dict(self) -> str | dict[str, Any]:
        config = self.model_dump(exclude_none=True)
        return {"image_version": config} if config else "image_version"


class DispatchInput(BaseModel):
    """A typed manual-dispatch input declaration."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    type: Literal["boolean", "choice", "number", "environment", "string"] = "string"
    description: str | None = None
    required: bool | None = None
    default: StrictBool | StrictInt | StrictFloat | StrictStr | None = None
    options: list[str] | None = None


class ScheduleTrigger(Trigger):
    """Trigger for scheduled events (cron)."""

    cron: str = Field(..., description="Cron expression")
    timezone: str | None = None

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to dictionary."""
        return {"schedule": [self.model_dump(exclude_none=True)]}


class WorkflowDispatchTrigger(Trigger):
    """Trigger for manual execution."""

    inputs: dict[str, DispatchInput | dict[str, Any]] | None = Field(
        None, description="Workflow inputs"
    )

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        if self.inputs:
            result["inputs"] = {
                name: (
                    item.model_dump(exclude_none=True)
                    if isinstance(item, DispatchInput)
                    else item
                )
                for name, item in self.inputs.items()
            }
        return {"workflow_dispatch": result} if result else "workflow_dispatch"


class ReleaseTrigger(Trigger):
    """Trigger for release events."""

    types: list[str] | None = Field(None, description="Release event types")

    def to_dict(self) -> str | dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        if self.types is not None:
            result["types"] = self.types
        return {"release": result} if result else "release"


# Factory functions for convenient trigger creation
def on_push(
    branches: list[str] | None = None,
    paths: list[str] | None = None,
    *,
    branches_ignore: list[str] | None = None,
    tags: list[str] | None = None,
    tags_ignore: list[str] | None = None,
    paths_ignore: list[str] | None = None,
) -> PushTrigger:
    """Create a PushTrigger conveniently."""
    return PushTrigger(
        branches=branches,
        paths=paths,
        branches_ignore=branches_ignore,
        tags=tags,
        tags_ignore=tags_ignore,
        paths_ignore=paths_ignore,
    )


def on_pull_request(
    branches: list[str] | None = None,
    types: list[str] | None = None,
    *,
    branches_ignore: list[str] | None = None,
    paths: list[str] | None = None,
    paths_ignore: list[str] | None = None,
) -> PullRequestTrigger:
    """Create a PullRequestTrigger conveniently."""
    return PullRequestTrigger(
        branches=branches,
        types=types,
        branches_ignore=branches_ignore,
        paths=paths,
        paths_ignore=paths_ignore,
    )


def on_schedule(cron: str, *, timezone: str | None = None) -> ScheduleTrigger:
    """Create a ScheduleTrigger conveniently."""
    return ScheduleTrigger(cron=cron, timezone=timezone)


def on_workflow_dispatch(
    inputs: dict[str, DispatchInput | dict[str, Any]] | None = None,
) -> WorkflowDispatchTrigger:
    """Create a WorkflowDispatchTrigger conveniently."""
    return WorkflowDispatchTrigger(inputs=inputs)


def on_release(types: list[str] | None = None) -> ReleaseTrigger:
    """Create a ReleaseTrigger conveniently."""
    return ReleaseTrigger(types=types)


on_pull_request_target = PullRequestTargetTrigger
on_merge_group = MergeGroupTrigger
on_workflow_run = WorkflowRunTrigger
on_event = ActivityTrigger

on_image_version = ImageVersionTrigger
