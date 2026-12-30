"""Offline checks for generated contribution lab files."""

import ast
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import FakeListChatModel

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[1]


def notebook_cell(name: str, marker: str) -> str:
    """Find a code cell by its unique source marker."""
    notebook = json.loads((HERE / name).read_text(encoding="utf-8"))
    cells = [
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code" and marker in "".join(cell["source"])
    ]
    assert len(cells) == 1
    return cells[0]


class FakeProfileAgent:
    """Return a profile without contacting a model provider."""

    def __init__(self, body: str) -> None:
        self.body = body
        self.calls = 0

    def invoke(self, request: dict) -> dict:
        self.calls += 1
        assert request["messages"][0]["role"] == "user"
        return {"messages": [SimpleNamespace(text=self.body)]}


def profile_namespace(agent: FakeProfileAgent, repo: Path) -> dict:
    customers = json.loads(
        (ROOT / "data/evals/even_harder/customers.json").read_text(encoding="utf-8")
    )
    namespace = {
        "Path": Path,
        "json": json,
        "customers": customers,
        "DATA": repo / "data",
        "EVEN_HARDER": repo / "data" / "evals" / "even_harder",
        "nematron": object(),
        "create_agent": lambda **kwargs: agent,
    }
    exec(notebook_cell("week2day2.ipynb", "def ensure_customer_profile"), namespace)  # noqa: S102
    return namespace


def test_profiles_are_created_once_and_preserve_verdicts(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    agent = FakeProfileAgent(
        "## Profile\n\nOccupation and interests.\n\n## History\n\nHistory."
    )
    namespace = profile_namespace(agent, tmp_path)
    ensure = namespace["ensure_customer_profile"]
    customer_id = namespace["customers"][0]["customer_id"]

    with ThreadPoolExecutor(max_workers=4) as executor:
        paths = list(executor.map(ensure, [customer_id] * 4))

    assert len(set(paths)) == 1
    assert paths[0].name == f"{customer_id}.md"
    assert "## Decision History\n\nNo previous verdicts recorded." in (
        paths[0].read_text()
    )
    assert agent.calls == 1

    exec(notebook_cell("week2day2.ipynb", "def get_customer_profile"), namespace)  # noqa: S102
    exec(notebook_cell("week2day2.ipynb", "def record_verdict_note"), namespace)  # noqa: S102
    verdict = namespace["record_verdict_note"].invoke(
        {"customer_id": customer_id, "decision": "approve", "reasoning": "Covered."}
    )
    assert verdict["success"]
    assert "Covered." in paths[0].read_text()
    assert namespace["get_customer_profile"].invoke({"customer_id": customer_id})[
        "profile_path"
    ] == str(paths[0])
    assert agent.calls == 1
    assert "error" in namespace["get_customer_profile"].invoke(
        {"customer_id": "../unknown"}
    )
    second_id = namespace["customers"][1]["customer_id"]
    assert ensure(second_id).name == f"{second_id}.md"
    assert agent.calls == 2


def test_bad_generated_profile_is_not_saved(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    agent = FakeProfileAgent("Unexpected output")
    namespace = profile_namespace(agent, tmp_path)
    customer_id = namespace["customers"][0]["customer_id"]

    with pytest.raises(ValueError, match="Invalid generated profile"):
        namespace["ensure_customer_profile"](customer_id)

    assert not list(tmp_path.rglob("*.md"))


def test_real_langchain_agent_with_offline_model(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    customers = json.loads(
        (ROOT / "data/evals/even_harder/customers.json").read_text(encoding="utf-8")
    )
    namespace = {
        "Path": Path,
        "json": json,
        "customers": customers,
        "DATA": tmp_path / "data",
        "EVEN_HARDER": tmp_path / "data" / "evals" / "even_harder",
        "nematron": FakeListChatModel(
            responses=["## Profile\n\nOccupation.\n\n## History\n\nHistory."]
        ),
        "create_agent": create_agent,
    }
    exec(notebook_cell("week2day2.ipynb", "def ensure_customer_profile"), namespace)  # noqa: S102
    profile = namespace["ensure_customer_profile"](customers[0]["customer_id"])
    assert profile.is_file()
    assert "## Decision History" in profile.read_text(encoding="utf-8")


@pytest.mark.parametrize("from_contribution", [False, True])
def test_profiles_use_shared_data_from_both_directories(
    tmp_path, monkeypatch, from_contribution: bool
) -> None:
    contribution = tmp_path / "community_contributions" / "anton_kovachev"
    contribution.mkdir(parents=True)
    monkeypatch.chdir(contribution if from_contribution else tmp_path)
    agent = FakeProfileAgent("## Profile\n\nOccupation.\n\n## History\n\nHistory.")
    namespace = profile_namespace(agent, tmp_path)
    customer_id = namespace["customers"][0]["customer_id"]

    profile = namespace["ensure_customer_profile"](customer_id)

    assert profile == (
        tmp_path
        / "data"
        / "evals"
        / "even_harder"
        / "customer_profiles"
        / f"{customer_id}.md"
    )


@pytest.mark.parametrize("canonical_exists", [False, True])
def test_legacy_profile_blocks_generation_and_preserves_both_copies(
    tmp_path, canonical_exists: bool
) -> None:
    agent = FakeProfileAgent("## Profile\n\nOccupation.\n\n## History\n\nHistory.")
    namespace = profile_namespace(agent, tmp_path)
    customer_id = namespace["customers"][0]["customer_id"]
    legacy = namespace["LEGACY_PROFILE_DIR"] / f"{customer_id}.md"
    canonical = namespace["PROFILE_DIR"] / f"{customer_id}.md"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("Legacy verdict history", encoding="utf-8")
    if canonical_exists:
        canonical.parent.mkdir(parents=True)
        canonical.write_text("Canonical verdict history", encoding="utf-8")

    with pytest.raises(RuntimeError, match="contribution-side profile"):
        namespace["ensure_customer_profile"](customer_id)

    assert legacy.read_text(encoding="utf-8") == "Legacy verdict history"
    assert canonical.exists() is canonical_exists
    if canonical_exists:
        assert canonical.read_text(encoding="utf-8") == "Canonical verdict history"
    assert agent.calls == 0


@pytest.mark.parametrize(
    ("notebook", "wording_variable"),
    [
        ("week1day2.ipynb", "policy_wording_short"),
        ("week1day4.ipynb", "short_wording"),
        ("week1day4cpu.ipynb", "short_wording"),
        ("week1day5_lab2.ipynb", None),
        ("week2day1.ipynb", "policy_wording_short"),
        ("week2day5.ipynb", "policy_wording_short"),
    ],
)
@pytest.mark.parametrize("from_contribution", [False, True])
def test_shared_data_and_local_short_wording(
    tmp_path,
    monkeypatch,
    notebook: str,
    wording_variable: str | None,
    from_contribution: bool,
) -> None:
    repo = tmp_path / "undercover"
    (repo / "labs").mkdir(parents=True)
    shared = repo / "data"
    shared.mkdir()
    harder = shared / "evals" / "harder"
    harder.mkdir(parents=True)
    contribution = repo / "community_contributions" / "anton_kovachev"
    local_data = contribution / "data"
    local_data.mkdir(parents=True)
    for folder in (shared, harder):
        (folder / "claims.json").write_text('{"source": "shared"}', encoding="utf-8")
    (local_data / "claims.json").write_text('{"source": "local"}', encoding="utf-8")
    (shared / "policy_wording_short.md").write_text("Shared wording", encoding="utf-8")
    short_wording = local_data / "policy_wording_short.md"
    short_wording.write_text("Contribution wording", encoding="utf-8")
    monkeypatch.chdir(contribution if from_contribution else repo)

    tree = ast.parse(notebook_cell(notebook, "DATA = next("))
    setup = [
        node
        for node in tree.body
        if (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id in {"DATA", "SHORT_WORDING_PATH", "HARDER"}
                for target in node.targets
            )
        )
        or (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "DATA"
        )
        or (isinstance(node, ast.FunctionDef) and node.name == "load")
    ]
    namespace = {"Path": Path, "json": json}
    exec(compile(ast.Module(body=setup, type_ignores=[]), notebook, "exec"), namespace)  # noqa: S102

    assert namespace["DATA"] == shared
    assert namespace["load"]("claims.json") == {"source": "shared"}
    assert namespace["SHORT_WORDING_PATH"] == short_wording
    if wording_variable is not None:
        tree = ast.parse(
            notebook_cell(notebook, f"{wording_variable} = SHORT_WORDING_PATH")
        )
        assignment = next(
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == wording_variable
                for target in node.targets
            )
        )
        code = compile(ast.Module(body=[assignment], type_ignores=[]), notebook, "exec")
        exec(code, namespace)  # noqa: S102
        assert namespace[wording_variable] == "Contribution wording"
        short_wording.unlink()
        with pytest.raises(FileNotFoundError):
            exec(code, namespace)  # noqa: S102


@pytest.mark.parametrize("from_contribution", [False, True])
def test_desks_recreate_policies_from_shared_data(
    tmp_path, monkeypatch, from_contribution: bool
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    for name in (
        "claims.json",
        "policies.json",
        "customers.json",
        "company.json",
        "policy_wording.md",
        "claims_manual.md",
    ):
        shutil.copy(ROOT / "data" / name, data / name)
    contribution = tmp_path / "community_contributions" / "anton_kovachev"
    contribution.mkdir(parents=True)
    monkeypatch.chdir(contribution if from_contribution else tmp_path)
    short_wording = tmp_path / "contribution_wording.md"
    short_wording.write_text("Contribution wording", encoding="utf-8")
    policies = json.loads((data / "policies.json").read_text(encoding="utf-8"))
    claims = json.loads((data / "claims.json").read_text(encoding="utf-8"))[:1]
    namespace = {
        "Path": Path,
        "json": json,
        "shutil": shutil,
        "DATA": data,
        "SHORT_WORDING_PATH": short_wording,
        "claims": claims,
        "load": lambda name: json.loads((data / name).read_text(encoding="utf-8")),
    }
    exec(notebook_cell("week1day5_lab2.ipynb", "def make_desk"), namespace)  # noqa: S102
    namespace["make_desk"](claims, use_short=True)

    full_wording = (contribution / "lab2_desk" / "policy_wording.md").read_text(
        encoding="utf-8"
    )
    assert full_wording == (data / "policy_wording.md").read_text(encoding="utf-8")
    assert (contribution / "lab2_desk_short" / "policy_wording.md").read_text(
        encoding="utf-8"
    ) == "Contribution wording"

    for desk in ("lab2_desk", "lab2_desk_short"):
        files = sorted((contribution / desk / "policies").glob("*.json"))
        assert len(files) == len(policies)
        assert {file.stem: json.loads(file.read_text()) for file in files} == {
            policy["policy_id"]: policy for policy in policies
        }

    sentinel = contribution / "lab2_desk" / "keep.txt"
    sentinel.write_text("Existing work", encoding="utf-8")
    with pytest.raises(FileExistsError, match="RESET_DESKS"):
        namespace["make_desk"](claims)
    assert sentinel.read_text(encoding="utf-8") == "Existing work"
    namespace["RESET_DESKS"] = True
    namespace["make_desk"](claims)
    assert not sentinel.exists()


@pytest.mark.parametrize("from_contribution", [False, True])
def test_qdrant_reset_requires_opt_in(
    tmp_path, monkeypatch, from_contribution: bool
) -> None:
    contribution = tmp_path / "community_contributions" / "anton_kovachev"
    memory = contribution / "qdrant_data"
    memory.mkdir(parents=True)
    sentinel = memory / "keep.txt"
    sentinel.write_text("Existing database", encoding="utf-8")
    monkeypatch.chdir(contribution if from_contribution else tmp_path)
    calls = []
    namespace = {
        "DATA": tmp_path / "data",
        "shutil": SimpleNamespace(rmtree=calls.append),
    }
    source = notebook_cell("week2day2.ipynb", "RESET_QDRANT_DATABASE = False")

    with pytest.raises(FileExistsError, match="RESET_QDRANT_DATABASE"):
        exec(source, namespace)  # noqa: S102
    assert sentinel.read_text(encoding="utf-8") == "Existing database"
    assert not calls
    source = source.replace(
        "RESET_QDRANT_DATABASE = False", "RESET_QDRANT_DATABASE = True"
    )
    exec(source, namespace)  # noqa: S102
    assert calls == [memory]
    assert sentinel.exists()


@pytest.mark.parametrize(
    "notebook",
    [
        "week2day1.ipynb",
        "week2day2.ipynb",
        "week2day3.ipynb",
        "week2day4.ipynb",
        "week2day5.ipynb",
        "week3day2_lab1.ipynb",
    ],
)
@pytest.mark.parametrize("from_contribution", [False, True])
def test_payout_import_from_both_directories(
    notebook: str, from_contribution: bool
) -> None:
    source = notebook_cell(notebook, "anton_kovachev.week2day1_payout import")
    tree = ast.parse(source)
    start = next(
        index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "REPO"
            for target in node.targets
        )
    )
    end = next(
        index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.ImportFrom)
        and node.module == "community_contributions.anton_kovachev.week2day1_payout"
    )
    code = ast.unparse(ast.Module(body=tree.body[start : end + 1], type_ignores=[]))
    script = (
        "import sys\nfrom pathlib import Path\n"
        + code
        + "\nassert work_out_payout.__module__ == "
        + "'community_contributions.anton_kovachev.week2day1_payout'\n"
    )
    subprocess.run(  # noqa: S603
        [sys.executable, "-I", "-c", script],
        cwd=HERE if from_contribution else ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "notebook", sorted(HERE.glob("*.ipynb")), ids=lambda path: path.name
)
def test_notebook_local_links_exist(notebook: Path) -> None:
    book = json.loads(notebook.read_text(encoding="utf-8"))
    for cell in book["cells"]:
        if cell["cell_type"] != "markdown":
            continue
        source = "".join(cell["source"])
        targets = re.findall(r'(?:src|href)=["\']([^"\']+)|\]\(([^)]+)', source)
        for html_target, markdown_target in targets:
            target = urlsplit(html_target or markdown_target)
            if target.scheme or target.netloc or not target.path:
                continue
            assert (notebook.parent / unquote(target.path)).exists(), (
                f"{notebook.name}: missing {target.path}"
            )
        for target, label in re.findall(
            r'<a href="([^"]*free\.ipynb)">([^<]+)</a>', source
        ):
            assert target.startswith("../../labs/")
            assert "(original lab)" in label


def test_day5_supabase_setup_matches_signin_cell() -> None:
    book = json.loads((HERE / "week2day5.ipynb").read_text(encoding="utf-8"))
    setup = next(
        "".join(cell["source"])
        for cell in book["cells"]
        if cell["cell_type"] == "markdown"
        and "Three lines in your .env file" in "".join(cell["source"])
    )
    signin = notebook_cell("week2day5.ipynb", "supabase_url = os.getenv(")
    for name in (
        "NEXT_PUBLIC_SUPABASE_URL",
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
        "HANDLER_PASSWORD",
    ):
        assert name in setup
        assert name in signin
    assert "VITE_SUPABASE_" not in setup
