"""
GitHub Actions module for WorkflowForge.

Provides all GitHub Actions specific functionality in a single namespace.
"""

from .job import Job
from .reusable_workflows import (
    call_workflow,
    Concurrency,
    on_workflow_call,
    ReusableWorkflowJob,
    WorkflowCallInput,
    WorkflowCallOutput,
    WorkflowCallSecret,
    WorkflowCallTrigger,
)
from .secrets import github_context, GitHubContext, Secret, secret, Variable, variable
from .step import action, ActionStep, run, RunStep, Step
from .strategy import Matrix, matrix, Strategy, strategy
from .triggers import (
    on_pull_request,
    on_push,
    on_release,
    on_schedule,
    on_workflow_dispatch,
    PullRequestTrigger,
    PushTrigger,
    ReleaseTrigger,
    ScheduleTrigger,
    WorkflowDispatchTrigger,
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
    "ReusableWorkflowJob",
    "WorkflowCallTrigger",
    "WorkflowCallInput",
    "WorkflowCallOutput",
    "WorkflowCallSecret",
    "Concurrency",
    "call_workflow",
    "on_workflow_call",
    "Step",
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
