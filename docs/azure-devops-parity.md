# Azure Pipelines YAML parity

## Scope and measurement

This inventory measures typed offline authoring and native YAML serialization
against the [Azure Pipelines YAML schema](https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/?view=azure-pipelines)
and the [resource authoring guide](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/resources?view=azure-devops),
reviewed on 2026-11-29. Each row is a configuration capability. Covered means
there is a structured public API and native serialization evidence for the
listed scope. Partial rows do not count toward the numerator. This is not a
claim of exhaustive server-side schema validation, task catalog coverage,
or successful execution on a live Azure DevOps organization.

## Capability inventory

Evidence abbreviations: **P** = tests/test_azure_parity.py;
**D** = tests/test_azure_deployment.py; **R** = tests/test_azure_resources.py.
Test names omit the test\_ prefix.

| ID  | Native capability                                          | Status  | Implementation and test evidence                                                                                          |
| --- | ---------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------- |
| A01 | Run names and commit-message suffix                        | Covered | ADOPipeline; P: pipeline_triggers_and_schedule                                                                            |
| A02 | CI triggers with branch, path and tag filters and batching | Covered | ADOCITrigger; P: pipeline_triggers_and_schedule                                                                           |
| A03 | PR triggers with cancellation, draft and filters           | Covered | ADOPRTrigger; P: pipeline_triggers_and_schedule                                                                           |
| A04 | Scheduled triggers with filters, always and batch          | Covered | ADOSchedule; P: pipeline_triggers_and_schedule                                                                            |
| A05 | Root job-list layout                                       | Covered | ADOPipeline.jobs; P: execution_strategies                                                                                 |
| A06 | Root step-list layout                                      | Covered | ADOPipeline.steps; P: native_step_shortcuts_and_controls                                                                  |
| A07 | Multi-stage layout and stage dependencies                  | Covered | ADOStage; P: stage_job_controls_and_pool_inheritance; R: stage_dependencies_and_templates                                 |
| A08 | Extends template with parameter bindings                   | Covered | ADOTemplate; P: parameters_variables_and_extends                                                                          |
| A09 | Stage, job, step and variable template references          | Covered | ADOTemplate; R: stage_dependencies_and_templates; P: parameters_variables_and_extends, native_step_shortcuts_and_controls |
| A10 | Variable mappings and read-only variable declarations      | Covered | ADOVariables; P: parameters_variables_and_extends, stage_job_controls_and_pool_inheritance                                |
| A11 | Variable group references                                  | Covered | ADOVariableGroup; P: parameters_variables_and_extends                                                                     |
| A12 | Scalar parameter declarations, defaults and allowed values | Covered | ADOParameter; P: parameters_variables_and_extends                                                                         |
| A13 | Structured parameter values and templateContext            | Partial | Native values can be passed, but nested objects and template-specific shapes are not fully typed or statically checked    |
| A14 | Hosted images, named and inherited pools                   | Covered | ADOPool, ADOJob; P: stage_job_controls_and_pool_inheritance                                                               |
| A15 | Self-hosted agent demands                                  | Covered | ADOPool.demands; P: stage_job_controls_and_pool_inheritance                                                               |
| A16 | Stage lock, manual trigger and skip controls               | Covered | ADOStage; P: stage_job_controls_and_pool_inheritance                                                                      |
| A17 | Job dependencies and conditions                            | Covered | ADOJob; P: stage_job_controls_and_pool_inheritance; R: unknown_dependency_and_duplicate_variables                         |
| A18 | Job timeouts and continue-on-error                         | Covered | ADOJob; P: stage_job_controls_and_pool_inheritance                                                                        |
| A19 | Workspace cleanup and resource uses                        | Covered | ADOWorkspace, ADOJobUses; P: stage_job_controls_and_pool_inheritance                                                      |
| A20 | Static job matrix and maximum parallelism                  | Covered | ADOStrategy; P: execution_strategies; R: invalid_matrix_controls                                                          |
| A21 | Runtime expression matrix and parallel job count           | Covered | ADOStrategy; P: execution_strategies                                                                                      |
| A22 | Task invocation and shared step controls                   | Covered | ADOTaskStep; P: native_step_shortcuts_and_controls                                                                        |
| A23 | Command-line, Bash and PowerShell shortcuts                | Covered | ADOScriptStep, ADOBashStep, ADOPwshStep, ADOPowerShellStep; P: native_step_shortcuts_and_controls                         |
| A24 | Checkout options including shallow, sparse and submodules  | Covered | ADOCheckoutStep; P: native_step_shortcuts_and_controls                                                                    |
| A25 | Publish and download pipeline artifacts                    | Covered | ADOPublishStep, ADODownloadStep; P: native_step_shortcuts_and_controls                                                    |
| A26 | Download external builds and packages                      | Covered | ADODownloadBuildStep, ADOGetPackageStep; P: native_container_and_external_artifact_controls; R: native_resources          |
| A27 | Review-app step                                            | Covered | ADOReviewAppStep; P: native_step_shortcuts_and_controls                                                                   |
| A28 | Step target, command and variable restrictions             | Covered | ADOStepTarget; P: native_step_shortcuts_and_controls                                                                      |
| A29 | Job and service containers with aliases and image options  | Covered | ADOContainer; R: native_resources, resource_image_and_script_warnings; P: native_container_and_external_artifact_controls |
| A30 | Deployment environment and resource selectors              | Covered | ADOEnvironment, ADODeployment; D: lifecycle_and_environment                                                               |
| A31 | Run-once deployment strategy                               | Covered | ADORunOnce; D: native_deployment_strategies                                                                               |
| A32 | Rolling deployment strategy                                | Covered | ADORolling; D: native_deployment_strategies, invalid_rolling_batch, rolling_requires_virtual_machines                     |
| A33 | Canary deployment strategy                                 | Covered | ADOCanary; D: native_deployment_strategies, invalid_canary_increments                                                     |
| A34 | Deployment lifecycle and success/failure hooks             | Covered | ADOLifecycleHook, ADODeploymentOutcome; D: lifecycle_and_environment, nested_security_and_pinning                         |
| A35 | Repository resources and trigger restrictions              | Covered | ADORepositoryResource; R: native_resources, bad_resources                                                                 |
| A36 | Pipeline resources and completion filters                  | Covered | ADOPipelineResource; R: native_resources                                                                                  |
| A37 | Generic container resources and mount controls             | Covered | ADOContainerResource; R: native_resources; P: native_container_and_external_artifact_controls                             |
| A38 | ACR resources and image-tag event triggers                 | Partial | Typed declarations and native output supported; event-resolved image identity and registry acceptance not verified        |
| A39 | External build, package and webhook resources              | Covered | ADOBuildResource, ADOPackageResource, ADOWebhookResource; R: native_resources, bad_resources                              |
| A40 | Compile-time conditional and iterative YAML insertion      | Partial | Expression values and references supported, but no typed if/each/insert AST                                               |

**Result: 37 covered of 40 capabilities (92.5%).** Partial capabilities are
excluded from the numerator. Coverage refers to the scoped inventory above,
not to every field or every possible Azure Pipelines configuration.

## Authoring example

See [deployment example](../examples/azure_devops/deployment/staged_deployment.py).
Use concrete models to preserve native step discriminator ordering and explicit
false, zero and empty dependency lists. The legacy job factory defaults to
ubuntu-latest; pass vm_image=None to inherit a pool explicitly, or use ADOJob
without an explicit VM image in a pipeline or stage with a pool.

The validator detects selected structural errors, including conflicting
layouts/strategies, invalid identifiers, duplicate identifiers, known
dependency cycles, invalid rolling batch sizes and invalid canary increments.
Security and pinning checks inspect concrete stages, jobs, deployment hooks,
inline scripts, container settings and resource definitions. Strict save
rejects errors and warnings before writing. The checks do not evaluate remote
templates, runtime expressions or arbitrary script semantics.

Azure DevOps organization administration, environment approvals and checks,
service connection authorization, variable-group contents, resource
provisioning, task-specific input schemas, and hosted-agent availability are
outside the YAML authoring inventory. No live tenant preview, pipeline
execution, or deployment was performed.

## Local verification evidence

The complete test matrix was executed on 2026-11-29 with isolated, locked
development environments and branch coverage enabled. The tested Git tree
before adding this evidence was
`83734889f96cca5c402472a4626d24b041c69f3c`.

| Python  | Tests passed | Total coverage | Mypy | Compiled examples |
| ------- | -----------: | -------------: | ---- | ----------------: |
| 3.13.18 |          812 |         97.16% | Pass |                11 |
| 3.14.10 |          812 |         97.15% | Pass |                11 |
| 3.15.2  |          812 |         97.15% | Pass |                11 |

All three environments reported 97% coverage for azure_devops.py and 100%
for both azure_structure.py and azure_validation.py (rounded to whole
percentages by coverage.py). All 37 source files passed mypy. Each test run
reported two warnings and no failures. All nine pre-commit hooks, Black, Ruff,
Isort and Flake8 passed. Bandit reported no issues; pip-audit and npm audit
reported no known vulnerabilities. The wheel and source distribution built
successfully and passed Twine validation. Dependency audits are point-in-time
checks, not a guarantee of absence of vulnerabilities.

Independent review and live Azure DevOps acceptance are separate gates;
local verification alone does not establish either.
