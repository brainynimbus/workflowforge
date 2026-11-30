"""AWS buildspec parity and regression tests."""

import pytest
from pydantic import ValidationError as ModelError
from ruamel.yaml import YAML

from workflowforge import ValidationError
from workflowforge import aws_codebuild as cb
from workflowforge.codebuild_validation import validate_codebuild_extensions
from workflowforge.pipeline_validation import render_validated

IMAGE = "example.invalid/builder@sha256:" + "a" * 64


def spec():
    return cb.buildspec().set_build_phase(cb.phase().add_command("echo build"))


def native(model):
    return YAML(typ="safe").load(model.to_yaml())


def test_batch_list_native_and_strict_save(tmp_path):
    batch = cb.BuildBatch(
        fast_fail=False,
        build_list=[
            cb.BatchTask(
                identifier="unit",
                buildspec="unit.yml",
                debug_session=False,
                ignore_failure=False,
                env=cb.BatchEnvironment(
                    compute_type="BUILD_GENERAL1_SMALL",
                    image=IMAGE,
                    privileged_mode=False,
                    type="LINUX_CONTAINER",
                    variables={"MODE": "", "TARGET": "test"},
                ),
            ),
            cb.BatchTask(
                identifier="integration",
                env=cb.BatchEnvironment(fleet="reserved-linux"),
            ),
        ],
    )
    model = spec().set_batch(batch)
    actual = native(model)["batch"]
    assert actual == {
        "fast-fail": False,
        "build-list": [
            {
                "identifier": "unit",
                "buildspec": "unit.yml",
                "debug-session": False,
                "ignore-failure": False,
                "env": {
                    "compute-type": "BUILD_GENERAL1_SMALL",
                    "image": IMAGE,
                    "privileged-mode": False,
                    "type": "LINUX_CONTAINER",
                    "variables": {"MODE": "", "TARGET": "test"},
                },
            },
            {"identifier": "integration", "env": {"fleet": "reserved-linux"}},
        ],
    }
    assert cb.BuildBatch.model_validate(actual).to_dict() == actual
    model.validate().require_valid(include_warnings=True)
    target = tmp_path / "buildspec.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert YAML(typ="safe").load(target.read_text()) == native(model)


def test_graph_and_matrix_and_fanout():
    graph = cb.BuildBatch(
        build_graph=[
            cb.BatchGraphTask(identifier="first"),
            cb.BatchGraphTask(identifier="second", depend_on=["first"]),
        ],
    )
    assert native(spec().set_batch(graph))["batch"]["build-graph"][1] == {
        "identifier": "second",
        "depend-on": ["first"],
    }
    spec().set_batch(graph).validate().require_valid(include_warnings=True)
    matrix = cb.BuildBatch(
        build_matrix=cb.BatchMatrix(
            static=cb.BatchMatrixStatic(
                ignore_failure=False,
                env=cb.BatchMatrixStaticEnvironment(
                    privileged_mode=False, type="LINUX_CONTAINER"
                ),
            ),
            dynamic=cb.BatchMatrixDynamic(
                buildspec=["unit.yml", "integration.yml"],
                env=cb.BatchMatrixDynamicEnvironment(
                    compute_type=["BUILD_GENERAL1_SMALL"],
                    image=[IMAGE],
                    variables={"MODE": ["", "test"]},
                ),
            ),
        )
    )
    actual = native(spec().set_batch(matrix))["batch"]
    assert actual["build-matrix"]["static"] == {
        "ignore-failure": False,
        "env": {"privileged-mode": False, "type": "LINUX_CONTAINER"},
    }
    assert actual["build-matrix"]["dynamic"] == {
        "buildspec": ["unit.yml", "integration.yml"],
        "env": {
            "compute-type": ["BUILD_GENERAL1_SMALL"],
            "image": [IMAGE],
            "variables": {"MODE": ["", "test"]},
        },
    }
    spec().set_batch(matrix).validate().require_valid(include_warnings=True)
    fanout = cb.BuildBatch(
        fast_fail=True, build_fanout=cb.BatchFanout(parallelism=5, ignore_failure=False)
    )
    assert native(spec().set_batch(fanout))["batch"] == {
        "fast-fail": True,
        "build-fanout": {"parallelism": 5, "ignore-failure": False},
    }
    spec().set_batch(fanout).validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    "format_name",
    [
        "CUCUMBERJSON",
        "JUNITXML",
        "NUNITXML",
        "NUNIT3XML",
        "TESTNGXML",
        "VISUALSTUDIOTRX",
        "CLOVERXML",
        "COBERTURAXML",
        "JACOCOXML",
        "SIMPLECOV",
    ],
)
def test_reports_formats(format_name):
    report = cb.BuildReport(
        files=["**/*.xml"],
        base_directory="results",
        discard_paths=False,
        file_format=format_name.lower(),
    )
    model = spec().add_report("tests", report)
    assert native(model)["reports"]["tests"] == {
        "files": ["**/*.xml"],
        "base-directory": "results",
        "discard-paths": "no",
        "file-format": format_name,
    }
    model.validate().require_valid(include_warnings=True)


def test_secondary_artifacts_proxy_and_legacy_reports():
    artifacts = (
        cb.artifacts(["dist/*"])
        .add_secondary(
            "reports",
            cb.BuildArtifact(
                files=["results/*"],
                name="test-output",
                base_directory="out",
                discard_paths=False,
                exclude_paths=["*.tmp"],
                enable_symlinks=False,
                s3_prefix="results",
            ).add_file("README.md"),
        )
        .add_secondary("docs", cb.BuildArtifact(files=["docs/*"]))
    )
    model = (
        spec()
        .set_artifacts(artifacts)
        .set_proxy(cb.BuildProxy(upload_artifacts=False, logs=True))
    )
    model.reports = {
        "$REPORT_GROUP_NAME": {"files": ["tests.xml"], "discard-paths": False},
        "arn:aws:codebuild:us-east-1:123456789012:report-group/example": {
            "files": ["coverage.xml"],
            "file-format": "coberturaxml",
        },
    }
    model.add_report("typed", cb.BuildReport(files=["test.xml"]))
    data = native(model)
    assert data["proxy"] == {"upload-artifacts": "no", "logs": "yes"}
    assert data["artifacts"]["secondary-artifacts"] == {
        "reports": {
            "files": ["results/*", "README.md"],
            "name": "test-output",
            "base-directory": "out",
            "discard-paths": "no",
            "exclude-paths": ["*.tmp"],
            "enable-symlinks": "no",
            "s3-prefix": "results",
        },
        "docs": {"files": ["docs/*"]},
    }
    assert data["reports"]["$REPORT_GROUP_NAME"]["discard-paths"] is False
    assert data["reports"]["typed"] == {"files": ["test.xml"]}
    model.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    "batch,location",
    [
        (cb.BuildBatch(), "batch"),
        (cb.BuildBatch(build_list=[]), "batch.build-list"),
        (
            cb.BuildBatch(
                build_list=[cb.BatchTask(identifier="x")],
                build_fanout=cb.BatchFanout(parallelism=1),
            ),
            "batch",
        ),
        (cb.BuildBatch(build_list=[cb.BatchTask(identifier="")]), "identifier"),
        (
            cb.BuildBatch(
                build_list=[cb.BatchTask(identifier="x"), cb.BatchTask(identifier="x")]
            ),
            "identifier",
        ),
        (
            cb.BuildBatch(build_list=[cb.BatchTask(identifier="x", buildspec=" ")]),
            "buildspec",
        ),
        (
            cb.BuildBatch(
                build_list=[
                    cb.BatchTask(
                        identifier="x",
                        env=cb.BatchEnvironment(
                            compute_type="BUILD_GENERAL1_SMALL", fleet="reserved"
                        ),
                    )
                ]
            ),
            ".env",
        ),
        (
            cb.BuildBatch(
                build_list=[
                    cb.BatchTask(
                        identifier="x", env=cb.BatchEnvironment(compute_type="")
                    )
                ]
            ),
            "compute-type",
        ),
        (
            cb.BuildBatch(
                build_graph=[cb.BatchGraphTask(identifier="x", depend_on=["missing"])]
            ),
            "depend-on",
        ),
        (
            cb.BuildBatch(
                build_graph=[
                    cb.BatchGraphTask(identifier="x", depend_on=["y"]),
                    cb.BatchGraphTask(identifier="y", depend_on=["x"]),
                ]
            ),
            "build-graph",
        ),
        (
            cb.BuildBatch(
                build_graph=[cb.BatchGraphTask(identifier="x", depend_on=["x"])]
            ),
            "build-graph",
        ),
        (cb.BuildBatch(build_fanout=cb.BatchFanout(parallelism=0)), "parallelism"),
        (cb.BuildBatch(build_fanout=cb.BatchFanout(parallelism=-2)), "parallelism"),
        (
            cb.BuildBatch(build_matrix=cb.BatchMatrix(dynamic=cb.BatchMatrixDynamic())),
            "dynamic",
        ),
        (
            cb.BuildBatch(
                build_matrix=cb.BatchMatrix(dynamic=cb.BatchMatrixDynamic(buildspec=[]))
            ),
            "buildspec",
        ),
        (
            cb.BuildBatch(
                build_matrix=cb.BatchMatrix(
                    dynamic=cb.BatchMatrixDynamic(
                        env=cb.BatchMatrixDynamicEnvironment(compute_type=[" "])
                    )
                )
            ),
            "compute-type",
        ),
        (
            cb.BuildBatch(
                build_matrix=cb.BatchMatrix(
                    dynamic=cb.BatchMatrixDynamic(
                        env=cb.BatchMatrixDynamicEnvironment(variables={"MODE": []})
                    )
                )
            ),
            "variables.MODE",
        ),
        (
            cb.BuildBatch(
                build_matrix=cb.BatchMatrix(
                    static=cb.BatchMatrixStatic(
                        env=cb.BatchMatrixStaticEnvironment(type="")
                    ),
                    dynamic=cb.BatchMatrixDynamic(buildspec=["unit.yml"]),
                )
            ),
            "static.env.type",
        ),
    ],
)
def test_invalid_batch_strict_save(batch, location, tmp_path):
    model = spec().set_batch(batch)
    assert any(location in d.location for d in model.validate().errors)
    target = tmp_path / "buildspec.yml"
    target.write_text("previous")
    with pytest.raises(ValidationError, match="CODEBUILD_SCHEMA"):
        model.save(str(target), strict=True, generate_diagram=False)
    assert target.read_text() == "previous"


@pytest.mark.parametrize(
    "report",
    [
        {"files": []},
        {"files": [""]},
        {"files": "test.xml"},
        {"files": ["test.xml"], "unknown": 1},
        {"files": ["test.xml"], "file-format": "invalid"},
        {"files": ["test.xml"], "file-format": 3},
        {"files": ["test.xml"], "base-directory": ""},
        {"files": ["test.xml"], "discard-paths": "invalid"},
        {"files": ["test.xml"], "discard-paths": 1},
    ],
)
def test_invalid_legacy_report(report):
    model = spec()
    model.reports = {"test": report}
    assert any(d.location.startswith("reports.test") for d in model.validate().errors)


def test_invalid_reports_and_artifact_inventory():
    model = spec()
    model.reports = {str(i): {"files": ["a"]} for i in range(6)}
    model.reports[""] = {"files": ["a"]}
    model.set_artifacts(
        cb.artifacts([""]).add_secondary("", cb.BuildArtifact(files=[]))
    )
    assert {
        "reports",
        "reports.",
        "artifacts.files",
        "artifacts.secondary-artifacts.",
        "artifacts.secondary-artifacts..files",
    } <= {d.location for d in model.validate().errors}
    assert validate_codebuild_extensions({"reports": {"bad": 3}})
    assert validate_codebuild_extensions({"proxy": {"invalid": "yes"}})
    assert validate_codebuild_extensions({"proxy": {"logs": "invalid"}})


@pytest.mark.parametrize(
    "action",
    [
        "ABORT",
        "CONTINUE",
        "RETRY",
        "RETRY-0",
        "RETRY-100",
        "RETRY-.*error.*",
        "Retry-3-.*timeout.*",
    ],
)
def test_failure_actions(action):
    model = spec()
    model.build.on_failure = action
    model.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize("action", ["INVALID", "RETRY-101", "RETRY-999999", "RETRY-"])
def test_invalid_failure_actions(action):
    model = spec()
    model.build.on_failure = action
    assert any(d.location == "phases.build.on-failure" for d in model.validate().errors)


def test_base_configuration_validation():
    model = spec()
    model.env = cb.BuildEnvironment(shell="unknown")
    model.build.runtime_versions = {"python": "3.13"}
    model.cache = cb.BuildCache(
        paths=["cache/*"], action="delete", fallback_keys=["k"] * 6
    )
    model.pre_build = cb.BuildPhase(run_as="builder")
    assert {
        "env.shell",
        "phases.build.runtime-versions",
        "phases.pre_build.commands",
        "cache.action",
        "cache.fallback-keys",
    } <= {d.location for d in model.validate().errors}


@pytest.mark.parametrize(
    "model,kwargs",
    [
        (cb.BatchFanout, {"parallelism": True}),
        (cb.BatchFanout, {"parallelism": "5"}),
        (cb.BatchTask, {"identifier": "x", "debug_session": "false"}),
        (cb.BuildBatch, {"unknown": True}),
        (cb.BuildReport, {"files": ["x"], "file_format": "invalid"}),
    ],
)
def test_typed_rejections(model, kwargs):
    with pytest.raises(ModelError):
        model(**kwargs)


@pytest.mark.parametrize("mode", ["build_list", "build_graph"])
def test_batch_security_and_pinning(mode, tmp_path):
    task_type = cb.BatchTask if mode == "build_list" else cb.BatchGraphTask
    env = cb.BatchEnvironment(
        image="example.invalid/builder:latest",
        privileged_mode=True,
        variables={"API_TOKEN": "example-test-value", "GIT_SSL_NO_VERIFY": "true"},
    )
    model = spec().set_batch(
        cb.BuildBatch(**{mode: [task_type(identifier="x", env=env)]})
    )
    result = model.validate()
    assert {"SEC004", "SEC005", "SEC007", "UNPINNED_REFERENCE"} <= {
        d.code for d in result.warnings
    }
    assert "example-test-value" not in str(result.diagnostics)
    target = tmp_path / "buildspec.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()


def test_matrix_security_and_pinning():
    model = spec().set_batch(
        cb.BuildBatch(
            build_matrix=cb.BatchMatrix(
                static=cb.BatchMatrixStatic(
                    env=cb.BatchMatrixStaticEnvironment(privileged_mode=True)
                ),
                dynamic=cb.BatchMatrixDynamic(
                    env=cb.BatchMatrixDynamicEnvironment(
                        image=[IMAGE, "example.invalid/builder:latest"],
                        variables={
                            "API_TOKEN": ["example-test-value"],
                            "GIT_SSL_NO_VERIFY": ["false", "true"],
                        },
                    )
                ),
            )
        )
    )
    result = model.validate()
    assert {"SEC004", "SEC005", "SEC007", "UNPINNED_REFERENCE"} <= {
        d.code for d in result.warnings
    }
    assert "example-test-value" not in str(result.diagnostics)
    with pytest.warns(UserWarning):
        data = native(model)
    assert data["batch"]["build-matrix"]["dynamic"]["env"]["image"] == [
        IMAGE,
        "example.invalid/builder:latest",
    ]


def test_install_runtime_only(tmp_path):
    model = cb.buildspec().set_install_phase(
        cb.phase()
        .add_runtime("java", "corretto17")
        .add_runtime("python", "3.x")
        .add_runtime("ruby", "$MY_RUBY_VAR")
    )
    assert native(model)["phases"] == {
        "install": {
            "runtime-versions": {
                "java": "corretto17",
                "python": "3.x",
                "ruby": "$MY_RUBY_VAR",
            }
        }
    }
    target = tmp_path / "buildspec.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert YAML(typ="safe").load(target.read_text()) == native(model)


@pytest.mark.parametrize("runtimes", [{}, {"python": ""}, {"": "latest"}])
def test_invalid_runtime_versions(runtimes):
    model = spec().set_install_phase(cb.BuildPhase(runtime_versions=runtimes))
    assert any(
        d.location == "phases.install.runtime-versions" for d in model.validate().errors
    )


@pytest.mark.parametrize("phase_name", ["pre_build", "build", "post_build"])
def test_explicit_empty_phase_is_not_dropped(phase_name):
    model = spec()
    setattr(model, phase_name, cb.BuildPhase())
    assert native(model)["phases"][phase_name] == {}
    assert any(
        d.location == f"phases.{phase_name}.commands" for d in model.validate().errors
    )


def test_explicit_empty_cache_is_not_dropped():
    model = spec().set_cache(cb.cache([]))
    assert native(model)["cache"] == {"paths": []}
    assert any(d.location == "cache.paths" for d in model.validate().errors)


@pytest.mark.parametrize("shell", ["bash", "/bin/sh", "powershell.exe", "cmd.exe"])
def test_shells_and_cache_save(shell):
    model = spec()
    model.set_env(cb.BuildEnvironment(shell=shell, git_credential_helper=True))
    model.set_cache(cb.BuildCache(paths=["cache/**/*"], action="save"))
    data = native(model)
    assert data["version"] == "0.2"
    assert data["env"] == {"shell": shell, "git-credential-helper": "yes"}
    assert data["cache"] == {"paths": ["cache/**/*"], "action": "save"}
    model.validate().require_valid(include_warnings=True)


@pytest.mark.parametrize(
    "version,env_key,variables_key",
    [("0.1", "environment_variables", "plaintext"), ("0.2", "env", "variables")],
)
def test_native_version_environment(version, env_key, variables_key, tmp_path):
    model = spec()
    model.version = version
    model.set_env(
        cb.BuildEnvironment(variables={"MODE": "test", "EMPTY": "", "COUNT": "0"})
    )
    data = native(model)
    assert data == {
        "version": version,
        env_key: {variables_key: {"MODE": "test", "EMPTY": "", "COUNT": "0"}},
        "phases": {"build": {"commands": ["echo build"]}},
    }
    target = tmp_path / "buildspec.yml"
    model.save(str(target), strict=True, generate_diagram=False)
    assert YAML(typ="safe").load(target.read_text()) == data


@pytest.mark.parametrize(
    "version,environment,location",
    [
        ("0.1", "env: {variables: {MODE: test}}", "env"),
        (
            "0.1",
            "environment_variables: {variables: {MODE: test}}",
            "environment_variables.variables",
        ),
        (
            "0.2",
            "environment_variables: {plaintext: {MODE: test}}",
            "environment_variables",
        ),
        ("0.2", "env: {plaintext: {MODE: test}}", "env.plaintext"),
        ("0.1", "environment_variables: invalid", "environment_variables"),
        (
            "0.1",
            "environment_variables: {plaintext: invalid}",
            "environment_variables.plaintext",
        ),
        (
            "0.1",
            "environment_variables: {plaintext: {MODE: 3}}",
            "environment_variables.plaintext",
        ),
        ("0.2", "env: {variables: {'': test}}", "env.variables"),
    ],
)
def test_version_schema_rejects_wrong_environment(version, environment, location):
    _, result = render_validated(
        "codebuild",
        lambda: (
            f'version: "{version}"\n{environment}\nphases: {{build: {{commands: [echo ok]}}}}\n'
        ),
    )
    assert any(
        d.location == location and d.code == "CODEBUILD_SCHEMA" for d in result.errors
    )


def test_legacy_environment_diagnostics(tmp_path):
    model = spec()
    model.version = "0.1"
    model.set_env(
        cb.BuildEnvironment(
            variables={
                "API_TOKEN": "example-test-value",
                "GIT_SSL_NO_VERIFY": "true",
            }
        )
    )
    warnings = model.validate().warnings
    assert {(d.code, d.location) for d in warnings} == {
        ("SEC004", "environment_variables.plaintext.API_TOKEN"),
        ("SEC007", "environment_variables.plaintext.GIT_SSL_NO_VERIFY"),
    }
    assert "example-test-value" not in str(warnings)
    target = tmp_path / "buildspec.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True, generate_diagram=False)
    assert not target.exists()


def test_legacy_environment_preserves_other_fields():
    model = spec()
    model.version = "0.1"
    model.set_env(
        cb.BuildEnvironment(
            shell="bash",
            variables={"MODE": "test"},
            git_credential_helper=False,
            parameter_store={"CONFIG": "/example/config"},
            secrets_manager={"CREDENTIAL": "example/credential"},
            exported_variables=["BUILD_ID"],
        )
    )
    assert native(model)["environment_variables"] == {
        "shell": "bash",
        "plaintext": {"MODE": "test"},
        "git-credential-helper": "no",
        "parameter-store": {"CONFIG": "/example/config"},
        "secrets-manager": {"CREDENTIAL": "example/credential"},
        "exported-variables": ["BUILD_ID"],
    }
    # Preservation of fields is not certification of every historical combination.
    assert not model.validate().warnings
    model.env.shell = "unknown"
    assert any(
        d.location == "environment_variables.shell" for d in model.validate().errors
    )
