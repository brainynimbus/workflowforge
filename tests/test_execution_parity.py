"""Native runner, token, environment and container regressions."""

from pydantic import ValidationError as ModelError
import pytest
from ruamel.yaml import YAML

from workflowforge import github_actions as gh
from workflowforge import PinningWarning, SecurityWarning, ValidationError
from workflowforge.execution_validation import validate_execution

IMAGE = "alpine@sha256:" + "a" * 64
DB = "postgres@sha256:" + "b" * 64


def workflow(job=None, **kwargs):
    if job is None:
        job = gh.job(runs_on="ubuntu-latest")
    return gh.workflow(name="Execution", on=gh.on_push(), **kwargs).add_job(
        "build", job.add_step(gh.run("echo ok"))
    )


def test_typed_execution_roundtrip(tmp_path):
    job = gh.job(
        runs_on=gh.RunnerSelection(group="linux", labels=["self-hosted", "arm64"]),
        environment=gh.environment(
            "staging", "https://example.invalid", deployment=False
        ),
        defaults=gh.Defaults(run=gh.RunDefaults(working_directory="src", shell="bash")),
        permissions=gh.TokenPermissions(id_token="none", pull_requests="read"),
        env={
            "ZERO": 0,
            "ENABLED": False,
            "EMPTY": "",
            "RATIO": 1.5,
            "LABEL": "${{ matrix.target }}",
        },
        container=gh.JobContainer(
            image=IMAGE,
            credentials=gh.RegistryCredentials(
                username="${{ github.actor }}",
                password="${{ secrets.REGISTRY_PASSWORD }}",
            ),
            env={"MODE": "test"},
            ports=[80, "8080:80"],
            volumes=["data:/data"],
            options="--cpus 1",
        ),
        services={
            "db": gh.ServiceContainer(
                image=DB,
                entrypoint="postgres",
                command="-c max_connections=20",
                env={"POSTGRES_PASSWORD": "${{ secrets.DB_PASSWORD }}"},
                ports=[5432],
                options="--health-interval 5s",
            ),
            "disabled": gh.ServiceContainer(image=""),
        },
    )
    model = workflow(
        job,
        permissions=gh.TokenPermissions(contents="read", vulnerability_alerts="none"),
        env={"FLAG": False, "COUNT": 0, "EMPTY": "", "RATE": 0.5},
        defaults=gh.Defaults(run=gh.RunDefaults(shell="bash", working_directory=".")),
    )
    rendered = model.to_yaml()
    data = YAML(typ="safe").load(rendered)
    assert data["permissions"] == {"contents": "read", "vulnerability-alerts": "none"}
    assert data["defaults"] == {"run": {"shell": "bash", "working-directory": "."}}
    assert data["env"] == {"FLAG": False, "COUNT": 0, "EMPTY": "", "RATE": 0.5}
    actual = data["jobs"]["build"]
    assert actual["runs-on"] == {"group": "linux", "labels": ["self-hosted", "arm64"]}
    assert actual["environment"] == {
        "name": "staging",
        "url": "https://example.invalid",
        "deployment": False,
    }
    assert actual["permissions"] == {"id-token": "none", "pull-requests": "read"}
    assert actual["env"] == {
        "ZERO": 0,
        "ENABLED": False,
        "EMPTY": "",
        "RATIO": 1.5,
        "LABEL": "${{ matrix.target }}",
    }
    assert actual["defaults"] == {"run": {"shell": "bash", "working-directory": "src"}}
    assert actual["container"] == {
        "image": IMAGE,
        "credentials": {
            "username": "${{ github.actor }}",
            "password": "${{ secrets.REGISTRY_PASSWORD }}",
        },
        "env": {"MODE": "test"},
        "ports": [80, "8080:80"],
        "volumes": ["data:/data"],
        "options": "--cpus 1",
    }
    assert actual["services"]["db"] == {
        "image": DB,
        "entrypoint": "postgres",
        "command": "-c max_connections=20",
        "env": {"POSTGRES_PASSWORD": "${{ secrets.DB_PASSWORD }}"},
        "ports": [5432],
        "options": "--health-interval 5s",
    }
    assert actual["services"]["disabled"] == {"image": ""}
    model.validate().require_valid(include_warnings=True)
    target = tmp_path / "execution.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == rendered


@pytest.mark.parametrize(
    "snapshot,expected",
    [
        ("my-image", "my-image"),
        (
            gh.RunnerSnapshot(
                image_name="my-image", version="2.*", if_condition="${{ success() }}"
            ),
            {"image-name": "my-image", "version": "2.*", "if": "${{ success() }}"},
        ),
        (
            gh.RunnerSnapshot.model_validate({"image-name": "my-image"}),
            {"image-name": "my-image"},
        ),
    ],
)
def test_snapshot(snapshot, expected):
    model = workflow(gh.job(runs_on="image-generation-runner", snapshot=snapshot))
    assert (
        YAML(typ="safe").load(model.to_yaml())["jobs"]["build"]["snapshot"] == expected
    )
    model.validate().require_valid(include_warnings=True)


def test_environment_serialization_and_expression():
    env = gh.Environment(name="staging", deployment=False)
    assert env.model_dump() == {"name": "staging", "deployment": False}
    env = gh.environment("staging", deployment="${{ github.ref_name == 'main' }}")
    model = workflow(gh.job(runs_on="ubuntu-latest", environment=env))
    assert (
        YAML(typ="safe").load(model.to_yaml())["jobs"]["build"]["environment"]
        == env.model_dump()
    )
    model.validate().require_valid(include_warnings=True)


def test_legacy_raw_values_and_call_permissions():
    job = gh.Job.model_validate(
        {
            "runs-on": {"labels": "${{ matrix.runner }}"},
            "container": {"image": IMAGE},
            "services": {"db": {"image": DB}},
            "defaults": {"run": {"shell": "bash"}},
            "permissions": {"pull-requests": "read"},
        }
    )
    model = workflow(job, permissions=gh.TokenPermissions())
    model.add_job(
        "call",
        gh.call_workflow(
            "./.github/workflows/called.yml",
            permissions=gh.TokenPermissions(contents="read"),
        ),
    )
    data = YAML(typ="safe").load(model.to_yaml())
    assert data["permissions"] == {}
    assert data["jobs"]["build"]["runs-on"] == {"labels": "${{ matrix.runner }}"}
    assert data["jobs"]["build"]["container"] == {"image": IMAGE}
    assert data["jobs"]["build"]["services"] == {"db": {"image": DB}}
    assert data["jobs"]["build"]["permissions"] == {"pull-requests": "read"}
    assert data["jobs"]["call"]["permissions"] == {"contents": "read"}
    model.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    "config,message",
    [
        ({"permissions": 3}, "permission mapping"),
        ({"permissions": {"unknown": "read"}}, "unsupported permission"),
        ({"permissions": {"id-token": "read"}}, "unsupported permission"),
        ({"permissions": {"copilot-requests": "read"}}, "unsupported permission"),
        ({"permissions": {"vulnerability-alerts": "write"}}, "unsupported permission"),
        ({"permissions": {"contents": True}}, "unsupported permission"),
        ({"env": []}, "must be a mapping"),
        ({"env": {"": "x"}}, "finite scalar"),
        ({"env": {"X": float("inf")}}, "finite scalar"),
        ({"env": {"X": {"nested": 1}}}, "finite scalar"),
        (
            {"env": {"X": "${{ steps.build.outputs.x }}"}},
            "unsupported expression context",
        ),
        ({"defaults": {}}, "contain run defaults"),
        ({"defaults": {"run": {}}}, "define shell or working-directory"),
        ({"defaults": {"run": {"shell": ""}}}, "nonempty string"),
        (
            {"defaults": {"run": {"shell": "${{ secrets.SHELL }}"}}},
            "unsupported expression context",
        ),
        ({"runs-on": []}, "runner name"),
        ({"runs-on": {}}, "contain group or labels"),
        ({"runs-on": {"group": ""}}, "group must be"),
        ({"runs-on": {"labels": []}}, "labels must be"),
        ({"runs-on": "${{ secrets.RUNNER }}"}, "unsupported expression context"),
        (
            {"runs-on": {"labels": ["${{ env.RUNNER }}"]}},
            "unsupported expression context",
        ),
        ({"snapshot": []}, "image name or mapping"),
        (
            {
                "snapshot": {
                    "image-name": "",
                    "version": "1.2.3",
                    "if": "",
                    "unknown": 1,
                }
            },
            "unsupported fields",
        ),
        ({"snapshot": {"image-name": "image", "version": "1.2.3"}}, "major version"),
        ({"snapshot": {"version": "2.*"}}, "image-name must be"),
        ({"snapshot": {"image-name": "image", "if": ""}}, "nonempty condition"),
        ({"environment": []}, "environment name or mapping"),
        ({"environment": {"name": "", "unknown": 1}}, "unsupported fields"),
        ({"environment": {"url": "https://example.invalid"}}, "name must be"),
        (
            {"environment": "${{ secrets.ENVIRONMENT }}"},
            "unsupported expression context",
        ),
        (
            {"environment": {"name": "${{ steps.build.outputs.x }}"}},
            "unsupported expression context",
        ),
        ({"environment": {"name": "prod", "url": ""}}, "url must be"),
        (
            {"environment": {"name": "prod", "url": "${{ secrets.URL }}"}},
            "unsupported expression context",
        ),
        (
            {"environment": {"name": "prod", "deployment": "false"}},
            "boolean or expression",
        ),
        (
            {"environment": {"name": "prod", "deployment": "${{ secrets.FLAG }}"}},
            "unsupported expression context",
        ),
        ({"container": ""}, "image must not be empty"),
        ({"container": 42}, "image or mapping"),
        ({"container": {}}, "image must be a string"),
        ({"container": {"image": IMAGE, "entrypoint": "sh"}}, "unsupported fields"),
        (
            {"container": {"image": IMAGE, "credentials": {"username": "x"}}},
            "requires username and password",
        ),
        ({"container": {"image": IMAGE, "env": {"X": []}}}, "finite scalar"),
        ({"container": {"image": IMAGE, "ports": [0]}}, "valid scalar entries"),
        ({"container": {"image": IMAGE, "volumes": [1]}}, "valid scalar entries"),
        ({"container": {"image": IMAGE, "options": []}}, "options must be a string"),
        ({"container": {"image": IMAGE, "options": "--label '"}}, "invalid quoting"),
        (
            {"container": {"image": IMAGE, "options": "--entrypoint=sh"}},
            "unsupported Docker option",
        ),
        (
            {"container": {"image": IMAGE, "options": "--network host"}},
            "unsupported Docker option",
        ),
        ({"services": []}, "services must be a mapping"),
        (
            {"services": {"db": {"image": DB, "options": "--network=host"}}},
            "unsupported Docker option",
        ),
        (
            {"services": {"db": {"image": DB, "command": ["postgres"]}}},
            "command must be a string",
        ),
    ],
)
def test_native_execution_validation(config, message):
    assert any(
        message in error for error in validate_execution(config, "jobs.build", job=True)
    )


def test_workflow_level_defaults_and_valid_legacy_shapes():
    assert validate_execution(
        {"defaults": {"run": {"shell": "${{ vars.SHELL }}"}}}, "$"
    )
    assert not validate_execution(
        {"permissions": "read-all", "env": {"X": "${{ secrets.TOKEN }}"}}, "$"
    )
    assert not validate_execution({"permissions": "write-all"}, "$")
    assert not validate_execution(
        {
            "runs-on": ["self-hosted", "linux"],
            "environment": "staging",
            "services": {"db": {"image": ""}},
        },
        "jobs.build",
        job=True,
    )
    assert not validate_execution(
        {
            "runs-on": {"group": "linux"},
            "container": IMAGE,
            "defaults": {"run": {"shell": "${{ matrix.shell }}"}},
        },
        "jobs.build",
        job=True,
    )


def test_strict_rejects_bad_typed_and_legacy_settings(tmp_path):
    model = workflow(
        gh.job(
            runs_on=gh.RunnerSelection(),
            container={"image": IMAGE, "options": "--network=host"},
        )
    )
    result = model.validate()
    assert not result.is_valid
    assert any("runs-on" in item.message for item in result.errors)
    assert any("Docker option" in item.message for item in result.errors)
    with pytest.raises(ValidationError):
        model.save(str(tmp_path / "bad.yml"), strict=True, generate_diagram=False)
    assert not (tmp_path / "bad.yml").exists()
    with pytest.raises(ModelError):
        gh.TokenPermissions(id_token="read")
    with pytest.raises(ModelError):
        gh.RunnerSelection(extra_field="invalid")


def test_typed_container_security_and_pinning(tmp_path):
    model = workflow(
        gh.job(
            runs_on="ubuntu-latest",
            container=gh.JobContainer(
                image="alpine",
                options="--privileged",
                credentials=gh.RegistryCredentials(
                    username="fixture", password="fixture-secret"
                ),
            ),
            services={
                "db": gh.ServiceContainer(
                    image=DB,
                    command="docker run alpine",
                    entrypoint="curl --insecure example.invalid",
                )
            },
        )
    )
    findings = model.validate().warnings
    assert {item.code for item in findings} >= {
        "SEC004",
        "SEC005",
        "SEC007",
        "UNPINNED_REFERENCE",
    }
    assert "fixture-secret" not in str(findings)
    assert any("services.db.command" in item.location for item in findings)
    with pytest.warns((PinningWarning, SecurityWarning)):
        rendered = model.to_yaml()
    assert "WARNING (WorkflowForge pinning)" in rendered
    assert (
        YAML(typ="safe").load(rendered)["jobs"]["build"]["services"]["db"]["command"]
        == "docker run alpine"
    )
    with pytest.raises(ValidationError):
        model.save(str(tmp_path / "bad.yml"), strict=True, generate_diagram=False)


def test_review_preserves_empty_environment_and_rejects_empty_defaults():
    model = workflow(env={}, defaults={})
    data = YAML(typ="safe").load(model.to_yaml())
    assert data["env"] == {}
    assert data["defaults"] == {}
    assert not model.validate().is_valid


def test_review_fluent_typed_values():
    model = workflow(
        gh.job(runs_on="ubuntu-latest")
        .set_env("ZERO", 0)
        .set_permissions(gh.TokenPermissions(contents="read"))
    )
    model.set_env("FLAG", False)
    data = YAML(typ="safe").load(model.to_yaml())
    assert data["env"] == {"FLAG": False}
    assert data["jobs"]["build"]["env"] == {"ZERO": 0}
    assert data["jobs"]["build"]["permissions"] == {"contents": "read"}


@pytest.mark.parametrize(
    "container",
    [
        "${{ secrets.IMAGE }}",
        {"image": "${{ steps.build.outputs.image }}"},
        {
            "image": IMAGE,
            "credentials": {
                "username": "fixture",
                "password": "${{ steps.auth.outputs.password }}",
            },
        },
    ],
)
def test_review_container_expression_contexts(container):
    assert any(
        "unsupported expression context" in error
        for error in validate_execution(
            {"container": container}, "jobs.build", job=True
        )
    )


@pytest.mark.parametrize("access", ["read", "none"])
@pytest.mark.parametrize("typed", [True, False])
def test_models_permission_roundtrip(access, typed, tmp_path):
    permissions = gh.TokenPermissions(models=access) if typed else {"models": access}
    model = workflow(
        gh.job(runs_on="ubuntu-latest", permissions=permissions),
        permissions=permissions,
    )
    model.add_job(
        "call",
        gh.call_workflow("./.github/workflows/reusable.yml", permissions=permissions),
    )
    model.validate().require_valid(include_warnings=True)
    data = YAML(typ="safe").load(model.to_yaml())
    expected = {"models": access}
    assert data["permissions"] == expected
    assert data["jobs"]["build"]["permissions"] == expected
    assert data["jobs"]["call"]["permissions"] == expected
    path = tmp_path / "models.yml"
    model.save(str(path), strict=True, generate_diagram=False)
    assert YAML(typ="safe").load(path.read_text()) == data


@pytest.mark.parametrize("access", ["write", "admin", ""])
def test_models_permission_invalid_typed(access):
    from pydantic import ValidationError as ModelError

    with pytest.raises(ModelError):
        gh.TokenPermissions(models=access)


@pytest.mark.parametrize("scope", ["workflow", "job", "call"])
@pytest.mark.parametrize("permission", [{"models": "write"}, {"unknown-scope": "read"}])
def test_models_permission_invalid_legacy(scope, permission, tmp_path):
    from workflowforge import ValidationError

    model = workflow(gh.job(runs_on="ubuntu-latest"))
    if scope == "workflow":
        model.permissions = permission
    elif scope == "job":
        model.jobs["build"].permissions = permission
    else:
        model.add_job(
            "call",
            gh.call_workflow(
                "./.github/workflows/reusable.yml", permissions=permission
            ),
        )
    result = model.validate()
    assert not result.is_valid
    assert any(
        "unsupported permission or access level" in d.message for d in result.errors
    )
    target = tmp_path / "invalid.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()
