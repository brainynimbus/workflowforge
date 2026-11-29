"""Native GitHub Actions reusable-workflow declarations and calling jobs."""

import re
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

from .execution import TokenPermissions
from .strategy import Strategy
from .triggers import Trigger

InputType = Literal["boolean", "number", "string"]
InputValue = StrictBool | StrictInt | StrictFloat | StrictStr
Permissions = TokenPermissions | dict[str, str] | Literal["read-all", "write-all"]
CacheMode = Literal["read", "write", "write-only", "none"]

_LOCAL_WORKFLOW = re.compile(r"(?:\./|\$/)\.github/workflows/[^/@\s]+\.ya?ml")
_REMOTE_WORKFLOW = re.compile(
    r"[^/@\s]+/[^/@\s]+/\.github/workflows/[^/@\s]+\.ya?ml@([^@\s]+)"
)
_EXPRESSION = re.compile(r"\$\{\{(?P<body>(?:'(?:''|[^'])*+'|[^'}]|\}(?!\}))*+)\}\}")
_EXPRESSION_TOKEN = re.compile(r"'(?:''|[^'])*'|[A-Za-z_][A-Za-z0-9_-]*|\.")
_CONTEXTS = {
    "github",
    "env",
    "vars",
    "job",
    "jobs",
    "steps",
    "runner",
    "secrets",
    "strategy",
    "matrix",
    "needs",
    "inputs",
}


def is_expression(value: Any) -> bool:
    """Identify a complete expression without evaluating it."""
    if not isinstance(value, str):
        return False
    match = _EXPRESSION.fullmatch(value.strip())
    return bool(match and match["body"].strip())


def expression_contexts(value: Any) -> set[str]:
    """Find known context roots in expressions, ignoring property names and strings."""
    contexts: set[str] = set()
    if isinstance(value, str):
        for match in _EXPRESSION.finditer(value):
            previous = ""
            for token in _EXPRESSION_TOKEN.findall(match["body"]):
                if previous != "." and token.casefold() in _CONTEXTS:
                    contexts.add(token.casefold())
                previous = token
    return contexts


def is_local_workflow_reference(value: Any) -> bool:
    """Recognize same-commit reusable workflow paths."""
    return (
        isinstance(value, str)
        and "${{" not in value
        and bool(_LOCAL_WORKFLOW.fullmatch(value))
    )


def is_workflow_reference(value: Any) -> bool:
    """Check a literal workflow file reference, without accessing GitHub."""
    if is_local_workflow_reference(value):
        return True
    if not isinstance(value, str) or "${{" in value:
        return False
    match = _REMOTE_WORKFLOW.fullmatch(value)
    return bool(match and not match.group(1).startswith("refs/"))


class _NativeModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", populate_by_name=True, allow_inf_nan=False
    )


class WorkflowCallInput(_NativeModel):
    """An input declaration for a called workflow."""

    type: InputType
    description: str | None = None
    required: bool | None = None
    default: InputValue | None = None


class WorkflowCallSecret(_NativeModel):
    """A named secret declaration; never a secret value."""

    description: str | None = None
    required: bool | None = None


class WorkflowCallOutput(_NativeModel):
    """A workflow output backed by a job output expression."""

    value: str
    description: str | None = None


class WorkflowCallTrigger(Trigger):
    """Expose a workflow to other workflows."""

    model_config = ConfigDict(extra="forbid")
    inputs: dict[str, WorkflowCallInput] | None = None
    secrets: dict[str, WorkflowCallSecret] | None = None
    outputs: dict[str, WorkflowCallOutput] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"workflow_call": self.model_dump(exclude_none=True)}


def on_workflow_call(
    *,
    inputs: dict[str, WorkflowCallInput] | None = None,
    secrets: dict[str, WorkflowCallSecret] | None = None,
    outputs: dict[str, WorkflowCallOutput] | None = None,
) -> WorkflowCallTrigger:
    """Create a typed reusable-workflow trigger."""
    return WorkflowCallTrigger(inputs=inputs, secrets=secrets, outputs=outputs)


class Concurrency(_NativeModel):
    """Control concurrent jobs or workflow runs."""

    group: str
    cancel_in_progress: bool | str | None = Field(None, alias="cancel-in-progress")
    queue: Literal["single", "max"] | None = None


class ReusableWorkflowJob(_NativeModel):
    """A job that delegates execution to another workflow.

    Runner, environment, steps and other execution-only fields belong in the
    called workflow, not in the calling job.
    """

    uses: str
    name: str | None = None
    with_: dict[str, InputValue] | None = Field(None, alias="with")
    secrets: dict[str, str] | Literal["inherit"] | None = None
    strategy: Strategy | None = None
    needs: str | list[str] | None = None
    if_condition: StrictBool | str | None = Field(None, alias="if")
    concurrency: str | Concurrency | None = None
    permissions: Permissions | None = None
    cache_mode: CacheMode | None = Field(None, alias="cache-mode")

    def set_needs(self, *job_ids: str) -> "ReusableWorkflowJob":
        """Set dependencies on jobs in the caller."""
        self.needs = job_ids[0] if len(job_ids) == 1 else list(job_ids)
        return self

    def set_condition(self, condition: bool | str) -> "ReusableWorkflowJob":
        """Set the condition for the call."""
        self.if_condition = condition
        return self

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Serialize native keys, preserving false, zero and empty values."""
        kwargs.setdefault("by_alias", True)
        kwargs.setdefault("exclude_none", True)
        data = super().model_dump(**kwargs)
        if self.strategy is not None and "strategy" in data:
            data["strategy"] = self.strategy.model_dump(exclude_none=True)
        return data


def call_workflow(
    uses: str,
    *,
    name: str | None = None,
    with_: dict[str, InputValue] | None = None,
    secrets: dict[str, str] | Literal["inherit"] | None = None,
    strategy: Strategy | None = None,
    needs: str | list[str] | None = None,
    if_condition: bool | str | None = None,
    concurrency: str | Concurrency | None = None,
    permissions: Permissions | None = None,
    cache_mode: CacheMode | None = None,
) -> ReusableWorkflowJob:
    """Create a reusable workflow invocation."""
    return ReusableWorkflowJob(
        uses=uses,
        name=name,
        with_=with_,
        secrets=secrets,
        strategy=strategy,
        needs=needs,
        if_condition=if_condition,
        concurrency=concurrency,
        permissions=permissions,
        cache_mode=cache_mode,
    )
