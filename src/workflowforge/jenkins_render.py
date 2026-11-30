"""Render native declarative directives and nested stages."""

from typing import Any

from .jenkins_declarative import (
    JenkinsAgent,
    JenkinsCredential,
    JenkinsMatrix,
    JenkinsOptions,
    JenkinsParameter,
    JenkinsStage,
    JenkinsStageDirectives,
    JenkinsWhen,
    groovy,
)
from .pinning import (
    check_image,
    check_jenkins_step,
    collect_pinning_diagnostics,
    pinning_comments,
)


def block(name: str, content: list[str], indent: str) -> list[str]:
    if not content:
        return []
    return [f"{indent}{name} {{", *content, f"{indent}}}"]


def agent_lines(agent: JenkinsAgent, indent: str, path: str) -> list[str]:
    config = agent.to_dict()
    if isinstance(config, str):
        return [f"{indent}agent {config}"]
    children = []
    native_names = {
        "custom_workspace": "customWorkspace",
        "reuse_node": "reuseNode",
        "registry_url": "registryUrl",
        "registry_credentials_id": "registryCredentialsId",
        "always_pull": "alwaysPull",
        "additional_build_args": "additionalBuildArgs",
        "yaml_file": "yamlFile",
        "default_container": "defaultContainer",
    }
    for kind, value in config.items():
        prefix = indent + "    "
        if isinstance(value, dict):
            fields: list[str] = []
            for key, item in value.items():
                if kind == "docker" and key == "image":
                    with collect_pinning_diagnostics() as messages:
                        check_image(item, f"{path}.docker.image")
                    fields.extend(
                        prefix + "    " + line
                        for line in pinning_comments(messages, "//")
                    )
                fields.append(
                    f"{prefix}    {native_names.get(key, key)} {groovy(item)}"
                )
            children.extend(block(kind, fields, prefix))
            if not fields:
                children.append(f"{prefix}{kind} true")
        else:
            if kind == "docker":
                with collect_pinning_diagnostics() as messages:
                    check_image(value, f"{path}.docker")
                children.extend(
                    prefix + line for line in pinning_comments(messages, "//")
                )
            children.append(f"{prefix}{kind} {groovy(value)}")
    return block("agent", children, indent)


def parameter_line(param: JenkinsParameter | dict[str, Any]) -> str:
    if isinstance(param, JenkinsParameter):
        return param.render()
    return (
        f"{param['type']}("
        + ", ".join(
            f"{key}: {groovy(value)}" for key, value in param.items() if key != "type"
        )
        + ")"
    )


def step_lines(steps: list[str], indent: str, path: str) -> list[str]:
    lines: list[str] = []
    for index, step in enumerate(steps, 1):
        with collect_pinning_diagnostics() as messages:
            check_jenkins_step(step, f"{path}[{index}]")
        lines.extend(indent + line for line in pinning_comments(messages, "//"))
        lines.append(f"{indent}{step}")
    return lines


def post_lines(post: dict[str, list[str]], indent: str, path: str) -> list[str]:
    children = []
    for condition, steps in post.items():
        children.extend(
            block(
                condition,
                step_lines(steps, indent + "        ", f"{path}.{condition}"),
                indent + "    ",
            )
        )
    return block("post", children, indent)


def environment_lines(
    environment: dict[str, str | JenkinsCredential], indent: str
) -> list[str]:
    children = []
    for key, value in environment.items():
        expression = (
            f"credentials({groovy(value.credential_id)})"
            if isinstance(value, JenkinsCredential)
            else groovy(value)
        )
        children.append(f"{indent}    {key} = {expression}")
    return block("environment", children, indent)


def option_lines(options: JenkinsOptions | list[str], indent: str) -> list[str]:
    entries = options.render() if isinstance(options, JenkinsOptions) else options
    return block("options", [f"{indent}    {entry}" for entry in entries], indent)


def tools_lines(tools: dict[str, str], indent: str) -> list[str]:
    return block(
        "tools",
        [f"{indent}    {key} {groovy(value)}" for key, value in tools.items()],
        indent,
    )


def directives_lines(
    directives: JenkinsStageDirectives, indent: str, path: str
) -> list[str]:
    lines: list[str] = []
    if directives.agent is not None:
        lines.extend(agent_lines(directives.agent, indent, f"{path}.agent"))
    if directives.when:
        if isinstance(directives.when, JenkinsWhen):
            lines.extend(directives.when.render(indent))
        else:
            lines.append(f"{indent}when {{ {directives.when} }}")
    if directives.environment:
        lines.extend(environment_lines(directives.environment, indent))
    if directives.tools:
        lines.extend(tools_lines(directives.tools, indent))
    if directives.options:
        lines.extend(option_lines(directives.options, indent))
    if directives.input:
        input_config = directives.input
        fields: list[str] = []
        for key, native in (
            ("message", "message"),
            ("id", "id"),
            ("ok", "ok"),
            ("submitter", "submitter"),
            ("submitter_parameter", "submitterParameter"),
        ):
            value = getattr(input_config, key)
            if value is not None:
                fields.append(f"{indent}    {native} {groovy(value)}")
        if input_config.parameters:
            fields.extend(
                block(
                    "parameters",
                    [f"{indent}        {p.render()}" for p in input_config.parameters],
                    indent + "    ",
                )
            )
        lines.extend(block("input", fields, indent))
    return lines


def matrix_lines(matrix: JenkinsMatrix, indent: str, path: str) -> list[str]:
    prefix = indent + "    "
    children = directives_lines(matrix, prefix, path)
    axes = []
    for axis in matrix.axes:
        axes.extend(
            block(
                "axis",
                [
                    f"{prefix}        name {groovy(axis.name)}",
                    f"{prefix}        values "
                    + ", ".join(groovy(value) for value in axis.values),
                ],
                prefix + "    ",
            )
        )
    children.extend(block("axes", axes, prefix))
    exclusions = []
    for exclude in matrix.excludes or []:
        items = []
        for excluded_axis in exclude.axes:
            entries = [f"{prefix}            name {groovy(excluded_axis.name)}"]
            for key, native in (("values", "values"), ("not_values", "notValues")):
                values = getattr(excluded_axis, key)
                if values is not None:
                    entries.append(
                        f"{prefix}            {native} "
                        + ", ".join(groovy(v) for v in values)
                    )
            items.extend(block("axis", entries, prefix + "        "))
        exclusions.extend(block("exclude", items, prefix + "    "))
    children.extend(block("excludes", exclusions, prefix))
    children.extend(stage_group("stages", matrix.stages, prefix, f"{path}.stages"))
    if matrix.post:
        children.extend(post_lines(matrix.post, prefix, f"{path}.post"))
    return block("matrix", children, indent)


def stage_group(
    kind: str, stages: list[JenkinsStage], indent: str, path: str
) -> list[str]:
    children = []
    for stage in stages:
        children.extend(stage_lines(stage, indent + "    ", f"{path}.{stage.name}"))
    return block(kind, children, indent)


def stage_lines(
    stage: JenkinsStage, indent: str, path: str, name: str | None = None
) -> list[str]:
    prefix = indent + "    "
    children = directives_lines(stage, prefix, path)
    if stage.fail_fast is not None:
        children.append(f"{prefix}failFast {groovy(stage.fail_fast)}")
    if stage.parallel is not None:
        parallel = []
        for key, child in stage.parallel.items():
            # The legacy mapping key is the declared branch/stage name.
            parallel.extend(
                stage_lines(child, prefix + "    ", f"{path}.parallel.{key}", key)
            )
        children.extend(block("parallel", parallel, prefix))
    elif stage.matrix is not None:
        children.extend(matrix_lines(stage.matrix, prefix, f"{path}.matrix"))
    elif stage.stages is not None:
        children.extend(stage_group("stages", stage.stages, prefix, f"{path}.stages"))
    else:
        children.extend(
            block(
                "steps",
                step_lines(stage.steps, prefix + "    ", f"{path}.steps"),
                prefix,
            )
        )
    if stage.post:
        children.extend(post_lines(stage.post, prefix, f"{path}.post"))
    return [
        f"{indent}stage({groovy(stage.name if name is None else name)}) {{",
        *children,
        f"{indent}}}",
    ]
