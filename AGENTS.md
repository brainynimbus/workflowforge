# WorkflowForge agent instructions

Read this file, the relevant provider code, tests, and CONTRIBUTING.md before
changing the repository. Follow the repository's existing contracts and the
user's explicit scope.

## Required engineering workflow

1. Research the current official provider documentation before designing or
    changing a feature. Record the relevant URLs and supported syntax in the
    implementation notes or provider coverage matrix. Prefer upstream references
    over third-party examples; do not invent undocumented syntax.
1. Analyze the existing models, serializers, CLI, validation, security
    diagnostics, documentation, and tests. Identify compatibility constraints
    and gaps before writing code.
1. Implement the smallest coherent, typed solution. Support native provider
    semantics rather than merely accepting arbitrary configuration dictionaries.
1. Add positive, negative, and regression tests. Exercise the public API,
    native output, strict validation, and relevant examples.
1. Perform a separate senior engineering review of the complete diff against
    the official specification. Check correctness, edge cases, compatibility,
    security, maintainability, test evidence, and documentation. Resolve findings
    and repeat relevant checks before committing. Distinguish local review from
    an independently obtained external review.
1. Commit reviewed, tested changes using scoped Conventional Commits. Report
    actual test results, remaining gaps, and any unverified provider behavior.
    Do not merge branches, publish packages, or create releases without explicit
    authorization.

## Provider references and parity

- [AWS CodeBuild buildspec](https://docs.aws.amazon.com/codebuild/latest/userguide/build-spec-ref.html)
    and [batch buildspec](https://docs.aws.amazon.com/codebuild/latest/userguide/batch-build-buildspec.html).
- [GitHub Actions workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax).
- [Jenkins Declarative Pipeline syntax](https://www.jenkins.io/doc/book/pipeline/syntax/).
- [Azure Pipelines YAML schema](https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/).

Maintain a separate branch and PR for each provider. Measure feature parity
against a named, explicit inventory of native configuration capabilities with
evidence for each supported item. Target at least 90% per provider; do not
confuse feature parity with test coverage or count an untyped escape hatch as
full typed support. Document exclusions (for example, provisioning APIs,
arbitrary scripted Groovy, and third-party plugins or tasks), limitations, and
provider acceptance that has not been verified against a live service.

## Architecture and security

- Keep Python definitions as the source of truth. Preserve deterministic native
    output and the common generated-file ASCII header.
- Use explicit Pydantic models and type annotations, with snake_case Python API
    names and exact provider-native serialization keys. Preserve existing public
    APIs and meaningful false, zero, and empty values where the provider allows them.
- Do not silently discard valid user configuration or change provider semantics.
    Use the common structured validation contract for offline checks. Strict CLI
    compilation and strict saves must reject errors and warnings before writing.
- Integrate new executable fields, secret-bearing settings, image references,
    and nested structures with preventive security and dependency-pinning checks.
    Keep diagnostics safe: do not emit secret values, execute generated commands,
    or make network requests during serialization or validation.
- Compile only trusted Python source; the CLI is not a sandbox.
- Prefer the existing dependencies and architecture. Keep changes focused and
    avoid unrelated refactors, generated diagrams, or dependency churn.

## Quality gates

- Support only the latest three stable Python minor versions (rolling N-2);
    currently 3.13, 3.14, and 3.15.
- English only: code identifiers, comments, docstrings, messages, logs, tests,
    examples, documentation, commits, PRs, and review findings. Translate legacy
    Spanish text when touching it. Keep imports grouped and sorted. Follow Black,
    isort, Ruff, and mypy conventions.
- Sync the locked development environment for each supported Python version
    before testing. Run the full test suite with branch coverage of at least 90%,
    mypy, and all pre-commit hooks. Do not weaken tests, disable checks, or exclude
    production code to meet the threshold.
- Run relevant example compilation and compare output to the native syntax.
    Keep examples and README documentation consistent with the public API.
- Follow CONTRIBUTING.md for additional lint, security, build, and packaging
    checks. Record failures and blockers rather than claiming a pass.

```bash
uv sync --locked --extra dev --python 3.13
uv run --no-sync pytest tests/ --cov=workflowforge --cov-branch --cov-fail-under=90
uv run --no-sync mypy src/
uv run --no-sync pre-commit run --all-files
```

Repeat the test and type-check commands with isolated, synchronized environments
for the other supported Python versions. Use semantic release to manage package
versions and CHANGELOG.md; never edit them manually.
