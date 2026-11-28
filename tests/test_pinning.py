"""Regression tests for advisory, offline dependency pinning checks."""

import warnings

import pytest
import yaml

from workflowforge import PinningWarning
from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge.jenkins_plugins import docker_run
from workflowforge.pinning import check_action, check_image, check_shell_dependencies
from workflowforge.templates import (
    docker_build_template,
    node_ci_template,
    python_ci_template,
    release_template,
)

SHA = "a" * 40
DIGEST = "sha256:" + "b" * 64


@pytest.mark.parametrize(
    "reference",
    [
        "actions/checkout@v4",
        "actions/checkout@v4.2.0",
        "owner/repo@main",
        "owner/repo@abc123",
        "owner/repo",
        "owner/repo@" + "z" * 40,
        "owner/repo/.github/workflows/test.yml@v1",
        "docker://alpine:3.21",
        "docker://alpine@sha256:abcd",
    ],
)
def test_mutable_action_reference_warns(reference):
    with pytest.warns(PinningWarning, match="steps"):
        check_action(reference, "jobs.test.steps[1]")


@pytest.mark.parametrize(
    "reference",
    [
        f"actions/checkout@{SHA}",
        f"owner/repo/.github/workflows/test.yml@{SHA}",
        "./.github/actions/local",
        "./.github/workflows/reusable.yml",
        f"docker://alpine@{DIGEST}",
    ],
)
def test_pinned_or_local_action_does_not_warn(reference):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        check_action(reference, "steps")


@pytest.mark.parametrize(
    "reference",
    [
        "alpine",
        "alpine:3.21",
        "registry.example.com:5000/team/image:latest",
        "alpine@sha256:abcd",
        "alpine@sha256:" + "g" * 64,
        "${{ inputs.image }}",
    ],
)
def test_mutable_or_unverifiable_image_warns(reference):
    with pytest.warns(PinningWarning, match="sha256"):
        check_image(reference, "container")


@pytest.mark.parametrize(
    "reference",
    [
        f"alpine@{DIGEST}",
        f"registry.example.com:5000/team/image:1.0@{DIGEST}",
        {"image": f"postgres@{DIGEST}", "ports": ["5432:5432"]},
    ],
)
def test_pinned_image_does_not_warn(reference):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        check_image(reference, "container")


@pytest.mark.parametrize(
    "command",
    [
        "docker pull alpine:3",
        "docker run --rm -it -e MODE=test alpine:3 sh",
        "podman image pull --platform linux/arm64 alpine:3",
        "docker container create --name test alpine:3",
        'docker pull "$IMAGE"',
        "echo starting\ndocker pull alpine:3",
    ],
)
def test_recognized_mutable_container_command_warns(command):
    with pytest.warns(PinningWarning, match="script"):
        check_shell_dependencies(command, "script")


@pytest.mark.parametrize(
    "command",
    [
        f"docker pull alpine@{DIGEST}",
        f"docker run --rm -it alpine@{DIGEST}",
        "docker build -t my-app:latest .",
        "docker push my-app:latest",
        'echo "docker pull alpine:latest"',
        "docker run --unknown-flag value alpine:latest",
        "docker run",
    ],
)
def test_pinned_or_unsupported_command_does_not_warn(command):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        check_shell_dependencies(command, "script")


def test_github_generation_warns_without_rewriting(tmp_path):
    workflow = gh.workflow(name="Test", on=gh.on_push())
    job = gh.job(runs_on="ubuntu-latest")
    job.container = {"image": "python:3.13"}
    job.services = {"database": {"image": "postgres:17"}}
    job.add_step(gh.action("actions/checkout@v4"))
    job.add_step(gh.action(f"actions/setup-python@{SHA}"))
    job.add_step(gh.action("docker://alpine:3"))
    workflow.add_job("test", job)
    path = tmp_path / "ci.yml"
    with pytest.warns(PinningWarning) as caught:
        workflow.save(str(path), generate_readme=True, generate_diagram=False)
    assert len(caught) == 4
    locations = [str(item.message) for item in caught]
    assert any("services.database" in message for message in locations)
    assert any("container" in message for message in locations)
    parsed = yaml.safe_load(path.read_text())
    assert parsed["jobs"]["test"]["steps"][0]["uses"] == "actions/checkout@v4"
    assert parsed["jobs"]["test"]["steps"][2]["uses"] == "docker://alpine:3"
    assert path.read_text() in (tmp_path / "ci_README.md").read_text()


def test_jenkins_generation_warns_for_agent_and_plugin():
    pipeline = jenkins.pipeline()
    pipeline.set_agent(jenkins.agent_docker("maven:3.9.3"))
    stage = jenkins.stage("Build")
    stage.add_step(docker_run("alpine:3", "sh 'echo hello'"))
    stage.add_step(f"sh 'docker pull alpine@{DIGEST}'")
    pipeline.add_stage(stage)
    with pytest.warns(PinningWarning) as caught:
        content = pipeline.to_jenkinsfile()
    assert len(caught) == 2
    assert "maven:3.9.3" in content
    assert "docker.image('alpine:3')" in content


def test_azure_generation_warns_for_image_not_native_tasks():
    pipeline = ado.pipeline()
    job = ado.job("test")
    job.add_step(ado.task("UsePythonVersion@0"))
    job.add_step(ado.script("docker pull alpine:3"))
    pipeline.add_job(job)
    with pytest.warns(PinningWarning, match="Azure DevOps") as caught:
        content = pipeline.to_yaml()
    assert len(caught) == 1
    assert "UsePythonVersion@0" in content
    assert "docker pull alpine:3" in content


def test_codebuild_generation_warns_for_phase_commands():
    spec = cb.buildspec()
    phase = cb.phase().add_command("docker run --rm alpine:3")
    phase.finally_commands = ["docker pull busybox"]
    spec.set_build_phase(phase)
    with pytest.warns(PinningWarning) as caught:
        content = spec.to_yaml()
    assert len(caught) == 2
    assert "docker run --rm alpine:3" in content
    assert "docker pull busybox" in content


@pytest.mark.parametrize(
    "factory",
    [python_ci_template, node_ci_template, docker_build_template, release_template],
)
def test_bundled_templates_are_pinned(factory):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        factory().to_yaml()


@pytest.mark.parametrize("revision", ["main", "v1.2.3", "abc123", "*/main"])
def test_jenkins_git_checkout_and_library_warn(revision):
    from workflowforge.jenkins_plugins import git_checkout

    pipeline = jenkins.pipeline()
    pipeline.add_library(f"shared@{revision}")
    pipeline.add_stage(
        jenkins.stage("Checkout").add_step(
            git_checkout("https://example.com/repo.git", branch=revision).to_step()
        )
    )
    with pytest.warns(PinningWarning) as caught:
        pipeline.to_jenkinsfile()
    assert len(caught) == 2


def test_jenkins_pinned_git_references():
    from workflowforge.jenkins_plugins import git_checkout

    pipeline = jenkins.pipeline()
    pipeline.add_library(f"shared@{SHA}")
    pipeline.add_stage(
        jenkins.stage("Checkout").add_step(
            git_checkout("https://example.com/repo.git", branch=SHA).to_step()
        )
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        pipeline.to_jenkinsfile()


@pytest.mark.parametrize(
    "inputs, expected",
    [
        ({"ref": "main"}, True),
        ({"ref": SHA}, False),
        ({"repository": "other/repo"}, True),
        ({}, False),
        ({"ref": "${{ github.sha }}"}, False),
    ],
)
def test_github_checkout_revision(inputs, expected):
    workflow = gh.workflow(name="Checkout", on=gh.on_push())
    workflow.add_job(
        "test",
        gh.job(runs_on="ubuntu-latest").add_step(
            gh.action(f"actions/checkout@{SHA}", with_=inputs)
        ),
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", PinningWarning)
        workflow.to_yaml()
    assert bool(caught) == expected


@pytest.mark.parametrize(
    "command",
    [
        "git clone https://example.com/repo.git",
        "git clone --branch v1 https://example.com/repo.git",
        "pip install git+https://example.com/repo.git@main",
        "npm install git+https://example.com/repo.git#main",
    ],
)
def test_inline_git_dependency_warns(command):
    with pytest.warns(PinningWarning, match="commit SHA"):
        check_shell_dependencies(command, "script")


@pytest.mark.parametrize(
    "command",
    [
        f"git clone --revision={SHA} https://example.com/repo.git",
        f"pip install git+https://example.com/repo.git@{SHA}",
        f"npm install git+https://example.com/repo.git#{SHA}",
        "git clone ./local-repository",
        "pip install -e .",
    ],
)
def test_inline_pinned_or_local_git_dependency(command):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PinningWarning)
        check_shell_dependencies(command, "script")


def test_github_comments_preserve_values_when_warnings_are_ignored():
    workflow = gh.workflow(name="Test", on=gh.on_push())
    job = gh.job(runs_on="ubuntu-latest")
    job.container = {"image": "python:3"}
    job.services = {"db": {"image": "postgres:17"}}
    job.add_step(gh.action("actions/checkout@v4", with_={"ref": "main"}))
    job.add_step(gh.action(f"actions/setup-python@{SHA}"))
    script = "echo start\ndocker pull alpine:3\necho end"
    job.add_step(gh.run(script))
    workflow.add_job("test", job)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PinningWarning)
        content = workflow.to_yaml()
    assert content.count("WARNING (WorkflowForge pinning)") == 5
    data = yaml.safe_load(content)["jobs"]["test"]
    assert data["container"]["image"] == "python:3"
    assert data["services"]["db"]["image"] == "postgres:17"
    assert data["steps"][0]["uses"] == "actions/checkout@v4"
    assert data["steps"][0]["with"]["ref"] == "main"
    assert data["steps"][2]["run"] == script
    assert "WARNING" not in next(
        line for line in content.splitlines() if f"actions/setup-python@{SHA}" in line
    )


def test_codebuild_comments_preserve_commands():
    spec = cb.buildspec()
    commands = ["docker pull alpine:3", f"docker pull alpine@{DIGEST}"]
    phase = cb.phase()
    for command in commands:
        phase.add_command(command)
    phase.finally_commands = ["docker pull busybox:latest"]
    spec.set_build_phase(phase)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PinningWarning)
        content = spec.to_yaml()
    assert content.count("WARNING (WorkflowForge pinning)") == 2
    parsed = yaml.safe_load(content)["phases"]["build"]
    assert parsed["commands"] == commands
    assert parsed["finally"] == ["docker pull busybox:latest"]


def test_azure_comments_preserve_multiline_script():
    pipeline = ado.pipeline()
    script = "echo start\ndocker pull alpine:3\necho end"
    pipeline.add_job(ado.job("test").add_step(ado.script(script)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PinningWarning)
        content = pipeline.to_yaml()
    assert content.count("WARNING (WorkflowForge pinning)") == 1
    assert yaml.safe_load(content)["jobs"][0]["steps"][0]["script"] == script


def test_jenkins_comments_are_standalone_and_adjacent():
    pipeline = jenkins.pipeline()
    pipeline.add_library("shared@main")
    pipeline.set_agent(jenkins.agent_docker("alpine:3"))
    pipeline.add_stage(
        jenkins.stage("Build").add_step("sh 'docker pull busybox:latest'")
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PinningWarning)
        content = pipeline.to_jenkinsfile()
    lines = content.splitlines()
    for reference in (
        "@Library('shared@main')",
        "docker 'alpine:3'",
        "sh 'docker pull busybox:latest'",
    ):
        index = next(i for i, line in enumerate(lines) if reference in line)
        assert (
            lines[index - 1].lstrip().startswith("// WARNING (WorkflowForge pinning)")
        )
    assert content.count("WARNING (WorkflowForge pinning)") == 3
