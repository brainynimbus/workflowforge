#!/usr/bin/env python3
"""
Python matrix testing with GitHub Actions using new modular imports.
"""

from workflowforge import github_actions


def build_pipeline() -> github_actions.Workflow:
    # Create workflow
    workflow = github_actions.workflow(
        name="Python Matrix Testing",
        on=[
            github_actions.on_push(branches=["main"]),
            github_actions.on_pull_request(branches=["main"]),
        ],
    )

    # Create job with matrix strategy
    job = github_actions.job(
        runs_on="ubuntu-latest",
        strategy=github_actions.strategy(
            matrix=github_actions.matrix(
                python_version=["3.13", "3.14", "3.15"],
                os=["ubuntu-latest", "windows-latest"],
            )
        ),
    )

    # Add steps
    job.add_step(
        github_actions.action(
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
        )
    )
    job.add_step(
        github_actions.action(
            "actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0",
            with_={"python-version": "${{ matrix.python_version }}"},
        )
    )
    job.add_step(github_actions.run("pip install pytest"))
    job.add_step(github_actions.run("pytest tests/"))

    workflow.add_job("test", job)
    return workflow


def main() -> None:
    workflow = build_pipeline()

    # Save workflow
    workflow.save("examples/github_actions/python_matrix.yml")
    print(
        "✅ Python matrix workflow created: examples/github_actions/python_matrix.yml"
    )


if __name__ == "__main__":
    main()
