# Contributing to WorkflowForge

We welcome contributions that improve WorkflowForge's developer experience, platform support, and documentation. This guide explains how to get started, follow our coding conventions, and submit high-quality pull requests.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [Coding Standards](#coding-standards)
- [Testing Requirements](#testing-requirements)
- [Pull Request Checklist](#pull-request-checklist)
- [Release Process](#release-process)

## Code of Conduct

Participation in this project is governed by the [Code of Conduct](CODE_OF_CONDUCT.md). Please read it carefully and report any concerns at once.

## Getting Started

- Fork the repository and clone your fork.
- Create and activate a Python 3.13+ virtual environment:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    ```
- Install Node.js 22 or newer with npm for Markdown linting. The hook installs the locked npm dependencies automatically.
- Install development dependencies:
    ```bash
    pip install -e .[dev]
    pre-commit install
    ```

## Development Workflow

- Use feature branches named after the work you are doing (e.g., `feature/github-actions-schedules`).
- Keep commits small, focused, and rebased on the latest `main` branch.
- Follow the Conventional Commit format **with mandatory scopes**. Examples:
    - `feat(github-actions): support reusable workflows`
    - `fix(templates): correct matrix variable references`
    - `docs(readme): clarify setup instructions`
- Open a pull request for your branch and fully complete the pull request template before requesting review.

## Coding Standards

- **Formatting**: Use `black` (line length 88) and `isort` with the `black` profile.
- **Linting**: Run `flake8`, `ruff format`, and `ruff check` if available.
- **Typing**: Enforce `mypy --install-types --non-interactive src/`.
- **Security**: Execute `bandit -r src/` and `safety check --ignore-unpinned-requirements` for dependency audits.
- **Documentation**: Keep docstrings in English and favour concise, explanatory comments when needed.

## Testing Requirements

Before opening a pull request, ensure the following pass locally:

```bash
black --check src/ tests/
isort --check-only src/ tests/
flake8 src/ tests/ examples/
mypy --install-types --non-interactive src/
pytest tests/ --cov=workflowforge --cov-branch --cov-fail-under=90 --cov-report=xml
bandit -r src/
safety check --ignore-unpinned-requirements
python -m build
python -m twine check dist/*
```

Execute the runnable examples under `examples/` relevant to your change, especially when modifying templates or generators.

## Pull Request Checklist

Include the completed pull request template to help reviewers understand scope and validation. Double-check that:

- [ ] The branch merges cleanly into `main`.
- [ ] All CI checks pass.
- [ ] Tests and linters were executed as listed above.
- [ ] Documentation (README and examples) was updated when behaviour changes.
- [ ] Commits follow `type(scope): description`.

## Release Process

Do not edit `CHANGELOG.md` or package version fields manually. Python Semantic Release derives versions from Conventional Commits (`fix` and `perf`: patch; `feat`: minor; breaking changes: major). Preserve breaking-change markers in squash-merge commit messages.

Maintainers dispatch `Publish WorkflowForge to PyPI` on `main` and select `pypi` to release. The workflow runs tests and security checks, updates both version fields and the lockfile, generates the changelog, creates the release commit and tag, and publishes the tagged package through PyPI trusted publishing. If no new version is due, it retries publication of the last tag. Select `testpypi` to publish a uniquely versioned preview without creating Git tags or releases.

To inspect the next version locally on `main` without changing files or publishing:

```bash
uv sync --locked --extra dev
uv run --no-sync semantic-release --noop version --print
```

The existing PyPI and TestPyPI environments must authorize the workflow through trusted publishing. A branch or environment policy that prevents the workflow token from pushing the release commit will need a maintainer-approved adjustment.

Thank you for helping make WorkflowForge better!
