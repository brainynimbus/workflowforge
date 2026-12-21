"""Test typed Declarative Pipeline features and their offline validation."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from workflowforge import jenkins_platform as j
from workflowforge.jenkins_declarative import groovy
from workflowforge.validation import ValidationError

DIGEST = "example/image@sha256:" + "a" * 64


def leaf(name="Build", **kwargs):
    return j.JenkinsStage(name=name, steps=["echo 'ok'"], **kwargs)


def pipeline(stage=None, **kwargs):
    return j.JenkinsPipeline(stages=[stage or leaf()], **kwargs)


def assert_invalid(model, location, code="INVALID_VALUE"):
    assert any(
        error.code == code and location in error.location
        for error in model.validate().errors
    ), model.validate().errors


@pytest.mark.parametrize(
    ("agent", "expected"),
    [
        (j.agent_none(), ["agent none"]),
        (j.JenkinsAgent(), ["agent any"]),
        (
            j.JenkinsAgent(node=j.JenkinsNode(label="linux", custom_workspace="dir")),
            ["node {", "label 'linux'", "customWorkspace 'dir'"],
        ),
        (
            j.agent_docker(
                j.JenkinsDocker(
                    image=DIGEST,
                    always_pull=False,
                    registry_url="https://registry.example",
                    registry_credentials_id="registry",
                    args="-u 1000",
                )
            ),
            [
                "docker {",
                f"image '{DIGEST}'",
                "alwaysPull false",
                "registryUrl 'https://registry.example'",
                "registryCredentialsId 'registry'",
                "args '-u 1000'",
            ],
        ),
        (j.JenkinsAgent(dockerfile=True), ["dockerfile true"]),
        (
            j.JenkinsAgent(
                dockerfile=j.JenkinsDockerfile(
                    filename="Dockerfile.ci",
                    dir="ci",
                    additional_build_args="--build-arg VERSION=1",
                )
            ),
            [
                "dockerfile {",
                "filename 'Dockerfile.ci'",
                "dir 'ci'",
                "additionalBuildArgs '--build-arg VERSION=1'",
            ],
        ),
        (j.JenkinsAgent(dockerfile=j.JenkinsDockerfile()), ["dockerfile true"]),
        (
            j.JenkinsAgent(
                kubernetes=j.JenkinsKubernetes(
                    yaml_file="pod.yaml", default_container="build"
                )
            ),
            ["kubernetes {", "yamlFile 'pod.yaml'", "defaultContainer 'build'"],
        ),
        (
            j.JenkinsAgent(kubernetes=j.JenkinsKubernetes(yaml="kind: Pod\nspec: {}")),
            [r"yaml 'kind: Pod\nspec: {}'"],
        ),
    ],
)
def test_native_agents(agent, expected):
    model = pipeline(agent=agent)
    if agent.none:
        model.stages[0].agent = j.agent_any()
    assert model.validate().is_valid
    rendered = model.to_jenkinsfile()
    for fragment in expected:
        assert fragment in rendered


@pytest.mark.parametrize(
    ("agent", "location", "code"),
    [
        (j.JenkinsAgent(label=""), "agent.label", "REQUIRED"),
        (j.JenkinsAgent(docker=""), "agent.docker", "REQUIRED"),
        (j.JenkinsAgent(node=j.JenkinsNode(label="")), "agent.node.label", "REQUIRED"),
        (
            j.JenkinsAgent(docker=j.JenkinsDocker(image=DIGEST, reuse_node=True)),
            "reuse_node",
            "INVALID_VALUE",
        ),
        (j.JenkinsAgent(dockerfile=False), "agent.dockerfile", "INVALID_VALUE"),
        (
            j.JenkinsAgent(kubernetes=j.JenkinsKubernetes()),
            "agent.kubernetes",
            "AGENT_CONFLICT",
        ),
        (
            j.JenkinsAgent(
                kubernetes=j.JenkinsKubernetes(yaml="pod", yaml_file="pod.yml")
            ),
            "agent.kubernetes",
            "AGENT_CONFLICT",
        ),
        (
            j.JenkinsAgent(kubernetes=j.JenkinsKubernetes(yaml_file="")),
            "yaml_file",
            "REQUIRED",
        ),
    ],
)
def test_invalid_agents(agent, location, code):
    assert_invalid(pipeline(agent=agent), location, code)


def test_groovy_literals():
    assert groovy(False) == "false"
    assert groovy(3) == "3"
    assert groovy(1.5) == "1.5"
    assert groovy(None) == "null"
    assert groovy(["a", False]) == "['a', false]"
    assert groovy("a'\\b\r\n") == r"'a\'\\b\r\n'"
    with pytest.raises(ValueError, match="Unsupported"):
        groovy(object())


def test_pipeline_options_and_triggers():
    model = pipeline(
        options=j.JenkinsOptions(
            timeout=j.JenkinsTimeout(time=5, unit="HOURS"),
            retry=2,
            skip_default_checkout=False,
            timestamps=True,
            disable_concurrent_builds=True,
            abort_previous=False,
            disable_resume=True,
            new_container_per_stage=True,
            override_index_triggers=False,
            preserve_stashes=4,
            quiet_period=0,
            skip_stages_after_unstable=True,
            checkout_to_subdirectory="source",
            build_discarder=j.JenkinsDiscarder(
                days_to_keep=7,
                num_to_keep=3,
                artifact_days_to_keep=2,
                artifact_num_to_keep=1,
            ),
            parallels_always_fail_fast=True,
            disable_restart_from_stage=True,
        ),
        triggers=j.JenkinsTriggers(
            cron="H 2 * * *",
            poll_scm="H/5 * * * *",
            upstream=j.JenkinsUpstream(upstream_projects="build", threshold="SUCCESS"),
        ),
    )
    assert model.validate().is_valid
    rendered = model.to_jenkinsfile()
    for fragment in (
        "timeout(time: 5, unit: 'HOURS')",
        "retry(2)",
        "skipDefaultCheckout(false)",
        "timestamps()",
        "disableConcurrentBuilds(abortPrevious: false)",
        "disableResume()",
        "newContainerPerStage()",
        "overrideIndexTriggers(false)",
        "preserveStashes(buildCount: 4)",
        "quietPeriod(0)",
        "skipStagesAfterUnstable()",
        "checkoutToSubdirectory('source')",
        "buildDiscarder(logRotator(daysToKeepStr: '7', numToKeepStr: '3', artifactDaysToKeepStr: '2', artifactNumToKeepStr: '1'))",
        "parallelsAlwaysFailFast()",
        "disableRestartFromStage()",
        "cron('H 2 * * *')",
        "pollSCM('H/5 * * * *')",
        "upstream(upstreamProjects: 'build', threshold: hudson.model.Result.SUCCESS)",
    ):
        assert fragment in rendered
    model.options = j.JenkinsOptions(disable_concurrent_builds=True)
    model.triggers = j.JenkinsTriggers(
        upstream=j.JenkinsUpstream(upstream_projects="build")
    )
    rendered = model.to_jenkinsfile()
    assert "disableConcurrentBuilds()" in rendered
    assert "upstream(upstreamProjects: 'build')" in rendered
    model.options = j.JenkinsOptions()
    model.triggers = j.JenkinsTriggers()
    assert "options {" not in model.to_jenkinsfile()
    assert "triggers {" not in model.to_jenkinsfile()


def test_stage_directives():
    stage = leaf(
        agent=j.agent_docker(j.JenkinsDocker(image=DIGEST, reuse_node=True)),
        environment={
            "API_KEY": j.JenkinsCredential(credential_id="secret-id"),
            "MODE": "test",
        },
        tools={"maven": "maven-3"},
        options=j.JenkinsOptions(timeout=j.JenkinsTimeout(time=2), timestamps=True),
        input=j.JenkinsInput(
            message="Proceed?",
            id="approval",
            ok="Deploy",
            submitter="release",
            submitter_parameter="APPROVER",
            parameters=[
                j.JenkinsParameter(
                    type="choice", name="TARGET", choices=["dev", "prod"]
                )
            ],
        ),
        post={"success": ["echo 'done'"]},
        when=j.JenkinsWhen(
            before_agent=True,
            before_input=False,
            before_options=True,
            conditions=[
                j.JenkinsCondition(
                    kind="allOf",
                    children=[
                        j.JenkinsCondition(
                            kind="branch",
                            arguments={"pattern": "main", "comparator": "EQUALS"},
                        ),
                        j.JenkinsCondition(
                            kind="not",
                            children=[j.JenkinsCondition(kind="buildingTag")],
                        ),
                        j.JenkinsCondition(
                            kind="anyOf",
                            children=[
                                j.JenkinsCondition(
                                    kind="expression", value="return true"
                                ),
                                j.JenkinsCondition(kind="tag", value=""),
                            ],
                        ),
                    ],
                )
            ],
        ),
    )
    model = pipeline(stage)
    assert model.validate().diagnostics == ()
    rendered = model.to_jenkinsfile()
    for fragment in (
        "reuseNode true",
        "API_KEY = credentials('secret-id')",
        "MODE = 'test'",
        "maven 'maven-3'",
        "timeout(time: 2, unit: 'MINUTES')",
        "input {",
        "message 'Proceed?'",
        "id 'approval'",
        "ok 'Deploy'",
        "submitter 'release'",
        "submitterParameter 'APPROVER'",
        "choice(name: 'TARGET', choices: ['dev', 'prod'])",
        "success {",
        "beforeAgent true",
        "beforeInput false",
        "beforeOptions true",
        "allOf {",
        "branch pattern: 'main', comparator: 'EQUALS'",
        "not {",
        "buildingTag()",
        "anyOf {",
        "expression { return true }",
        "tag ''",
    ):
        assert fragment in rendered


def test_matrix_parallel_and_sequential_stages():
    matrix = j.JenkinsMatrix(
        axes=[
            j.JenkinsAxis(name="OS", values=["linux", "windows"]),
            j.JenkinsAxis(name="PYTHON", values=["3.13", "3.14"]),
        ],
        excludes=[
            j.JenkinsExclude(
                axes=[
                    j.JenkinsExcludeAxis(name="OS", values=["windows"]),
                    j.JenkinsExcludeAxis(name="PYTHON", not_values=["3.13"]),
                ]
            ),
        ],
        stages=[leaf("Test")],
        agent=j.agent_label("linux"),
        environment={"MODE": "test"},
        post={"always": ["echo 'matrix done'"]},
    )
    stage = j.JenkinsStage(
        name="Group",
        stages=[
            j.JenkinsStage(
                name="Parallel",
                fail_fast=False,
                parallel={
                    "unit": leaf(
                        "Unit",
                        when=j.JenkinsWhen(
                            conditions=[j.JenkinsCondition(kind="branch", value="main")]
                        ),
                    ),
                    "integration": j.JenkinsStage(
                        name="Integration", stages=[leaf("First"), leaf("Second")]
                    ),
                },
            ),
            j.JenkinsStage(name="Matrix", matrix=matrix, fail_fast=True),
        ],
    )
    model = pipeline(stage)
    assert model.validate().is_valid
    rendered = model.to_jenkinsfile()
    for fragment in (
        "stage('Group')",
        "parallel {",
        "failFast false",
        "stage('unit')",
        "stage('integration')",
        "stage('First')",
        "stage('Second')",
        "matrix {",
        "failFast true",
        "axes {",
        "axis {",
        "name 'OS'",
        "values 'linux', 'windows'",
        "excludes {",
        "exclude {",
        "notValues '3.13'",
        "stage('Test')",
        "echo 'matrix done'",
    ):
        assert fragment in rendered
    assert "'unit': {" not in rendered


@pytest.mark.parametrize(
    ("condition", "valid"),
    [
        (j.JenkinsCondition(kind="branch", value="main"), True),
        (j.JenkinsCondition(kind="changelog", value=".*"), True),
        (
            j.JenkinsCondition(
                kind="changeset",
                arguments={"pattern": "**/*.py", "caseSensitive": False},
            ),
            True,
        ),
        (
            j.JenkinsCondition(
                kind="changeRequest", arguments={"target": "main", "comparator": "GLOB"}
            ),
            True,
        ),
        (j.JenkinsCondition(kind="changeRequest"), True),
        (
            j.JenkinsCondition(
                kind="environment", arguments={"name": "MODE", "value": "prod"}
            ),
            True,
        ),
        (
            j.JenkinsCondition(kind="equals", arguments={"expected": 1, "actual": 1}),
            True,
        ),
        (
            j.JenkinsCondition(kind="triggeredBy", arguments={"cause": "TimerTrigger"}),
            True,
        ),
        (j.JenkinsCondition(kind="tag"), False),
        (j.JenkinsCondition(kind="environment"), False),
        (j.JenkinsCondition(kind="buildingTag", value="bad"), False),
        (j.JenkinsCondition(kind="branch"), False),
        (j.JenkinsCondition(kind="branch", arguments={"wrong": "main"}), False),
        (
            j.JenkinsCondition(
                kind="branch",
                value="main",
                arguments={"pattern": "main", "comparator": "bad"},
            ),
            False,
        ),
        (j.JenkinsCondition(kind="branch", value="main", children=[]), False),
        (j.JenkinsCondition(kind="expression", arguments={"wrong": "value"}), False),
        (j.JenkinsCondition(kind="not", children=[]), False),
        (
            j.JenkinsCondition(
                kind="not",
                children=[
                    j.JenkinsCondition(kind="buildingTag"),
                    j.JenkinsCondition(kind="buildingTag"),
                ],
            ),
            False,
        ),
        (
            j.JenkinsCondition(
                kind="anyOf",
                value="bad",
                children=[j.JenkinsCondition(kind="buildingTag")],
            ),
            False,
        ),
    ],
)
def test_conditions(condition, valid):
    model = pipeline(leaf(when=j.JenkinsWhen(conditions=[condition])))
    assert model.validate().is_valid == valid


@pytest.mark.parametrize(
    ("parameter", "valid"),
    [
        (
            j.JenkinsParameter(
                type="string", name="NAME", default_value="", trim=False
            ),
            True,
        ),
        (
            j.JenkinsParameter(type="text", name="TEXT", default_value="line1\nline2"),
            True,
        ),
        (
            j.JenkinsParameter(type="booleanParam", name="FLAG", default_value=False),
            True,
        ),
        (
            j.JenkinsParameter(type="choice", name="MODE", choices=["test", "prod"]),
            True,
        ),
        (j.JenkinsParameter(type="password", name="PASSWORD"), True),
        (j.JenkinsParameter(type="choice", name="MODE", choices=[]), False),
        (
            j.JenkinsParameter(
                type="choice", name="MODE", choices=["test"], default_value="test"
            ),
            False,
        ),
        (j.JenkinsParameter(type="string", name="NAME", choices=["test"]), False),
        (
            j.JenkinsParameter(type="booleanParam", name="FLAG", default_value="false"),
            False,
        ),
        (j.JenkinsParameter(type="string", name="NAME", default_value=1), False),
        (j.JenkinsParameter(type="text", name="NAME", trim=True), False),
    ],
)
def test_parameters(parameter, valid):
    model = pipeline(parameters=[parameter])
    assert model.validate().is_valid == valid
    if valid:
        assert f"{parameter.type}(name: '{parameter.name}'" in model.to_jenkinsfile()


def test_legacy_parameter_validation():
    for choice in (3, [3], []):
        model = pipeline(
            parameters=[{"type": "choice", "name": "X", "choices": choice}]
        )
        assert_invalid(model, "choices")


@pytest.mark.parametrize(
    ("stage", "location", "code"),
    [
        (
            leaf(options=j.JenkinsOptions(disable_resume=True)),
            "options",
            "INVALID_VALUE",
        ),
        (leaf(post={"invalid": []}), "post", "INVALID_VALUE"),
        (
            leaf(environment={"bad-name": "value"}, tools={"bad-tool": "version"}),
            "environment",
            "INVALID_ID",
        ),
        (leaf(when=j.JenkinsWhen(conditions=[])), "when", "REQUIRED"),
        (leaf(when=""), "when", "REQUIRED"),
        (leaf(input=j.JenkinsInput(message="")), "input.message", "REQUIRED"),
        (leaf(fail_fast=True), "fail_fast", "INVALID_VALUE"),
        (j.JenkinsStage(name="empty", stages=[]), "stages", "REQUIRED"),
        (j.JenkinsStage(name="empty", parallel={}), "parallel", "REQUIRED"),
        (
            j.JenkinsStage(name="conflict", steps=["echo 'ok'"], stages=[leaf()]),
            "stages[0]",
            "STAGE_CONFLICT",
        ),
        (
            j.JenkinsStage(
                name="nested",
                parallel={
                    "p": j.JenkinsStage(
                        name="Nested", matrix=j.JenkinsMatrix(axes=[], stages=[])
                    )
                },
            ),
            "parallel.p",
            "UNSUPPORTED_STAGE",
        ),
    ],
)
def test_invalid_stages(stage, location, code):
    assert_invalid(pipeline(stage), location, code)


def test_invalid_options():
    assert_invalid(
        pipeline(options=j.JenkinsOptions(abort_previous=False)), "abort_previous"
    )
    with pytest.raises(PydanticValidationError):
        j.JenkinsTimeout(time=0)
    with pytest.raises(PydanticValidationError):
        j.JenkinsOptions(quiet_period=-1)
    with pytest.raises(PydanticValidationError):
        j.JenkinsOptions(preserve_stashes=51)


def test_invalid_matrix():
    axes = [
        j.JenkinsAxis(name="OS", values=["linux", "linux"]),
        j.JenkinsAxis(name="OS", values=[]),
    ]
    excludes = [
        j.JenkinsExclude(axes=[]),
        j.JenkinsExclude(axes=[j.JenkinsExcludeAxis(name="MISSING", values=["x"])]),
        j.JenkinsExclude(
            axes=[
                j.JenkinsExcludeAxis(name="OS", values=["linux"], not_values=["linux"])
            ]
        ),
        j.JenkinsExclude(
            axes=[
                j.JenkinsExcludeAxis(name="OS"),
                j.JenkinsExcludeAxis(name="OS", not_values=["linux"]),
            ]
        ),
    ]
    model = pipeline(
        j.JenkinsStage(
            name="matrix",
            matrix=j.JenkinsMatrix(axes=axes, stages=[], excludes=excludes),
        )
    )
    assert_invalid(model, "axes[0].values", "DUPLICATE_ID")
    assert_invalid(model, "axes[1].name", "DUPLICATE_ID")
    assert_invalid(model, "axes[1].values", "REQUIRED")
    assert_invalid(model, "excludes[0]", "REQUIRED")
    assert_invalid(model, "excludes[1]")
    assert_invalid(model, "excludes[2]")
    assert_invalid(model, "excludes[3]")


def test_nested_security_and_pinning_strict(tmp_path):
    stage = j.JenkinsStage(
        name="group",
        stages=[
            leaf(
                "unsafe",
                agent=j.agent_docker(
                    j.JenkinsDocker(image="alpine:latest", args="--privileged")
                ),
                environment={"API_KEY": "fixture-value"},
                input=j.JenkinsInput(
                    message="?",
                    parameters=[
                        j.JenkinsParameter(
                            type="password", name="PW", default_value="fixture-password"
                        )
                    ],
                ),
                post={"always": ["sh 'curl -k https://example.invalid'"]},
            ),
        ],
    )
    model = pipeline(stage)
    findings = model.validate().warnings
    codes = {item.code for item in findings}
    assert {"UNPINNED_REFERENCE", "SEC004", "SEC005", "SEC007"} <= codes
    assert sum(item.code == "SEC004" for item in findings) == 2
    assert all("fixture-" not in item.message for item in findings)
    target = tmp_path / "Jenkinsfile"
    with pytest.raises(ValidationError, match="SEC004"):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()
