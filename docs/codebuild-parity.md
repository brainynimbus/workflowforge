# AWS CodeBuild buildspec parity

## Scope and measurement

The inventory measures typed offline authoring and native YAML serialization
against the [AWS buildspec reference](https://docs.aws.amazon.com/codebuild/latest/userguide/build-spec-ref.html)
and [batch buildspec reference](https://docs.aws.amazon.com/codebuild/latest/userguide/batch-build-buildspec.html),
retrieved on 2026-11-29. Each row describes a distinct configuration capability,
not an individual test. A covered item has a typed public API and native output
assertions. Partial items do not count toward the covered total. Offline
validation checks selected structural constraints; it is not a complete
implementation of the AWS service-side validator.

Project provisioning, IAM, webhook configuration, build orchestration APIs,
project-level artifact definitions, service quotas, and external shell commands
are outside the buildspec authoring inventory. No live CodeBuild build or
AWS resource creation was performed.

## Capability inventory

Evidence abbreviations:

- **Base:** `tests/test_codebuild.py` and `test_codebuild_full_configuration`
    in `tests/test_provider_options.py`.
- **Parity:** `tests/test_codebuild_parity.py`, with test names listed below.
- **Validation:** `tests/test_pipeline_validation.py`.

| ID   | Native capability                                       | Status  | Implementation and test evidence                                                                                                                                                                                 |
| ---- | ------------------------------------------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CB01 | Buildspec versions 0.1 and 0.2                          | Partial | Native 0.2 and documented legacy environment keys are tested; historical artifacts.type and all 0.1 combinations are not certified; Parity: native_version_environment, version_schema_rejects_wrong_environment |
| CB02 | Global run-as                                           | Covered | BuildSpec.run_as; Base                                                                                                                                                                                           |
| CB03 | Shell selection                                         | Covered | BuildEnvironment.shell; Parity: shells_and_cache_save                                                                                                                                                            |
| CB04 | Plain environment variables                             | Covered | BuildEnvironment.variables; Base                                                                                                                                                                                 |
| CB05 | Parameter Store references                              | Covered | BuildEnvironment.parameter_store; Base                                                                                                                                                                           |
| CB06 | Secrets Manager references                              | Covered | BuildEnvironment.secrets_manager; Base                                                                                                                                                                           |
| CB07 | Exported variables                                      | Covered | BuildEnvironment.exported_variables; Base                                                                                                                                                                        |
| CB08 | Git credential helper                                   | Covered | BuildEnvironment.git_credential_helper; Base and Parity: shells_and_cache_save                                                                                                                                   |
| CB09 | Explicit proxy artifact upload                          | Covered | BuildProxy.upload_artifacts; Parity: secondary_artifacts_proxy_and_legacy_reports                                                                                                                                |
| CB10 | Explicit proxy logs                                     | Covered | BuildProxy.logs; Parity: secondary_artifacts_proxy_and_legacy_reports                                                                                                                                            |
| CB11 | Four native build phases and commands                   | Covered | BuildSpec and BuildPhase; Base and Parity: explicit_empty_phase_is_not_dropped                                                                                                                                   |
| CB12 | Phase-level run-as                                      | Covered | BuildPhase.run_as; Base                                                                                                                                                                                          |
| CB13 | Failure action and retry configuration                  | Covered | BuildPhase.on_failure; Parity: failure_actions and invalid_failure_actions                                                                                                                                       |
| CB14 | Runtime selection, including install without commands   | Covered | BuildPhase.runtime_versions; Parity: install_runtime_only and invalid_runtime_versions; numeric versions can be expressed as strings                                                                             |
| CB15 | Finally commands                                        | Covered | BuildPhase.finally_commands; Base and Validation                                                                                                                                                                 |
| CB16 | Report group name, ARN and environment reference        | Covered | BuildSpec.add_report; Parity: secondary_artifacts_proxy_and_legacy_reports                                                                                                                                       |
| CB17 | Report files and base directory                         | Covered | BuildReport; Parity: reports_formats and invalid_legacy_report                                                                                                                                                   |
| CB18 | Report path flattening                                  | Covered | BuildReport.discard_paths; Parity: reports_formats and legacy reports                                                                                                                                            |
| CB19 | Test and coverage report formats                        | Covered | BuildReport.file_format; Parity: reports_formats (all ten documented formats)                                                                                                                                    |
| CB20 | Primary artifact files and name                         | Covered | BuildArtifacts; Base                                                                                                                                                                                             |
| CB21 | Primary artifact base directory and path flattening     | Covered | BuildArtifact; Base                                                                                                                                                                                              |
| CB22 | Artifact exclusions and symlink preservation            | Covered | BuildArtifact; Base                                                                                                                                                                                              |
| CB23 | Artifact S3 prefix                                      | Covered | BuildArtifact.s3_prefix; Base                                                                                                                                                                                    |
| CB24 | Named secondary artifact definitions                    | Covered | BuildArtifacts.add_secondary; Parity: secondary_artifacts_proxy_and_legacy_reports                                                                                                                               |
| CB25 | Cache paths                                             | Covered | BuildCache.paths; Base and Parity: explicit_empty_cache_is_not_dropped                                                                                                                                           |
| CB26 | Cache key and fallback keys                             | Covered | BuildCache; Base and Parity: base_configuration_validation                                                                                                                                                       |
| CB27 | Cache restore/save actions                              | Covered | BuildCache.action; Base and Parity: shells_and_cache_save                                                                                                                                                        |
| CB28 | Batch fast-fail                                         | Covered | BuildBatch.fast_fail; Parity: batch_list_native_and_strict_save and graph_and_matrix_and_fanout                                                                                                                  |
| CB29 | Parallel build list and task identifiers                | Covered | BatchTask; Parity: batch_list_native_and_strict_save and invalid_batch_strict_save                                                                                                                               |
| CB30 | Build graph and task dependencies                       | Covered | BatchGraphTask; Parity: graph_and_matrix_and_fanout and invalid_batch_strict_save                                                                                                                                |
| CB31 | Per-task alternate buildspec                            | Covered | BatchTask.buildspec; Parity: batch_list_native_and_strict_save                                                                                                                                                   |
| CB32 | Task debug session and ignore-failure                   | Covered | BatchTask; Parity: batch_list_native_and_strict_save                                                                                                                                                             |
| CB33 | Task compute type, fleet, image and environment type    | Covered | BatchEnvironment; Parity: batch_list_native_and_strict_save and invalid_batch_strict_save                                                                                                                        |
| CB34 | Task privilege and environment overrides                | Covered | BatchEnvironment; Parity: batch_list_native_and_strict_save and batch_security_and_pinning                                                                                                                       |
| CB35 | Matrix static settings                                  | Covered | BatchMatrixStatic; Parity: graph_and_matrix_and_fanout                                                                                                                                                           |
| CB36 | Matrix buildspec and environment axes                   | Covered | BatchMatrixDynamic; Parity: graph_and_matrix_and_fanout and invalid_batch_strict_save                                                                                                                            |
| CB37 | Fanout parallelism and ignore-failure                   | Covered | BatchFanout; Parity: graph_and_matrix_and_fanout and typed_rejections                                                                                                                                            |
| CB38 | Environment-type-specific failure/runtime compatibility | Partial | Native values are emitted; project image, compute mode and runtime compatibility are not resolved                                                                                                                |
| CB39 | Secondary artifact cross-project contract               | Partial | Native definitions and files validated; matching project artifact identifiers is not verified                                                                                                                    |
| CB40 | Alternate buildspec contract across files               | Missing | Paths are serialized but the referenced buildspecs are not opened or validated                                                                                                                                   |

The conservative inventory contains 36 covered capabilities out of 40
(90%), with three partial and one missing. This accounts for incomplete
historical version 0.1 coverage as well as cross-field and cross-resource
compatibility checks. The percentage does not measure execution coverage.

## Usage

See [the batch graph example](../examples/codebuild/batch/batch_graph.py). The typed
models are exposed through `workflowforge.aws_codebuild`.

```python
from workflowforge import aws_codebuild as cb

spec = cb.buildspec().set_build_phase(cb.phase().add_command("echo build"))
spec.set_batch(
    cb.BuildBatch(
        fast_fail=False,
        build_graph=[
            cb.BatchGraphTask(identifier="unit"),
            cb.BatchGraphTask(identifier="package", depend_on=["unit"]),
        ],
    )
)
spec.add_report("tests", cb.BuildReport(files=["results/*.xml"]))
spec.save("buildspec.yml", strict=True, generate_diagram=False)
```

The legacy report dictionary API remains supported, including case-insensitive
format names and boolean discard-paths values. For new definitions, prefer
`BuildReport`. Batch booleans remain YAML booleans; artifact and proxy booleans
serialize as native yes/no strings. List and graph task environments support
compute type or fleet, but not both simultaneously.

## Buildspec version compatibility

AWS documents the historical key changes in the
[buildspec versions table](https://docs.aws.amazon.com/codebuild/latest/userguide/build-spec-ref.html#build-spec-ref-versions).
Version 0.1 uses `environment_variables.plaintext`; version 0.2 uses
`env.variables`. WorkflowForge emits the corresponding names without changing
the Python environment API. The validator rejects mixed environment dialects,
and preventive credential and TLS checks recognize the historical location.
Version 0.1 executes commands in separate shell instances. Other supplied
fields remain serialized rather than silently discarded, but their full
historical combinations and the deprecated `artifacts.type` property have not
been certified. Use 0.2 for new buildspecs.

## Validation and security

Strict validation rejects unsupported versions and shells, missing required
phase commands, misplaced or empty runtime configuration, invalid failure
actions, excessive fallback keys, invalid report formats and file lists,
ambiguous batch modes, invalid fanout counts, duplicate task identifiers,
unknown graph dependencies and cycles, and empty matrix axes. An install
phase may declare runtimes without commands. Matrix variable values may be
empty strings.

Existing preventive security and pinning checks continue to scan phase
commands, cleanup commands and environment variables. Batch task and matrix
overrides now participate in literal credential, insecure TLS, privileged mode
and image pinning checks. Advisory findings contain field locations instead
of credential values. Strict saves reject errors and warnings before writing.

Image identifiers, runtime availability, fleet authorization, batch limits,
effective secret access, alternate buildspec contents and project artifact
contracts remain subject to AWS service-side validation. Provider-managed
image tags may trigger the conservative image pinning advisory; no registry
lookup is performed.

## Verification

The local certification uses locked development dependencies, full branch
coverage tests on Python 3.13, 3.14 and 3.15, mypy, pre-commit hooks, example
compilation and package metadata validation. See the pull request for the
exact final revision and results. Tests inspect generated YAML and strict
validation without executing build commands or contacting AWS.
