"""Generate a Declarative Pipeline with nested stages and a matrix."""

from workflowforge import jenkins_platform as j


def build_pipeline() -> j.JenkinsPipeline:
    """Compose a pipeline with a matrix and an approval stage."""
    return j.JenkinsPipeline(
        agent=j.agent_label("linux"),
        options=j.JenkinsOptions(
            timeout=j.JenkinsTimeout(time=30),
            disable_concurrent_builds=True,
        ),
        triggers=j.JenkinsTriggers(cron="H 2 * * *"),
        stages=[
            j.JenkinsStage(
                name="Test",
                fail_fast=True,
                matrix=j.JenkinsMatrix(
                    axes=[j.JenkinsAxis(name="VERSION", values=["3.13", "3.14"])],
                    stages=[j.stage("Run").add_step("sh 'echo $VERSION'")],
                    environment={"MODE": "test"},
                ),
            ),
            j.JenkinsStage(
                name="Deploy",
                input=j.JenkinsInput(message="Deploy?", submitter="release"),
                when=j.JenkinsWhen(
                    before_input=True,
                    conditions=[j.JenkinsCondition(kind="branch", value="main")],
                ),
                steps=["echo 'Deploying'"],
            ),
        ],
        post={"always": ["echo 'Finished'"]},
    )


if __name__ == "__main__":
    print(build_pipeline().to_jenkinsfile(), end="")
