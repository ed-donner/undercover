"""Business context files read by the app during seeding only."""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def load_plan_rules() -> dict[str, Any]:
    """Load the canonical plan rules from data governance's context package."""
    content = (ROOT / "context" / "plans.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(content)


def load_plans() -> list[dict[str, Any]]:
    """Load plan rows from the canonical context rule document."""
    return load_plan_rules()["plans"]


def load_documents() -> dict[str, dict[str, str]]:
    """Load complete packaged documents and their versions from front matter."""
    documents = {}
    for name in ("policy_wording", "claims_manual"):
        content = (ROOT / "context" / f"{name}.md").read_text(encoding="utf-8")
        match = FRONT_MATTER.match(content)
        if match is None:
            raise ValueError(f"{name}.md has no YAML front matter")
        metadata = yaml.safe_load(match.group(1))
        documents[name] = {
            "version": str(metadata["version"]),
            "content": content,
            "source": metadata["source"],
        }
    return documents
