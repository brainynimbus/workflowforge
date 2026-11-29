"""Contract and regression tests for offline validation."""

import pytest

from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import Diagnostic
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge import ValidationError, ValidationResult
from workflowforge.pipeline_validation import render_validated


def github():
    return gh.workflow(name="CI", on=gh.on_push()).add_job(
        "build", gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok"))
    )


def azure():
    return ado.pipeline().add_job(ado.job("build").add_step(ado.script("echo ok")))


def codebuild():
    return cb.buildspec().set_build_phase(cb.phase().add_command("echo ok"))


def jenkinsfile():
    return jenkins.pipeline().add_stage(jenkins.stage("Build").add_step("echo ok"))


@pytest.mark.parametrize("factory", [github, azure, codebuild, jenkinsfile])
def test_valid_contract(factory, tmp_path):
    pipeline = factory()
    result = pipeline.validate()
    assert result == ValidationResult()
    assert result.is_valid and not result.errors and not result.warnings
    result.require_valid(include_warnings=True)
    path = tmp_path / "pipeline"
    options = {} if factory is azure else {"generate_diagram": False}
    pipeline.save(str(path), strict=True, **options)
    assert path.is_file()


@pytest.mark.parametrize(
    "factory",
    [lambda: gh.workflow(name="", on={}), ado.pipeline, cb.buildspec, jenkins.pipeline],
)
def test_invalid_strict_save(factory, tmp_path):
    pipeline = factory()
    result = pipeline.validate()
    assert not result.is_valid and result.errors
    assert all(isinstance(diagnostic, Diagnostic) for diagnostic in result.errors)
    path = tmp_path / "pipeline"
    path.write_text("previous")
    with pytest.raises(ValidationError, match="REQUIRED"):
        pipeline.save(str(path), strict=True)
    assert path.read_text() == "previous"


def test_github_dependencies_and_fields():
    pipeline = github()
    pipeline.jobs["build"].set_needs("deploy", "missing").set_timeout(-1)
    job = gh.job(runs_on="", strategy=gh.strategy(max_parallel=0))
    job.set_needs("build")
    job.add_step(gh.RunStep(run="", id="bad id", timeout_minutes=-1))
    job.add_step(gh.RunStep(run="echo ok", id="bad id"))
    pipeline.add_job("deploy", job)
    pipeline.add_job("bad id", gh.job(runs_on="ubuntu-latest"))
    result = pipeline.validate()
    assert {
        "UNKNOWN_DEPENDENCY",
        "DEPENDENCY_CYCLE",
        "INVALID_VALUE",
        "REQUIRED",
        "INVALID_ID",
        "DUPLICATE_ID",
    } <= {d.code for d in result.errors}
    assert any(d.location == "jobs.build.needs" for d in result.errors)
    assert any(d.location == "jobs.deploy.strategy.max-parallel" for d in result.errors)
    assert any(
        d.location == "jobs.deploy.steps[0].timeout-minutes" for d in result.errors
    )


def test_github_self_dependency_and_schema():
    pipeline = github()
    pipeline.jobs["build"].set_needs("build")
    pipeline.on = {"unknown": {}}
    codes = {d.code for d in pipeline.validate().errors}
    assert {"DEPENDENCY_CYCLE", "GITHUB_SCHEMA"} <= codes


def test_github_valid_dag():
    pipeline = github()
    pipeline.add_job(
        "deploy",
        gh.job(runs_on="ubuntu-latest")
        .add_step(gh.run("echo deploy"))
        .set_needs("build"),
    )
    assert pipeline.validate().is_valid


def test_azure_invalid_jobs():
    pipeline = azure()
    pipeline.add_job(
        ado.job("build", vm_image="", strategy=ado.strategy({"bad-matrix": {}}))
        .add_step(ado.script(" "))
        .add_step(ado.task(""))
    )
    pipeline.add_job(ado.job("bad-id"))
    codes = {d.code for d in pipeline.validate().errors}
    assert {"REQUIRED", "DUPLICATE_ID", "INVALID_ID"} <= codes


def test_codebuild_invalid_fields():
    pipeline = cb.buildspec()
    pipeline.version = "0.3"
    phase = cb.phase().add_command(" ")
    phase.finally_commands = [""]
    pipeline.set_build_phase(phase)
    pipeline.set_artifacts(cb.artifacts([]))
    pipeline.set_cache(cb.cache([]))
    pipeline.cache.key = "key"
    result = pipeline.validate()
    assert {d.location for d in result.errors} >= {
        "version",
        "phases.build.commands[0]",
        "phases.build.finally[0]",
        "artifacts.files",
        "cache.paths",
    }


def test_jenkins_invalid_structure():
    pipeline = jenkinsfile()
    pipeline.agent = jenkins.JenkinsAgent(any=True, label="linux")
    pipeline.add_stage(jenkins.stage("Build"))
    stage = jenkins.stage("").add_step("echo ok")
    child = jenkins.stage("Child").set_when("branch 'main'")
    child.parallel = {"nested": jenkins.stage("Nested").add_step("echo ok")}
    stage.parallel = {"": child}
    pipeline.add_stage(stage)
    pipeline.add_stage(jenkins.stage("Blank").add_step(" "))
    pipeline.parameters = [{"name": "X"}, {"type": "string", "name": "X"}]
    result = pipeline.validate()
    assert {
        "AGENT_CONFLICT",
        "DUPLICATE_ID",
        "STAGE_CONFLICT",
        "UNSUPPORTED_STAGE",
        "REQUIRED",
        "RENDER_ERROR",
    } <= {d.code for d in result.errors}


def test_jenkins_parallel_commands():
    pipeline = jenkinsfile()
    stage = jenkins.stage("Parallel")
    stage.parallel = {"unit": jenkins.stage("Unit").add_step(" ")}
    pipeline.add_stage(stage)
    assert any(
        d.location == "stages[1].parallel.unit.steps[0]"
        for d in pipeline.validate().errors
    )


def test_structured_pinning_warning(tmp_path):
    pipeline = github()
    pipeline.jobs["build"].add_step(gh.action("actions/checkout@v4"))
    result = pipeline.validate()
    assert result.is_valid and not result.errors
    assert len(result.warnings) == 1
    warning = result.warnings[0]
    assert warning.code == "UNPINNED_REFERENCE"
    assert "steps[2].uses" in warning.location
    assert "actions/checkout@v4" not in warning.message
    result.require_valid()
    with pytest.raises(ValidationError, match="UNPINNED_REFERENCE"):
        pipeline.save(str(tmp_path / "pipeline.yml"), strict=True)
    assert not (tmp_path / "pipeline.yml").exists()


@pytest.mark.parametrize(
    ("renderer", "code"),
    [(lambda: "name: [broken", "YAML_SYNTAX"), (lambda: "[]", "YAML_STRUCTURE")],
)
def test_render_diagnostics(renderer, code):
    _, result = render_validated("github", renderer)
    assert result.errors[0].code == code


def test_model_validate_remains_available():
    pipeline = github()
    assert isinstance(gh.Workflow.model_validate(pipeline), gh.Workflow)
