"""Tests for deterministic workflow documentation."""

import pytest

from workflowforge import aws_codebuild as cb
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge.documentation import generate_workflow_readme


@pytest.mark.parametrize(
    ("platform", "title", "language"),
    [
        ("github", "GitHub Actions", "yaml"),
        ("jenkins", "Jenkins Pipeline", "groovy"),
        ("codebuild", "AWS CodeBuild", "yaml"),
    ],
)
def test_readme_template(platform, title, language):
    content = "example pipeline content"
    readme = generate_workflow_readme(content, platform)
    assert f"# {title} Workflow" in readme
    assert f"```{language}\n{content}" in readme
    assert readme == generate_workflow_readme(content, platform)


@pytest.mark.parametrize(
    "generator",
    [
        lambda: gh.workflow(name="Test", on=gh.on_push()),
        jenkins.pipeline,
        cb.buildspec,
    ],
)
def test_save_readme_without_network_or_overwriting_pipeline(tmp_path, generator):
    pipeline = generator()
    path = tmp_path / "pipeline"
    pipeline.save(str(path), generate_readme=True, generate_diagram=False)
    assert path.is_file()
    readme = tmp_path / "pipeline_README.md"
    assert readme.is_file()
    assert path.read_text() in readme.read_text()
    assert readme.read_text() == pipeline.generate_readme()
