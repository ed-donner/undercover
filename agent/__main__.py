"""Run the UnderCover Agent on one claim: uv run -m agent CLM-1001"""

import sys
import uuid

from agent.main import run


def main(argv: list[str]) -> None:
    """Run the agent on the claim named on the command line and print its reply."""
    if len(argv) != 2:  # noqa: PLR2004
        sys.exit("Usage: uv run -m agent CLM-1001")
    print(run(argv[1], uuid.uuid4().hex))


if __name__ == "__main__":
    main(sys.argv)
