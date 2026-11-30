"""Native execution controls and expression parser regressions."""

import pytest
from pydantic import ValidationError as ModelError
from ruamel.yaml import YAML

from workflowforge import ValidationError
from workflowforge import github_actions as gh
from workflowforge.control_validation import (
    validate_job_controls,
    validate_step_controls,
)
from workflowforge.expressions import (
    EARLY_CONTEXTS,
    STATUS_FUNCTIONS,
    STEP_CONTEXTS,
    validate_expression,
)
from workflowforge.schema_validation import validate_github_actions_schema

E = "${{ "
END = " }}"


def expr(body):
    return E + body + END


def workflow(job=None, **kwargs):
    return gh.workflow(name="Controls", on=gh.on_push(), **kwargs).add_job(
        "check",
        (
            job
            if job is not None
            else gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok"))
        ),
    )


@pytest.mark.parametrize(
    "condition",
    [
        False,
        True,
        "success()",
        "always() && !cancelled()",
        "github.ref == 'refs/heads/main'",
        expr("contains(github.event.pull_request.labels.*.name, 'safe')"),
        expr("needs['prepare'].result == 'success' || failure()"),
        expr("fromJSON(inputs.settings).enabled == true"),
        expr("github.run_number >= -2.5e-2 && github.run_number != 0xff"),
        expr("startsWith(github.ref, 'refs/') && endsWith(github.ref, '/main')"),
        expr("case(inputs.enabled, true, false)"),
        expr("format('{0} }} {1}', 'It''s', github.ref) != ''"),
        expr("join(github.event.commits.*.id, ',') != ''"),
        expr("toJSON(github.event) != 'null'"),
    ],
)
def test_valid_job_condition(condition):
    job = gh.job(runs_on="ubuntu-latest", if_condition=condition).add_step(
        gh.run("echo ok")
    )
    model = workflow(job)
    assert YAML(typ="safe").load(model.to_yaml())["jobs"]["check"]["if"] == condition
    model.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    "condition",
    [
        "",
        " ",
        "success(",
        "success() failure()",
        "success(true)",
        "badFunction()",
        "matrix.os == 'linux'",
        "secrets.FLAG == 'true'",
        "env.OK",
        "hashFiles('a')",
        "unknown.value",
        "github..ref",
        "github['ref'",
        "github[ ]",
        "github.ref &&",
        "&& true",
        "github.ref = 'main'",
        'github.ref == "main"',
        expr(""),
        expr("true, false"),
        expr("contains(github.ref)"),
        expr("case(true, 'yes', false, 'no')"),
        expr("github.ref == 'broken"),
        expr("true") + " suffix",
    ],
)
def test_invalid_job_condition(condition):
    job = gh.job(runs_on="ubuntu-latest", if_condition=condition).add_step(
        gh.run("echo ok")
    )
    result = workflow(job).validate()
    assert not result.is_valid
    assert any("jobs.check.if" in item.message for item in result.errors)


def test_native_image_version_trigger():
    model = gh.workflow(
        name="Image event",
        on=gh.on_image_version(names=["My*"], versions=["1.*", "2.*"]),
    )
    model.add_job("check", gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok")))
    assert YAML(typ="safe").load(model.to_yaml())["on"] == {
        "image_version": {"names": ["My*"], "versions": ["1.*", "2.*"]}
    }
    model.validate().require_valid(include_warnings=True)
    assert gh.on_image_version().to_dict() == "image_version"


@pytest.mark.parametrize(
    "config",
    [
        {"names": []},
        {"versions": [1]},
        {"names": [""]},
        {"types": ["created"]},
        {"unknown": True},
    ],
)
def test_invalid_image_version_filters(config):
    model = workflow()
    model.on = {"image_version": config}
    assert any("image_version" in item.message for item in model.validate().errors)


def test_native_step_factories_and_controls(tmp_path):
    job = gh.job(
        runs_on="ubuntu-latest",
        if_condition=False,
        timeout_minutes=expr("fromJSON(vars.JOB_TIMEOUT)"),
        continue_on_error=expr("matrix.experimental"),
        strategy=gh.strategy(
            matrix=gh.matrix(experimental=[False, True]),
            fail_fast=expr("inputs.fail_fast"),
            max_parallel=expr("fromJSON(vars.PARALLEL)"),
        ),
    )
    step = gh.run(
        "echo ok",
        name="Run " + expr("matrix.experimental"),
        shell="bash",
        id="run_test",
        if_condition=expr("success() && hashFiles('*.txt') != ''"),
        env={"FLAG": False, "COUNT": 0, "EMPTY": "", "DATA": expr("toJSON(matrix)")},
        timeout_minutes=expr("fromJSON(env.TIMEOUT)"),
        continue_on_error=False,
        working_directory="src/" + expr("matrix.experimental"),
    )
    action = gh.action(
        "./action",
        with_={
            "enabled": False,
            "number": 0,
            "label": expr("steps.run_test.outputs.label"),
        },
        step_options=gh.StepOptions(
            id="act",
            if_condition=False,
            env={},
            timeout_minutes=360,
            continue_on_error=expr("inputs.allow_failure"),
        ),
    )
    model = workflow(job.add_step(step).add_step(action))
    rendered = model.to_yaml()
    data = YAML(typ="safe").load(rendered)["jobs"]["check"]
    assert data["if"] is False
    assert data["timeout-minutes"] == expr("fromJSON(vars.JOB_TIMEOUT)")
    assert data["continue-on-error"] == expr("matrix.experimental")
    assert data["strategy"]["fail-fast"] == expr("inputs.fail_fast")
    assert data["strategy"]["max-parallel"] == expr("fromJSON(vars.PARALLEL)")
    assert data["steps"] == [step.to_dict(), action.to_dict()]
    assert data["steps"][0]["continue-on-error"] is False
    assert data["steps"][1]["if"] is False
    assert data["steps"][1]["env"] == {}
    assert data["steps"][1]["with"]["number"] == 0
    model.validate().require_valid(include_warnings=True)
    target = tmp_path / "controls.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == rendered


def test_legacy_action_keywords_and_native_aliases():
    assert gh.action("./action", id="legacy-input", enabled=False).to_dict()[
        "with"
    ] == {"id": "legacy-input", "enabled": False}
    assert (
        gh.action(
            "./action", "Override", step_options=gh.StepOptions(name="Original")
        ).name
        == "Override"
    )
    step = gh.RunStep.model_validate(
        {
            "run": "echo ok",
            "if": False,
            "continue-on-error": False,
            "timeout-minutes": 360,
            "working-directory": "src",
        }
    )
    assert step.to_dict() == {
        "run": "echo ok",
        "if": False,
        "continue-on-error": False,
        "timeout-minutes": 360,
        "working-directory": "src",
    }
    assert (
        gh.ActionStep.model_validate({"uses": "./action", "with": {}}).to_dict()["with"]
        == {}
    )


@pytest.mark.parametrize("value", [1, 360, expr("fromJSON(inputs.timeout)")])
def test_step_timeout_valid(value):
    assert not validate_step_controls(
        {"run": "echo ok", "timeout-minutes": value}, "step"
    )


@pytest.mark.parametrize(
    "value",
    [0, -1, 361, 1.5, True, "5", "bad", expr("bogus.timeout"), expr("success()")],
)
def test_step_timeout_invalid(value):
    assert validate_step_controls({"run": "echo ok", "timeout-minutes": value}, "step")


@pytest.mark.parametrize("value", [1, 360, 720, expr("fromJSON(vars.TIMEOUT)")])
def test_job_timeout_runner_dependent(value):
    assert not validate_job_controls({"timeout-minutes": value}, "job")


@pytest.mark.parametrize("value", [0, -1, False, 1.5, "10", expr("secrets.TIMEOUT")])
def test_job_timeout_invalid(value):
    assert validate_job_controls({"timeout-minutes": value}, "job")


@pytest.mark.parametrize(
    "value", [False, True, expr("inputs.experimental"), expr("matrix.experimental")]
)
def test_continue_on_error_valid(value):
    assert not validate_job_controls({"continue-on-error": value}, "job")
    assert not validate_step_controls({"continue-on-error": value}, "step")


@pytest.mark.parametrize(
    "value", [0, 1, "true", "false", "", expr("unknown.flag"), expr("inputs.flag &&")]
)
def test_continue_on_error_invalid(value):
    assert validate_job_controls({"continue-on-error": value}, "job")
    assert validate_step_controls({"continue-on-error": value}, "step")


@pytest.mark.parametrize(
    "strategy",
    [
        {"fail-fast": False, "max-parallel": 1},
        {
            "fail-fast": expr("inputs.fail_fast"),
            "max-parallel": expr("fromJSON(vars.PARALLEL)"),
        },
        {"matrix": expr("fromJSON(needs.prepare.outputs.matrix)")},
    ],
)
def test_strategy_valid(strategy):
    assert not validate_job_controls({"strategy": strategy}, "job")


@pytest.mark.parametrize(
    "strategy",
    [
        [],
        {"unknown": True},
        {"fail-fast": 1},
        {"fail-fast": "false"},
        {"max-parallel": 0},
        {"max-parallel": -1},
        {"max-parallel": 1.5},
        {"max-parallel": True},
        {"max-parallel": expr("matrix.parallel")},
        {"fail-fast": expr("steps.test.outputs.ok")},
        {"matrix": []},
        {"matrix": "plain"},
        {"matrix": expr("matrix.self")},
    ],
)
def test_strategy_invalid(strategy):
    assert validate_job_controls({"strategy": strategy}, "job")


@pytest.mark.parametrize(
    "step",
    [
        {"run": "echo ok", "uses": "./action"},
        {"uses": expr("vars.ACTION")},
        {"uses": ""},
        {"uses": "./action", "shell": "bash"},
        {"run": "echo ok", "with": {"input": "value"}},
        {"run": "echo ok", "if": expr("secrets.FLAG")},
        {"run": "echo ok", "env": {"KEY": expr("unknown.value")}},
        {"run": "echo ok", "env": {"KEY": []}},
        {"run": "echo ok", "env": {"": False}},
        {"run": "echo ok", "env": []},
        {"run": "echo ok", "env": {"KEY": float("inf")}},
        {"run": "echo " + E + "github.ref"},
        {"run": "echo ok", "working-directory": expr("unknown.path")},
        {"run": "echo ok", "shell": ""},
        {"uses": "./action", "with": {"KEY": expr("contains(github.ref)")}},
    ],
)
def test_invalid_step_controls(step):
    assert validate_step_controls(step, "step")


def test_strict_save_rejects_invalid_controls(tmp_path):
    model = workflow(
        gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok", timeout_minutes=361))
    )
    target = tmp_path / "invalid.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()
    with pytest.raises(ModelError):
        gh.RunStep(run="echo ok", timeout_minutes=1.5)
    with pytest.raises(ModelError):
        gh.strategy(max_parallel=True)


def test_parser_resource_limits_and_interpolation():
    for body in ("(" * 52 + "true" + ")" * 52, "'" + "a" * 21001 + "'"):
        assert validate_expression(
            expr(body), "if", contexts=EARLY_CONTEXTS, mode="condition"
        )
    assert not validate_expression(
        "prefix-" + expr("github.ref") + "-" + expr("vars.VALUE"),
        "name",
        contexts=EARLY_CONTEXTS,
    )
    assert validate_expression(E + "github.ref", "name", contexts=EARLY_CONTEXTS)
    assert validate_expression(17, "if", contexts=EARLY_CONTEXTS, mode="condition")
    assert not validate_expression(
        expr("hashFiles('**/*.txt')"),
        "run",
        contexts=STEP_CONTEXTS,
        functions=frozenset({"hashfiles"}),
    )
    assert validate_expression(
        expr("hashFiles()"),
        "run",
        contexts=STEP_CONTEXTS,
        functions=frozenset({"hashfiles"}),
    )
    assert validate_expression(
        expr("success(1)"), "if", contexts=EARLY_CONTEXTS, functions=STATUS_FUNCTIONS
    )


def test_reusable_job_controls_and_malformed_interpolations():
    called = gh.call_workflow(
        "./.github/workflows/reusable.yml",
        if_condition=False,
        strategy=gh.strategy(fail_fast=expr("inputs.fail_fast")),
    )
    model = workflow().add_job("call", called)
    assert YAML(typ="safe").load(model.to_yaml())["jobs"]["call"]["if"] is False
    model.validate().require_valid(include_warnings=True)
    called.with_ = {"target": expr("github.ref &&")}
    assert not model.validate().is_valid


def test_secret_and_untrusted_expression_security_is_preserved():
    model = workflow(
        gh.job(runs_on="ubuntu-latest").add_step(
            gh.run(
                "echo " + expr("github.event.pull_request.title"),
                env={"API_TOKEN": "fixture-secret"},
            )
        )
    )
    findings = model.validate().warnings
    assert {"SEC003", "SEC004"} <= {item.code for item in findings}
    assert "fixture-secret" not in str(findings)


def test_schema_reports_controls_without_crashing():
    data = {
        "name": "Controls",
        "on": "push",
        "jobs": {
            "check": {
                "runs-on": "ubuntu-latest",
                "strategy": {"max-parallel": expr("vars.PARALLEL")},
                "steps": [
                    {
                        "run": "echo ok",
                        "timeout-minutes": expr("fromJSON(vars.TIMEOUT)"),
                    }
                ],
            }
        },
    }
    assert not validate_github_actions_schema(data)


def test_review_shell_must_be_literal():
    assert validate_step_controls(
        {"run": "echo ok", "shell": expr("vars.SHELL")}, "step"
    )
    assert not validate_step_controls({"run": "echo ok", "shell": "bash"}, "step")


def test_review_hashfiles_argument_limit():
    value = expr("hashFiles(" + ", ".join(["'a'"] * 256) + ")")
    assert validate_expression(
        value, "run", contexts=STEP_CONTEXTS, functions=frozenset({"hashfiles"})
    )


def test_review_long_step_conditions_roundtrip():
    condition = expr("github.ref == 'refs/heads/" + "long-branch-" * 12 + "'")
    step = gh.run(
        "echo ok",
        if_condition=condition,
        name="Test " + expr("format('{0}', '" + "x" * 120 + "')"),
    )
    model = workflow(gh.job(runs_on="ubuntu-latest").add_step(step))
    assert YAML(typ="safe").load(model.to_yaml())["jobs"]["check"]["steps"] == [
        step.to_dict()
    ]
    model.validate().require_valid(include_warnings=True)
