# Jenkins Declarative Pipeline parity

## Scope and measurement

This inventory measures typed offline authoring and native Jenkinsfile
serialization against the [official Declarative Pipeline syntax reference](https://www.jenkins.io/doc/book/pipeline/syntax/),
retrieved on 2026-11-29. A covered row has a structured public API and native
serialization evidence. Partial rows do not count toward the numerator.
The inventory measures configuration capabilities, not test coverage or
all combinations of plugins and runtime behavior.

Controller administration, plugin installation, credentials provisioning,
arbitrary Scripted Pipeline, and the catalog of third-party steps and options
are outside this inventory. The legacy string-based steps and options remain
available; arbitrary Groovy is not statically validated or counted as typed
support. The library does not execute generated pipelines or resolve resources.

## Capability inventory

Test evidence refers to tests in `tests/test_jenkins_parity.py` unless
otherwise specified. The names in the last column omit the `test_` prefix.

| ID  | Native capability                                                                    | Status  | Test evidence                                                                                         |
| --- | ------------------------------------------------------------------------------------ | ------- | ----------------------------------------------------------------------------------------------------- |
| J01 | Pipeline-level any agent                                                             | Covered | native_agents                                                                                         |
| J02 | No global agent                                                                      | Covered | native_agents                                                                                         |
| J03 | Agent label and label expressions                                                    | Covered | test_jenkins.py, native_agents                                                                        |
| J04 | Node agent and custom workspace                                                      | Covered | native_agents                                                                                         |
| J05 | Docker agent image, label, args and registry options                                 | Covered | native_agents, stage_directives                                                                       |
| J06 | Dockerfile agent, build context and arguments                                        | Covered | native_agents                                                                                         |
| J07 | Kubernetes pod agent                                                                 | Partial | native_agents; external pod files and inline pod policy not validated                                 |
| J08 | Per-stage agent and reuseNode                                                        | Covered | stage_directives, invalid_agents                                                                      |
| J09 | Sequential stage groups                                                              | Covered | matrix_parallel_and_sequential_stages                                                                 |
| J10 | Parallel stage groups                                                                | Covered | matrix_parallel_and_sequential_stages                                                                 |
| J11 | Stage body exclusivity and nesting limits                                            | Covered | invalid_stages                                                                                        |
| J12 | Matrix axes                                                                          | Covered | matrix_parallel_and_sequential_stages, invalid_matrix                                                 |
| J13 | Matrix exclusions with values                                                        | Covered | matrix_parallel_and_sequential_stages, invalid_matrix                                                 |
| J14 | Matrix exclusions with notValues                                                     | Covered | matrix_parallel_and_sequential_stages, invalid_matrix                                                 |
| J15 | Per-cell directives                                                                  | Partial | Static directives supported; runtime interpolated values not typed                                    |
| J16 | failFast on parallel and matrix stages                                               | Covered | matrix_parallel_and_sequential_stages, invalid_stages                                                 |
| J17 | Global and stage environment literals                                                | Covered | test_jenkins.py, stage_directives                                                                     |
| J18 | Credential references in environment                                                 | Covered | stage_directives, nested_security_and_pinning_strict                                                  |
| J19 | Pipeline and stage post conditions                                                   | Covered | stage_directives, invalid_stages, test_provider_options.py                                            |
| J20 | Build and artifact retention                                                         | Covered | pipeline_options_and_triggers                                                                         |
| J21 | Checkout subdirectory and skipDefaultCheckout                                        | Covered | pipeline_options_and_triggers                                                                         |
| J22 | Concurrency and abortPrevious                                                        | Covered | pipeline_options_and_triggers, invalid_options                                                        |
| J23 | Resume and restart-from-stage controls                                               | Covered | pipeline_options_and_triggers                                                                         |
| J24 | Container per stage                                                                  | Covered | pipeline_options_and_triggers                                                                         |
| J25 | Branch indexing trigger override                                                     | Covered | pipeline_options_and_triggers                                                                         |
| J26 | Stash preservation                                                                   | Covered | pipeline_options_and_triggers, invalid_options                                                        |
| J27 | Quiet period and retries                                                             | Covered | pipeline_options_and_triggers, invalid_options                                                        |
| J28 | Timeout and units                                                                    | Covered | pipeline_options_and_triggers, stage_directives                                                       |
| J29 | Timestamps and skipStagesAfterUnstable                                               | Covered | pipeline_options_and_triggers                                                                         |
| J30 | Global parallel fail-fast option                                                     | Covered | pipeline_options_and_triggers                                                                         |
| J31 | String, text and boolean parameters                                                  | Covered | parameters                                                                                            |
| J32 | Choice and password parameters                                                       | Covered | parameters, nested_security_and_pinning_strict                                                        |
| J33 | Cron trigger                                                                         | Covered | pipeline_options_and_triggers                                                                         |
| J34 | SCM polling trigger                                                                  | Covered | pipeline_options_and_triggers                                                                         |
| J35 | Upstream trigger                                                                     | Covered | pipeline_options_and_triggers                                                                         |
| J36 | Global and stage tool selection                                                      | Covered | stage_directives, test_provider_options.py                                                            |
| J37 | Stage input and approval parameters                                                  | Covered | stage_directives, invalid_stages                                                                      |
| J38 | Branch, tag, changelog, changeset, changeRequest, environment and trigger conditions | Covered | conditions, stage_directives                                                                          |
| J39 | Composite when and evaluation ordering                                               | Covered | stage_directives, conditions                                                                          |
| J40 | General runtime Groovy expressions and typed executable steps                        | Partial | Literal equals and raw expression/step bodies supported, but no complete typed expression or step AST |

**37 of 40 covered (92.5%); three partial.** This is an offline configuration
inventory, not a claim that all Jenkins plugins or Jenkins controller
validation rules are implemented.

## Native output and compatibility

Use `JenkinsPipeline`, `JenkinsStage`, `JenkinsAgent`, `JenkinsOptions`,
`JenkinsTriggers`, `JenkinsParameter`, `JenkinsWhen`, `JenkinsInput` and
`JenkinsMatrix` through `workflowforge.jenkins_platform`. The
[declarative matrix example](../examples/jenkins/matrix/declarative_matrix.py) combines
matrix stages, triggers and an approval. Existing factory functions and
string steps are retained. Legacy parallel mapping keys remain the native
stage names, now emitted as declarative stage blocks. A pipeline description
is emitted as a comment because it is not a native declarative directive.

Strict saves and CLI compilation reject reported errors and warnings
before writing output. Literal Docker agents and recognized commands are
checked for mutable references, and nested environments, password parameters,
Docker arguments and commands are scanned for known security risks.
Neither Groovy evaluation nor controller-side plugin validation is performed.
Kubernetes YAML, Dockerfiles, external shared libraries, and arbitrary
Groovy/plugin code must be reviewed separately. No live Jenkins controller
or native linter acceptance has been verified.

## Verification

The full suite ran with branch coverage on the three supported Python
versions, using locked dependencies and isolated environments. The tests
include positive native output assertions, negative structural checks and
strict-save regressions. See the PR for exact results and independent review.
