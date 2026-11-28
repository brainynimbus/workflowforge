"""Provision locked Markdown tooling and run the local pre-commit hook."""

from pathlib import Path
import shutil
import subprocess  # nosec B404 - fixed executables, no shell
import sys


def main() -> int:
    directory = Path(__file__).resolve().parent
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        print("Markdown linting requires Node.js 22+ and npm.", file=sys.stderr)
        return 1
    result = subprocess.run(  # nosec B603 - fixed npm arguments
        [
            npm,
            "ci",
            "--ignore-scripts",
            "--include=dev",
            "--no-audit",
            "--no-fund",
            "--engine-strict",
        ],
        cwd=directory,
        check=False,
    )
    if result.returncode:
        return result.returncode
    return subprocess.run(  # nosec B603 - fixed CLI, filenames after --
        [
            node,
            str(directory / "node_modules/markdownlint-cli/markdownlint.js"),
            *sys.argv[1:],
        ],
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
