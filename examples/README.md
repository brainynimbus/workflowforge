# WorkflowForge Examples

This directory contains examples demonstrating the modular import structure of WorkflowForge.

## New Import Style

Use the modular imports for a clear, type-safe API:

```python
from workflowforge import github_actions

workflow = github_actions.workflow(name="CI", on=github_actions.on_push())
job = github_actions.job(runs_on="ubuntu-latest")
job.add_step(
    github_actions.action("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1")
)
```

## Examples

### GitHub Actions

- **basic_ci.py** - Simple CI pipeline with checkout and hello world
- **python_matrix.py** - Matrix testing across Python versions and OS

### Jenkins

- **maven_build.py** - Maven build pipeline with multiple stages

### AWS CodeBuild

- **node_app.py** - Node.js application build with testing and artifacts

## Running Examples

After installing the CLI with `uv tool install --python 3.13 workflowforge`,
compile all examples without creating a project virtual environment:

```bash
workflowforge compile examples/ --recursive --output-dir generated/
workflowforge compile examples/github_actions/basic_ci.py --readme --diagram
workflowforge compile examples/azure_devops/python_ci_scan.py --checkov
```

Each example exposes a `build_pipeline()` factory. Direct Python execution
remains supported from the repository root if the library is installed in
the current Python environment:

```bash
python examples/github_actions/basic_ci.py
python examples/jenkins/maven_build.py
python examples/codebuild/node_app.py
```

## Benefits of Modular Structure

✅ **Platform separation** - Clear namespace for each platform
✅ **Snake case naming** - Follows Python conventions

### Azure DevOps

- **hello_world.py** - Minimal ADO pipeline that echoes a message
- **python_ci.py** - Python matrix CI across Ubuntu/Windows/macOS with pip cache
- **python_ci_scan.py** - Same as above, plus optional Checkov scan of emitted YAML
    ✅ **IDE autocompletion** - Better IntelliSense support
    ✅ **Shorter aliases** - `gh = github_actions` for convenience
