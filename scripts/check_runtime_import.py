"""Import the Runtime app in a temporary environment with only runtime dependencies."""

import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    """Run one command and fail the isolated check when it exits unsuccessfully."""
    subprocess.run(command, cwd=cwd, env=env, check=True)


def main() -> None:
    """Create a temporary runtime-only environment and verify imports are inert."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = pyproject["dependency-groups"]["runtime"]
    with tempfile.TemporaryDirectory(prefix="undercover-runtime-check-") as folder:
        temporary = Path(folder)
        requirements_path = temporary / "requirements.txt"
        requirements_path.write_text("\n".join(requirements) + "\n", encoding="utf-8")
        environment_path = temporary / "venv"
        base_env = os.environ.copy()
        for name in (
            "DATABASE_URL",
            "AWS_LAMBDA_FUNCTION_NAME",
            "AWS_REGION",
            "OPENROUTER_API_KEY",
            "UNDERCOVER_API_KEY",
        ):
            base_env.pop(name, None)
        run(
            ["uv", "venv", "--python", sys.executable, str(environment_path)],
            cwd=temporary,
            env=base_env,
        )
        python = (
            environment_path / "Scripts" / "python.exe"
            if os.name == "nt"
            else environment_path / "bin" / "python"
        )
        run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                "-r",
                str(requirements_path),
            ],
            cwd=temporary,
            env=base_env,
        )
        import_env = base_env.copy()
        import_env["PYTHONPATH"] = str(ROOT)
        import_env["PYTHONNOUSERSITE"] = "1"
        import_env["PYTHONDONTWRITEBYTECODE"] = "1"
        run(
            [
                str(python),
                "-c",
                "import runtime.main; from agent import main, improver; "
                "assert main.CHECKPOINTERS.pool is None; "
                "assert improver.CHECKPOINTER.pool is None; "
                "print('runtime imports passed without opening checkpoint pools')",
            ],
            cwd=temporary,
            env=import_env,
        )


if __name__ == "__main__":
    main()
