"""Build a Linux Python 3.12 Lambda zip without using the project environment."""

import argparse
import os
import shutil
import subprocess
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILES = (
    "claims.json",
    "policies.json",
    "customers.json",
    "plans.json",
    "company.json",
    "policy_wording.md",
    "claims_manual.md",
    "claim_agent_models.json",
    "security/claims.json",
    "security/policies.json",
    "security/customers.json",
)


def run(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    """Run one package command and raise if it fails."""
    subprocess.run(command, cwd=cwd, env=env, check=True)


def stage_package(stage: Path, temporary: Path) -> None:
    """Install server wheels and copy only runtime code and data."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = temporary / "requirements.txt"
    requirements.write_text(
        "\n".join(pyproject["dependency-groups"]["server"]) + "\n",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    for name in ("DATABASE_URL", "AWS_LAMBDA_FUNCTION_NAME", "OPENROUTER_API_KEY"):
        environment.pop(name, None)
    run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(stage),
            "--python-platform",
            "x86_64-unknown-linux-gnu",
            "--python-version",
            "3.12",
            "--only-binary",
            ":all:",
            "-r",
            str(requirements),
        ],
        cwd=temporary,
        env=environment,
    )
    backend_target = stage / "backend"
    backend_target.mkdir()
    for source in (ROOT / "backend").glob("*.py"):
        shutil.copy2(source, backend_target / source.name)
    for relative in DATA_FILES:
        source = ROOT / "data" / relative
        destination = stage / "data" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    dashboard_source = ROOT / "dashboard" / "dist"
    if not (dashboard_source / "index.html").is_file():
        raise FileNotFoundError("Run `npm run build` before packaging Lambda")
    (stage / "dashboard").mkdir()
    shutil.copytree(dashboard_source, stage / "dashboard" / "dist")


def write_zip(stage: Path, output: Path) -> None:
    """Write a compressed zip rooted at the package files."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for source in stage.rglob("*"):
            if source.is_file():
                archive.write(source, source.relative_to(stage).as_posix())


def main() -> None:
    """Build to an optional destination or a temporary directory for review."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="undercover-lambda-") as folder:
        temporary = Path(folder)
        stage = temporary / "package"
        stage.mkdir()
        output = (
            args.output.resolve()
            if args.output
            else temporary / "undercover-lambda.zip"
        )
        stage_package(stage, temporary)
        write_zip(stage, output)
        size = output.stat().st_size
        if size >= 50 * 1024 * 1024:
            raise RuntimeError(f"Lambda zip is over 50 MB: {size} bytes")
        with zipfile.ZipFile(output) as archive:
            names = set(archive.namelist())
        required = {
            "backend/lambda_handler.py",
            "backend/main.py",
            "backend/prompts.py",
            "dashboard/dist/index.html",
        }
        if not required.issubset(names):
            raise RuntimeError("Lambda zip is missing required application files")
        if any(
            name.startswith("agent/") or name.startswith("data/evals/")
            for name in names
        ):
            raise RuntimeError("Lambda zip contains files outside its runtime package")
        print(
            f"Linux Python 3.12 package: {size / (1024 * 1024):.2f} MB ({size} bytes)"
        )
        if args.output:
            print(f"Wrote {output}")


if __name__ == "__main__":
    main()
