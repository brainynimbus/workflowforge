"""Generate a CodeBuild graph, reports and secondary artifacts."""

from workflowforge import aws_codebuild as cb


def build_pipeline() -> cb.BuildSpec:
    return (
        cb.buildspec()
        .set_install_phase(cb.phase().add_runtime("python", "3.13"))
        .set_build_phase(
            cb.phase().add_command("python -m pytest --junitxml=results.xml")
        )
        .set_batch(
            cb.BuildBatch(
                fast_fail=False,
                build_graph=[
                    cb.BatchGraphTask(identifier="unit", ignore_failure=False),
                    cb.BatchGraphTask(
                        identifier="integration",
                        depend_on=["unit"],
                        env=cb.BatchEnvironment(variables={"TEST_MODE": "integration"}),
                    ),
                ],
            )
        )
        .add_report(
            "tests", cb.BuildReport(files=["results.xml"], file_format="JUNITXML")
        )
        .set_artifacts(
            cb.artifacts(["results.xml"]).add_secondary(
                "reports", cb.BuildArtifact(files=["results.xml"], discard_paths=False)
            )
        )
        .set_proxy(cb.BuildProxy(upload_artifacts=True, logs=True))
    )


if __name__ == "__main__":
    build_pipeline().save("buildspec.yml", strict=True, generate_diagram=False)
