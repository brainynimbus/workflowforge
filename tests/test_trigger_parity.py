"""Native trigger serialization, validation, and security regressions."""

import pytest
from ruamel.yaml import YAML

from workflowforge import github_actions as gh
from workflowforge import ValidationError
from workflowforge.trigger_validation import validate_trigger_options


def workflow(on):
    return gh.workflow(name="Events", on=on).add_job(
        "check", gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok"))
    )


def test_complete_push_filters():
    model = workflow(
        gh.on_push(
            branches=["main", "release/**", "!release/old"],
            tags_ignore=["test-*"],
            paths=["src/**", "!src/docs/**"],
        )
    )
    assert YAML(typ="safe").load(model.to_yaml())["on"] == {
        "push": {
            "branches": ["main", "release/**", "!release/old"],
            "tags-ignore": ["test-*"],
            "paths": ["src/**", "!src/docs/**"],
        }
    }
    model.validate().require_valid(include_warnings=True)
    assert gh.on_push(
        tags=["v*"], branches_ignore=["dev"], paths_ignore=["docs/**"]
    ).to_dict() == {
        "push": {
            "branches-ignore": ["dev"],
            "tags": ["v*"],
            "paths-ignore": ["docs/**"],
        }
    }


def test_pull_request_merge_and_workflow_run():
    triggers = [
        gh.on_pull_request(branches_ignore=["dev"], types=["opened"], paths=["src/**"]),
        gh.on_pull_request_target(
            branches=["main"], paths_ignore=["docs/**"], types=["closed"]
        ),
        gh.on_merge_group(types=["checks_requested"], branches=["main"]),
        gh.on_workflow_run(
            workflows=["CI"], types=["completed"], branches_ignore=["dev"]
        ),
    ]
    model = workflow(triggers)
    assert YAML(typ="safe").load(model.to_yaml())["on"] == {
        "pull_request": {
            "types": ["opened"],
            "branches-ignore": ["dev"],
            "paths": ["src/**"],
        },
        "pull_request_target": {
            "types": ["closed"],
            "branches": ["main"],
            "paths-ignore": ["docs/**"],
        },
        "merge_group": {"types": ["checks_requested"], "branches": ["main"]},
        "workflow_run": {
            "workflows": ["CI"],
            "types": ["completed"],
            "branches-ignore": ["dev"],
        },
    }
    model.validate().require_valid(include_warnings=True)
    assert gh.on_pull_request_target().to_dict() == "pull_request_target"
    assert gh.on_pull_request(paths_ignore=["docs/**"]).to_dict() == {
        "pull_request": {"paths-ignore": ["docs/**"]}
    }


def test_multiple_schedules_and_activity_events(tmp_path):
    model = workflow(
        [
            gh.on_schedule("30 5 * * 1-5", timezone="America/Santo_Domingo"),
            gh.on_event(event="issues", types=["opened", "labeled"]),
            gh.on_schedule("15 17 * * 1-5"),
            gh.on_event(event="fork"),
            gh.on_event(event="repository_dispatch", types=["build_complete"]),
        ]
    )
    expected = {
        "schedule": [
            {"cron": "30 5 * * 1-5", "timezone": "America/Santo_Domingo"},
            {"cron": "15 17 * * 1-5"},
        ],
        "issues": {"types": ["opened", "labeled"]},
        "fork": None,
        "repository_dispatch": {"types": ["build_complete"]},
    }
    model.validate().require_valid(include_warnings=True)
    target = tmp_path / "events.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert YAML(typ="safe").load(target.read_text())["on"] == expected
    assert model.to_yaml() == target.read_text()
    assert gh.on_schedule("30 5 * * 1-5").to_dict() == {
        "schedule": [{"cron": "30 5 * * 1-5"}]
    }


def test_dispatch_typed_and_legacy_inputs():
    model = workflow(
        gh.on_workflow_dispatch(
            {
                "enabled": gh.DispatchInput(
                    type="boolean", default=False, required=False
                ),
                "count": gh.DispatchInput(type="number", default=0),
                "target": gh.DispatchInput(
                    type="choice", options=["staging", "prod"], default="staging"
                ),
                "environment": gh.DispatchInput(type="environment", required=True),
                "label": gh.DispatchInput(type="string", default=""),
                "legacy": {"type": "number", "default": 1.25},
            }
        )
    )
    assert YAML(typ="safe").load(model.to_yaml())["on"]["workflow_dispatch"][
        "inputs"
    ] == {
        "enabled": {"type": "boolean", "default": False, "required": False},
        "count": {"type": "number", "default": 0},
        "target": {
            "type": "choice",
            "options": ["staging", "prod"],
            "default": "staging",
        },
        "environment": {"type": "environment", "required": True},
        "label": {"type": "string", "default": ""},
        "legacy": {"type": "number", "default": 1.25},
    }
    model.validate().require_valid(include_warnings=True)
    assert gh.on_workflow_dispatch().to_dict() == "workflow_dispatch"


@pytest.mark.parametrize(
    "triggers",
    [
        [gh.on_push(), gh.on_push()],
        [gh.on_push(branches=["main"]), gh.on_push()],
        [gh.on_push(), gh.on_push(branches=["main"])],
        [gh.on_push(branches=["main"]), gh.on_push(branches=["dev"])],
        [gh.on_merge_group(), gh.on_merge_group(types=["checks_requested"])],
    ],
)
def test_duplicate_trigger_does_not_overwrite(triggers, tmp_path):
    model = workflow(triggers)
    assert not model.validate().is_valid
    target = tmp_path / "bad.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()


@pytest.mark.parametrize(
    ("event", "config", "expected"),
    [
        (
            "push",
            {"branches": ["main"], "branches-ignore": ["dev"]},
            "cannot be combined",
        ),
        ("push", {"tags": ["v*"], "tags-ignore": ["v0*"]}, "cannot be combined"),
        (
            "pull_request",
            {"paths": ["src/**"], "paths-ignore": ["docs/**"]},
            "cannot be combined",
        ),
        ("merge_group", {"branches": ["!main"]}, "positive pattern"),
        (
            "workflow_run",
            {"workflows": ["CI"], "branches": [], "branches-ignore": ["dev"]},
            "nonempty string list",
        ),
        ("push", {"paths": []}, "nonempty string list"),
        ("push", {"paths": "src/**"}, "nonempty string list"),
        ("pull_request", {"tags": ["v*"]}, "unsupported fields"),
        ("pull_request", {"types": ["not_an_event"]}, "unsupported activity types"),
        (
            "pull_request_target",
            {"types": ["not_an_event"]},
            "unsupported activity types",
        ),
        ("merge_group", {"types": ["completed"]}, "unsupported activity types"),
        (
            "workflow_run",
            {"workflows": ["CI"], "types": ["opened"]},
            "unsupported activity types",
        ),
        ("workflow_run", None, "workflows is required"),
        ("workflow_run", {}, "nonempty workflow names"),
        ("issue_comment", {"types": []}, "nonempty string list"),
        ("fork", {"types": ["created"]}, "unsupported activity types"),
        ("repository_dispatch", {"types": ["x" * 101]}, "at most 100"),
        ("schedule", None, "nonempty list"),
        ("schedule", [], "nonempty list"),
        ("schedule", ["bad"], "must be mappings"),
        ("schedule", [{"cron": "@daily"}], "five fields"),
        ("schedule", [{"cron": "0 0 * * *", "timezone": ""}], "timezone name"),
        (
            "schedule",
            [{"cron": "0 0 * * *", "unsupported": True}],
            "unsupported fields",
        ),
        ("push", ["bad"], "must be a mapping"),
        ("workflow_dispatch", {"inputs": []}, "must be a mapping"),
        (
            "workflow_dispatch",
            {"inputs": {f"x{i}": {} for i in range(26)}},
            "at most 25",
        ),
        ("workflow_dispatch", {"inputs": {"": {}}}, "named mapping"),
        ("workflow_dispatch", {"inputs": {"x": "bad"}}, "named mapping"),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "invalid"}}},
            "type is invalid",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"unknown": True}}},
            "unsupported fields",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"required": "true"}}},
            "must be a boolean",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"description": 4}}},
            "must be a string",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "choice", "options": []}}},
            "nonempty choices",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "choice", "options": ["a"], "default": "b"}}},
            "one of its choices",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "string", "options": ["a"]}}},
            "only valid for choice",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "number", "default": True}}},
            "match its input type",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "number", "default": float("inf")}}},
            "match its input type",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "boolean", "default": "false"}}},
            "match its input type",
        ),
        (
            "workflow_dispatch",
            {"inputs": {"x": {"type": "environment", "default": 5}}},
            "match its input type",
        ),
    ],
)
def test_invalid_native_event_options(event, config, expected):
    assert any(expected in error for error in validate_trigger_options({event: config}))


def test_invalid_filter_and_dispatch_fail_strict_validation(tmp_path):
    model = workflow(gh.on_push(branches=[], branches_ignore=["dev"]))
    assert not model.validate().is_valid
    target = tmp_path / "bad.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()
    model = workflow(
        gh.on_workflow_dispatch(
            {"x": gh.DispatchInput(type="choice", options=["a"], default="b")}
        )
    )
    assert not model.validate().is_valid


def test_dispatch_credential_diagnostics():
    model = workflow(
        gh.on_workflow_dispatch(
            {
                "api_key": gh.DispatchInput(type="string", default="fixture-value"),
                "password": gh.DispatchInput(type="choice", options=["fixture-choice"]),
            }
        )
    )
    findings = model.validate().warnings
    assert {item.location for item in findings if item.code == "SEC004"} == {
        "on.workflow_dispatch.inputs.api_key.default",
        "on.workflow_dispatch.inputs.password.options[0]",
    }
    assert "fixture-value" not in str(findings)
    assert "fixture-choice" not in str(findings)


def test_target_event_preserves_security_checks():
    model = workflow(gh.on_pull_request_target(branches=["main"]))
    model.jobs["check"].add_step(
        gh.action(
            "actions/checkout@" + "a" * 40,
            with_={
                "ref": "${{ github.event.pull_request.head.sha }}",
            },
        )
    )
    assert "SEC002" in {item.code for item in model.validate().warnings}


def test_trigger_options_simple_and_required_configuration():
    assert validate_trigger_options("push") == []
    assert validate_trigger_options(["push", "fork"]) == []
    assert validate_trigger_options("schedule")
    assert validate_trigger_options("workflow_run")
    assert not validate_trigger_options(None)


def test_issue_field_and_status_activity_types():
    model = workflow(
        gh.on_event(
            event="issues", types=["field_added", "field_removed", "status_changed"]
        )
    )
    assert model.validate().is_valid
    assert YAML(typ="safe").load(model.to_yaml())["on"]["issues"]["types"] == [
        "field_added",
        "field_removed",
        "status_changed",
    ]
