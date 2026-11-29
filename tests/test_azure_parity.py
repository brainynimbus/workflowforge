"""Native serialization evidence for the Azure Pipelines parity inventory."""

import pytest
from ruamel.yaml import YAML

from workflowforge import azure_devops as ado


def native(model):
    assert model.validate().is_valid
    return YAML(typ="safe").load(model.to_yaml())


def test_pipeline_triggers_and_schedule():
    model = ado.pipeline(
        name="Build_$(Date:yyyyMMdd)",
        append_commit_message_to_run_name=False,
        trigger=ado.ADOCITrigger(
            batch=False,
            branches=ado.ADOFilter(include=["main"], exclude=["experimental"]),
            paths=ado.ADOFilter(include=["src/*"]),
            tags=ado.ADOFilter(exclude=["draft-*"]),
        ),
        pr=ado.ADOPRTrigger(
            auto_cancel=False,
            drafts=False,
            branches=ado.ADOFilter(include=["main"]),
            paths=ado.ADOFilter(exclude=["docs/*"]),
        ),
        schedules=[
            ado.ADOSchedule(
                cron="0 2 * * *",
                display_name="Nightly",
                branches=ado.ADOFilter(include=["main"]),
                always=True,
                batch=False,
            )
        ],
        steps=[ado.script("echo build")],
    )
    data = native(model)
    assert data["name"] == "Build_$(Date:yyyyMMdd)"
    assert data["appendCommitMessageToRunName"] is False
    assert data["trigger"] == {
        "batch": False,
        "branches": {"include": ["main"], "exclude": ["experimental"]},
        "paths": {"include": ["src/*"]},
        "tags": {"exclude": ["draft-*"]},
    }
    assert data["pr"] == {
        "autoCancel": False,
        "drafts": False,
        "branches": {"include": ["main"]},
        "paths": {"exclude": ["docs/*"]},
    }
    assert data["schedules"] == [
        {
            "cron": "0 2 * * *",
            "displayName": "Nightly",
            "branches": {"include": ["main"]},
            "always": True,
            "batch": False,
        }
    ]


def test_parameters_variables_and_extends():
    model = ado.pipeline(
        extends=ado.ADOTemplate(
            template="templates/pipeline.yml", parameters={"mode": "release"}
        ),
        parameters=[
            ado.ADOParameter(
                name="mode",
                type="string",
                default="release",
                values=["release", "debug"],
            ),
            ado.ADOParameter(name="attempts", type="number", default=0),
            ado.ADOParameter(name="enabled", type="boolean", default=False),
        ],
        variables=[
            ado.ADOVariable(name="MODE", value="release", readonly=True),
            ado.ADOVariableGroup(group="configuration"),
            ado.ADOTemplate(template="vars.yml", parameters={"region": "east"}),
        ],
    )
    data = native(model)
    assert data["extends"] == {
        "template": "templates/pipeline.yml",
        "parameters": {"mode": "release"},
    }
    assert data["variables"] == [
        {"name": "MODE", "value": "release", "readonly": True},
        {"group": "configuration"},
        {"template": "vars.yml", "parameters": {"region": "east"}},
    ]
    assert data["parameters"][0]["values"] == ["release", "debug"]
    assert data["parameters"][1]["default"] == 0
    assert data["parameters"][2]["default"] is False
    assert not any(key in data for key in ("jobs", "steps", "stages"))


def test_stage_job_controls_and_pool_inheritance():
    build = ado.ADOJob(
        name="Build",
        variables={"MODE": "release"},
        condition="succeeded()",
        continue_on_error=False,
        timeout_in_minutes=0,
        cancel_timeout_in_minutes=5,
        workspace=ado.ADOWorkspace(clean="all"),
        uses=ado.ADOJobUses(repositories=["shared"], pools=["agents"]),
        steps=[ado.script("echo build")],
    )
    verify = ado.job(
        "Verify",
        vm_image=None,
        depends_on=["Build"],
        pool=ado.ADOPool(name="agents", demands=["Agent.OS -equals Linux"]),
    ).add_step(ado.ADOTemplate(template="verify.yml"))
    stage = ado.ADOStage(
        stage="CI",
        display_name="Continuous integration",
        depends_on=[],
        condition="succeeded()",
        lock_behavior="sequential",
        trigger="manual",
        is_skippable=False,
        jobs=[build, verify],
    )
    data = native(
        ado.pipeline(pool="agents", lock_behavior="runLatest").add_stage(stage)
    )
    assert data["pool"] == "agents"
    assert data["lockBehavior"] == "runLatest"
    item = data["stages"][0]
    assert item["dependsOn"] == []
    assert item["lockBehavior"] == "sequential"
    assert item["trigger"] == "manual"
    assert item["isSkippable"] is False
    job = item["jobs"][0]
    assert "pool" not in job
    assert job["variables"] == {"MODE": "release"}
    assert job["condition"] == "succeeded()"
    assert job["continueOnError"] is False
    assert job["timeoutInMinutes"] == 0
    assert job["cancelTimeoutInMinutes"] == 5
    assert job["workspace"] == {"clean": "all"}
    assert job["uses"] == {"repositories": ["shared"], "pools": ["agents"]}
    assert item["jobs"][1]["dependsOn"] == ["Build"]
    assert item["jobs"][1]["pool"] == {
        "name": "agents",
        "demands": ["Agent.OS -equals Linux"],
    }
    assert item["jobs"][1]["steps"] == [{"template": "verify.yml"}]
    assert native(
        ado.pipeline().add_job(ado.job("Default").add_step(ado.script("echo ok")))
    )["jobs"][0]["pool"] == {"vmImage": "ubuntu-latest"}


@pytest.mark.parametrize(
    ("strategy", "expected"),
    [
        (
            ado.strategy({"Linux": {"image": "ubuntu-latest"}}, max_parallel=0),
            {"matrix": {"Linux": {"image": "ubuntu-latest"}}, "maxParallel": 0},
        ),
        (
            ado.strategy("$[ dependencies.Generate.outputs['matrix.value'] ]"),
            {"matrix": "$[ dependencies.Generate.outputs['matrix.value'] ]"},
        ),
        (ado.strategy(parallel=3), {"parallel": 3}),
    ],
)
def test_execution_strategies(strategy, expected):
    assert (
        native(
            ado.pipeline().add_job(
                ado.job("Build", strategy=strategy).add_step(ado.script("echo build"))
            )
        )["jobs"][0]["strategy"]
        == expected
    )


def test_native_step_shortcuts_and_controls():
    model = ado.pipeline(
        steps=[
            ado.task(
                "UsePythonVersion@0",
                inputs={"versionSpec": "3.13"},
                name="Python",
                enabled=False,
                continue_on_error=False,
                timeout_in_minutes=0,
                retry_count_on_task_failure=2,
                condition="succeeded()",
                target=ado.ADOStepTarget(
                    container="host",
                    commands="restricted",
                    settable_variables=["output"],
                ),
                env={"MODE": "ci"},
            ),
            ado.ADOScriptStep(
                script="echo cmd", working_directory="src", fail_on_stderr=False
            ),
            ado.ADOBashStep(bash="echo bash"),
            ado.ADOPwshStep(
                pwsh="Write-Host ok",
                error_action_preference="stop",
                ignore_last_exit_code=False,
            ),
            ado.ADOPowerShellStep(
                powershell="Write-Host ok", ignore_last_exit_code=True
            ),
            ado.ADOCheckoutStep(
                checkout="self",
                clean=False,
                fetch_depth=0,
                fetch_tags=False,
                lfs=False,
                persist_credentials=False,
                submodules="recursive",
                path="src",
                sparse_checkout_directories="src",
                workspace_repo=True,
            ),
            ado.ADOPublishStep(publish="output", artifact="build"),
            ado.ADODownloadStep(
                download="current", artifact="build", patterns="**/*.zip"
            ),
            ado.ADOReviewAppStep(review_app="preview"),
            ado.ADOTemplate(template="steps.yml"),
        ]
    )
    steps = native(model)["steps"]
    assert [next(iter(step)) for step in steps] == [
        "task",
        "script",
        "bash",
        "pwsh",
        "powershell",
        "checkout",
        "publish",
        "download",
        "reviewApp",
        "template",
    ]
    assert steps[0] == {
        "task": "UsePythonVersion@0",
        "displayName": "Python",
        "condition": "succeeded()",
        "continueOnError": False,
        "enabled": False,
        "env": {"MODE": "ci"},
        "timeoutInMinutes": 0,
        "retryCountOnTaskFailure": 2,
        "target": {
            "container": "host",
            "commands": "restricted",
            "settableVariables": ["output"],
        },
        "inputs": {"versionSpec": "3.13"},
    }
    assert steps[1]["workingDirectory"] == "src"
    assert steps[1]["failOnStderr"] is False
    assert steps[3]["errorActionPreference"] == "stop"
    assert steps[3]["ignoreLASTEXITCODE"] is False
    assert steps[4]["ignoreLASTEXITCODE"] is True
    assert steps[5]["fetchDepth"] == 0
    assert steps[5]["submodules"] == "recursive"
    assert steps[5]["workspaceRepo"] is True
    assert steps[5]["persistCredentials"] is False
    assert steps[6] == {"publish": "output", "artifact": "build"}
    assert steps[7] == {
        "download": "current",
        "artifact": "build",
        "patterns": "**/*.zip",
    }


def test_native_container_and_external_artifact_controls():
    digest = "alpine@sha256:" + "a" * 64
    resources = ado.ADOResources(
        containers=[
            ado.ADOContainerResource(
                container="tools",
                image=digest,
                map_docker_socket=False,
                mount_read_only=ado.ADOMountReadOnly(work=True),
            ),
            ado.ADOContainerResource(
                container="registry",
                type="acr",
                azure_subscription="arm",
                resource_group="rg",
                registry="images",
                repository="web",
                trigger=ado.ADOContainerResourceTrigger(
                    tags=ado.ADOFilter(include=["release*"])
                ),
            ),
        ],
        builds=[
            ado.ADOBuildResource(
                build="external", type="Jenkins", connection="jenkins", source="build"
            )
        ],
        packages=[
            ado.ADOPackageResource(
                package="pkg",
                type="npm",
                connection="npm",
                name="example",
                tag="latest",
                trigger="none",
            )
        ],
    )
    model = ado.pipeline(resources=resources).add_job(
        ado.job("Build", container="tools")
        .add_step(
            ado.ADODownloadBuildStep(download_build="external", patterns="**/*.zip")
        )
        .add_step(ado.ADOGetPackageStep(get_package="pkg", path="packages"))
    )
    data = native(model)
    assert data["resources"]["containers"][0]["mapDockerSocket"] is False
    assert data["resources"]["containers"][1]["azureSubscription"] == "arm"
    assert data["resources"]["containers"][1]["trigger"] == {
        "tags": {"include": ["release*"]}
    }
    assert data["resources"]["packages"][0]["tag"] == "latest"
    assert data["jobs"][0]["steps"][0]["patterns"] == "**/*.zip"
    assert data["jobs"][0]["steps"][1]["path"] == "packages"
    model = ado.pipeline().add_job(
        ado.job(
            "Build", container=ado.ADOContainer(image=digest, map_docker_socket=True)
        ).add_step(ado.script("echo ok"))
    )
    assert any(
        d.code == "SEC005" and d.location.endswith("mapDockerSocket")
        for d in model.validate().warnings
    )


def test_reserved_deployment_and_abstract_step_rejected():
    deployment = ado.ADODeployment(
        deployment="Deploy",
        environment="production",
        strategy=ado.ADODeploymentStrategy(
            run_once=ado.ADORunOnce(
                deploy=ado.ADOLifecycleHook(steps=[ado.script("echo deploy")])
            )
        ),
    )
    assert any(
        d.code == "INVALID_ID"
        for d in ado.pipeline().add_job(deployment).validate().errors
    )
    assert not ado.pipeline().add_step(ado.ADOStep()).validate().is_valid
