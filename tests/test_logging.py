"""Verify that library diagnostics use standard logging rather than stdout."""

import logging
from unittest.mock import patch

import pytest

from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins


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
