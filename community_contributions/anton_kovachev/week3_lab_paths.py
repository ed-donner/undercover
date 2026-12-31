"""Local prerequisites and state-file checks for the Week 3 notebooks."""

import json
from pathlib import Path


def require_files(repo: Path, *names: str) -> None:
    """Stop before deployment if the matching product build is unavailable."""
    missing = [name for name in names if not (repo / name).is_file()]
    if missing:
        raise FileNotFoundError(
            "Week 3 requires the matching UnderCover product build. "
            f"Missing from {repo}: {', '.join(missing)}. "
            "Use a checkout containing those files before running this lab."
        )


def check_memory_state(repo: Path, *names: str) -> None:
    """Protect the canonical lab state from conflicting contribution copies."""
    contribution = repo / "community_contributions" / "anton_kovachev"
    for name in names:
        canonical = repo / "labs" / name
        alternative = contribution / name
        if canonical.exists():
            try:
                canonical_state = json.loads(canonical.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise RuntimeError(
                    f"Cannot read memory state at {canonical}."
                ) from error
        if not alternative.exists():
            continue
        if not canonical.exists():
            raise RuntimeError(
                f"Memory state exists at {alternative}, but not at {canonical}. "
                "Inspect the state and resolve its location before running the lab."
            )
        try:
            alternative_state = json.loads(alternative.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise RuntimeError(
                f"Cannot compare memory state at {canonical} and {alternative}."
            ) from error
        if canonical_state != alternative_state:
            raise RuntimeError(
                f"Conflicting memory state at {canonical} and {alternative}. "
                "Inspect both files and resolve the conflict before running the lab."
            )
