"""
WorkflowForge - A robust and flexible library for creating CI/CD pipelines.

This library allows you to create GitHub Actions workflows, Jenkins pipelines,
and AWS CodeBuild BuildSpecs programmatically with type validation and autocompletion.
"""

import logging

from . import azure_devops as azure_devops
from . import codebuild as aws_codebuild
from . import github_actions_module as github_actions
from . import jenkins as jenkins_platform
from .pinning import PinningWarning
from .pipeline_validation import Diagnostic, ValidationResult
from .security import SecurityWarning
from .validation import ValidationError


def _configure_logging() -> None:
    """Show operational messages by default without configuring root logging."""
    logger = logging.getLogger(__name__)
    if logger.handlers:
        # Preserve explicit application configuration and avoid duplicate handlers.
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("[%(levelname)s] WorkflowForge: %(message)s")
    )
    logger.addHandler(handler)
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    logger.propagate = False


_configure_logging()

__version__ = "1.1.3"
__all__ = [
    "github_actions",
    "jenkins_platform",
    "aws_codebuild",
    "azure_devops",
    "PinningWarning",
    "Diagnostic",
    "ValidationResult",
    "ValidationError",
    "SecurityWarning",
]
