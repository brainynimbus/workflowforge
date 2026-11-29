"""Exercise validation diagnostics and trigger/reference serialization."""

import pytest

from workflowforge import github_actions as gh
from workflowforge import secrets
from workflowforge.schema_validation import (
    validate_github_actions_schema,
    validate_workflow_yaml,
)
from workflowforge.templates import node_ci_template
from workflowforge.validation import (
    validate_cron_expression,
    validate_docker_image,
    validate_environment_name,
    validate_job_name,
    validate_secret_name,
    validate_step_name,
    validate_workflow_structure,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ([], "mapping at the top level"),
        ({}, "Missing required field: name"),
        ({"name": "CI", "on": "unknown", "jobs": []}, "Invalid trigger"),
        (
            {"name": "CI", "on": {"unknown": {}}, "jobs": {"build": 4}},
            "must be an object",
        ),
        (
            {
                "name": "CI",
                "on": "push",
                "jobs": {"build": {"unexpected": True, "steps": {}}},
            },
            "Invalid job field",
        ),
        (
            {
                "name": "CI",
                "on": "push",
                "jobs": {
                    "build": {"runs-on": "ubuntu-latest", "steps": [42, {"wrong": 1}]}
                },
            },
            "Invalid step field",
        ),
    ],
)
def test_schema_diagnostics(value, expected):
    assert any(expected in error for error in validate_github_actions_schema(value))


def test_schema_workflow_yaml_errors():
    assert validate_workflow_yaml("name: [broken")[0].startswith("YAML syntax error")
    assert validate_workflow_yaml("[]") == [
        "Workflow definition must be a mapping at the top level"
    ]
    errors = validate_github_actions_schema(
        {"name": "CI", "on": "push", "jobs": {"build": {"steps": [None, {}]}}}
    )
    assert any("runs-on" in e for e in errors)
    assert any("must be an object" in e for e in errors)
    assert any("either 'uses' or 'run'" in e for e in errors)


@pytest.mark.parametrize(
    ("validator", "valid", "invalid"),
    [
        (validate_job_name, "build_test", "1build"),
        (validate_step_name, "Build", ""),
        (validate_environment_name, "prod-us", "prod us"),
        (validate_secret_name, "API_KEY", "api-key"),
        (validate_cron_expression, "0 2 * * *", "* * *"),
        (validate_docker_image, "example/alpine:3", "BAD IMAGE"),
    ],
)
def test_basic_validators(validator, valid, invalid):
    assert validator(valid)
    assert not validator(invalid)


def test_workflow_required_fields():
    assert len(validate_workflow_structure({})) == 3
    assert validate_workflow_structure({"name": "CI", "on": "push", "jobs": {}}) == [
        "Workflow must have at least one job"
    ]
    assert validate_workflow_structure(
        {"name": "CI", "on": "push", "jobs": {"bad name": {}}}
    ) == ["Invalid job name: 'bad name'"]


def test_trigger_filters():
    push = gh.PushTrigger(
        branches_ignore=["dev"],
        tags=["v*"],
        tags_ignore=["tmp*"],
        paths=["src/*"],
        paths_ignore=["docs/*"],
    )
    assert push.to_dict() == {
        "push": {
            "branches-ignore": ["dev"],
            "tags": ["v*"],
            "tags-ignore": ["tmp*"],
            "paths": ["src/*"],
            "paths-ignore": ["docs/*"],
        }
    }
    pr = gh.PullRequestTrigger(
        types=["opened"],
        branches_ignore=["dev"],
        paths=["src/*"],
        paths_ignore=["docs/*"],
    )
    assert pr.to_dict() == {
        "pull_request": {
            "types": ["opened"],
            "branches-ignore": ["dev"],
            "paths": ["src/*"],
            "paths-ignore": ["docs/*"],
        }
    }
    assert gh.on_release(["published"]).to_dict() == {
        "release": {"types": ["published"]}
    }
    assert gh.on_workflow_dispatch({"target": {"type": "string"}}).to_dict() == {
        "workflow_dispatch": {"inputs": {"target": {"type": "string"}}}
    }
    assert gh.on_push(paths=["src/*"]).to_dict() == {"push": {"paths": ["src/*"]}}


def test_reference_factories():
    assert secrets.github_context().actor() == "${{ github.actor }}"
    assert secrets.github_context().repository() == "${{ github.repository }}"
    assert secrets.jenkins_credential("id") == "credentials('id')"
    assert secrets.jenkins_env("MODE") == "env.MODE"
    assert secrets.jenkins_param("TARGET") == "params.TARGET"
    assert secrets.codebuild_secret("SECRET") == "$SECRET"
    assert secrets.codebuild_parameter("PARAM") == "$PARAM"
    assert secrets.codebuild_env("MODE") == "$MODE"


def test_yarn_template():
    data = node_ci_template(package_manager="yarn").to_yaml()
    assert "yarn install --frozen-lockfile" in data
    assert "yarn test" in data
