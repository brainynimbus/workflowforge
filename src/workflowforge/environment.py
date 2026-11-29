"""Deployment environment configuration for GitHub Actions jobs."""

from typing import Any

from pydantic import BaseModel, Field, StrictBool


class Environment(BaseModel):
    """Represents deployment environment."""

    name: str = Field(..., description="Environment name")
    url: str | None = Field(None, description="Environment URL")

    deployment: StrictBool | str | None = None

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Serialize environment."""
        result: dict[str, Any] = {"name": self.name}
        if self.url:
            result["url"] = self.url
        if self.deployment is not None:
            result["deployment"] = self.deployment
        return result


# Environment factory
def environment(
    name: str, url: str | None = None, *, deployment: bool | str | None = None
) -> Environment:
    """Create a deployment environment."""
    return Environment(name=name, url=url, deployment=deployment)
