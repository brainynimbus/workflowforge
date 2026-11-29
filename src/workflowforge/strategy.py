"""Strategy and matrix definitions for jobs."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


class Matrix(BaseModel):
    """Represents a build matrix."""

    model_config = {"extra": "allow"}

    include: list[dict[str, Any]] | None = Field(
        None, description="Additional configurations"
    )
    exclude: list[dict[str, Any]] | None = Field(
        None, description="Configurations to exclude"
    )

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Serialize matrix including dynamic variables."""
        result = super().model_dump(**kwargs)
        return {k: v for k, v in result.items() if v is not None}


class Strategy(BaseModel):
    """Represents execution strategy for jobs."""

    model_config = ConfigDict(populate_by_name=True)

    matrix: Matrix | str | None = Field(None, description="Configuration matrix")
    fail_fast: StrictBool | str | None = Field(
        None, alias="fail-fast", description="Fail fast on error"
    )
    max_parallel: StrictInt | str | None = Field(
        None, alias="max-parallel", description="Maximum parallel jobs"
    )

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Serialize strategy."""
        result: dict[str, Any] = {}

        if self.matrix is not None:
            result["matrix"] = (
                self.matrix.model_dump(**kwargs)
                if isinstance(self.matrix, Matrix)
                else self.matrix
            )
        if self.fail_fast is not None:
            result["fail-fast"] = self.fail_fast
        if self.max_parallel is not None:
            result["max-parallel"] = self.max_parallel

        return result


# Factory functions for convenient strategy creation
def matrix(**variables: Any) -> Matrix:
    """Create a Matrix conveniently."""
    return Matrix(**variables)


def strategy(
    matrix: Matrix | str | None = None,
    fail_fast: bool | str | None = None,
    max_parallel: int | str | None = None,
) -> Strategy:
    """Create a Strategy conveniently."""
    return Strategy(matrix=matrix, fail_fast=fail_fast, max_parallel=max_parallel)
