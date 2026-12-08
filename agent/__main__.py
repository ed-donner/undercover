"""CLI entry point for `uv run -m agent`."""

import sys

from agent.main import run_cli

if __name__ == "__main__":
    run_cli(sys.argv[1:])
