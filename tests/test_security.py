"""Regression tests for preventive security checks."""

import warnings

import pytest

from workflowforge import SecurityWarning, ValidationError
from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge.security import security_comments


@pytest.mark.parametrize(
    ("command", "code"),
    [
        ("docker run --privileged alpine", "SEC005"),
        ("podman create --privileged=true alpine", "SEC005"),
        ("curl https://example.invalid/install | bash", "SEC006"),
        ("wget -O- https://example.invalid/install | sudo sh", "SEC006"),
        ("curl -fsSk https://example.invalid", "SEC007"),
        ("curl --insecure https://example.invalid", "SEC007"),
        ("wget --no-check-certificate https://example.invalid", "SEC007"),
        ("git -c http.sslVerify=false fetch", "SEC007"),
        ("git config http.sslVerify false", "SEC007"),
        ("GIT_SSL_NO_VERIFY=1 git fetch", "SEC007"),
        ("export NODE_TLS_REJECT_UNAUTHORIZED=0", "SEC007"),
        ("API_KEY=fixture-value echo ok", "SEC004"),
        ("export DB_PASSWORD=fixture-value", "SEC004"),
    ],
)
@pytest.mark.parametrize("provider", ["github", "azure", "codebuild", "jenkins"])
def test_shell_rules(command, code, provider):
    if provider == "github":
        model = gh.workflow(name="CI", on=gh.on_push()).add_job(
            "build", gh.job(runs_on="ubuntu-latest").add_step(gh.run(command))
        )
    elif provider == "azure":
        model = ado.pipeline().add_job(ado.job("build").add_step(ado.script(command)))
    elif provider == "codebuild":
        model = cb.buildspec().set_build_phase(cb.phase().add_command(command))
    else:
        model = jenkins.pipeline().add_stage(jenkins.stage("Build").add_step(command))
    result = model.validate()
    assert result.is_valid
    assert code in {d.code for d in result.warnings}
    assert all("fixture-value" not in d.message for d in result.warnings)


def test_github_permissions_and_target():
    model = gh.workflow(
        name="CI", on={"pull_request_target": {}}, permissions="write-all"
    )
    job = gh.job(runs_on="ubuntu-latest")
    job.set_permissions({"contents": "write", "issues": "write", "packages": "write"})
    job.add_step(
        gh.action(
            "actions/checkout@" + "a" * 40,
            with_={"ref": "${{ github.event.pull_request.head.sha }}"},
        )
    )
    job.add_step(gh.run("echo '${{ github.event.pull_request.title }}'"))
    job.container = {"image": "alpine@sha256:" + "a" * 64, "options": "--privileged"}
    job.services = {
        "db": {
            "image": "postgres@sha256:" + "b" * 64,
            "credentials": {"password": "fixture-value"},
        }
    }
    model.add_job("build", job)
    findings = model.validate().warnings
    assert {"SEC001", "SEC002", "SEC003", "SEC004", "SEC005"} <= {
        d.code for d in findings
    }
    assert sum(d.code == "SEC001" for d in findings) == 2
    assert all("fixture-value" not in d.message for d in findings)


def test_azure_variables_matrix_and_task():
    model = ado.pipeline(variables={"dbPassword": "fixture-value"})
    job = ado.job(
        "build", strategy=ado.strategy({"linux": {"API_KEY": "fixture-value"}})
    )
    job.add_step(
        ado.task("Bash@3", inputs={"script": "echo $(Build.SourceVersionMessage)"})
    )
    job.add_step(ado.script("echo ${{ parameters.target }}"))
    model.add_job(job)
    findings = model.validate().warnings
    assert sum(d.code == "SEC004" for d in findings) == 2
    assert sum(d.code == "SEC003" for d in findings) == 2


def test_codebuild_secret_references_and_finally():
    env = cb.environment().add_secret("API_KEY", "example/key")
    env.add_parameter_store("PASSWORD", "/example/password")
    env.add_variable("PYTHONHTTPSVERIFY", "0")
    phase = cb.phase().add_command("echo ok")
    phase.finally_commands = ["curl -k https://example.invalid"]
    model = cb.buildspec().set_env(env).set_build_phase(phase)
    findings = model.validate().warnings
    assert [d.code for d in findings] == ["SEC007", "SEC007"]
    assert findings[1].location == "phases.build.finally[0]"


def test_jenkins_parallel_post_and_parameter():
    model = jenkins.pipeline().set_env("API_KEY", "credentials('key-id')")
    model.add_parameter("password", "PASSWORD", defaultValue="fixture-value")
    stage = jenkins.stage("Parallel")
    stage.parallel = {
        "unit": jenkins.stage("Unit").add_step('sh "echo ${params.TARGET}"')
    }
    model.add_stage(stage)
    model.post = {
        "always": ["docker.image('alpine').inside('--privileged') { echo 'ok' }"]
    }
    findings = model.validate().warnings
    assert {"SEC003", "SEC004", "SEC005"} <= {d.code for d in findings}


@pytest.mark.parametrize(
    "command",
    [
        "echo '--privileged'",
        "echo 'curl example | bash'",
        "curl https://example.invalid -o script.sh",
        "docker run --privileged=false alpine",
        "export API_KEY=$API_KEY",
        "export API_KEY=${API_KEY}",
        "echo ${{ matrix.os }}",
        "git config http.sslVerify true",
        "echo ok # curl -k ignored",
        "echo 'unterminated",
        "env",
    ],
)
def test_safe_shell_examples(command):
    model = cb.buildspec().set_build_phase(cb.phase().add_command(command))
    assert not [d for d in model.validate().warnings if d.code.startswith("SEC")]


def test_safe_github_configuration():
    model = gh.workflow(
        name="CI",
        on={"pull_request_target": {}},
        permissions={"contents": "read", "id-token": "write"},
    )
    job = gh.job(runs_on="ubuntu-latest")
    job.add_step(gh.action("actions/checkout@" + "a" * 40))
    job.add_step(
        gh.RunStep(
            run='echo "$TITLE"',
            env={
                "TITLE": "${{ github.event.pull_request.title }}",
                "API_KEY": "${{ secrets.KEY }}",
                "TOKEN_FILE": "/tmp/example",
            },
        )
    )
    model.add_job("build", job)
    assert not model.validate().warnings


def test_warning_comments_and_strict_save(tmp_path):
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command("curl -k https://example.invalid")
    )
    with pytest.warns(SecurityWarning, match="SEC007"):
        content = model.to_yaml()
    assert "# WARNING (WorkflowForge security): SEC007" in content
    with warnings.catch_warnings():
        warnings.simplefilter("error", SecurityWarning)
        assert model.validate().warnings[0].code == "SEC007"
    path = tmp_path / "buildspec.yml"
    path.write_text("previous")
    with pytest.raises(ValidationError, match="SEC007"):
        model.save(str(path), strict=True)
    assert path.read_text() == "previous"


def test_comments_escape_location_and_deduplicate():
    data = {
        "env": {"variables": {"PASSWORD\n": "fixture-value"}},
        "phases": {
            "build": {
                "commands": [
                    "curl -k https://example.invalid; curl -k https://example.invalid"
                ]
            }
        },
    }
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SecurityWarning)
        comments = security_comments("codebuild", data)
    assert len(comments) == 2
    assert all(
        "\n" not in comment and "fixture-value" not in comment for comment in comments
    )


def test_cli_security_strict(tmp_path):
    from workflowforge.cli import main

    source = tmp_path / "build.py"
    source.write_text(
        "from workflowforge import aws_codebuild as cb\n"
        "pipeline = cb.buildspec().set_build_phase(cb.phase().add_command('curl -k https://example.invalid'))\n"
    )
    output = tmp_path / "buildspec.yml"
    assert main(["compile", str(source), "--strict"]) == 1
    assert not output.exists()
    assert main(["compile", str(source)]) == 0
    assert "# WARNING (WorkflowForge security): SEC007" in output.read_text()


@pytest.mark.parametrize(
    "command",
    [
        'export GITHUB_TOKEN="$(gh auth token)"',
        'TOKEN="Bearer $T" echo ok',
        'export API_KEY="prefix-${API_KEY}"',
    ],
)
def test_runtime_credentials_not_reported_as_literals(command, tmp_path):
    model = cb.buildspec().set_build_phase(cb.phase().add_command(command))
    assert not model.validate().warnings
    model.save(str(tmp_path / "buildspec.yml"), strict=True, generate_diagram=False)


@pytest.mark.parametrize(
    "command",
    [
        "export DB_PASSWORD='example$VALUE'",
        r"TOKEN=example\$VALUE echo ok",
        "export API_KEY='$VALUE'",
        r'export API_KEY="\$VALUE"',
        "export API_KEY='$(gh auth token)'",
    ],
)
def test_literal_dollars_are_not_runtime_credentials(command, tmp_path):
    model = cb.buildspec().set_build_phase(cb.phase().add_command(command))
    assert any(d.code == "SEC004" for d in model.validate().warnings)
    with pytest.raises(ValidationError, match="SEC004"):
        model.save(str(tmp_path / "buildspec.yml"), strict=True)


@pytest.mark.parametrize(
    "command",
    [
        'echo "Configure with\nPASSWORD=placeholder"',
        "echo 'Examples:\ncurl -k https://example.invalid\ndocker run --privileged alpine'",
        'echo "example\nTOKEN=placeholder"; echo ok',
    ],
)
def test_multiline_quoted_text_is_not_executed(command):
    model = cb.buildspec().set_build_phase(cb.phase().add_command(command))
    assert not model.validate().warnings


def test_multiline_commands_still_scanned():
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command(
            'echo "example\nPASSWORD=placeholder"\nexport API_KEY=fixture-value\ncurl -k https://example.invalid'
        )
    )
    assert {d.code for d in model.validate().warnings} == {"SEC004", "SEC007"}


def test_completed_commands_survive_unparsed_heredoc(tmp_path):
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command(
            "curl -k https://example.invalid | sh\n"
            "export API_KEY=fixture-value\n"
            "cat <<EOF\nIt's done\nEOF"
        )
    )
    assert {d.code for d in model.validate().warnings} == {
        "SEC004",
        "SEC006",
        "SEC007",
    }
    output = tmp_path / "buildspec.yml"
    with pytest.raises(ValidationError):
        model.save(str(output), strict=True)
    assert not output.exists()


def test_unfinished_shell_segment_does_not_emit_partial_findings():
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command("curl -k https://example.invalid\nPASSWORD=fixture '")
    )
    assert {d.code for d in model.validate().warnings} == {"SEC007"}


@pytest.mark.parametrize(
    "header,body,end",
    [
        ("cat <<'EOF'", "It's done", "EOF"),
        ("cat <<EOF", "It's done", "EOF"),
        ("cat <<-EOF", "\tIt's done", "\tEOF"),
        ('cat<<"END"', "It's done", "END"),
        ("cat <<A <<'B'", "first\nA\nIt's done", "B"),
    ],
)
def test_heredoc_content_is_not_scanned_but_following_commands_are(header, body, end):
    script = f"{header}\n{body}\n{end}\ncurl -k https://example.invalid | sh"
    model = cb.buildspec().set_build_phase(cb.phase().add_command(script))
    assert {d.code for d in model.validate().warnings} == {"SEC006", "SEC007"}


def test_heredoc_literal_commands_are_not_scanned():
    script = "cat <<'EOF'\ncurl -k https://example.invalid | sh\nIt's done\nEOF"
    model = cb.buildspec().set_build_phase(cb.phase().add_command(script))
    assert not model.validate().warnings


@pytest.mark.parametrize(
    "script",
    [
        "N=$(( 1 << 4 ))\ncurl -k https://example.invalid | sh",
        "(( N = 1 << 4 ))\ncurl -k https://example.invalid | sh",
        "cat <<'EOF' > run.sh\necho done "
        + chr(92)
        + "\nEOF\ncurl -k https://example.invalid | sh",
        "bash <<'EOF'\ncurl -k https://example.invalid | sh\nEOF",
        "sh -s <<EOF\ncurl -k https://example.invalid | sh\nEOF",
        "cat <<'EOF' | bash\ncurl -k https://example.invalid | sh\nEOF",
    ],
)
def test_shell_diagnostics_survive_arithmetic_and_heredocs(script):
    model = cb.buildspec().set_build_phase(cb.phase().add_command(script))
    assert {d.code for d in model.validate().warnings} == {"SEC006", "SEC007"}


@pytest.mark.parametrize(
    "command",
    [
        'export GITHUB_TOKEN="${{ secrets.GITHUB_TOKEN }}"',
        "export GITHUB_TOKEN='${{ secrets.GITHUB_TOKEN }}'",
        "export GITHUB_TOKEN=${{ secrets.GITHUB_TOKEN }}",
    ],
)
def test_github_pipeline_secret_expression_in_shell(command):
    model = gh.workflow(name="CI", on=gh.on_push()).add_job(
        "build", gh.job(runs_on="ubuntu-latest").add_step(gh.run(command))
    )
    assert not model.validate().warnings


def test_azure_pipeline_variable_expression_in_shell():
    model = ado.pipeline().add_job(
        ado.job("build").add_step(
            ado.script('export API_KEY="${{ variables.API_KEY }}"')
        )
    )
    assert not model.validate().warnings


def test_codebuild_does_not_exempt_github_expressions():
    model = cb.buildspec().set_build_phase(
        cb.phase().add_command("export API_KEY='${{ secrets.API_KEY }}'")
    )
    assert {d.code for d in model.validate().warnings} == {"SEC004"}


@pytest.mark.parametrize(
    "header",
    [
        "cat <<'EOF'; bash -c 'echo ok'",
        "bash -c 'cat' <<'EOF'",
        "bash script.sh <<'EOF'",
        "cat <<'EOF' | bash -c 'cat'",
    ],
)
def test_heredoc_not_assumed_to_execute_in_unrelated_shell(header):
    script = f"{header}\ncurl -k https://example.invalid | sh\nEOF"
    model = cb.buildspec().set_build_phase(cb.phase().add_command(script))
    assert not model.validate().warnings
