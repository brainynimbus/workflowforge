"""Verify that library diagnostics use standard logging rather than stdout."""

import logging
import subprocess
import sys
from unittest.mock import patch

import pytest

from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins


@pytest.fixture(autouse=True)
def capture_library_logs(caplog):
    """Capture the isolated library namespace without changing propagation."""
    logger = logging.getLogger("workflowforge")
    logger.addHandler(caplog.handler)
    try:
        yield
    finally:
        logger.removeHandler(caplog.handler)


@pytest.mark.parametrize(
    ("factory", "message"),
    [
        (
            lambda: gh.workflow(name="Test", on=gh.on_push()),
            "Workflow diagram saved",
        ),
        (jenkins.pipeline, "Pipeline diagram saved"),
        (cb.buildspec, "BuildSpec diagram saved"),
    ],
)
def test_diagram_message(factory, message, tmp_path, caplog, capsys):
    model = factory()
    path = tmp_path / "pipeline"
    with patch.object(type(model), "generate_diagram", return_value="diagram.png"):
        with caplog.at_level(logging.INFO, logger="workflowforge"):
            model.save(str(path))
    assert path.is_file()
    assert any(
        record.levelno == logging.INFO
        and record.name.startswith("workflowforge.")
        and record.getMessage() == f"{message}: diagram.png"
        for record in caplog.records
    )
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "factory",
    [lambda: gh.workflow(name="Test", on=gh.on_push()), ado.pipeline],
)
def test_missing_checkov(factory, tmp_path, caplog, capsys):
    model = factory()
    kwargs = {"scan_with_checkov": True}
    if isinstance(model, gh.Workflow):
        kwargs["generate_diagram"] = False
    with patch("shutil.which", return_value=None):
        with caplog.at_level(logging.WARNING, logger="workflowforge"):
            model.save(str(tmp_path / "pipeline.yml"), **kwargs)
    assert any(
        record.levelno == logging.WARNING
        and record.getMessage() == "Checkov not found; skipping scan."
        for record in caplog.records
    )
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("configure_root", [False, True])
def test_default_stderr_logging_in_fresh_process(configure_root):
    code = f"""
import importlib
import logging

if {configure_root!r}:
    logging.basicConfig(level=logging.DEBUG)
root = logging.getLogger()
original_level = root.level
original_handlers = root.handlers[:]

import workflowforge
importlib.reload(workflowforge)

assert root.level == original_level
assert root.handlers == original_handlers

logger = logging.getLogger("workflowforge.workflow")
logger.debug("hidden debug")
logger.info("visible info")
logger.warning("visible warning")
logger.error("visible error")
logger.critical("visible critical")
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "[INFO] WorkflowForge: visible info",
        "[WARNING] WorkflowForge: visible warning",
        "[ERROR] WorkflowForge: visible error",
        "[CRITICAL] WorkflowForge: visible critical",
    ]


def test_preconfigured_application_logger_is_preserved():
    code = """
import logging

logger = logging.getLogger("workflowforge")
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("CUSTOM: %(message)s"))
logger.addHandler(handler)
logger.setLevel(logging.DEBUG)
logger.propagate = False

import workflowforge

assert logger.handlers == [handler]
assert logger.level == logging.DEBUG
assert logger.propagate is False
logging.getLogger("workflowforge.workflow").debug("application debug")
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout == ""
    assert result.stderr.strip() == "CUSTOM: application debug"


def test_consumer_can_use_root_logging():
    code = """
import logging
import workflowforge

logger = logging.getLogger("workflowforge")
logger.handlers.clear()
logger.setLevel(logging.NOTSET)
logger.propagate = True
logging.basicConfig(level=logging.DEBUG, format="ROOT: %(message)s")
logging.getLogger("workflowforge.workflow").debug("root debug")
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout == ""
    assert result.stderr.strip() == "ROOT: root debug"
