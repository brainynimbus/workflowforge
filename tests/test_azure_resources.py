"""Exercise external resources and native Azure pipeline shapes."""

import pytest
from ruamel.yaml import YAML

from workflowforge import azure_devops as ado
from workflowforge.azure_structure import lifecycle_hooks
from workflowforge.azure_validation import validate_azure
from workflowforge.pipeline_validation import _Checks

DIGEST = "alpine@sha256:" + "a" * 64


def test_native_resources():
    resources = ado.ADOResources(
        repositories=[
            ado.ADORepositoryResource(
                repository="shared", type="git", name="Project/shared", trigger=["main"]
            ),
            ado.ADORepositoryResource(
                repository="github",
                type="github",
                name="org/repo",
                endpoint="github-connection",
                trigger="none",
            ),
        ],
        pipelines=[
            ado.ADOPipelineResource(
                pipeline="upstream",
                source="Build",
                trigger=ado.ADOPipelineResourceTrigger(
                    enabled=False, stages=["Build"], tags=["release"]
                ),
            )
        ],
        containers=[
            ado.ADOContainerResource(
                container="tools",
                image=DIGEST,
                mount_read_only=ado.ADOMountReadOnly(work=False, tools=True),
            )
        ],
        builds=[
            ado.ADOBuildResource(
                build="external",
                type="Jenkins",
                connection="jenkins",
                source="build",
                trigger=True,
            )
        ],
        packages=[
            ado.ADOPackageResource(
                package="package",
                type="npm",
                connection="npm",
                name="example",
                trigger="none",
            )
        ],
        webhooks=[
            ado.ADOWebhookResource(
                webhook="event",
                connection="hook",
                filters=[ado.ADOWebhookFilter(path="event.type", value="build")],
            )
        ],
    )
    model = ado.pipeline(resources=resources).add_job(
        ado.job(
            "Build",
            container="tools",
            services={"db": ado.ADOContainer(image=DIGEST), "sidecar": "tools"},
        )
        .add_step(ado.ADOCheckoutStep(checkout="shared"))
        .add_step(ado.ADODownloadBuildStep(download_build="external"))
        .add_step(ado.ADOGetPackageStep(get_package="package"))
    )
    assert not model.validate().diagnostics
    data = YAML(typ="safe").load(model.to_yaml())
    assert set(data["resources"]) == {
        "repositories",
        "pipelines",
        "containers",
        "builds",
        "packages",
        "webhooks",
    }
    assert data["resources"]["containers"][0]["mountReadOnly"] == {
        "work": False,
        "tools": True,
    }
    assert next(iter(data["resources"]["containers"][0])) == "container"
    assert data["resources"]["pipelines"][0]["trigger"]["enabled"] is False
    assert data["resources"]["packages"][0]["trigger"] == "none"
    assert data["jobs"][0]["steps"][1:] == [
        {"downloadBuild": "external"},
        {"getPackage": "package"},
    ]


def test_bad_resources():
    expression = "$" + "{{ parameters.repo }}"
    model = (
        ado.pipeline(
            resources=ado.ADOResources(
                repositories=[
                    ado.ADORepositoryResource(
                        repository="bad id",
                        type="github",
                        name=expression,
                        ref="$(branch)",
                        trigger=["main"],
                    ),
                    ado.ADORepositoryResource(repository="bad id", type="git", name=""),
                ],
                webhooks=[
                    ado.ADOWebhookResource(
                        webhook="hook",
                        connection="",
                        filters=[ado.ADOWebhookFilter(path="", value="build")],
                    )
                ],
            )
        )
        .add_step(ado.ADODownloadBuildStep(download_build="missing"))
        .add_step(ado.ADOGetPackageStep(get_package="missing"))
    )
    errors = model.validate().errors
    assert {
        "INVALID_ID",
        "DUPLICATE_ID",
        "REQUIRED",
        "INVALID_VALUE",
        "UNKNOWN_RESOURCE",
    } <= {d.code for d in errors}
    assert any(
        d.location.endswith(".name") and d.code == "INVALID_VALUE" for d in errors
    )


def test_template_and_dynamic_resource_references():
    model = ado.pipeline(
        extends=ado.ADOTemplate(template="base.yml", parameters={"value": "test"})
    )
    assert model.validate().is_valid
    model = ado.pipeline().add_step(ado.ADOGetPackageStep(get_package="$(package)"))
    assert model.validate().is_valid


def test_resource_image_and_script_warnings():
    model = ado.pipeline(
        resources=ado.ADOResources(
            containers=[
                ado.ADOContainerResource(
                    container="tools", image="alpine:latest", options="--privileged"
                )
            ]
        )
    ).add_job(
        ado.job("Build", container="tools", services={"db": "postgres:latest"})
        .add_step(
            ado.task("AzureCLI@2", inputs={"inlineScript": "docker pull alpine:latest"})
        )
        .add_step(ado.task("Bash@3", inputs={"script": "echo safe"}))
    )
    warnings = model.validate().warnings
    assert any(
        d.code == "SEC005" and "resources.containers" in d.location for d in warnings
    )
    pins = [d for d in warnings if d.code == "UNPINNED_REFERENCE"]
    assert len(pins) == 3
    assert any("inlineScript" in d.location for d in pins)
    assert any("services.db" in d.location for d in pins)


@pytest.mark.parametrize("pool", ["", ado.ADOPool(), ado.ADOPool(vm_image="")])
def test_invalid_pools(pool):
    assert (
        not ado.pipeline(pool=pool).add_step(ado.script("echo ok")).validate().is_valid
    )


def test_invalid_step_controls():
    model = (
        ado.pipeline()
        .add_step(
            ado.ADOBashStep(
                bash="",
                name="bad id",
                retry_count_on_task_failure=11,
                timeout_in_minutes=-1,
            )
        )
        .add_step(ado.ADOCheckoutStep(checkout="none", fetch_depth=0, name="bad id"))
    )
    errors = model.validate().errors
    assert {"REQUIRED", "INVALID_ID", "DUPLICATE_ID", "INVALID_VALUE"} <= {
        d.code for d in errors
    }


@pytest.mark.parametrize(
    "strategy",
    [
        ado.ADOStrategy(matrix={}, parallel=1),
        ado.ADOStrategy(max_parallel=1),
        ado.ADOStrategy(matrix="invalid"),
        ado.ADOStrategy(parallel=0),
    ],
)
def test_invalid_matrix_controls(strategy):
    assert (
        not ado.pipeline()
        .add_job(ado.job("Build", strategy=strategy).add_step(ado.script("echo ok")))
        .validate()
        .is_valid
    )


def test_stage_dependencies_and_templates():
    model = (
        ado.pipeline()
        .add_stage(
            ado.ADOStage(
                stage="A", depends_on=["B"], jobs=[ado.ADOTemplate(template="jobs.yml")]
            )
        )
        .add_stage(
            ado.ADOStage(
                stage="B", jobs=[ado.job("Build").add_step(ado.script("echo ok"))]
            )
        )
    )
    assert any(d.code == "DEPENDENCY_CYCLE" for d in model.validate().errors)
    model = (
        ado.pipeline()
        .add_stage(ado.ADOTemplate(template="stages.yml"))
        .add_stage(
            ado.ADOStage(
                stage="B",
                depends_on="external",
                jobs=[ado.ADOTemplate(template="jobs.yml")],
            )
        )
    )
    assert model.validate().is_valid


def test_unknown_dependency_and_duplicate_variables():
    model = ado.pipeline(
        variables=[
            ado.ADOVariable(name="A", value="x"),
            ado.ADOVariable(name="A", value="y"),
            ado.ADOVariableGroup(group=""),
        ]
    ).add_job(ado.job("Build", depends_on="missing").add_step(ado.script("echo ok")))
    assert {"UNKNOWN_DEPENDENCY", "DUPLICATE_ID", "REQUIRED"} <= {
        d.code for d in model.validate().errors
    }


def test_conflicting_layouts_and_empty_templates():
    model = (
        ado.pipeline(extends=ado.ADOTemplate(template=""))
        .add_step(ado.script("echo ok"))
        .add_stage(ado.ADOStage(stage="Empty"))
    )
    assert {"LAYOUT_CONFLICT", "REQUIRED"} <= {d.code for d in model.validate().errors}


def test_structural_validator_missing_identifier():
    checks = _Checks()
    validate_azure({"jobs": [{"steps": [{"script": "echo ok"}]}]}, checks)
    assert any(d.code == "REQUIRED" for d in checks.items)
    assert not list(lifecycle_hooks({"runOnce": {"on": {"failure": None}}}, "strategy"))
