"""Build a native multi-stage Azure pipeline with a run-once deployment."""

from workflowforge import azure_devops as ado


def build_pipeline() -> ado.ADOPipeline:
    model = ado.pipeline(
        name="Staged deployment",
        trigger=ado.ADOCITrigger(branches=ado.ADOFilter(include=["main"])),
        pr="none",
        pool=ado.ADOPool(vm_image="ubuntu-latest"),
    )
    model.add_stage(
        ado.ADOStage(stage="Build").add_job(
            ado.job("Package", vm_image=None)
            .add_step(ado.script("mkdir -p output && echo ready > output/status.txt"))
            .add_step(ado.ADOPublishStep(publish="output", artifact="app"))
        )
    )
    return model.add_stage(
        ado.ADOStage(stage="Release", depends_on="Build").add_job(
            ado.ADODeployment(
                deployment="DeployApp",
                environment="production",
                strategy=ado.ADODeploymentStrategy(
                    run_once=ado.ADORunOnce(
                        deploy=ado.ADOLifecycleHook(
                            steps=[
                                ado.ADODownloadStep(download="current", artifact="app"),
                                ado.ADOBashStep(bash="echo Deploy artifact"),
                            ]
                        )
                    )
                ),
            )
        )
    )
