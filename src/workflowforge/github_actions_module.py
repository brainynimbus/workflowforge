"""
GitHub Actions module for WorkflowForge.

Provides all GitHub Actions specific functionality in a single namespace.
"""

from .environment import Environment, environment
from .execution import (
    Defaults,
    JobContainer,
    RegistryCredentials,
    RunDefaults,
    RunnerSelection,
    RunnerSnapshot,
    ServiceContainer,
    TokenPermissions,
)
from .job import Job
from .reusable_workflows import (
    Concurrency,
    ReusableWorkflowJob,
    WorkflowCallInput,
    WorkflowCallOutput,
    WorkflowCallSecret,
    WorkflowCallTrigger,
    call_workflow,
    on_workflow_call,
)
from .secrets import GitHubContext, Secret, Variable, github_context, secret, variable
from .step import ActionStep, RunStep, Step, StepOptions, action, run
from .strategy import Matrix, Strategy, matrix, strategy
from .triggers import (
    ActivityTrigger,
    DispatchInput,
    ImageVersionTrigger,
    MergeGroupTrigger,
    PullRequestTargetTrigger,
    PullRequestTrigger,
    PushTrigger,
    ReleaseTrigger,
    ScheduleTrigger,
    WorkflowDispatchTrigger,
    WorkflowRunTrigger,
    on_event,
    on_image_version,
    on_merge_group,
    on_pull_request,
    on_pull_request_target,
    on_push,
    on_release,
    on_schedule,
    on_workflow_dispatch,
    on_workflow_run,
)
from .workflow import Workflow

# Aliases with snake_case naming
workflow = Workflow
job = Job
push_trigger = PushTrigger
pull_request_trigger = PullRequestTrigger
schedule_trigger = ScheduleTrigger
workflow_dispatch_trigger = WorkflowDispatchTrigger
release_trigger = ReleaseTrigger

__all__ = [
    "Workflow",
    "Job",
    "Environment",
    "environment",
    "Defaults",
    "RunDefaults",
    "RunnerSelection",
    "RunnerSnapshot",
    "TokenPermissions",
    "JobContainer",
    "ServiceContainer",
    "RegistryCredentials",
    "ReusableWorkflowJob",
    "WorkflowCallTrigger",
    "ActivityTrigger",
    "DispatchInput",
    "MergeGroupTrigger",
    "PullRequestTargetTrigger",
    "WorkflowRunTrigger",
    "on_event",
    "on_merge_group",
    "on_pull_request_target",
    "on_workflow_run",
    "WorkflowCallInput",
    "WorkflowCallOutput",
    "WorkflowCallSecret",
    "Concurrency",
    "call_workflow",
    "on_workflow_call",
    "Step",
    "StepOptions",
    "ImageVersionTrigger",
    "on_image_version",
    "ActionStep",
    "RunStep",
    "PushTrigger",
    "PullRequestTrigger",
    "ScheduleTrigger",
    "WorkflowDispatchTrigger",
    "ReleaseTrigger",
    "Strategy",
    "Matrix",
    "Secret",
    "Variable",
    "GitHubContext",
    # Functions (snake_case)
    "workflow",
    "job",
    "action",
    "run",
    "on_push",
    "on_pull_request",
    "on_schedule",
    "on_workflow_dispatch",
    "on_release",
    "matrix",
    "strategy",
    "secret",
    "variable",
    "github_context",
    # Aliases (snake_case)
    "push_trigger",
    "pull_request_trigger",
    "schedule_trigger",
    "workflow_dispatch_trigger",
    "release_trigger",
]
