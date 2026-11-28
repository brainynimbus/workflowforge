"""Deterministic documentation for generated workflows."""


def generate_workflow_readme(workflow_content: str, platform: str = "github") -> str:
    """Generate deterministic workflow documentation without network access."""
    platform_name = {
        "github": "GitHub Actions",
        "jenkins": "Jenkins Pipeline",
        "codebuild": "AWS CodeBuild",
        "azure": "Azure DevOps",
    }.get(platform, platform.title())

    language = "groovy" if platform == "jenkins" else "yaml"

    return f"""# {platform_name} Workflow

## Overview
This {platform_name} workflow was generated using WorkflowForge.

## Workflow Content
```{language}
{workflow_content}
```

## Setup Instructions
1. Review the workflow configuration above
2. Configure required secrets/variables in your {platform_name} settings
3. Ensure all dependencies and permissions are properly set
4. Test the workflow in a development environment first

## Maintenance
- Review and update dependencies regularly
- Monitor workflow execution and performance
- Update documentation when making changes

---
*Generated with WorkflowForge*
"""
