"""Deterministic branding for generated pipeline files."""

_ANVIL = (
    "    __________________________",
    " __/                          |",
    " \\                            |",
    "  \\_________          ________/",
    "            \\        /",
    "             |      |",
    "            /        \\",
    "        ___/          \\___",
    "       |__________________|",
    "",
    "WorkflowForge | Pipeline as Code",
    "Automatically generated. Do not edit manually.",
    "https://github.com/brainynimbus/workflowforge",
)


def generated_header(prefix: str = "#") -> list[str]:
    """Return the approved ASCII anvil and provenance as source comments."""
    return [f"{prefix} {line}" if line else prefix for line in _ANVIL]
