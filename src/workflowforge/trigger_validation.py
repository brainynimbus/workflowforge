"""Offline validation of native GitHub Actions event settings."""

import math
from typing import Any, TypeGuard


def _strings(value: Any) -> TypeGuard[list[str]]:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and bool(item.strip()) for item in value)
    )


def _filters(config: dict[str, Any], event: str, names: tuple[str, ...]) -> list[str]:
    errors = []
    for name in names:
        negative = f"{name}-ignore"
        if name in config and negative in config:
            errors.append(f"on.{event}: {name} and {negative} cannot be combined")
        for key in (name, negative):
            if key in config:
                value = config[key]
                if not _strings(value):
                    errors.append(f"on.{event}.{key} must be a nonempty string list")
                elif key == name and all(pattern.startswith("!") for pattern in value):
                    errors.append(f"on.{event}.{key} requires a positive pattern")
    return errors


def _dispatch(config: dict[str, Any]) -> list[str]:
    inputs = config.get("inputs", {})
    if not isinstance(inputs, dict):
        return ["workflow_dispatch.inputs must be a mapping"]
    errors = []
    if len(inputs) > 25:
        errors.append("workflow_dispatch accepts at most 25 inputs")
    for name, definition in inputs.items():
        path = f"workflow_dispatch.inputs.{name}"
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(definition, dict)
        ):
            errors.append("workflow_dispatch inputs require named mapping definitions")
            continue
        kind = definition.get("type", "string")
        if kind not in ("boolean", "choice", "number", "environment", "string"):
            errors.append(f"{path}.type is invalid")
            continue
        if set(definition) - {"type", "description", "required", "default", "options"}:
            errors.append(f"{path} contains unsupported fields")
        if "required" in definition and type(definition["required"]) is not bool:
            errors.append(f"{path}.required must be a boolean")
        if "description" in definition and not isinstance(
            definition["description"], str
        ):
            errors.append(f"{path}.description must be a string")
        options = definition.get("options")
        if kind == "choice":
            if not _strings(options):
                errors.append(f"{path}.options requires nonempty choices")
            elif "default" in definition and definition["default"] not in options:
                errors.append(f"{path}.default must be one of its choices")
        elif "options" in definition:
            errors.append(f"{path}.options is only valid for choice inputs")
        if "default" not in definition or kind == "choice":
            continue
        value = definition["default"]
        valid = (
            type(value) is bool
            if kind == "boolean"
            else (
                (type(value) is int or (type(value) is float and math.isfinite(value)))
                if kind == "number"
                else isinstance(value, str)
            )
        )
        if not valid:
            errors.append(f"{path}.default must match its input type")
    return errors


def validate_trigger_options(events: Any) -> list[str]:
    """Check filter conflicts, schedules, dispatch inputs and workflow-run shape."""
    if isinstance(events, str):
        events = {events: None}
    elif isinstance(events, list):
        events = {event: None for event in events if isinstance(event, str)}
    if not isinstance(events, dict):
        return []
    errors = []
    filters = {
        "push": ("branches", "tags", "paths"),
        "pull_request": ("branches", "paths"),
        "pull_request_target": ("branches", "paths"),
        "merge_group": ("branches",),
        "workflow_run": ("branches",),
    }
    activity_types = {
        "pull_request": {
            "assigned",
            "unassigned",
            "labeled",
            "unlabeled",
            "opened",
            "edited",
            "closed",
            "reopened",
            "synchronize",
            "converted_to_draft",
            "locked",
            "unlocked",
            "enqueued",
            "dequeued",
            "milestoned",
            "demilestoned",
            "ready_for_review",
            "review_requested",
            "review_request_removed",
            "auto_merge_enabled",
            "auto_merge_disabled",
        },
        "merge_group": {"checks_requested"},
        "workflow_run": {"requested", "in_progress", "completed"},
        "release": {
            "published",
            "unpublished",
            "created",
            "edited",
            "deleted",
            "prereleased",
            "released",
        },
        "branch_protection_rule": {"created", "edited", "deleted"},
        "check_run": {"created", "rerequested", "completed", "requested_action"},
        "check_suite": {"completed"},
        "discussion": {
            "created",
            "edited",
            "deleted",
            "transferred",
            "pinned",
            "unpinned",
            "labeled",
            "unlabeled",
            "locked",
            "unlocked",
            "category_changed",
            "answered",
            "unanswered",
        },
        "discussion_comment": {"created", "edited", "deleted"},
        "issues": {
            "opened",
            "edited",
            "deleted",
            "transferred",
            "pinned",
            "unpinned",
            "closed",
            "reopened",
            "assigned",
            "unassigned",
            "labeled",
            "unlabeled",
            "locked",
            "unlocked",
            "milestoned",
            "demilestoned",
            "typed",
            "untyped",
            "field_added",
            "field_removed",
            "status_changed",
        },
        "issue_comment": {"created", "edited", "deleted"},
        "label": {"created", "edited", "deleted"},
        "milestone": {"created", "closed", "opened", "edited", "deleted"},
        "pull_request_review": {"submitted", "edited", "dismissed"},
        "pull_request_review_comment": {"created", "edited", "deleted"},
        "registry_package": {"published", "updated"},
        "watch": {"started"},
    }
    activity_types["pull_request_target"] = activity_types["pull_request"]
    no_types = {
        "push",
        "create",
        "delete",
        "deployment",
        "deployment_status",
        "fork",
        "gollum",
        "image_version",
        "page_build",
        "public",
        "status",
        "workflow_call",
        "workflow_dispatch",
    }
    for event, config in events.items():
        if event == "schedule":
            if not isinstance(config, list) or not config:
                errors.append("on.schedule must be a nonempty list")
                continue
            for entry in config:
                if not isinstance(entry, dict):
                    errors.append("on.schedule entries must be mappings")
                    continue
                cron = entry.get("cron")
                if not isinstance(cron, str) or len(cron.split()) != 5:
                    errors.append("on.schedule.cron must have five fields")
                if "timezone" in entry and (
                    not isinstance(entry["timezone"], str)
                    or not entry["timezone"].strip()
                ):
                    errors.append("on.schedule.timezone must be a timezone name")
                if set(entry) - {"cron", "timezone"}:
                    errors.append("on.schedule contains unsupported fields")
            continue
        if config is None:
            if event == "workflow_run":
                errors.append("workflow_run.workflows is required")
            continue
        if not isinstance(config, dict):
            errors.append(f"on.{event} must be a mapping")
            continue
        if event in filters:
            names = filters[event]
            errors.extend(_filters(config, event, names))
            allowed = set(names) | {f"{name}-ignore" for name in names}
            if event != "push":
                allowed.add("types")
            if event == "workflow_run":
                allowed.add("workflows")
            if set(config) - allowed:
                errors.append(f"on.{event} contains unsupported fields")
        if "types" in config:
            types = config["types"]
            if not _strings(types):
                errors.append(f"on.{event}.types must be a nonempty string list")
            elif event in no_types or (
                event in activity_types
                and any(item not in activity_types[event] for item in types)
            ):
                errors.append(f"on.{event}.types contains unsupported activity types")
            elif event == "repository_dispatch" and any(
                len(item) > 100 for item in types
            ):
                errors.append(
                    "on.repository_dispatch.types must be at most 100 characters each"
                )
        if event == "image_version":
            if set(config) - {"names", "versions"}:
                errors.append("on.image_version contains unsupported fields")
            for field in ("names", "versions"):
                if field in config and not _strings(config[field]):
                    errors.append(
                        f"on.image_version.{field} must be a nonempty string list"
                    )
        if event == "workflow_run" and not _strings(config.get("workflows")):
            errors.append("workflow_run.workflows requires nonempty workflow names")
        if event == "workflow_dispatch":
            errors.extend(_dispatch(config))
    return errors
