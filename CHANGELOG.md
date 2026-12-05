# Changelog

All notable changes to WorkflowForge will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- version list -->

## v2.1.0 (2026-11-29)

### Bug Fixes

- **jenkins**: Isolate matrix example output
    ([`f3952e4`](https://github.com/brainynimbus/workflowforge/commit/f3952e47c16454fa1ce7b1f69fc7e6937be28042))

### Features

- **azure-devops**: Expand typed pipeline parity
    ([`c28c746`](https://github.com/brainynimbus/workflowforge/commit/c28c7463efc63cd32f5c62e3d0802b9739ec8c7b))

- **jenkins**: Expand declarative pipeline parity
    ([`f94c75f`](https://github.com/brainynimbus/workflowforge/commit/f94c75fac2ac0a65836e302641837e2a949c9cad))

## v2.0.0 (2026-11-29)

### Bug Fixes

- **ci**: Provision markdown tooling and clarify Python matrix migration
    ([#11](https://github.com/brainynimbus/workflowforge/pull/11),
    [`3eabdd7`](https://github.com/brainynimbus/workflowforge/commit/3eabdd7f83fd311e908374818ab101ba29fd8544))

- **ci**: Serialize Markdown hooks and align formatting rules
    ([#11](https://github.com/brainynimbus/workflowforge/pull/11),
    [`3eabdd7`](https://github.com/brainynimbus/workflowforge/commit/3eabdd7f83fd311e908374818ab101ba29fd8544))

- **cli**: Clean newly imported standard-library-named helpers
    ([`82ef4b9`](https://github.com/brainynimbus/workflowforge/commit/82ef4b997613c7aade62adc18a80f83500a2255a))

- **cli**: Isolate helpers on source-local search paths
    ([`ccfd2d9`](https://github.com/brainynimbus/workflowforge/commit/ccfd2d96c0192c6e2c68be5575d616d59e3569c5))

- **cli**: Isolate source-local imports between pipeline definitions
    ([`1372ddf`](https://github.com/brainynimbus/workflowforge/commit/1372ddfe5f6cd52011fdb73917b4d6d2b05adefb))

- **cli**: Preserve dependencies outside source import roots
    ([`6a01e8c`](https://github.com/brainynimbus/workflowforge/commit/6a01e8c1b4cb2279fd789d09c4849c9aa9190968))

- **cli**: Preserve genuine imports by module origin
    ([`f248482`](https://github.com/brainynimbus/workflowforge/commit/f24848230a55561979944c3909ab000126e8f010))

- **codebuild**: Serialize legacy buildspec environment keys
    ([`a8fdd3b`](https://github.com/brainynimbus/workflowforge/commit/a8fdd3b55b7ed12395423cf3cba2034f5075f18d))

- **github-actions**: Support GitHub Models token permission
    ([`065bec6`](https://github.com/brainynimbus/workflowforge/commit/065bec66d09aeb16e18d024674416431d5e05854))

- **logging**: Enable operational messages by default
    ([#18](https://github.com/brainynimbus/workflowforge/pull/18),
    [`407bc98`](https://github.com/brainynimbus/workflowforge/commit/407bc989dbd36a974b67b0217f5bb6d8dcc4da03))

- **security**: Distinguish executable heredocs and pipeline references
    ([`3ab96ed`](https://github.com/brainynimbus/workflowforge/commit/3ab96edd11494fd0be5336ea3a4fc21d15a7d173))

- **security**: Harden dependencies and publishing workflows
    ([#11](https://github.com/brainynimbus/workflowforge/pull/11),
    [`3eabdd7`](https://github.com/brainynimbus/workflowforge/commit/3eabdd7f83fd311e908374818ab101ba29fd8544))

- **security**: Preserve multiline shell quote context
    ([`013bdbf`](https://github.com/brainynimbus/workflowforge/commit/013bdbf2d8cb2a31063e5ad542321da656f85e23))

- **security**: Preserve shell quoting for credential detection
    ([`9fd332d`](https://github.com/brainynimbus/workflowforge/commit/9fd332d90f4c4da4059cd70a0bf58b83fe62c2ba))

- **security**: Recognize runtime credential assignments
    ([`4bd4f8e`](https://github.com/brainynimbus/workflowforge/commit/4bd4f8e1f81b58c1d12f05d3bc556f15e7870535))

- **security**: Recognize shell heredoc boundaries
    ([`af99b5a`](https://github.com/brainynimbus/workflowforge/commit/af99b5a94ab5ceec5e557e95c38da88f6aaab539))

- **security**: Retain diagnostics from completed shell statements
    ([`a978b41`](https://github.com/brainynimbus/workflowforge/commit/a978b41bbf632c605b42e5ec35f3ad1aabf118ea))

### Chores

- **deps**: Update pinned GitHub Actions across workflows and templates
    ([#20](https://github.com/brainynimbus/workflowforge/pull/20),
    [`5612422`](https://github.com/brainynimbus/workflowforge/commit/5612422a0970ac2197063276602e3cfe79f6be30))

- **license**: Adopt AGPL-3.0-only
    ([`122fb19`](https://github.com/brainynimbus/workflowforge/commit/122fb1932ac2d8c36fc121510a878404977a503a))

### Code Style

- Organize imports and simplify source comments
    ([#18](https://github.com/brainynimbus/workflowforge/pull/18),
    [`407bc98`](https://github.com/brainynimbus/workflowforge/commit/407bc989dbd36a974b67b0217f5bb6d8dcc4da03))

### Continuous Integration

- **release**: Automate versioning and publishing
    ([`97fc0cc`](https://github.com/brainynimbus/workflowforge/commit/97fc0cc0adf5fe8de2ee6e7f3513f5b62e77381d))

### Documentation

- **cli**: Leave changelog generation to release automation
    ([`94336b0`](https://github.com/brainynimbus/workflowforge/commit/94336b09ea60667c4cde42ea212af5bebab8e620))

- **readme**: Add Buy Me a Coffee badge
    ([`106b6e7`](https://github.com/brainynimbus/workflowforge/commit/106b6e73730f291f032f81fd275bcc8af59b3f0c))

- **readme**: Add project logo and documentation badge
    ([`22ae901`](https://github.com/brainynimbus/workflowforge/commit/22ae901d1b1502cea1d1c94a5ecd5f7b97c42b4e))

- **readme**: Link official project website
    ([`3df34d7`](https://github.com/brainynimbus/workflowforge/commit/3df34d73046e026e8034397d77d85d7ac5628691))

### Features

- **cli**: Compile Python pipeline definitions without project environments
    ([`bd76e5b`](https://github.com/brainynimbus/workflowforge/commit/bd76e5b8ddaef1d0581a08679c82e6246095e18f))

- **codebuild**: Expand native buildspec and batch parity
    ([`ec053ff`](https://github.com/brainynimbus/workflowforge/commit/ec053ff17d3cf0c1f4d9bea0169f4951ecd2bfb8))

- **core**: Add ASCII branding and agent instructions
    ([`c7ffff1`](https://github.com/brainynimbus/workflowforge/commit/c7ffff1234be818fac9af510d52c27e1369bc040))

- **github-actions**: Expand native event trigger support
    ([`1fe73cb`](https://github.com/brainynimbus/workflowforge/commit/1fe73cbd0a960f1824110cfde54f89832b6f9a2c))

- **github-actions**: Support native expressions and execution controls
    ([`158a199`](https://github.com/brainynimbus/workflowforge/commit/158a19980cc321c9c4a16e4325a488c3ad01b005))

- **github-actions**: Support reusable workflows and execution controls
    ([`f22b67b`](https://github.com/brainynimbus/workflowforge/commit/f22b67b6df99f208d3a29ab6d1259d9921030940))

- **github-actions**: Support reusable workflows and execution controls
    ([`c0dc47a`](https://github.com/brainynimbus/workflowforge/commit/c0dc47a8cd35ff49b4eff8eba83a347fa725f421))

- **github-actions**: Support typed runner and container configuration
    ([`15ecd81`](https://github.com/brainynimbus/workflowforge/commit/15ecd81ab73dc01b522d4bc0b4286cf079e604ac))

- **security**: Add preventive pipeline diagnostics SEC001-SEC007
    ([`ec0cb8c`](https://github.com/brainynimbus/workflowforge/commit/ec0cb8c7a08756d553b598b7df7a1ba939699124))

- **security**: Persist pinning warnings in generated pipelines
    ([#19](https://github.com/brainynimbus/workflowforge/pull/19),
    [`922cfbe`](https://github.com/brainynimbus/workflowforge/commit/922cfbe7382cfcfe646b8085e05906ed93c915e4))

- **security**: Replace AI documentation with local templates and warn on mutable dependencies
    ([#17](https://github.com/brainynimbus/workflowforge/pull/17),
    [`494d7a6`](https://github.com/brainynimbus/workflowforge/commit/494d7a67a8b958efa5dc276157d404d714671c03))

- **validation**: Unify provider validation and strict compilation
    ([`ecd6d24`](https://github.com/brainynimbus/workflowforge/commit/ecd6d241003563bc884a3799f36d5e1d8a92b954))

### Refactoring

- **logging**: Use standard library loggers for operational messages
    ([#18](https://github.com/brainynimbus/workflowforge/pull/18),
    [`407bc98`](https://github.com/brainynimbus/workflowforge/commit/407bc989dbd36a974b67b0217f5bb6d8dcc4da03))

- **logging**: Use standard library logging for operational messages
    ([#18](https://github.com/brainynimbus/workflowforge/pull/18),
    [`407bc98`](https://github.com/brainynimbus/workflowforge/commit/407bc989dbd36a974b67b0217f5bb6d8dcc4da03))

### Testing

- **coverage**: Enforce ninety percent coverage across providers
    ([`8ad595b`](https://github.com/brainynimbus/workflowforge/commit/8ad595b469b56d58c6c4ad95535cd0c01b876fc7))

### Breaking Changes

- **release**: The unreleased changes since v1.1.3 remove AI documentation integration and the
    use_ai and ai_model arguments, and require Python 3.13 or newer. Record these previously merged
    changes at the release automation migration boundary.

## [1.1.3] - 2025-09-28

### Added

- GitHub Actions workflow validator recognises reusable workflows, modern job-level fields, and recently introduced trigger events to stay aligned with GitHub's schema.

### Fixed

- Template regression tests now assert expected matrix versions without tripping formatter inconsistencies across CI environments.

## [1.1.2] - 2025-08-30

### Changed

- README: update usage guide and examples; clarified AI docs and visualization sections
- Policy: reinforce English-only for code, docs, and commits

## [1.1.0] - 2025-08-29

### Added

- Azure DevOps YAML support (`workflowforge.azure_devops`): pipeline/job/steps/task modeling and YAML emitter
- Python CI template for Azure Pipelines with multi-OS matrix (Ubuntu/Windows/macOS) and pip caching via Cache@2
- Minimal Azure DevOps hello-world template and examples under `examples/azure_devops/`

### Changed

- Exported `azure_devops` from public API for `from workflowforge import azure_devops`
- Consistent YAML indentation for Azure Pipelines emitter to improve readability

### Security

- CI/CD remains on GitHub Actions with tag/version guard and idempotent PyPI/TestPyPI publishing (`skip-existing`)

## [1.0.0] - 2025-08-29

### Changed

- Promote project to stable release (1.0.0)
- Update classifiers to Production/Stable

### Fixed

- Correct GitHub Actions matrix variable references:
    - Use `matrix.python_version` instead of `matrix.python-version`
    - Use `matrix.node_version` instead of `matrix.node-version`
- Align examples and CI workflow with corrected matrix variable names

## [1.0b7] - 2025-08-27

### Changed

- Regenerated examples (python_matrix) and validated with yamllint
- Maintenance: version bump to 1.0b7

## [1.0b6] - 2025-08-27

### Changed

- Removed legacy references in docs and comments
- Cleaned egg-info artifacts from repo
- Ensured examples generate YAML/Jenkinsfile without lingering images

## [1.0b5] - 2024-12-19

### Added

- Complete mypy compliance with strict type checking (51 → 0 errors)
- Enterprise-grade type safety across all modules
- Enhanced type annotations for visualization, triggers, strategy, step modules
- Type guards for safe type checking in AI documentation
- Professional-grade code quality with comprehensive type validation

### Changed

- All modules now use proper dict[str, Any] typing for flexible data structures
- Enhanced IDE support with strict type annotations
- Improved code reliability through comprehensive type checking
- Elevated code quality to enterprise standards

### Fixed

- All mypy type errors resolved across entire codebase
- Proper return types and function annotations implemented
- Type assignment issues in codebuild.py resolved
- Enhanced type safety in templates.py with factory functions

## [1.0b4] - 2024-12-19

### Added

- TRUE dogfooding: WorkflowForge generates its own GitHub Actions workflows
- Professional CI/CD pipeline with Python 3.11, 3.12, 3.13 test matrix
- Security scanning integration with Bandit and Safety tools
- OIDC trusted publishing for PyPI deployment (no API tokens needed)
- Automated TestPyPI publishing on main branch merges
- Complete mypy compliance with strict type checking (51 → 0 errors)
- Type safety across all modules with proper annotations

### Changed

- Enhanced publish workflow with comprehensive quality checks
- Integrated security scanning into CI/CD pipeline
- Improved project automation with self-generated workflows
- Migrated all type annotations to strict mypy compliance
- Enhanced type safety with proper dict[str, Any] annotations

### Fixed

- Removed generated diagram artifacts to maintain clean repository
- Eliminated image pollution in project structure
- Fixed all mypy type errors across visualization, triggers, strategy, step modules
- Corrected return types and function annotations for complete type safety
- Resolved codebuild.py type assignment issues with proper dict typing

## [1.0b3] - 2024-12-19

### Added

- Strict mypy configuration with Pydantic plugin for enhanced type safety
- Professional quality badges in README (mypy, black, isort, ruamel.yaml)
- Comprehensive pre-commit hooks including yamllint for generated files
- GitHub Actions publish workflow with proper ruamel.yaml formatting

### Changed

- **BREAKING**: Migrated from PyYAML to ruamel.yaml for superior YAML generation
- **BREAKING**: Removed top-level import compatibility – use platform-specific modules only
- Translated all Spanish docstrings and comments to English for professional codebase
- Improved YAML formatting with precise indentation (mapping=2, sequence=4, offset=2)
- Enhanced code quality with flake8, black, and isort integration
- Streamlined module exports to platform-specific imports only

### Fixed

- All flake8 code style issues resolved (F541, E501, E712, E999)
- YAML validation now passes with proper indentation and formatting
- Boolean comparisons in tests simplified to Pythonic style
- Line length violations fixed across entire codebase
- Pre-commit hooks now pass successfully on all files

### Removed

- Top-level backwards compatibility imports from `__init__.py`
- Spanish language docstrings and comments
- PyYAML dependency in favor of ruamel.yaml
- npm-groovy-lint from pre-commit (simplified validation)

## [1.0b2] - 2024-12-18

### Added

- Initial release with GitHub Actions, Jenkins, and AWS CodeBuild support
- Pydantic-based models for type safety and validation
- AI-powered documentation generation with Ollama
- Pipeline visualization with Graphviz
- Comprehensive examples and templates
- Pre-commit hooks for code quality

### Features

- Platform-specific modules: github_actions, jenkins_platform, aws_codebuild
- Type-safe pipeline generation with IDE autocompletion
- YAML/Groovy output with validation
- Modular architecture with clean API design

## [1.1.1] - 2025-08-30

### Changed

- Version bump for TestPyPI publication and minor documentation/tooling updates
