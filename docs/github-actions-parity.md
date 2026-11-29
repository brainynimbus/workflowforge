# GitHub Actions workflow parity

## Scope and evidence

This inventory covers authoring native GitHub Actions workflow YAML and
action metadata, not repository administration or runner provisioning.
The official references are:

- [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
- [Context availability](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)
- [Dependency caching](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)
- [Action metadata syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax)

A covered item must have an explicit Python API, native serialization and
automated evidence. Partial support does not count as complete. Related
subfields are grouped by configuration capability, not counted independently
to inflate coverage. The status below is an initial inventory, not a claim
of 90% parity or live GitHub certification.

| Capability                                    | Status  | Evidence or remaining work                       |
| --------------------------------------------- | ------- | ------------------------------------------------ |
| Workflow name and run name                    | Covered | Workflow, reusable tests                         |
| Push branch, tag and path filters             | Partial | Typed fields; exclusion conflicts not validated  |
| Pull request activity and filters             | Partial | Target and merge-group typed events missing      |
| Schedule                                      | Partial | Timezone and multiple schedules                  |
| Manual dispatch                               | Partial | Typed input definitions needed                   |
| Release events                                | Covered | ReleaseTrigger, schema tests                     |
| Other activity events                         | Partial | Generic typed event model needed                 |
| Workflow run trigger                          | Missing | Typed configuration                              |
| Reusable workflow declaration                 | Covered | WorkflowCallTrigger, reusable tests              |
| Reusable typed inputs                         | Covered | WorkflowCallInput, reusable tests                |
| Reusable secret declarations                  | Covered | WorkflowCallSecret, reusable tests               |
| Reusable outputs                              | Covered | WorkflowCallOutput, reusable tests               |
| Reusable workflow call                        | Covered | ReusableWorkflowJob, reusable tests              |
| Calling inputs and named or inherited secrets | Covered | ReusableWorkflowJob, reusable tests              |
| Job dependencies                              | Covered | Job, ReusableWorkflowJob, validation tests       |
| Job display name                              | Covered | Job, ReusableWorkflowJob, reusable tests         |
| Job conditions                                | Partial | Full expression validation outside this scope    |
| Runner labels and groups                      | Partial | Group selection and mapping syntax               |
| Runner snapshots                              | Missing | Typed snapshot configuration                     |
| Environments                                  | Partial | Native options and expressions                   |
| Workflow and job concurrency                  | Covered | Concurrency, reusable tests                      |
| Workflow and job cache access                 | Covered | Cache modes, SEC008, reusable tests              |
| Workflow and job permissions                  | Partial | Typed permission vocabulary                      |
| Workflow and job environment                  | Partial | Scalar and expression variants                   |
| Workflow and job defaults                     | Partial | Typed shell and working directory                |
| Job outputs                                   | Covered | Job.set_output, reusable tests                   |
| Run and action steps                          | Partial | Rich factory arguments and expression variants   |
| Step IDs and names                            | Covered | Step, provider tests                             |
| Step conditions and environment               | Partial | Full expression variants                         |
| Step and job timeouts                         | Partial | Limits and expression variants                   |
| Step and job continue-on-error                | Partial | Expression support                               |
| Static and dynamic matrices                   | Covered | Matrix, Strategy, reusable tests                 |
| Matrix include and exclude                    | Covered | Matrix, provider tests                           |
| Matrix fail-fast and max-parallel             | Partial | Expression variants                              |
| Job containers                                | Partial | Typed native configuration                       |
| Service containers                            | Partial | Typed command, entrypoint and options            |
| Background, wait, cancel and parallel steps   | Missing | Typed execution controls                         |
| Composite action metadata                     | Missing | Separate metadata artifact                       |
| JavaScript and Docker action metadata         | Missing | Separate metadata artifacts                      |
| Cross-workflow contract verification          | Missing | Resolve inputs, outputs, secrets and access caps |

The initial inventory has 16 covered items out of 40 (40.0%). Partial and
missing items remain open. This is a conservative configuration inventory,
not a percentage of every GitHub feature.

## Reusable workflows

Use `on_workflow_call()` to declare the callable workflow and
`call_workflow()` to invoke it. The calling job accepts only the native
calling-job fields, not runner or execution-step configuration.

- Local `./.github/workflows/file.yml` and `$/.github/workflows/file.yml`
    references point to the same commit; the dollar-prefix form is not
    available on GitHub Enterprise Server.
- Remote references should use a full commit SHA.
- Literal values preserve their Python scalar types, including zero, false
    and empty strings.
- Prefer explicit named secret references to inheriting all secrets.
- Use `cache_mode="read"` on a calling job to explicitly cap cache access
    when invoking workflows from low-trust events.
- `SEC008` flags explicit write-capable modes when the trigger may have
    read-only defaults. It is an offline heuristic, not a trust decision.

Offline validation checks the call shape, literal references, selected
expression contexts, declared default types, identifiable job output
references, dependency cycles, concurrency and security diagnostics. It
does not execute or fully parse expressions, resolve remote or local
workflow contracts across files, verify organization secret inheritance,
or determine effective permissions or cache caps across nested workflows.
GitHub remains the authority for runtime behavior and access checks.

## Native execution evidence

The [native smoke run 46223148299](https://github.com/brainynimbus/workflowforge/actions/runs/46223148299)
completed successfully on GitHub-hosted runners. Its dedicated certification
branch, `ci/github-actions-native-smoke`, contains two workflows generated
from the committed library at `c0dc47a`. The fixture commit is `1e49b63`.

The run verified a local reusable workflow invocation, typed string,
boolean and number inputs (including false and zero), output propagation
through the called job and the calling job, and dependency execution.
Both jobs completed successfully with empty token permissions. The smoke
test does not establish native acceptance of every configuration in this
inventory, nor cross-repository access or secret-inheritance behavior.

Long shell commands are emitted using a quoted YAML scalar to avoid
artificial trailing spaces when wrapping plain scalars. Regression tests
compare the parsed command to the original string. See
[YAML 1.2.2 scalar styles](https://yaml.org/spec/1.2.2/#73-flow-scalar-styles).
