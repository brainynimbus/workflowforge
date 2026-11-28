"""Predefined templates for common workflows."""

from .job import Job
from .secrets import secret
from .step import action, run
from .strategy import matrix, strategy
from .triggers import on_pull_request, on_push, on_release
from .workflow import Workflow


def python_ci_template(
    name: str = "Python CI",
    python_versions: list[str] = ["3.13", "3.14", "3.15"],
    branches: list[str] = ["main"],
) -> Workflow:
    """Generate a Python CI workflow.

    Defaults follow WorkflowForge's N-2 policy. Pass python_versions explicitly
    to preserve a downstream project's own interpreter coverage, including older
    versions supported by its CI runner.
    """
    workflow = Workflow(
        name=name, on=[on_push(branches=branches), on_pull_request(branches=branches)]
    )

    # Test job with matrix
    test_job = Job(
        runs_on="ubuntu-latest",
        strategy=strategy(matrix=matrix(python_version=python_versions)),
    )

    test_job.add_step(
        action(
            "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            name="Checkout code",
        )
    )
    test_job.add_step(
        action(
            "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
            name="Set up Python ${{ matrix.python_version }}",
            with_={"python-version": "${{ matrix.python_version }}"},
        )
    )
    test_job.add_step(run("pip install -e .[dev]", name="Install dependencies"))
    test_job.add_step(run("pytest", name="Run tests"))

    workflow.add_job("test", test_job)
    return workflow


def docker_build_template(
    name: str = "Docker Build",
    image_name: str = "my-app",
    dockerfile_path: str = "Dockerfile",
) -> Workflow:
    """Template for Docker build workflow."""
    workflow = Workflow(name=name, on=[on_push(), on_pull_request()])

    build_job = Job(runs_on="ubuntu-latest")
    build_job.add_step(
        action(
            "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            name="Checkout code",
        )
    )
    build_job.add_step(
        action(
            "docker/setup-buildx-action@8d2750c68a42422c14e847fe6c8ac0403b4cbd6f",
            name="Set up Docker Buildx",
        )
    )
    build_job.add_step(
        action(
            "docker/login-action@c94ce9fb468520275223c153574b00df6fe4bcc9",
            name="Login to Docker Hub",
            with_={
                "username": "${{ secrets.DOCKER_USERNAME }}",
                "password": secret("DOCKER_PASSWORD"),
            },
        )
    )
    build_job.add_step(
        action(
            "docker/build-push-action@ca052bb54ab0790a636c9b5f226502c73d547a25",
            name="Build and push",
            with_={
                "context": ".",
                "file": dockerfile_path,
                "push": "true",
                "tags": f"{image_name}:latest",
            },
        )
    )

    workflow.add_job("build", build_job)
    return workflow


def node_ci_template(
    name: str = "Node.js CI",
    node_versions: list[str] = ["18", "20"],
    package_manager: str = "npm",
) -> Workflow:
    """Template for Node.js CI workflow."""
    workflow = Workflow(name=name, on=[on_push(), on_pull_request()])

    test_job = Job(
        runs_on="ubuntu-latest",
        strategy=strategy(matrix=matrix(node_version=node_versions)),
    )

    test_job.add_step(
        action(
            "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            name="Checkout code",
        )
    )
    test_job.add_step(
        action(
            "actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020",
            name="Setup Node.js ${{ matrix.node_version }}",
            with_={
                "node-version": "${{ matrix.node_version }}",
                "cache": package_manager,
            },
        )
    )

    if package_manager == "npm":
        test_job.add_step(run("npm ci", name="Install dependencies"))
        test_job.add_step(run("npm test", name="Run tests"))
    elif package_manager == "yarn":
        test_job.add_step(
            run("yarn install --frozen-lockfile", name="Install dependencies")
        )
        test_job.add_step(run("yarn test", name="Run tests"))

    workflow.add_job("test", test_job)
    return workflow


def release_template(
    name: str = "Release",
    build_command: str = "python -m build",
    test_command: str | None = "pytest",
) -> Workflow:
    """Template for release workflow with PyPI publishing."""
    workflow = Workflow(name=name, on=[on_release(types=["published"])])

    # Test job
    if test_command:
        test_job = Job(runs_on="ubuntu-latest")
        test_job.add_step(
            action(
                "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
                name="Checkout code",
            )
        )
        test_job.add_step(
            action(
                "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
                name="Setup Python",
            )
        )
        test_job.add_step(run("pip install -e .[dev]", name="Install dependencies"))
        test_job.add_step(run(test_command, name="Run tests"))
        workflow.add_job("test", test_job)

    # Build job
    build_job = Job(runs_on="ubuntu-latest")
    if test_command:
        build_job.set_needs("test")

    build_job.add_step(
        action(
            "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            name="Checkout code",
        )
    )
    build_job.add_step(
        action(
            "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
            name="Setup Python",
        )
    )
    build_job.add_step(run("pip install build", name="Install build tools"))
    build_job.add_step(run(build_command, name="Build package"))
    build_job.add_step(
        action(
            "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
            name="Upload artifacts",
            with_={"name": "dist", "path": "dist/"},
        )
    )

    # Publish job
    from .environment import environment

    publish_job = Job(
        runs_on="ubuntu-latest",
        environment=environment("pypi", "https://pypi.org/p/<package-name>"),
        permissions={"id-token": "write"},
    )
    publish_job.set_needs("build")

    publish_job.add_step(
        action(
            "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093",
            name="Download artifacts",
            with_={"name": "dist", "path": "dist/"},
        )
    )
    publish_job.add_step(
        action(
            "pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086",
            name="Publish to PyPI",
        )
    )

    workflow.add_job("build", build_job)
    workflow.add_job("publish", publish_job)
    return workflow
