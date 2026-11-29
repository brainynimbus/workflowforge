# GitHub Actions workflow parity

## Scope and evidence

This inventory covers authoring native GitHub Actions workflow YAML and
action metadata, not repository administration or runner provisioning.
The official references are:

- [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- [Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
- [Context availability](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)
- [Dependency caching](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)
- [Action metadata syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax)

A covered item must have an explicit Python API, native serialization and
automated evidence. Partial support does not count as complete. Related
subfields are grouped by configuration capability, not counted independently
to inflate coverage. The status below is an evolving inventory, not a claim
of 90% parity or live GitHub certification.

| Capability                                    | Status  | Evidence or remaining work                                             |
| --------------------------------------------- | ------- | ---------------------------------------------------------------------- |
| Workflow name and run name                    | Covered | Workflow, reusable tests                                               |
| Push branch, tag and path filters             | Covered | Native filters, conflict and serialization tests                       |
| Pull request activity and filters             | Covered | PR, PR target and merge group; trigger tests                           |
| Schedule                                      | Covered | Multiple cron entries and timezone; trigger tests                      |
| Manual dispatch                               | Covered | DispatchInput and validation tests                                     |
| Release events                                | Covered | ReleaseTrigger, schema tests                                           |
| Other activity events                         | Partial | Typed ActivityTrigger; image_version filters remain                    |
| Workflow run trigger                          | Covered | WorkflowRunTrigger; required names and filters                         |
| Reusable workflow declaration                 | Covered | WorkflowCallTrigger, reusable tests                                    |
| Reusable typed inputs                         | Covered | WorkflowCallInput, reusable tests                                      |
| Reusable secret declarations                  | Covered | WorkflowCallSecret, reusable tests                                     |
| Reusable outputs                              | Covered | WorkflowCallOutput, reusable tests                                     |
| Reusable workflow call                        | Covered | ReusableWorkflowJob, reusable tests                                    |
| Calling inputs and named or inherited secrets | Covered | ReusableWorkflowJob, reusable tests                                    |
| Job dependencies                              | Covered | Job, ReusableWorkflowJob, validation tests                             |
| Job display name                              | Covered | Job, ReusableWorkflowJob, reusable tests                               |
| Job conditions                                | Partial | Full expression validation outside this scope                          |
| Runner labels and groups                      | Covered | RunnerSelection; native strings, arrays and mapping; execution tests   |
| Runner snapshots                              | Covered | RunnerSnapshot; image name, version and condition; execution tests     |
| Environments                                  | Covered | Environment; name, URL and deployment expression; execution tests      |
| Workflow and job concurrency                  | Covered | Concurrency, reusable tests                                            |
| Workflow and job cache access                 | Covered | Cache modes, SEC008, reusable tests                                    |
| Workflow and job permissions                  | Covered | TokenPermissions; granular scopes and empty mapping; execution tests   |
| Workflow and job environment                  | Covered | Scalar values and context validation; execution tests                  |
| Workflow and job defaults                     | Covered | Defaults, RunDefaults and expression validation; execution tests       |
| Job outputs                                   | Covered | Job.set_output, reusable tests                                         |
| Run and action steps                          | Partial | Rich factory arguments and expression variants                         |
| Step IDs and names                            | Covered | Step, provider tests                                                   |
| Step conditions and environment               | Partial | Full expression variants                                               |
| Step and job timeouts                         | Partial | Limits and expression variants                                         |
| Step and job continue-on-error                | Partial | Expression support                                                     |
| Static and dynamic matrices                   | Covered | Matrix, Strategy, reusable tests                                       |
| Matrix include and exclude                    | Covered | Matrix, provider tests                                                 |
| Matrix fail-fast and max-parallel             | Partial | Expression variants                                                    |
| Job containers                                | Covered | JobContainer; credentials, ports, volumes and options; execution tests |
| Service containers                            | Covered | ServiceContainer; command, entrypoint and options; execution tests     |
| Background, wait, cancel and parallel steps   | Missing | Typed execution controls                                               |
| Composite action metadata                     | Missing | Separate metadata artifact                                             |
| JavaScript and Docker action metadata         | Missing | Separate metadata artifacts                                            |
| Cross-workflow contract verification          | Missing | Resolve inputs, outputs, secrets and access caps                       |

The current inventory has 29 covered items out of 40 (72.5%). Partial and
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

## Typed event triggers

The trigger API now supports complete push filters, pull request and target
filters, merge queue filters, named upstream workflow runs, multiple scheduled
entries with optional IANA timezone names, and typed manual dispatch inputs.
Existing dictionary-based dispatch declarations remain supported. The generic
activity trigger supports documented repository event names and activity
types, including issue field and status changes (availability of preview
features depends on the GitHub account).

The offline validator checks mutually exclusive filters, positive patterns,
event-specific activity types, required workflow names, schedule structure,
and input defaults and choices. The dispatch limit is 25 input properties.
Duplicate event definitions are rejected rather than silently overwriting
earlier definitions; repeated schedule definitions are combined in order.
Credential-like literal dispatch defaults and choices produce SEC004
diagnostics without including their values.

Validation does not evaluate glob matching, fully parse cron expressions,
resolve timezones, simulate event delivery, or enforce runtime payload
size and account-specific feature availability. The new trigger
configurations are verified locally; event delivery on the GitHub service
has not been certified for this increment. Default-branch-only events are
not triggered by the feature branch smoke test. The remaining image_version
name/version filter model is tracked as partial support.

## Typed execution configuration

Use RunnerSelection for runner groups and labels, RunnerSnapshot for custom
image generation, TokenPermissions for granular token access, Defaults and
RunDefaults for shell settings, and JobContainer and ServiceContainer for
container configuration. RegistryCredentials accepts secret references.
Existing native mapping forms remain supported. Scalar environment values
preserve their native YAML types. Environment supports an optional deployment
boolean or expression; custom deployment protection rules require a deployment.

See the official [custom image reference](https://docs.github.com/en/actions/how-tos/manage-runners/larger-runners/use-custom-images)
and [deployment reference](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/control-deployments).
The execution regression suite checks native field names, context allowlists,
strict-save errors, literal credentials, privileged containers, image pinning
and disabled services. The context checks are heuristic, not a complete
expression parser. Container command analysis is advisory; Docker entrypoints
and arguments are not necessarily interpreted by a shell. Runtime availability
of runner groups, snapshot runners, registry images, deployment policies,
and effective token access depends on the target repository and organization.
No live snapshot or container provisioning was performed for this block.
