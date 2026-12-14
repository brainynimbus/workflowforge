"""Native reusable workflow API, serialization, and validation regressions."""

import pytest
from pydantic import ValidationError as ModelError
from ruamel.yaml import YAML

from workflowforge import ValidationError
from workflowforge import github_actions as gh
from workflowforge.reusable_validation import (
    validate_call_job,
    validate_call_trigger,
    validate_concurrency,
)
from workflowforge.schema_validation import validate_github_actions_schema


def parse(workflow):
    return YAML(typ="safe").load(workflow.to_yaml())


def ordinary_job():
    return gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok"))


def test_called_workflow():
    trigger = gh.on_workflow_call(
        inputs={
            "enabled": gh.WorkflowCallInput(
                type="boolean", default=False, required=False
            ),
            "count": gh.WorkflowCallInput(type="number", default=0),
            "target": gh.WorkflowCallInput(
                type="string", default="", description="Target"
            ),
            "ratio": gh.WorkflowCallInput(type="number", default=1.5),
        },
        secrets={
            "credential": gh.WorkflowCallSecret(required=True, description="Credential")
        },
        outputs={
            "result": gh.WorkflowCallOutput(value="${{ jobs.build.outputs.result }}")
        },
    )
    workflow = gh.workflow(name="Called", on=trigger)
    workflow.add_job(
        "build",
        ordinary_job().set_output("result", "${{ steps.compile.outputs.result }}"),
    )
    data = parse(workflow)
    assert data["on"]["workflow_call"]["inputs"] == {
        "enabled": {"type": "boolean", "default": False, "required": False},
        "count": {"type": "number", "default": 0},
        "target": {"type": "string", "default": "", "description": "Target"},
        "ratio": {"type": "number", "default": 1.5},
    }
    assert data["on"]["workflow_call"]["secrets"] == {
        "credential": {"required": True, "description": "Credential"}
    }
    assert (
        data["on"]["workflow_call"]["outputs"]["result"]["value"]
        == "${{ jobs.build.outputs.result }}"
    )
    assert workflow.validate().is_valid


@pytest.mark.parametrize(
    "reference",
    [
        "./.github/workflows/build.yml",
        "$/.github/workflows/build.yaml",
        "owner/repo/.github/workflows/build.yml@" + "a" * 40,
    ],
)
def test_call_workflow(reference, tmp_path):
    workflow = gh.workflow(name="Caller", on=gh.on_push())
    workflow.add_job("prepare", ordinary_job())
    job = (
        gh.call_workflow(
            reference,
            name="Call",
            with_={"enabled": False, "count": 0, "target": "", "ratio": 1.5},
            secrets={"credential": "${{ secrets.CREDENTIAL }}"},
            strategy=gh.strategy(
                matrix="${{ fromJSON(needs.prepare.outputs.matrix) }}",
                fail_fast=False,
                max_parallel=2,
            ),
            concurrency=gh.Concurrency(
                group="deploy", cancel_in_progress=False, queue="max"
            ),
            permissions={},
            cache_mode="read",
        )
        .set_needs("prepare")
        .set_condition("${{ success() }}")
    )
    workflow.add_job("call", job)
    assert parse(workflow)["jobs"]["call"] == {
        "name": "Call",
        "uses": reference,
        "with": {"enabled": False, "count": 0, "target": "", "ratio": 1.5},
        "secrets": {"credential": "${{ secrets.CREDENTIAL }}"},
        "strategy": {
            "matrix": "${{ fromJSON(needs.prepare.outputs.matrix) }}",
            "fail-fast": False,
            "max-parallel": 2,
        },
        "needs": "prepare",
        "if": "${{ success() }}",
        "concurrency": {"group": "deploy", "cancel-in-progress": False, "queue": "max"},
        "permissions": {},
        "cache-mode": "read",
    }
    workflow.validate().require_valid(include_warnings=True)
    target = tmp_path / "caller.yml"
    workflow.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == workflow.to_yaml()


def test_call_model_parsing_and_inherit():
    workflow = gh.workflow(
        name="Caller",
        on=[gh.on_push(), gh.on_workflow_call()],
        jobs={"call": {"uses": "./.github/workflows/build.yml", "secrets": "inherit"}},
    )
    assert isinstance(workflow.jobs["call"], gh.ReusableWorkflowJob)
    assert parse(workflow)["jobs"]["call"] == {
        "uses": "./.github/workflows/build.yml",
        "secrets": "inherit",
    }
    assert workflow.validate().is_valid
    job = gh.call_workflow("./.github/workflows/build.yml")
    assert job.set_needs("a", "b").needs == ["a", "b"]
    assert job.set_needs().needs == []
    with pytest.raises(ModelError):
        gh.ReusableWorkflowJob(
            uses="./.github/workflows/build.yml", runs_on="ubuntu-latest"
        )
    with pytest.raises(ModelError):
        gh.workflow(
            name="Caller",
            on=gh.on_push(),
            jobs={"call": {"uses": "./.github/workflows/build.yml", "steps": []}},
        )


def test_call_strict_security_and_pinning(tmp_path):
    workflow = gh.workflow(name="Caller", on=gh.on_push()).add_job(
        "call",
        gh.call_workflow(
            "owner/repo/.github/workflows/build.yml@main",
            with_={"api_key": "fixture-value"},
            secrets={"credential": "fixture-value"},
        ),
    )
    result = workflow.validate()
    assert result.is_valid
    assert {item.code for item in result.warnings} == {"UNPINNED_REFERENCE", "SEC004"}
    assert sum(item.code == "SEC004" for item in result.warnings) == 2
    assert "fixture-value" not in str(result)
    target = tmp_path / "caller.yml"
    with pytest.raises(ValidationError):
        workflow.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        ([], "must be a mapping"),
        ({"unexpected": {}}, "unsupported fields"),
        ({"inputs": []}, "inputs must be a mapping"),
        ({"inputs": {"": {}}}, "nonempty identifiers"),
        ({"inputs": {"x": 1}}, "must be a mapping"),
        ({"inputs": {"x": {"type": "choice"}}}, "must be boolean, number or string"),
        (
            {"inputs": {"x": {"type": "boolean", "default": "false"}}},
            "must match its input type",
        ),
        (
            {"inputs": {"x": {"type": "number", "default": True}}},
            "must match its input type",
        ),
        (
            {"inputs": {"x": {"type": "number", "default": float("inf")}}},
            "must match its input type",
        ),
        (
            {"secrets": {"x": {"required": "yes", "description": 1, "value": "bad"}}},
            "unsupported fields",
        ),
        ({"outputs": {"x": {"value": "literal"}}}, "must be an output expression"),
        (
            {"outputs": {"x": {"value": "${{ jobs.unknown.outputs.value }}"}}},
            "unknown job",
        ),
        (
            {"outputs": {"x": {"value": "${{ jobs.build.outputs.unknown }}"}}},
            "unknown job output",
        ),
    ],
)
def test_invalid_call_trigger(call, expected):
    assert any(expected in e for e in validate_call_trigger(call, {"build": {}}))


@pytest.mark.parametrize(
    ("job", "expected"),
    [
        ({"with": {}}, "requires uses"),
        ({"uses": "./.github/workflows/a.yml", "steps": []}, "unsupported fields"),
        ({"uses": "actions/checkout@main"}, "literal reusable workflow"),
        ({"uses": "./.github/workflows/a.yml@main"}, "literal reusable workflow"),
        ({"uses": "${{ inputs.workflow }}"}, "literal reusable workflow"),
        ({"uses": "./.github/workflows/a.yml", "with": {"x": []}}, "scalar values"),
        (
            {"uses": "./.github/workflows/a.yml", "secrets": {"x": 1}},
            "named string mapping",
        ),
        (
            {"uses": "./.github/workflows/a.yml", "secrets": "all"},
            "named string mapping",
        ),
        (
            {"uses": "./.github/workflows/a.yml", "cache-mode": "invalid"},
            "cache-mode is invalid",
        ),
    ],
)
def test_invalid_call_job(job, expected):
    assert any(expected in e for e in validate_call_job(job, "jobs.call"))


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ("", "must not be empty"),
        ([], "string or mapping"),
        ({"unexpected": True}, "unsupported fields"),
        ({"group": ""}, "group is required"),
        ({"group": "deploy", "cancel-in-progress": "false"}, "boolean or expression"),
        ({"group": "deploy", "queue": "invalid"}, "single or max"),
        (
            {"group": "deploy", "queue": "max", "cancel-in-progress": True},
            "cannot combine",
        ),
    ],
)
def test_invalid_concurrency(config, expected):
    assert any(expected in e for e in validate_concurrency(config, "concurrency"))


def test_valid_concurrency_and_schema():
    assert not validate_concurrency("deploy", "concurrency")
    assert not validate_concurrency(
        {
            "group": "deploy",
            "cancel-in-progress": "${{ github.ref == 'refs/heads/main' }}",
        },
        "concurrency",
    )
    assert not validate_call_trigger(None, {})
    assert not validate_call_trigger(
        {"inputs": {"x": {"type": "string", "default": "${{ vars.X }}"}}}, {}
    )
    assert not validate_call_trigger(
        {"outputs": {"x": {"value": "${{ jobs.call.outputs.result }}"}}},
        {"call": {"uses": "./.github/workflows/a.yml"}},
    )
    data = {
        "name": "CI",
        "on": {"workflow_call": {}},
        "concurrency": {"group": "ci"},
        "jobs": {
            "call": {
                "uses": "./.github/workflows/a.yml",
                "strategy": {"matrix": "not-expression"},
            }
        },
    }
    assert any("matrix must be" in e for e in validate_github_actions_schema(data))


def test_call_trigger_literal_secret_default():
    workflow = gh.workflow(
        name="Called",
        on=gh.on_workflow_call(
            inputs={
                "api_key": gh.WorkflowCallInput(type="string", default="fixture-value")
            }
        ),
    ).add_job("build", ordinary_job())
    warnings = workflow.validate().warnings
    assert [item.code for item in warnings] == ["SEC004"]
    assert "fixture-value" not in str(warnings)


def test_workflow_and_job_options():
    workflow = gh.workflow(
        name="Caller",
        on=gh.on_push(),
        run_name="CI - ${{ github.ref }}",
        cache_mode="write",
        concurrency=gh.Concurrency(
            group="ci-${{ github.ref }}", cancel_in_progress=False, queue="max"
        ),
        permissions={},
    )
    workflow.add_job(
        "build",
        gh.job(
            name="Build",
            runs_on="ubuntu-latest",
            concurrency=gh.Concurrency(group="build", cancel_in_progress=True),
            cache_mode="none",
            if_condition="${{ success() }}",
        ).add_step(gh.run("echo ok")),
    )
    data = parse(workflow)
    assert data["permissions"] == {}
    assert data["run-name"] == "CI - ${{ github.ref }}"
    assert data["cache-mode"] == "write"
    assert data["concurrency"] == {
        "group": "ci-${{ github.ref }}",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert data["jobs"]["build"] == {
        "name": "Build",
        "runs-on": "ubuntu-latest",
        "concurrency": {"group": "build", "cancel-in-progress": True},
        "cache-mode": "none",
        "if": "${{ success() }}",
        "steps": [{"run": "echo ok"}],
    }
    workflow.validate().require_valid(include_warnings=True)


def test_call_strategy_native_aliases():
    workflow = gh.workflow(
        name="Caller",
        on=gh.on_push(),
        jobs={
            "call": {
                "uses": "./.github/workflows/build.yml",
                "strategy": {
                    "matrix": {"target": ["a", "b"]},
                    "fail-fast": False,
                    "max-parallel": 1,
                },
            }
        },
    )
    assert parse(workflow)["jobs"]["call"]["strategy"] == {
        "matrix": {"target": ["a", "b"]},
        "fail-fast": False,
        "max-parallel": 1,
    }
    workflow.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    ("event", "workflow_mode", "job_mode", "expected_location"),
    [
        ("pull_request_target", "write", None, "cache-mode"),
        ("issue_comment", None, "write-only", "jobs.call.cache-mode"),
        ("workflow_run", "read", "write", "jobs.call.cache-mode"),
        ("workflow_call", None, "write", "jobs.call.cache-mode"),
        ("pull_request_target", "write", "read", None),
        ("issue_comment", "write", "none", None),
        ("pull_request_target", None, None, None),
        ("pull_request", "write", None, None),
        ("push", "write", None, None),
        ("workflow_dispatch", None, "write", None),
    ],
)
def test_cache_mode_security(event, workflow_mode, job_mode, expected_location):
    event_config = {"workflows": ["CI"]} if event == "workflow_run" else {}
    workflow = gh.workflow(
        name="Cache access", on={event: event_config}, cache_mode=workflow_mode
    ).add_job(
        "call",
        gh.call_workflow("./.github/workflows/build.yml", cache_mode=job_mode),
    )
    findings = workflow.validate()
    assert findings.is_valid
    expected = [] if expected_location is None else [expected_location]
    assert [
        item.location for item in findings.warnings if item.code == "SEC008"
    ] == expected


@pytest.mark.parametrize(
    ("job", "expected"),
    [
        ({"with": {"target": "${{ secrets.API_KEY }}"}}, "secrets context"),
        ({"with": {"target": "prefix-${{ env.TARGET }}"}}, "env context"),
        ({"secrets": {"key": "${{ steps.build.outputs.value }}"}}, "steps context"),
        ({"secrets": {"key": "${{ runner.name }}"}}, "runner context"),
    ],
)
def test_call_context_restrictions(job, expected):
    workflow = gh.workflow(name="Caller", on=gh.on_push()).add_job(
        "call", gh.ReusableWorkflowJob(uses="./.github/workflows/build.yml", **job)
    )
    result = workflow.validate()
    assert not result.is_valid
    assert any(expected in item.message for item in result.errors)


def test_call_allowed_contexts_and_quoted_tokens():
    workflow = gh.workflow(name="Caller", on=gh.on_push()).add_job(
        "call",
        gh.call_workflow(
            "./.github/workflows/build.yml",
            with_={
                "target": "${{ format('{0}: secrets, env', matrix.env) }}",
                "label": "prefix-${{ inputs.target }}-${{ vars.LABEL }}",
            },
            secrets={"credential": "${{ secrets.CREDENTIAL }}"},
        ),
    )
    workflow.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    ("section", "declaration", "expected"),
    [
        (
            "inputs",
            {"type": "string", "default": "${{ secrets.TOKEN }}"},
            "secrets context",
        ),
        ("outputs", {"value": "${{ steps.build.outputs.x }}"}, "steps context"),
        ("outputs", {"value": "${{   }}"}, "must be an output expression"),
    ],
)
def test_called_workflow_context_restrictions(section, declaration, expected):
    errors = validate_call_trigger({section: {"value": declaration}}, {})
    assert any(expected in error for error in errors)


def test_workflow_and_job_concurrency_validation():
    workflow = gh.workflow(
        name="CI",
        on=gh.on_push(),
        concurrency=gh.Concurrency(group="ci", queue="max", cancel_in_progress=True),
    ).add_job(
        "build",
        gh.job(
            runs_on="ubuntu-latest",
            concurrency=gh.Concurrency(group=""),
        ).add_step(gh.run("echo ok")),
    )
    errors = [item.message for item in workflow.validate().errors]
    assert any("cannot combine" in error for error in errors)
    assert any("jobs.build.concurrency.group is required" in error for error in errors)


def test_reusable_workflow_diagram():
    from workflowforge.visualization import visualizer

    workflow = gh.workflow(name="Caller", on=gh.on_push())
    workflow.add_job("prepare", ordinary_job())
    workflow.add_job(
        "call",
        gh.call_workflow("./.github/workflows/build.yml", needs="prepare"),
    )
    dot = visualizer()._create_github_dot(workflow)
    assert 'call [label="call\\nReusable workflow"]' in dot
    assert "prepare -> call" in dot
    assert "call\\nRuns on" not in dot


def test_concurrency_contexts():
    assert validate_concurrency("${{ matrix.target }}", "concurrency") == [
        "concurrency does not allow the matrix context"
    ]
    assert not validate_concurrency(
        "deploy-${{ matrix.target }}", "jobs.deploy.concurrency", job_level=True
    )
    errors = validate_concurrency(
        {
            "group": "${{ secrets.GROUP }}",
            "cancel-in-progress": "${{ steps.build.outputs.cancel }}",
        },
        "jobs.deploy.concurrency",
        job_level=True,
    )
    assert len(errors) == 2
    assert any("secrets context" in error for error in errors)
    assert any("steps context" in error for error in errors)


def test_expression_with_escaped_quotes_and_braces():
    from workflowforge.reusable_workflows import expression_contexts, is_expression

    value = "${{ format('it''s }} {0}', matrix.env) }}"
    assert is_expression(value)
    assert expression_contexts(value) == {"matrix"}
    assert not is_expression("${{ " + "'" * 10000 + " unfinished")
    assert not is_expression("${{ }} ${{ }}")
    assert expression_contexts("${{ github['secrets'] }}") == {"github"}


def test_execution_job_cache_mode_alias():
    job = gh.Job.model_validate({"runs_on": "ubuntu-latest", "cache-mode": "read"})
    job.add_step(gh.run("echo ok"))
    workflow = gh.workflow(name="CI", on=gh.on_push()).add_job("build", job)
    assert parse(workflow)["jobs"]["build"]["cache-mode"] == "read"


@pytest.mark.parametrize(
    "command",
    [
        (
            'test "$TARGET" = smoke && test "$ENABLED" = false && '
            'test "$COUNT" = 0 && echo \'result=ok\' >> "$GITHUB_OUTPUT"'
        ),
        "echo " + "word " * 60,
        'printf "%s\\n" "' + "two  spaces " * 25 + '"',
        "echo " + "word " * 40 + "\n" + "echo done\n",
        "echo " + "word " * 40 + "\r\n",
    ],
)
def test_long_run_command_preserves_content_without_artificial_whitespace(command):
    workflow = gh.workflow(name="Long command", on=gh.on_push()).add_job(
        "check", gh.job(runs_on="ubuntu-latest").add_step(gh.run(command))
    )
    rendered = workflow.to_yaml()
    assert all(line == line.rstrip() for line in rendered.splitlines())
    assert (
        YAML(typ="safe").load(rendered)["jobs"]["check"]["steps"][0]["run"] == command
    )
    assert workflow.to_yaml() == rendered
    workflow.validate().require_valid(include_warnings=True)


def test_long_run_command_retains_pinning_diagnostic():
    command = 'docker run alpine echo "' + "word " * 40 + '"'
    workflow = gh.workflow(name="Long command", on=gh.on_push()).add_job(
        "check", gh.job(runs_on="ubuntu-latest").add_step(gh.run(command))
    )
    findings = workflow.validate()
    assert any(item.code == "UNPINNED_REFERENCE" for item in findings.warnings)
    from workflowforge import PinningWarning

    with pytest.warns(PinningWarning):
        rendered = workflow.to_yaml()
    assert "WARNING (WorkflowForge pinning)" in rendered
    assert (
        YAML(typ="safe").load(rendered)["jobs"]["check"]["steps"][0]["run"] == command
    )
