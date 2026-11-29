#!/usr/bin/env python3
"""
Generate an Azure DevOps Python CI matrix pipeline using WorkflowForge.
"""

from workflowforge import azure_devops as ado


def build_pipeline() -> ado.ADOPipeline:
    pipeline = ado.python_ci_template_azure(
        python_versions=["3.13", "3.14", "3.15"],
        branches=["main"],
        os_list=["ubuntu-latest", "windows-latest", "macOS-latest"],
        use_cache=True,
    )
    return pipeline


def main() -> None:
    pipeline = build_pipeline()
    pipeline.save("examples/azure_devops/python_ci.yml")
    print("✅ Azure DevOps pipeline created: examples/azure_devops/python_ci.yml")


if __name__ == "__main__":
    main()
