"""Native Azure deployment strategy and recursive diagnostics regressions."""

import pytest
from ruamel.yaml import YAML

from workflowforge import azure_devops as ado
from workflowforge.validation import ValidationError


def hook(command="echo ready", **kwargs):
    return ado.ADOLifecycleHook(steps=[ado.ADOBashStep(bash=command, **kwargs)])


def deployment(strategy, environment="production", **kwargs):
    return ado.ADODeployment(
        deployment="DeployWeb", environment=environment, strategy=strategy, **kwargs
    )


@pytest.mark.parametrize(
    ("strategy", "key", "config"),
    [
        (
            ado.ADODeploymentStrategy(run_once=ado.ADORunOnce(deploy=hook())),
            "runOnce",
            {},
        ),
        (
            ado.ADODeploymentStrategy(
                rolling=ado.ADORolling(max_parallel="25%", deploy=hook())
            ),
            "rolling",
            {"maxParallel": "25%"},
        ),
        (
            ado.ADODeploymentStrategy(
                canary=ado.ADOCanary(increments=[10, 20], deploy=hook())
            ),
            "canary",
            {"increments": [10, 20]},
        ),
    ],
)
def test_native_deployment_strategies(strategy, key, config):
    model = ado.pipeline(trigger="none", pr="none").add_stage(
        ado.ADOStage(stage="Release").add_job(deployment(strategy))
    )
    assert model.validate().is_valid
    data = YAML(typ="safe").load(model.to_yaml())
    job = data["stages"][0]["jobs"][0]
    assert next(iter(job)) == "deployment"
    assert job["environment"] == "production"
    assert job["strategy"] == {
        key: {**config, "deploy": {"steps": [{"bash": "echo ready"}]}}
    }


def test_lifecycle_and_environment():
    lifecycle = ado.ADORunOnce(
        pre_deploy=hook(),
        deploy=ado.ADOLifecycleHook(
            pool="server", steps=[ado.ADOTemplate(template="deploy.yml")]
        ),
        route_traffic=hook(enabled=False, timeout_in_minutes=0),
        post_route_traffic=hook(),
        on=ado.ADODeploymentOutcome(success=hook(), failure=hook()),
    )
    model = ado.pipeline().add_job(
        deployment(
            ado.ADODeploymentStrategy(run_once=lifecycle),
            environment=ado.ADOEnvironment(
                name="production",
                resource_name="web",
                resource_type="virtualMachine",
                resource_id=1,
                tags="linux",
            ),
            depends_on=[],
        )
    )
    assert model.validate().is_valid
    job = model.to_dict()["jobs"][0]
    assert job["environment"] == {
        "name": "production",
        "resourceName": "web",
        "resourceType": "virtualMachine",
        "resourceId": 1,
        "tags": "linux",
    }
    assert job["dependsOn"] == []
    native = job["strategy"]["runOnce"]
    assert native["deploy"] == {
        "pool": "server",
        "steps": [{"template": "deploy.yml"}],
    }
    assert native["routeTraffic"]["steps"][0]["enabled"] is False
    assert native["routeTraffic"]["steps"][0]["timeoutInMinutes"] == 0
    assert set(native["on"]) == {"success", "failure"}


@pytest.mark.parametrize(
    ("strategy", "code", "location"),
    [
        (ado.ADODeploymentStrategy(), "STRATEGY_CONFLICT", ".strategy"),
        (
            ado.ADODeploymentStrategy(
                run_once=ado.ADORunOnce(deploy=hook()),
                rolling=ado.ADORolling(max_parallel=1, deploy=hook()),
            ),
            "STRATEGY_CONFLICT",
            ".strategy",
        ),
        (
            ado.ADODeploymentStrategy(run_once=ado.ADORunOnce()),
            "REQUIRED",
            ".strategy.runOnce",
        ),
        (
            ado.ADODeploymentStrategy(
                run_once=ado.ADORunOnce(deploy=ado.ADOLifecycleHook())
            ),
            "REQUIRED",
            ".deploy.steps",
        ),
        (
            ado.ADODeploymentStrategy(
                run_once=ado.ADORunOnce(on=ado.ADODeploymentOutcome())
            ),
            "REQUIRED",
            ".runOnce.on",
        ),
    ],
)
def test_invalid_deployment_strategy(strategy, code, location):
    model = ado.pipeline().add_job(deployment(strategy))
    assert any(
        d.code == code and d.location.endswith(location)
        for d in model.validate().errors
    )


@pytest.mark.parametrize("value", [0, -1, "0%", "101%", "invalid"])
def test_invalid_rolling_batch(value):
    model = ado.pipeline().add_job(
        deployment(
            ado.ADODeploymentStrategy(
                rolling=ado.ADORolling(max_parallel=value, deploy=hook())
            )
        )
    )
    assert any(d.location.endswith("maxParallel") for d in model.validate().errors)


@pytest.mark.parametrize("value", [1, "100%", "${{ parameters.batch }}"])
def test_valid_rolling_batch(value):
    model = ado.pipeline().add_job(
        deployment(
            ado.ADODeploymentStrategy(
                rolling=ado.ADORolling(max_parallel=value, deploy=hook())
            )
        )
    )
    assert model.validate().is_valid


@pytest.mark.parametrize("increments", [[], [0], [-1], [10, 10]])
def test_invalid_canary_increments(increments):
    model = ado.pipeline().add_job(
        deployment(
            ado.ADODeploymentStrategy(
                canary=ado.ADOCanary(increments=increments, deploy=hook())
            )
        )
    )
    assert any(d.location.endswith("increments") for d in model.validate().errors)


def test_rolling_requires_virtual_machines():
    model = ado.pipeline().add_job(
        deployment(
            ado.ADODeploymentStrategy(
                rolling=ado.ADORolling(max_parallel=1, deploy=hook())
            ),
            environment=ado.ADOEnvironment(
                name="production", resource_type="Kubernetes"
            ),
        )
    )
    assert any(d.location.endswith("resourceType") for d in model.validate().errors)


def test_nested_security_and_pinning(tmp_path):
    lifecycle = ado.ADORunOnce(
        deploy=hook("docker pull alpine:latest", env={"API_KEY": "fixture"}),
        on=ado.ADODeploymentOutcome(failure=hook("curl -k https://example.invalid")),
    )
    model = ado.pipeline().add_stage(
        ado.ADOStage(
            stage="Release",
            variables=[ado.ADOVariable(name="PASSWORD", value="fixture")],
        ).add_job(
            deployment(
                ado.ADODeploymentStrategy(run_once=lifecycle),
                container=ado.ADOContainer(image="alpine:3", options="--privileged"),
            )
        )
    )
    diagnostics = model.validate().warnings
    assert {"SEC004", "SEC005", "SEC007", "UNPINNED_REFERENCE"} <= {
        d.code for d in diagnostics
    }
    assert any("strategy.runOnce.on.failure" in d.location for d in diagnostics)
    assert any("strategy.runOnce.deploy" in d.location for d in diagnostics)
    assert all("fixture" not in d.message for d in diagnostics)
    target = tmp_path / "azure-pipelines.yml"
    with pytest.raises(ValidationError):
        model.save(str(target), strict=True)
    assert not target.exists()
