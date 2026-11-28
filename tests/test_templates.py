"""Tests for workflow templates."""

import yaml

from workflowforge.templates import (
    docker_build_template,
    node_ci_template,
    python_ci_template,
)


def test_python_ci_template():
    """Test Python CI template."""
    workflow = python_ci_template(python_versions=["3.11", "3.12"])
    yaml_output = workflow.to_yaml()

    parsed = yaml.safe_load(yaml_output)
    assert parsed["name"] == "Python CI"
    assert "test" in parsed["jobs"]
    assert "strategy" in parsed["jobs"]["test"]
    # Ensure matrix variable name matches the matrix key (python_version)
    steps = parsed["jobs"]["test"]["steps"]
    setup_step = next(
        (
            step
            for step in steps
            if step.get("uses")
            == "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065"
        ),
        None,
    )
    assert setup_step, "Missing actions/setup-python step"
    assert setup_step["with"]["python-version"] == "${{ matrix.python_version }}"


def test_docker_build_template():
    """Test Docker build template."""
    workflow = docker_build_template(image_name="my-app")
    yaml_output = workflow.to_yaml()

    parsed = yaml.safe_load(yaml_output)
    assert parsed["name"] == "Docker Build"
    assert "build" in parsed["jobs"]


def test_node_ci_template():
    """Test Node.js CI template."""
    workflow = node_ci_template(node_versions=["18", "20"])
    yaml_output = workflow.to_yaml()

    parsed = yaml.safe_load(yaml_output)
    assert parsed["name"] == "Node.js CI"
    assert "test" in parsed["jobs"]
    # Ensure matrix variable name matches the matrix key (node_version)
    steps = parsed["jobs"]["test"]["steps"]
    setup_step = next(
        (
            step
            for step in steps
            if step.get("uses")
            == "actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020"
        ),
        None,
    )
    assert setup_step, "Missing actions/setup-node step"
    assert setup_step["with"]["node-version"] == "${{ matrix.node_version }}"


def test_python_template_matrix_policy():
    """Default coverage follows N-2; downstream overrides remain independent."""
    from workflowforge.azure_devops import python_ci_template_azure

    for versions in (None, ["3.11", "3.12", "3.13"]):
        expected = ["3.13", "3.14", "3.15"] if versions is None else versions
        kwargs = {} if versions is None else {"python_versions": versions}
        gh = yaml.safe_load(python_ci_template(**kwargs).to_yaml())
        assert gh["jobs"]["test"]["strategy"]["matrix"]["python_version"] == expected
        ado = yaml.safe_load(
            python_ci_template_azure(os_list=["ubuntu-latest"], **kwargs).to_yaml()
        )
        assert [
            item["python.version"]
            for item in ado["jobs"][0]["strategy"]["matrix"].values()
        ] == expected
