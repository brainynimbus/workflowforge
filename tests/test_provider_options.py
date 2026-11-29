"""Regression tests for optional provider fields and rendering."""

from pathlib import Path
import subprocess

import pytest
from ruamel.yaml import YAML

from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge import jenkins_plugins as plugins
from workflowforge.environment import environment
from workflowforge.visualization import visualizer


def test_codebuild_full_configuration():
    env = cb.environment()
    env.shell = "bash"
    env.git_credential_helper = False
    env.exported_variables = ["BUILD_ID"]
    env.add_variable("MODE", "test")
    env.add_parameter_store("CONFIG", "/example/config")
    env.add_secret("CREDENTIAL", "example/credential")
    install = cb.phase().add_runtime("python", "3.13").add_command("echo install")
    install.run_as = "builder"
    install.set_on_failure("ABORT")
    install.finally_commands = ["echo cleanup"]
    artifacts = cb.artifacts(["dist/*"]).add_file("README.md")
    artifacts.name = "dist"
    artifacts.discard_paths = False
    artifacts.base_directory = "."
    artifacts.exclude_paths = ["*.tmp"]
    artifacts.enable_symlinks = True
    artifacts.s3_prefix = "builds"
    cache = cb.cache([".cache/*"]).add_path("vendor/*")
    cache.key = "build-cache"
    cache.fallback_keys = ["previous-cache"]
    cache.action = "restore"
    spec = cb.buildspec()
    spec.run_as = "builder"
    spec.set_env(env).set_install_phase(install)
    spec.set_pre_build_phase(cb.phase().add_command("echo prepare"))
    spec.set_build_phase(cb.phase().add_command("echo build"))
    spec.set_post_build_phase(cb.phase().add_command("echo finish"))
    spec.set_artifacts(artifacts).set_cache(cache)
    spec.reports = {"tests": {"files": ["test.xml"]}}
    data = YAML(typ="safe").load(spec.to_yaml())
    assert data["run-as"] == "builder"
    assert data["env"] == {
        "shell": "bash",
        "variables": {"MODE": "test"},
        "parameter-store": {"CONFIG": "/example/config"},
        "secrets-manager": {"CREDENTIAL": "example/credential"},
        "exported-variables": ["BUILD_ID"],
        "git-credential-helper": "no",
    }
    assert data["phases"]["install"] == {
        "run-as": "builder",
        "on-failure": "ABORT",
        "runtime-versions": {"python": "3.13"},
        "commands": ["echo install"],
        "finally": ["echo cleanup"],
    }
    assert list(data["phases"]) == ["install", "pre_build", "build", "post_build"]
    assert data["artifacts"] == {
        "files": ["dist/*", "README.md"],
        "name": "dist",
        "discard-paths": "no",
        "base-directory": ".",
        "exclude-paths": ["*.tmp"],
        "enable-symlinks": "yes",
        "s3-prefix": "builds",
    }
    assert data["cache"] == {
        "key": "build-cache",
        "fallback-keys": ["previous-cache"],
        "action": "restore",
        "paths": [".cache/*", "vendor/*"],
    }
    assert data["reports"] == spec.reports


def test_jenkins_declarative_options():
    pipeline = jenkins.pipeline().set_agent(jenkins.agent_label("linux"))
    pipeline.set_env("MODE", "test").add_tool("maven", "maven-3")
    pipeline.add_parameter("string", "TARGET", defaultValue="dev")
    pipeline.add_parameter("choice", "COUNT", choices=2)
    pipeline.add_credential("example-id", "Credential reference")
    pipeline.set_description("Example")
    pipeline.options = ["disableConcurrentBuilds()"]
    pipeline.triggers = ["cron('H 2 * * *')"]
    pipeline.post = {"always": ["echo 'finished'"]}
    stage = jenkins.stage("Test").set_when("branch 'main'")
    stage.parallel = {"unit": jenkins.stage("Unit").add_step("echo 'unit'")}
    pipeline.add_stage(stage)
    result = pipeline.to_jenkinsfile()
    for value in (
        "label 'linux'",
        "description 'Example - Generated with WorkflowForge'",
        "MODE = 'test'",
        "maven 'maven-3'",
        "string(name: 'TARGET', defaultValue: 'dev')",
        "choice(name: 'COUNT', choices: 2)",
        "credentials(name: 'example-id', description: 'Credential reference')",
        "disableConcurrentBuilds()",
        "cron('H 2 * * *')",
        "when { branch 'main' }",
        "parallel {",
        "echo 'unit'",
        "echo 'finished'",
    ):
        assert value in result
    pipeline.set_description("")
    assert pipeline.description == "Generated with WorkflowForge"
    assert jenkins.JenkinsAgent().to_dict() == "any"


def test_jenkins_plugin_renderers():
    git = plugins.git_checkout("https://example.invalid/repo", "main", "git-id")
    git.shallow = True
    git.depth = 2
    assert git.to_step() == (
        "checkout scm: [$class: 'GitSCM', branches: [[name: 'main']], "
        "userRemoteConfigs: [[url: 'https://example.invalid/repo', "
        "credentialsId: 'git-id']], extensions: [[$class: 'CloneOption', "
        "shallow: true, depth: 2]]]"
    )
    assert plugins.docker_run("alpine", "echo ok", "--read-only") == (
        "docker.image('alpine').inside('--read-only') { echo ok }"
    )
    docker = plugins.DockerPlugin(
        image="alpine", registry_url="https://registry.invalid", credentials_id="id"
    )
    assert ".withRegistry('https://registry.invalid', 'id')" in docker.to_step(
        "echo ok"
    )
    docker.registry_url = None
    assert ".withRegistry(null, 'id')" in docker.to_step("echo ok")
    assert plugins.slack_notify("#build", "done", "good").endswith("color: 'good'")
    slack = plugins.SlackNotification(channel="#build", message="done")
    slack.token_credential_id = "slack-id"
    assert slack.to_step().endswith("tokenCredentialId: 'slack-id'")
    assert plugins.email_notify("dev@example.invalid", "CI", "done").endswith(
        "body: 'done'"
    )
    email = plugins.EmailNotification(
        to="dev@example.invalid", subject="CI", body="done", attach_log=True
    )
    assert email.to_step().endswith("attachLog: true")
    assert plugins.archive_artifacts("dist/*").endswith("allowEmptyArchive: false")
    archive = plugins.ArtifactArchiver(
        artifacts="dist/*", fingerprint=True, only_if_successful=False
    )
    assert archive.to_step().endswith("fingerprint: true, onlyIfSuccessful: false")
    assert plugins.publish_junit("test.xml", True).endswith("allowEmptyResults: true")
    report = plugins.JUnitPublisher(test_results="test.xml", keep_long_stdio=True)
    assert report.to_step().endswith("keepLongStdio: true")


def test_job_and_step_options():
    env = environment("production", "https://example.invalid")
    assert env.model_dump() == {"name": "production", "url": "https://example.invalid"}
    matrix = gh.matrix(python=["3.13"], include=[{"python": "3.14"}])
    strategy = gh.strategy(matrix=matrix, fail_fast=False, max_parallel=2)
    assert strategy.model_dump() == {
        "matrix": {"python": ["3.13"], "include": [{"python": "3.14"}]},
        "fail-fast": False,
        "max-parallel": 2,
    }
    step_fields = {
        "name": "Build",
        "id": "build",
        "if": "success()",
        "continue_on_error": False,
        "timeout_minutes": 5,
        "env": {"MODE": "test"},
    }
    action = gh.ActionStep(uses="./action", with_params={"arg": "value"}, **step_fields)
    run = gh.RunStep(
        run="echo ok", shell="bash", **{"working-directory": "src"}, **step_fields
    )
    common = {
        "name": "Build",
        "id": "build",
        "if": "success()",
        "continue-on-error": False,
        "timeout-minutes": 5,
        "env": {"MODE": "test"},
    }
    assert action.to_dict() == {"uses": "./action", "with": {"arg": "value"}, **common}
    assert run.to_dict() == {
        "run": "echo ok",
        "shell": "bash",
        "working-directory": "src",
        **common,
    }
    job = gh.job(runs_on="ubuntu-latest", environment=env)
    job.set_needs("prepare").set_env("MODE", "test")
    job.set_condition("success()").set_timeout(10).set_output("result", "ok")
    job.set_permissions({"contents": "read"}).add_step(action)
    assert job.needs == "prepare"
    job.set_needs("prepare", "lint")
    result = job.model_dump(exclude_none=True)
    assert result["needs"] == ["prepare", "lint"]
    assert result["if"] == "success()"
    assert result["environment"] == env.model_dump()
    assert result["outputs"] == {"result": "ok"}
    assert result["permissions"] == {"contents": "read"}
    assert result["steps"] == [action.to_dict()]


@pytest.mark.parametrize("provider", ["github", "azure"])
@pytest.mark.parametrize("scenario", ["success", "outside", "missing", "failure"])
def test_checkov_scan_paths(provider, scenario, tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    target = (tmp_path if scenario == "outside" else workspace) / "ci.yml"
    model = (
        gh.workflow(name="CI", on=gh.on_push())
        if provider == "github"
        else ado.pipeline()
    )
    options = {"generate_diagram": False} if provider == "github" else {}
    calls = []
    monkeypatch.setattr("shutil.which", lambda _: "/opt/tools/checkov")

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if scenario == "failure":
            raise OSError("checkov unavailable")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", run)
    if scenario == "missing":
        original = Path.is_file
        monkeypatch.setattr(
            Path, "is_file", lambda p: False if p == target else original(p)
        )
    model.save(str(target), scan_with_checkov=True, **options)
    assert target.exists()
    if scenario in ("success", "failure"):
        framework = "github_actions" if provider == "github" else "azure_pipelines"
        assert calls == [
            (
                ["/opt/tools/checkov", "--framework", framework, "--file", str(target)],
                {"check": False},
            )
        ]
    else:
        assert calls == []


@pytest.mark.parametrize("provider", ["github", "jenkins", "codebuild"])
@pytest.mark.parametrize("returncode", [0, 1])
def test_diagram_rendering(provider, returncode, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    if provider == "github":
        model = gh.workflow(name="CI", on=[gh.on_push(), gh.on_pull_request()])
        model.add_job("prepare", gh.job(runs_on="ubuntu-latest"))
        model.add_job("build", gh.job(runs_on="ubuntu-latest").set_needs("prepare"))
        expected = "prepare -> build"
    elif provider == "jenkins":
        model = jenkins.pipeline().set_agent(jenkins.agent_label("linux"))
        model.add_stage(jenkins.stage("Build").add_step("echo ok"))
        expected = "agent -> Build"
    else:
        model = cb.buildspec().set_env(cb.environment().add_variable("MODE", "test"))
        model.set_build_phase(cb.phase().add_command("echo ok"))
        model.set_artifacts(cb.artifacts(["dist/*"]))
        expected = "build -> artifacts"

    def render(args, **kwargs):
        dot = Path(args[2]).read_text()
        assert expected in dot
        if returncode == 0:
            Path(args[4]).write_bytes(b"rendered")
        return subprocess.CompletedProcess(args, returncode)

    monkeypatch.setattr(subprocess, "run", render)
    path = Path(model.generate_diagram())
    assert path.suffix == (".png" if returncode == 0 else ".dot")
    assert path.is_file()
    if returncode:
        assert expected in path.read_text()
    else:
        assert path.read_bytes() == b"rendered"


def test_visualizer_agent_labels():
    viz = visualizer()
    assert viz._format_jenkins_agent(jenkins.agent_docker("alpine")) == "Docker: alpine"
    assert viz._format_jenkins_agent(jenkins.agent_any()) == "Any"
