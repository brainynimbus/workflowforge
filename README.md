# WorkflowForge

![WorkflowForge logo](assets/workflowforge-color.svg)

**Official website:** [WorkflowForge](https://brainynimbus.github.io/workflowforge-website/)

[GitHub Actions parity and typed execution reference](docs/github-actions-parity.md)

[AWS CodeBuild parity and typed buildspec reference](docs/codebuild-parity.md)

[Jenkins Declarative Pipeline parity and typed directives reference](docs/jenkins-parity.md)

[Azure Pipelines parity and typed configuration reference](docs/azure-devops-parity.md)

## 📊 Project Status

[![License: AGPL-3.0][license-badge]][license-url]
[![PyPI version][pypi-badge]][pypi-url]
[![Downloads][pepy-badge]][pepy-url]
[![Test PyPI][testpypi-badge]][testpypi-url]
[![Python Versions][python-versions-badge]][python-versions-url]
[![Tests][tests-badge]][tests-url]
[![pre-commit.ci status][precommit-badge]][precommit-url]
[![Ruff][ruff-badge]][ruff-url]
[![Security][security-badge]][security-url]
[![Maintained by Brainy Nimbus][maintained-badge]][maintained-url]
[![Documentation][docs-badge]][docs-url]
[![Buy Me a Coffee][coffee-badge]][coffee-url]

A robust and flexible library for creating GitHub Actions workflows, Azure DevOps pipelines, Jenkins pipelines, and AWS CodeBuild BuildSpecs programmatically in Python.

## ✨ Features

- **Compile CLI**: Generate pipelines from Python files without managing a project virtual environment
- **Intuitive API**: Fluent and easy-to-use syntax
- **Type Validation**: Built on Pydantic for automatic validation
- **IDE Support**: Full autocompletion with type hints
- **Type Safety**: Complete mypy compliance with strict type checking
- **Multi-Platform**: GitHub Actions, Azure DevOps, Jenkins, AWS CodeBuild
- **Pipeline Visualization**: Automatic diagram generation with Graphviz
- **Secrets Support**: Secure credential handling across all platforms
- **Templates**: Pre-built workflows for common use cases
- **Validation**: Schema validation and best practices checking
- **Optional Security Scan**: On-demand Checkov scan for generated workflows (GitHub Actions and Azure)
- **Deterministic documentation**: Template-based README generation without external services
- **Pinning warnings**: Advisory checks for immutable action and container image references

## Installation

For command-line use, install WorkflowForge once in an automatically managed,
isolated environment (Python 3.13 or newer):

```bash
uv tool install --python 3.13 workflowforge
```

Alternatively, if pipx and a supported Python are installed:

```bash
pipx install --python python3.13 workflowforge
```

After the CLI is released to PyPI, you can also run it without a persistent
installation:

```bash
uvx --python 3.13 workflowforge compile pipelines/
```

For Python library use, install it into your existing Python environment:

```bash
pip install workflowforge
```

## Compile pipelines

Define a zero-argument `build_pipeline()` function returning one WorkflowForge
pipeline model. The compiler also accepts a module containing exactly one
distinct pipeline model at module scope.

```python
from workflowforge import github_actions as gh


def build_pipeline() -> gh.Workflow:
    workflow = gh.workflow(name="CI", on=gh.on_push(branches=["main"]))
    job = gh.job(runs_on="ubuntu-latest")
    job.add_step(gh.run("echo Hello"))
    workflow.add_job("test", job)
    return workflow
```

Save this as `pipelines/ci.py` and compile it:

```bash
workflowforge compile pipelines/ci.py
workflowforge compile pipelines/
workflowforge compile pipelines/ --recursive --output-dir generated/
```

Generated pipelines begin with the WorkflowForge ASCII anvil and an English
provenance comment. Edit the Python source and recompile instead of editing
the generated YAML or Jenkinsfile manually.

Outputs default to the source directory. With `--output-dir`, relative
subdirectories are preserved. GitHub Actions and Azure DevOps use the source
filename with a `.yml` extension; Jenkins uses `Jenkinsfile` and CodeBuild uses
`buildspec.yml`. Put multiple Jenkins or CodeBuild definitions in separate
directories to avoid filename collisions. Existing generated paths are replaced;
collisions between planned outputs and symbolic-link outputs are rejected.

| Option              | Behavior                                                                            |
| ------------------- | ----------------------------------------------------------------------------------- |
| `--recursive`       | Include subdirectories; skip hidden and underscore-prefixed paths.                  |
| `--output-dir PATH` | Write outputs below the specified directory.                                        |
| `--strict`          | Fail on validation errors and pinning/security warnings.                            |
| `--dry-run`         | Print rendered pipeline contents without compiler-generated files or scans.         |
| `--readme`          | Generate a deterministic README next to each output.                                |
| `--diagram`         | Generate a diagram for GitHub Actions, Jenkins and CodeBuild; Graphviz is optional. |
| `--checkov`         | Run Checkov for GitHub Actions and Azure DevOps when installed; advisory only.      |
| `--verbose`         | Enable DEBUG logging.                                                               |

Use `workflowforge compile --help` for the available options. Without
`--strict`, structural diagnostics and pinning/security warnings are advisory; execution
and output errors still return a nonzero exit code. Validation is offline and does not guarantee acceptance by the remote CI provider.

**Trust boundary:** compilation executes Python source, including top-level
statements and the factory. It is not a sandbox. Only compile trusted files.
Use a dedicated pipeline directory; name import-only helper files with a leading
underscore, and keep side effects inside an `if __name__ == "__main__":` guard.
Dry runs do not prevent side effects in user Python code. The CLI runs with its
own installed dependencies; use a Python project environment instead when
pipeline sources require additional third-party packages.

## Examples

The examples support both direct Python execution and the compile CLI:

```bash
workflowforge compile examples/ --recursive --output-dir generated/
workflowforge compile examples/github_actions/basic_ci.py --readme --diagram
workflowforge compile examples/azure_devops/python_ci_scan.py --checkov
```

## Pipeline validation

All four providers expose an offline validation interface:

```python
result = pipeline.validate()
if not result.is_valid:
    for diagnostic in result.errors:
        print(diagnostic.code, diagnostic.location, diagnostic.message)
```

Each diagnostic provides a code, severity, location and message. Errors
indicate invalid structure; warnings include mutable dependency references.
`result.is_valid` is false only when errors exist.
`result.require_valid(include_warnings=True)` rejects both errors and warnings.

Use `pipeline.save("pipeline.yml", strict=True)` (or the appropriate output
filename for the provider) to reject invalid output before writing a file.
The CLI uses the same engine with `workflowforge compile --strict`.
Normal library saves remain advisory.

Validation covers supported model fields and generated YAML syntax,
GitHub job dependencies and cycles, Azure identifiers and matrix names,
CodeBuild phases and commands, and Jenkins stage and agent constraints.
It does not execute commands, verify remote resources, or replace the
provider's native validator.

For Pydantic model construction use `Model.model_validate(data)`;
the deprecated Pydantic `Model.validate(data)` name is now reserved for
instance-level pipeline validation.

## Preventive security checks

WorkflowForge checks supported pipeline models offline and reports these
advisory diagnostics in `validate().warnings`, the CLI logs and generated
YAML/Jenkinsfile header comments. Direct serialization also emits
`workflowforge.SecurityWarning`. Strict saves and compilation reject findings.

| Code   | Check                                                                                                |
| ------ | ---------------------------------------------------------------------------------------------------- |
| SEC001 | GitHub Actions write-all or at least three write permissions other than id-token                     |
| SEC002 | GitHub pull_request_target with explicit PR head checkout expressions                                |
| SEC003 | Direct interpolation of recognized untrusted GitHub/Azure inputs or Jenkins Groovy shell expressions |
| SEC004 | Literal values in credential-like fields and shell variable assignments                              |
| SEC005 | Explicit privileged Docker/Podman commands, GitHub container options, Jenkins Docker inside options  |
| SEC006 | Direct curl/wget-to-shell pipelines                                                                  |
| SEC007 | Recognized curl, wget, Git and environment TLS verification bypasses                                 |
| SEC008 | Explicit write-capable GitHub cache modes on potentially low-trust triggers                          |

The checks do not execute scripts, resolve expressions, query external systems,
or scan arbitrary source files. Recognized shell runtime substitutions and composed variable references are
not treated as entirely literal credentials. Credential references and managed secret
mappings are exempt where recognized. Diagnostics do not print credential
values. The source pipeline itself is not redacted or rewritten.

These are conservative, syntax-based heuristics, not a complete vulnerability
scanner or shell parser. They can miss indirect commands, aliases, multiline
constructs and other obfuscation, or report legitimate high-privilege use.
Review findings in context and combine them with native CI controls and
dedicated security scanners.

## Workflow documentation

Generate a deterministic README and optional diagram:

```python
workflow.save("ci.yml", generate_readme=True, generate_diagram=True)
readme = workflow.generate_readme()
```

README generation uses local templates without external services.

## Immutable dependency pinning

WorkflowForge emits a `PinningWarning` during pipeline serialization when it detects mutable GitHub Actions references or container images without a SHA-256 digest. Generation and saving continue normally; references are not rewritten or resolved over the network. Generated YAML and Jenkinsfiles also include adjacent pinning warning comments, even when Python warning filters suppress the console warning.

- GitHub Actions: remote actions and reusable workflow references, Docker actions, job containers and services.
- Jenkins: Docker agents, literal Docker Pipeline image calls, Git-backed shared libraries, and GitSCM checkout revisions.
- GitHub Actions: explicit checkout revisions and external repositories without a commit pin. The triggering commit of the current repository is exempt.
- All four providers: recognizable direct remote Git clone commands and explicit Git-backed package installation references.
- GitHub Actions, Azure DevOps and CodeBuild: recognizable inline Docker/Podman pull, run and create commands. Simple Jenkins shell steps are also checked.

For GitHub actions, use a complete 40-character commit SHA instead of a branch or version tag. For OCI images, use `repository@sha256:<64 hexadecimal characters>`; an image tag alone, including a fixed semantic version, is not immutable.

```python
from workflowforge import github_actions as gh

job = gh.job(runs_on="ubuntu-latest")
# Emits PinningWarning when the workflow is generated:
job.add_step(gh.action("actions/checkout@v4"))
# Verified immutable reference for the same action version:
job.add_step(gh.action("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"))
```

Dynamic references are reported as unverifiable where recognized. Local actions, provider-managed Azure task versions and hosted runner labels are not treated as Git commit references. This is an offline advisory check, not a full shell or Groovy parser: external Dockerfiles, external scripts, CodeBuild project images, aliases, arbitrary command substitutions, package lockfiles and unknown command options are outside its coverage. Separate clone and checkout commands are not correlated. Registry packages and provider-managed tools have different integrity mechanisms and are not subject to Git SHA validation. Image output tags are not input dependencies.

Use standard Python warning filters with `workflowforge.PinningWarning` to manage warning visibility. WorkflowForge does not turn these warnings into errors; callers may opt into stricter behavior through Python's own warning settings.

## 📊 Pipeline Visualization (Automatic)

WorkflowForge automatically generates visual diagrams of your pipelines using **Graphviz**:

```bash
# Install Graphviz (one-time setup)
brew install graphviz          # macOS
sudo apt-get install graphviz  # Ubuntu
choco install graphviz         # Windows
```

```python
# Generate workflow with automatic diagram
workflow.save(".github/workflows/ci.yml", generate_diagram=True)
# Creates: ci.yml + CI_Pipeline_workflow.png

# Generate diagram separately
diagram_path = workflow.generate_diagram("png")
print(f"📊 Diagram saved: {diagram_path}")

# Multiple formats supported
workflow.generate_diagram("svg")  # Vector graphics
workflow.generate_diagram("pdf")  # PDF document
```

**Features:**

- ✅ **Automatic generation** - every pipeline gets a visual diagram
- ✅ **Multiple formats** - PNG, SVG, PDF, DOT
- ✅ **Smart fallback** - DOT files if Graphviz not installed
- ✅ **Platform-specific styling** - Azure DevOps (blue), GitHub (purple), Jenkins (orange), CodeBuild (toasted AWS yellow)
- ✅ **Comprehensive view** - shows triggers, jobs, dependencies, step counts

## 📖 Basic Usage

### GitHub Actions Usage

```python
from workflowforge import github_actions

# Create workflow using snake_case functions
workflow = github_actions.workflow(
    name="My Workflow", on=github_actions.on_push(branches=["main"])
)

# Create job
job = github_actions.job(runs_on="ubuntu-latest")
job.add_step(
    github_actions.action(
        "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", name="Checkout"
    )
)
job.add_step(github_actions.run("echo 'Hello World!'", name="Say Hello"))

# Add job to workflow
workflow.add_job("hello", job)

# Generate YAML
print(workflow.to_yaml())

# Save with documentation and diagram
workflow.save(
    ".github/workflows/hello.yml", generate_readme=True, generate_diagram=True
)
# Creates: hello.yml + hello_README.md + My_Workflow.png
```

### Reusable workflows

Use typed inputs, outputs and secrets with `on_workflow_call()` and invoke
the reusable workflow with `call_workflow()`. See the
[GitHub Actions parity inventory](docs/github-actions-parity.md) for examples,
supported features, security guidance and remaining gaps.

### Jenkins Pipeline Usage

```python
from workflowforge import jenkins_platform

# Create Jenkins pipeline using snake_case
pipeline = jenkins_platform.pipeline()
pipeline.set_agent(jenkins_platform.agent_docker("maven:3.9.3-eclipse-temurin-17"))

# Add stages
build_stage = jenkins_platform.stage("Build")
build_stage.add_step("sh 'mvn clean compile'")
pipeline.add_stage(build_stage)

# Generate Jenkinsfile with diagram
pipeline.save("Jenkinsfile", generate_diagram=True)
# Creates: Jenkinsfile + jenkins_pipeline.png
```

For typed agents, stage directives, sequential and parallel stages, matrix
axes and exclusions, and offline validation, see the
[Jenkins parity inventory](docs/jenkins-parity.md).

### AWS CodeBuild BuildSpec Usage

```python
from workflowforge import aws_codebuild

# Create BuildSpec using snake_case
spec = aws_codebuild.buildspec()

# Add environment
env = aws_codebuild.environment()
env.add_variable("JAVA_HOME", "/usr/lib/jvm/java-17-openjdk")
spec.set_env(env)

# Add build phase
build_phase = aws_codebuild.phase()
build_phase.add_command("mvn clean package")
spec.set_build_phase(build_phase)

# Set artifacts
artifacts_obj = aws_codebuild.artifacts(["target/*.jar"])
spec.set_artifacts(artifacts_obj)

# Generate buildspec.yml with documentation and diagram
spec.save("buildspec.yml", generate_readme=True, generate_diagram=True)
# Creates: buildspec.yml + buildspec_README.md + codebuild_spec.png
```

For batch list, graph, matrix and fanout models, secondary artifacts, typed
reports and proxy settings, see the [AWS CodeBuild parity reference](docs/codebuild-parity.md).

### Azure DevOps Usage

Generate a simple “hello” pipeline:

```python
from workflowforge import azure_devops as ado

pipeline = ado.hello_world_template_azure(
    name="Hello ADO",
    message="Hello Azure DevOps from WorkflowForge!",
)
pipeline.save("azure-pipelines.yml")
```

Or generate a Python matrix CI with caching across Ubuntu/Windows/macOS:

```python
from workflowforge import azure_devops as ado

pipeline = ado.python_ci_template_azure(
    python_versions=["3.13", "3.14", "3.15"],
    os_list=["ubuntu-latest", "windows-latest", "macOS-latest"],
    use_cache=True,
)
pipeline.save("azure-pipelines.yml")
```

Optionally, scan the emitted YAML with Checkov (if installed):

```python
from workflowforge import azure_devops as ado

pipeline = ado.python_ci_template_azure()
pipeline.save("azure-pipelines.yml", scan_with_checkov=True)
```

See also: `examples/azure_devops/python_ci_scan.py`.

## Modular Import Structure

WorkflowForge supports **platform-specific imports** with **snake_case naming** following Python conventions:

### Platform Modules

```python
# Import specific platforms
from workflowforge import github_actions, jenkins_platform, aws_codebuild, azure_devops

# Or use short aliases
from workflowforge import github_actions as gh
from workflowforge import jenkins_platform as jenkins
from workflowforge import aws_codebuild as cb
from workflowforge import azure_devops as ado
```

### Benefits

✅ **Platform separation** - Clear namespace for each platform
✅ **Snake case naming** - Follows Python PEP 8 conventions
✅ **IDE autocompletion** - Better IntelliSense support
✅ **Shorter code** - `gh.action()` vs `github_actions.action()`

## 🔧 Advanced Examples

### Build Matrix Workflow

```python
from workflowforge import github_actions as gh

job = gh.job(
    runs_on="ubuntu-latest",
    strategy=gh.strategy(
        matrix=gh.matrix(
            python_version=["3.13", "3.14", "3.15"],
            os=["ubuntu-latest", "windows-latest"],
        )
    ),
)
```

### Multiple Triggers

```python
from workflowforge import github_actions as gh

workflow = gh.workflow(
    name="CI/CD",
    on=[
        gh.on_push(branches=["main"]),
        gh.on_pull_request(branches=["main"]),
        gh.on_schedule("0 2 * * *"),  # Daily at 2 AM
    ],
)
```

### Jobs with Dependencies

```python
from workflowforge import github_actions as gh

test_job = gh.job(runs_on="ubuntu-latest")
deploy_job = gh.job(runs_on="ubuntu-latest")
deploy_job.needs = "test"

workflow = gh.workflow(name="CI/CD")
workflow.add_job("test", test_job)
workflow.add_job("deploy", deploy_job)
```

## 📚 Complete Documentation

### Platform Support

**GitHub Actions:**

- `on_push()`, `on_pull_request()`, `on_schedule()`, `on_workflow_dispatch()`
- `action()`, `run()` steps
- `secret()`, `variable()`, `github_context()` for credentials
- Build matrices, strategies, environments
- Optional Checkov scan: `workflow.save(path, scan_with_checkov=True)`

**Jenkins:**

- `pipeline()`, `stage()`, `agent_docker()`, `agent_any()`
- `jenkins_credential()`, `jenkins_env()`, `jenkins_param()`
- Shared libraries, parameters, post actions

**AWS CodeBuild:**

- `buildspec()`, `phase()`, `environment()`, `artifacts()`
- `codebuild_secret()`, `codebuild_parameter()`, `codebuild_env()`
- Runtime versions, caching, reports

**Azure DevOps:**

- `pipeline()`, `job()`, `strategy(matrix=...)`, `task()`, `script()`
- Build matrices, multi-OS matrix, and pip caching
- Hello world template
- Optional Checkov scan: `pipeline.save(path, scan_with_checkov=True)`

### Workflow documentation

- Template-generated README files for GitHub Actions, Jenkins and AWS CodeBuild.
- Generate separately with `generate_readme()` or alongside a pipeline with `save(..., generate_readme=True)`.

### Pipeline Visualization

- **Graphviz Integration**: Native diagram generation using DOT language
- **Multiple Formats**: PNG, SVG, PDF, DOT files
- **Platform Styling**: Color-coded diagrams (Azure DevOps: blue, GitHub: purple, Jenkins: orange, CodeBuild: toasted AWS yellow)
- **Smart Fallback**: DOT files if Graphviz not installed, images if available
- **Comprehensive View**: Shows triggers, jobs, dependencies, step counts, execution flow

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork the repository
1. Create a feature branch
1. Add tests
1. Submit a pull request

## 👨‍💻 Author & Maintainer

**Brainy Nimbus, LLC** - We love opensource! 💖

Website: [brainynimbus.io](https://brainynimbus.io)
Email: <info@brainynimbus.io>
GitHub: [@brainynimbus](https://github.com/brainynimbus)

## 📄 License

WorkflowForge is licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only). See [LICENSE](LICENSE) and [NOTICE](NOTICE) for details. Previously released versions retain their original license.

## 🔗 Links

**GitHub Actions:**

- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [Actions Marketplace](https://github.com/marketplace?type=actions)
- [Workflow Syntax](https://docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions)

**Jenkins:**

- [Jenkins Documentation](https://www.jenkins.io/doc/)
- [Pipeline Syntax](https://www.jenkins.io/doc/book/pipeline/syntax/)
- [Jenkins Plugins](https://plugins.jenkins.io/)

**AWS CodeBuild:**

- [CodeBuild Documentation](https://docs.aws.amazon.com/codebuild/)
- [BuildSpec Reference](https://docs.aws.amazon.com/codebuild/latest/userguide/build-spec-ref.html)
- [CodeBuild Samples](https://docs.aws.amazon.com/codebuild/latest/userguide/samples.html)

**Azure DevOps Pipelines:**

- [YAML schema reference](https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema)
- [Customize Python pipelines](https://learn.microsoft.com/en-us/azure/devops/pipelines/ecosystems/customize-python)

## Logging

WorkflowForge uses Python's standard logging library for operational messages.
By default, INFO, WARNING, ERROR and CRITICAL messages are emitted to stderr
using the library's own logger. DEBUG is disabled unless explicitly enabled.
The root logger is not modified and messages are not propagated to it by
default, avoiding duplicate output.

```text
[INFO] WorkflowForge: Workflow diagram saved: ci.png
[WARNING] WorkflowForge: Checkov not found; skipping scan.
```

Applications can change the library's log level:

```python
import logging

logging.getLogger("workflowforge").setLevel(logging.DEBUG)
```

To route WorkflowForge messages through the application's root logging
configuration instead, replace the default handler and enable propagation:

```python
import logging
import workflowforge

logger = logging.getLogger("workflowforge")
logger.handlers.clear()
logger.setLevel(logging.NOTSET)
logger.propagate = True
logging.basicConfig(level=logging.INFO)
```

Existing handlers configured for the WorkflowForge logger before importing the
package are preserved. Diagram creation is logged at INFO and skipped or
unsuccessful optional scans at WARNING. Library diagnostics are not written
directly to stdout.

## Python support policy

WorkflowForge officially supports the three most recent stable Python minor releases (N-2). The current supported versions are Python 3.13, 3.14, and 3.15. When a new stable minor release becomes available, the oldest supported minor version is retired in a subsequent WorkflowForge release. Pre-release Python versions are outside official support.

### Downstream CI migration

The default Python matrix in both CI templates now targets Python 3.13–3.15. This changes generated pipelines when callers omit `python_versions`. WorkflowForge's installation requirement is independent of the Python versions that downstream projects test. To retain existing coverage, explicitly pass your project's supported versions, for example:

```python
from workflowforge.templates import python_ci_template
from workflowforge.azure_devops import python_ci_template_azure

versions = ["3.11", "3.12", "3.13"]
python_ci_template(python_versions=versions)
python_ci_template_azure(python_versions=versions)
```

[coffee-badge]: https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=flat&logo=buymeacoffee&logoColor=black
[coffee-url]: https://buymeacoffee.com/kenkogeek
[docs-badge]: https://img.shields.io/badge/docs-WorkflowForge-blue?style=flat
[docs-url]: https://brainynimbus.github.io/workflowforge-website/
[license-badge]: https://img.shields.io/badge/License-AGPL--3.0-blue.svg
[license-url]: https://www.gnu.org/licenses/agpl-3.0.html
[maintained-badge]: https://img.shields.io/badge/maintained%20by-Brainy%20Nimbus-8A2BE2?style=flat
[maintained-url]: https://brainynimbus.io/
[pepy-badge]: https://static.pepy.tech/badge/workflowforge
[pepy-url]: https://pepy.tech/project/workflowforge
[precommit-badge]: https://results.pre-commit.ci/badge/github/brainynimbus/workflowforge/main.svg
[precommit-url]: https://results.pre-commit.ci/latest/github/brainynimbus/workflowforge/main
[pypi-badge]: https://badge.fury.io/py/workflowforge.svg
[pypi-url]: https://badge.fury.io/py/workflowforge
[python-versions-badge]: https://img.shields.io/badge/python-3.13%20%7C%203.14%20%7C%203.15-blue
[python-versions-url]: https://www.python.org/
[ruff-badge]: https://img.shields.io/badge/linting-ruff-46A3FF?logo=ruff&logoColor=white
[ruff-url]: https://github.com/astral-sh/ruff
[security-badge]: https://img.shields.io/badge/security-bandit-brightgreen?style=flat
[security-url]: https://bandit.readthedocs.io/
[testpypi-badge]: https://img.shields.io/badge/Test%20PyPI-published-green
[testpypi-url]: https://test.pypi.org/project/workflowforge/
[tests-badge]: https://github.com/brainynimbus/workflowforge/workflows/Publish%20WorkflowForge%20to%20PyPI/badge.svg
[tests-url]: https://github.com/brainynimbus/workflowforge/actions
