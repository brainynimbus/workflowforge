"""Compile trusted Python pipeline definitions from the command line."""

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import importlib
import logging
from pathlib import Path
import runpy
import shutil
import sys
from types import ModuleType
import warnings

from . import __version__
from .azure_devops import ADOPipeline
from .codebuild import BuildSpec
from .documentation import generate_workflow_readme
from .jenkins import JenkinsPipeline
from .pinning import PinningWarning
from .schema_validation import validate_workflow_yaml, validate_yaml_syntax
from .visualization import visualizer
from .workflow import Workflow

logger = logging.getLogger(__name__)
Pipeline = Workflow | JenkinsPipeline | BuildSpec | ADOPipeline
PIPELINE_TYPES = (Workflow, JenkinsPipeline, BuildSpec, ADOPipeline)


@dataclass
class Compilation:
    source: Path
    target: Path
    pipeline: Pipeline
    platform: str
    content: str


@contextmanager
def _local_imports(folder: Path) -> Iterator[None]:
    """Temporarily isolate modules belonging to the source directory."""
    folder = folder.resolve()
    original_path = sys.path[:]
    original_modules = sys.modules.copy()
    local_names = {
        entry.stem if entry.is_file() else entry.name
        for entry in folder.iterdir()
        if entry.is_dir() or entry.suffix == ".py"
    } - {"workflowforge"}

    original_roots = {Path(entry).resolve() for entry in original_path}

    def from_source(module: ModuleType | None) -> bool:
        if module is None:
            return False

        def within_source(location: str) -> bool:
            path = Path(location).resolve()
            if not path.is_relative_to(folder):
                return False
            relative = path.relative_to(folder)
            if {"site-packages", "dist-packages", ".venv"} & set(relative.parts):
                return False
            return not any(
                root != folder
                and root.is_relative_to(folder)
                and path.is_relative_to(root)
                for root in original_roots
            )

        spec = getattr(module, "__spec__", None)
        origin = getattr(spec, "origin", None) or getattr(module, "__file__", None)
        if origin and origin not in ("built-in", "frozen"):
            return within_source(origin)
        locations = getattr(spec, "submodule_search_locations", None)
        return (
            locations is not None
            and bool(locations)
            and all(within_source(location) for location in locations)
        )

    def shadows_local(name: str) -> bool:
        root = name.partition(".")[0]
        return root in local_names and (
            root not in sys.stdlib_module_names
            or from_source(original_modules.get(root))
        )

    displaced = {
        name: module for name, module in original_modules.items() if shadows_local(name)
    }
    for name in displaced:
        del sys.modules[name]
    sys.path.insert(0, str(folder))
    importlib.invalidate_caches()
    try:
        yield
    finally:
        for name, module in tuple(sys.modules.items()):
            if name in displaced or (
                name.partition(".")[0] != "workflowforge"
                and from_source(module)
                and original_modules.get(name) is not module
            ):
                del sys.modules[name]
        sys.modules.update(displaced)
        sys.path[:] = original_path
        importlib.invalidate_caches()


def _load(source: Path) -> Pipeline:
    """Load an explicit pipeline or zero-argument build_pipeline factory."""
    with _local_imports(source.parent):
        namespace = runpy.run_path(str(source))
        factory = namespace.get("build_pipeline")
        if factory is not None:
            if not callable(factory):
                raise ValueError("build_pipeline must be callable")
            model = factory()
        else:
            models = {
                id(value): value
                for value in namespace.values()
                if isinstance(value, PIPELINE_TYPES)
            }
            if len(models) != 1:
                raise ValueError(
                    "define one pipeline object or a build_pipeline() factory"
                )
            model = next(iter(models.values()))
        if not isinstance(model, PIPELINE_TYPES):
            raise ValueError("expected a WorkflowForge pipeline model")
        return model


def _sources(path: Path, recursive: bool) -> list[Path]:
    if path.is_file() and path.suffix == ".py":
        return [path]
    if not path.is_dir():
        raise ValueError("expected a Python file or directory")
    candidates = path.rglob("*.py") if recursive else path.glob("*.py")
    return sorted(
        candidate
        for candidate in candidates
        if candidate.is_file()
        and not candidate.is_symlink()
        and not any(
            part.startswith((".", "_")) for part in candidate.relative_to(path).parts
        )
    )


def _plan(source: Path, root: Path, output: Path | None) -> Compilation:
    logger.debug("Loading pipeline definition: %s", source)
    model = _load(source)
    folder = (
        source.parent if output is None else output / source.parent.relative_to(root)
    )
    if isinstance(model, JenkinsPipeline):
        platform, name, content = "jenkins", "Jenkinsfile", model.to_jenkinsfile()
    elif isinstance(model, BuildSpec):
        platform, name, content = "codebuild", "buildspec.yml", model.to_yaml()
    elif isinstance(model, ADOPipeline):
        platform, name, content = "azure", source.stem + ".yml", model.to_yaml()
    else:
        platform, name, content = "github", source.stem + ".yml", model.to_yaml()
    return Compilation(source, folder / name, model, platform, content)


def _validate(plan: Compilation) -> list[str]:
    if isinstance(plan.pipeline, Workflow):
        errors = validate_workflow_yaml(plan.content)
        if not plan.pipeline.jobs:
            errors.append("workflow must contain at least one job")
        return errors
    if isinstance(plan.pipeline, JenkinsPipeline):
        return [] if plan.pipeline.stages else ["pipeline must contain stages"]
    errors = validate_yaml_syntax(plan.content)
    if isinstance(plan.pipeline, ADOPipeline) and not plan.pipeline.jobs:
        errors.append("pipeline must contain jobs")
    if isinstance(plan.pipeline, BuildSpec) and not any(
        (
            plan.pipeline.install,
            plan.pipeline.pre_build,
            plan.pipeline.build,
            plan.pipeline.post_build,
        )
    ):
        errors.append("buildspec must contain phases")
    return errors


def _diagram(plan: Compilation) -> None:
    """Render supported diagrams at the output path."""
    viz = visualizer()
    base = str(plan.target.with_suffix("")) + "_diagram"
    model = plan.pipeline
    if isinstance(model, Workflow):
        content = viz._create_github_dot(model)
    elif isinstance(model, JenkinsPipeline):
        content = viz._create_jenkins_dot(model)
    elif isinstance(model, BuildSpec):
        content = viz._create_codebuild_dot(model)
    else:
        logger.warning("Diagrams are not supported for Azure DevOps: %s", plan.source)
        return
    logger.info("Diagram saved: %s", viz._render_diagram(content, base))


def _scan(plan: Compilation) -> None:
    if plan.platform not in ("github", "azure"):
        logger.warning("Checkov is not supported for %s", plan.platform)
        return
    executable = shutil.which("checkov")
    if executable is None:
        logger.warning("Checkov not found; skipping scan.")
        return
    import subprocess  # nosec B404

    framework = "github_actions" if plan.platform == "github" else "azure_pipelines"
    try:
        result = subprocess.run(  # nosec B603
            [executable, "--framework", framework, "--file", str(plan.target)],
            check=False,
        )
        if result.returncode:
            logger.warning("Checkov exited with status %s", result.returncode)
    except OSError:
        logger.warning("Checkov scan encountered an error; continuing.")


def _compile(args: argparse.Namespace) -> int:
    path = Path(args.path).resolve()
    root = path if path.is_dir() else path.parent
    output = Path(args.output_dir).resolve() if args.output_dir else None
    with warnings.catch_warnings():
        if args.strict:
            warnings.simplefilter("error", PinningWarning)
        plans = [
            _plan(source, root, output) for source in _sources(path, args.recursive)
        ]
    if not plans:
        raise ValueError("no Python pipeline definitions found")
    destinations: set[Path] = set()
    for plan in plans:
        targets = [plan.target]
        if args.readme:
            targets.append(plan.target.with_name(plan.target.stem + "_README.md"))
        if args.diagram and plan.platform != "azure":
            targets.extend(
                plan.target.with_name(plan.target.stem + "_diagram" + extension)
                for extension in (".png", ".dot")
            )
        for target in targets:
            resolved = target.resolve()
            if resolved in destinations:
                raise ValueError(f"output collision: {target}")
            if target.is_symlink() or resolved != target:
                raise ValueError(f"symlink output is not supported: {target}")
            if target.exists() and not target.is_file():
                raise ValueError(f"output is not a regular file: {target}")
            destinations.add(resolved)
        errors = _validate(plan)
        for error in errors:
            logger.warning("%s: %s", plan.source, error)
        if args.strict and errors:
            raise ValueError(f"validation failed: {plan.source}")
    for plan in plans:
        if args.dry_run:
            sys.stdout.write(f"--- {plan.target} ---\n{plan.content}\n")
            continue
        plan.target.parent.mkdir(parents=True, exist_ok=True)
        plan.target.write_text(plan.content, encoding="utf-8")
        logger.info("Compiled %s -> %s", plan.source, plan.target)
        if args.readme:
            readme = plan.target.with_name(plan.target.stem + "_README.md")
            readme.write_text(
                generate_workflow_readme(plan.content, plan.platform), encoding="utf-8"
            )
        if args.diagram:
            _diagram(plan)
        if args.checkov:
            _scan(plan)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the WorkflowForge CLI."""
    parser = argparse.ArgumentParser(
        prog="workflowforge", description="Compile trusted Python pipeline definitions."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    compile_parser = commands.add_parser(
        "compile", help="Compile a Python file or directory"
    )
    compile_parser.add_argument("path")
    compile_parser.add_argument("--recursive", action="store_true")
    compile_parser.add_argument("--output-dir")
    compile_parser.add_argument("--strict", action="store_true")
    compile_parser.add_argument("--dry-run", action="store_true")
    compile_parser.add_argument("--diagram", action="store_true")
    compile_parser.add_argument("--readme", action="store_true")
    compile_parser.add_argument("--checkov", action="store_true")
    compile_parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.verbose:
        logging.getLogger("workflowforge").setLevel(logging.DEBUG)
    try:
        return _compile(args)
    except (Exception, SystemExit) as error:
        logger.error("Compilation failed: %s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
