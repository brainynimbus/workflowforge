"""Typed native AWS CodeBuild batch configuration."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


class _BatchModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, exclude_none=True)


class BatchEnvironment(_BatchModel):
    """Environment overrides for a list or graph task."""

    compute_type: str | None = Field(None, alias="compute-type")
    fleet: str | None = None
    image: str | None = None
    privileged_mode: StrictBool | None = Field(None, alias="privileged-mode")
    type: str | None = None
    variables: dict[str, str] | None = None


class BatchTask(_BatchModel):
    """An independent task in a build list."""

    identifier: str
    buildspec: str | None = None
    debug_session: StrictBool | None = Field(None, alias="debug-session")
    env: BatchEnvironment | None = None
    ignore_failure: StrictBool | None = Field(None, alias="ignore-failure")


class BatchGraphTask(BatchTask):
    """A task in a dependency graph."""

    depend_on: list[str] | None = Field(None, alias="depend-on")


class BatchMatrixStaticEnvironment(_BatchModel):
    """Environment settings common to every matrix cell."""

    privileged_mode: StrictBool | None = Field(None, alias="privileged-mode")
    type: str | None = None


class BatchMatrixStatic(_BatchModel):
    """Static matrix settings."""

    ignore_failure: StrictBool | None = Field(None, alias="ignore-failure")
    env: BatchMatrixStaticEnvironment | None = None


class BatchMatrixDynamicEnvironment(_BatchModel):
    """Axes for environment overrides in a build matrix."""

    compute_type: list[str] | None = Field(None, alias="compute-type")
    image: list[str] | None = None
    variables: dict[str, list[str]] | None = None


class BatchMatrixDynamic(_BatchModel):
    """Axes used to produce the Cartesian product of build tasks."""

    buildspec: list[str] | None = None
    env: BatchMatrixDynamicEnvironment | None = None


class BatchMatrix(_BatchModel):
    """Build matrix with static and dynamic configuration."""

    static: BatchMatrixStatic | None = None
    dynamic: BatchMatrixDynamic


class BatchFanout(_BatchModel):
    """Split a test task across multiple parallel builds."""

    parallelism: StrictInt
    ignore_failure: StrictBool | None = Field(None, alias="ignore-failure")


class BuildBatch(_BatchModel):
    """Select one of the four native batch modes."""

    fast_fail: StrictBool | None = Field(None, alias="fast-fail")
    build_list: list[BatchTask] | None = Field(None, alias="build-list")
    build_graph: list[BatchGraphTask] | None = Field(None, alias="build-graph")
    build_matrix: BatchMatrix | None = Field(None, alias="build-matrix")
    build_fanout: BatchFanout | None = Field(None, alias="build-fanout")
