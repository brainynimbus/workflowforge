"""Demonstrate typed execution controls and native expressions."""

from workflowforge import github_actions as gh


def build_pipeline() -> gh.Workflow:
    workflow = gh.workflow(
        name="Execution controls",
        on=gh.on_workflow_dispatch(
            inputs={
                "experimental": gh.DispatchInput(type="boolean", default=False),
                "parallel": gh.DispatchInput(type="number", default=2),
            }
        ),
        permissions=gh.TokenPermissions(contents="read"),
    )
    job = gh.job(
        runs_on="ubuntu-latest",
        if_condition="${{ !cancelled() }}",
        strategy=gh.strategy(
            matrix=gh.matrix(python_version=["3.13", "3.14", "3.15"]),
            fail_fast="${{ !inputs.experimental }}",
            max_parallel="${{ inputs.parallel }}",
        ),
        timeout_minutes=15,
        continue_on_error="${{ inputs.experimental }}",
    )
    job.add_step(
        gh.action(
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            step_options=gh.StepOptions(id="checkout", timeout_minutes=5),
        )
    )
    job.add_step(
        gh.run(
            'echo "Testing $PYTHON_VERSION"',
            id="verify",
            shell="bash",  # nosec B604 - YAML configuration only
            if_condition="success()",
            env={"PYTHON_VERSION": "${{ matrix.python_version }}"},
            continue_on_error=False,
            timeout_minutes=5,
        )
    )
    return workflow.add_job("test", job)
