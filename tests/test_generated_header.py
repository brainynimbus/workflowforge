"""Regression coverage for the approved generated-file ASCII branding."""

import pytest
from ruamel.yaml import YAML

from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge import PinningWarning, SecurityWarning
from workflowforge.generated_header import generated_header

APPROVED = r"""#     __________________________
#  __/                          |
#  \                            |
#   \_________          ________/
#             \        /
#              |      |
#             /        \
#         ___/          \___
#        |__________________|
#
# WorkflowForge | Pipeline as Code
# Automatically generated. Do not edit manually.
# https://github.com/brainynimbus/workflowforge
"""


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        (
            gh.workflow(name="CI", on=gh.on_push()).add_job(
                "build", gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok"))
            ),
            {
                "name": "CI",
                "on": "push",
                "jobs": {
                    "build": {"runs-on": "ubuntu-latest", "steps": [{"run": "echo ok"}]}
                },
            },
        ),
        (
            ado.pipeline().add_job(ado.job("build").add_step(ado.script("echo ok"))),
            {
                "jobs": [
                    {
                        "job": "build",
                        "pool": {"vmImage": "ubuntu-latest"},
                        "steps": [{"script": "echo ok"}],
                    }
                ]
            },
        ),
        (
            cb.buildspec().set_build_phase(cb.phase().add_command("echo ok")),
            {"version": "0.2", "phases": {"build": {"commands": ["echo ok"]}}},
        ),
    ],
)
def test_yaml_header(model, expected, tmp_path):
    rendered = model.to_yaml()
    assert rendered.startswith(APPROVED)
    assert rendered.isascii()
    assert rendered.count("WorkflowForge | Pipeline as Code") == 1
    assert YAML(typ="safe").load(rendered) == expected
    assert model.to_yaml() == rendered
    target = tmp_path / "pipeline.yml"
    if isinstance(model, ado.ADOPipeline):
        model.save(str(target), strict=True)
    else:
        model.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == rendered


def test_jenkins_header(tmp_path):
    model = jenkins.pipeline().add_stage(jenkins.stage("Build").add_step("echo ok"))
    rendered = model.to_jenkinsfile()
    approved = "\n".join("//" + line[1:] for line in APPROVED.splitlines()) + "\n"
    assert rendered.startswith(approved)
    assert all(line.startswith("//") for line in rendered.splitlines()[:13])
    assert "pipeline {" in rendered
    assert all(line.isascii() and line == line.rstrip() for line in generated_header())
    target = tmp_path / "Jenkinsfile"
    model.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == rendered


def test_diagnostics_still_follow_header():
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command("docker run --privileged alpine")
    )
    with pytest.warns((PinningWarning, SecurityWarning)):
        rendered = model.to_yaml()
    assert rendered.startswith(APPROVED + "# WARNING (WorkflowForge security):")
    assert "WARNING (WorkflowForge pinning)" in rendered
    assert YAML(typ="safe").load(rendered)["phases"]["build"]["commands"] == [
        "docker run --privileged alpine"
    ]
    assert {item.code for item in model.validate().warnings} >= {
        "SEC005",
        "UNPINNED_REFERENCE",
    }
