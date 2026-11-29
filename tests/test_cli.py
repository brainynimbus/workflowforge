"""Exercise compilation and its filesystem and command-line contracts."""

import subprocess
import sys
import types
from unittest.mock import patch

import pytest
import yaml

from workflowforge.cli import main

GITHUB = """from workflowforge import github_actions as gh

def build_pipeline():
    workflow = gh.workflow(name="CI", on=gh.on_push())
    workflow.add_job("test", gh.job(runs_on="ubuntu-latest").add_step(gh.run("echo ok")))
    return workflow
"""
JENKINS = """from workflowforge import jenkins_platform as j
pipeline = j.pipeline().add_stage(j.stage("Build").add_step("echo 'ok'"))
"""
CODEBUILD = """from workflowforge import aws_codebuild as cb
pipeline = cb.buildspec().set_build_phase(cb.phase().add_command("echo ok"))
"""
AZURE = """from workflowforge import azure_devops as ado
pipeline = ado.pipeline().add_job(ado.job("test").add_step(ado.script("echo ok")))
"""


@pytest.mark.parametrize(
    ("source", "filename", "marker"),
    [
        (GITHUB, "pipeline.yml", "jobs:"),
        (JENKINS, "Jenkinsfile", "stage('Build')"),
        (CODEBUILD, "buildspec.yml", "phases:"),
        (AZURE, "pipeline.yml", "jobs:"),
    ],
)
def test_compile_provider(tmp_path, source, filename, marker):
    path = tmp_path / "pipeline.py"
    path.write_text(source)
    assert main(["compile", str(path), "--strict", "--readme"]) == 0
    output = tmp_path / filename
    assert marker in output.read_text()
    assert output.read_text() in (tmp_path / (output.stem + "_README.md")).read_text()
    if output.suffix == ".yml":
        assert isinstance(yaml.safe_load(output.read_text()), dict)


def test_recursive_directory_preserves_tree(tmp_path):
    root = tmp_path / "pipelines"
    root.mkdir()
    (root / "ci.py").write_text(GITHUB)
    (root / "_helper.py").write_text("raise RuntimeError('not a pipeline')")
    (root / ".venv").mkdir()
    (root / ".venv" / "bad.py").write_text("raise RuntimeError('ignored')")
    nested = root / "nested"
    nested.mkdir()
    (nested / "build.py").write_text(CODEBUILD)
    output = tmp_path / "generated"
    assert main(["compile", str(root), "--output-dir", str(output)]) == 0
    assert (output / "ci.yml").exists()
    assert not (output / "nested").exists()
    assert main(["compile", str(root), "--recursive", "--output-dir", str(output)]) == 0
    assert (output / "nested" / "buildspec.yml").exists()


def test_dry_run_never_writes_outputs(tmp_path, capsys):
    source = tmp_path / "ci.py"
    source.write_text(GITHUB)
    output = tmp_path / "generated"
    assert (
        main(
            [
                "compile",
                str(source),
                "--dry-run",
                "--output-dir",
                str(output),
                "--diagram",
                "--readme",
                "--checkov",
            ]
        )
        == 0
    )
    assert "jobs:" in capsys.readouterr().out
    assert not output.exists()


def test_collision_detected_before_writing(tmp_path):
    for name in ("first.py", "second.py"):
        (tmp_path / name).write_text(JENKINS)
    assert main(["compile", str(tmp_path)]) == 1
    assert not (tmp_path / "Jenkinsfile").exists()


def test_strict_validation_and_pinning(tmp_path):
    source = tmp_path / "ci.py"
    source.write_text(
        "from workflowforge import github_actions as gh\npipeline = gh.workflow(name='CI', on=gh.on_push())"
    )
    assert main(["compile", str(source), "--strict"]) == 1
    assert not source.with_suffix(".yml").exists()
    source.write_text(
        GITHUB.replace('gh.run("echo ok")', 'gh.action("actions/checkout@v4")')
    )
    assert main(["compile", str(source), "--strict"]) == 1
    assert not source.with_suffix(".yml").exists()
    assert main(["compile", str(source)]) == 0
    assert "WARNING (WorkflowForge pinning)" in source.with_suffix(".yml").read_text()


@pytest.mark.parametrize(
    "content",
    [
        "pass",
        "raise RuntimeError('boom')",
        "raise SystemExit(2)",
        "def build_pipeline(): return None",
    ],
)
def test_invalid_source(tmp_path, content):
    source = tmp_path / "invalid.py"
    source.write_text(content)
    assert main(["compile", str(source)]) == 1
    assert not source.with_suffix(".yml").exists()


def test_local_helper_and_main_guard(tmp_path):
    (tmp_path / "_helper.py").write_text(GITHUB)
    source = tmp_path / "ci.py"
    source.write_text(
        "from _helper import build_pipeline\nif __name__ == '__main__':\n    raise RuntimeError('must not execute main')\n"
    )
    assert main(["compile", str(tmp_path)]) == 0


def test_checkov_optional_and_diagram_output(tmp_path):
    source = tmp_path / "ci.py"
    source.write_text(GITHUB)
    with (
        patch("workflowforge.cli.shutil.which", return_value=None),
        patch("subprocess.run", side_effect=FileNotFoundError),
    ):
        assert main(["compile", str(source), "--diagram", "--checkov"]) == 0
    assert (tmp_path / "ci_diagram.dot").is_file()


def test_reject_symlink_output(tmp_path):
    source = tmp_path / "ci.py"
    source.write_text(GITHUB)
    target = tmp_path / "other.yml"
    target.write_text("untouched")
    source.with_suffix(".yml").symlink_to(target)
    assert main(["compile", str(source)]) == 1
    assert target.read_text() == "untouched"


def test_module_entrypoint(tmp_path):
    source = tmp_path / "ci.py"
    source.write_text(GITHUB)
    result = subprocess.run(
        [sys.executable, "-m", "workflowforge.cli", "compile", str(source)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert source.with_suffix(".yml").exists()


@pytest.mark.parametrize("package", [False, True])
def test_recursive_compile_isolates_same_named_helpers(tmp_path, package):
    for label in ("first", "second"):
        folder = tmp_path / label
        folder.mkdir()
        helper = folder / "_shared_helper.py"
        if package:
            helper = folder / "_shared_helper" / "__init__.py"
            helper.parent.mkdir()
        helper.write_text(GITHUB.replace('name="CI"', f'name="{label}"'))
        (folder / "ci.py").write_text("from _shared_helper import build_pipeline\n")
    assert main(["compile", str(tmp_path), "--recursive"]) == 0
    for label in ("first", "second"):
        result = yaml.safe_load((tmp_path / label / "ci.yml").read_text())
        assert result["name"] == label
    assert "_shared_helper" not in sys.modules


def test_local_imports_restore_cached_modules_on_failure(tmp_path, monkeypatch):
    original = types.ModuleType("_cached_helper")
    monkeypatch.setitem(sys.modules, "_cached_helper", original)
    (tmp_path / "_cached_helper.py").write_text("value = 'local'")
    source = tmp_path / "broken.py"
    source.write_text(
        "import _cached_helper\n"
        "assert _cached_helper.value == 'local'\n"
        "raise RuntimeError('intentional failure')\n"
    )
    original_path = sys.path[:]
    assert main(["compile", str(source)]) == 1
    assert sys.modules["_cached_helper"] is original
    assert sys.path == original_path


def test_recursive_compile_cleans_new_stdlib_named_helpers(tmp_path, monkeypatch):
    name = "antigravity"
    monkeypatch.delitem(sys.modules, name, raising=False)
    for label in ("first", "second"):
        folder = tmp_path / label
        folder.mkdir()
        (folder / f"_{name}.py").write_text(
            GITHUB.replace('name="CI"', f'name="{label}"')
        )
        (folder / f"{name}.py").write_text(f"from _{name} import build_pipeline\n")
        (folder / "ci.py").write_text(f"from {name} import build_pipeline\n")
    # Explicitly compile each source so the non-private helper is not discovered.
    for label in ("first", "second"):
        folder = tmp_path / label
        assert main(["compile", str(folder / "ci.py")]) == 0
        assert yaml.safe_load((folder / "ci.yml").read_text())["name"] == label
        assert name not in sys.modules


def test_preserve_genuine_stdlib_import_with_local_data_directory(tmp_path):
    (tmp_path / "statistics").mkdir()
    source = tmp_path / "ci.py"
    source.write_text("import statistics\n" + GITHUB)
    code = """
import sys
from workflowforge.cli import main
sys.modules.pop("statistics", None)
assert main(["compile", sys.argv[1]]) == 0
assert "statistics" in sys.modules
original = sys.modules["statistics"]
import statistics
assert statistics is original
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(source)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_preserve_dependency_in_nested_environment(tmp_path):
    site = tmp_path / ".venv" / "site-packages"
    site.mkdir(parents=True)
    (site / "_installed_dependency.py").write_text("class Marker: pass\n")
    source = tmp_path / "ci.py"
    source.write_text("import _installed_dependency\n" + GITHUB)
    code = """
import sys
from workflowforge.cli import main
sys.path.append(sys.argv[2])
assert main(["compile", sys.argv[1]]) == 0
original = sys.modules["_installed_dependency"]
import _installed_dependency
assert _installed_dependency is original
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(source), str(site)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_recursive_compile_isolates_helpers_on_added_search_paths(tmp_path):
    for label in ("first", "second"):
        folder = tmp_path / label
        helper = folder / "_lib"
        helper.mkdir(parents=True)
        (helper / "_nested_helper.py").write_text(
            GITHUB.replace('name="CI"', f'name="{label}"')
        )
        (folder / "ci.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).parent / '_lib'))\n"
            "from _nested_helper import build_pipeline\n"
        )
    assert main(["compile", str(tmp_path), "--recursive"]) == 0
    for label in ("first", "second"):
        result = yaml.safe_load((tmp_path / label / "ci.yml").read_text())
        assert result["name"] == label
    assert "_nested_helper" not in sys.modules
