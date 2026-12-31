"""Offline checks for Week 3 notebook paths and memory-state safeguards."""

import ast
import builtins
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from community_contributions.anton_kovachev.week3_lab_paths import (
    check_memory_state,
    require_files,
)

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[1]
NOTEBOOKS = (
    "week3day1.ipynb",
    "week3day2_lab2.ipynb",
    "week3day3.ipynb",
    "week3day4_lab1.ipynb",
    "week3day4_lab2.ipynb",
    "week3day5_lab1.ipynb",
    "week3day5_lab2.ipynb",
)


def code_cells(name: str) -> list[str]:
    """Return a notebook's code cells."""
    notebook = json.loads((HERE / name).read_text(encoding="utf-8"))
    return [
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    ]


@pytest.mark.parametrize("name", NOTEBOOKS)
@pytest.mark.parametrize("nested", [False, True])
def test_root_discovery_from_both_working_directories(
    name: str, nested: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "labs").mkdir()
    (tmp_path / "pyproject.toml").touch()
    contribution = tmp_path / "community_contributions" / "anton_kovachev"
    contribution.mkdir(parents=True)
    monkeypatch.chdir(contribution if nested else tmp_path)
    source = next(cell for cell in code_cells(name) if "REPO = next(" in cell)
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
    discovery = ast.Module(body=tree.body[start : start + 2], type_ignores=[])
    namespace = {"Path": Path}
    exec(compile(discovery, name, "exec"), namespace)  # noqa: S102
    assert namespace["REPO"] == tmp_path


@pytest.mark.parametrize("name", NOTEBOOKS[1:])
def test_missing_product_build_stops_before_aws_import(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "labs").mkdir()
    (tmp_path / "pyproject.toml").touch()
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT))
    original_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if "week3day4_aws" in (fromlist or ()):
            pytest.fail("AWS helper was imported before preflight")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    source = next(cell for cell in code_cells(name) if "require_files(REPO" in cell)
    with pytest.raises(FileNotFoundError, match="matching UnderCover product build"):
        exec(compile(source, name, "exec"), {})  # noqa: S102


def test_require_files_lists_every_missing_path(tmp_path: Path) -> None:
    (tmp_path / "present").touch()
    with pytest.raises(FileNotFoundError, match="missing-one.*missing-two"):
        require_files(tmp_path, "present", "missing-one", "missing-two")
    require_files(tmp_path, "present")


def test_endpoint_ownership_is_not_reset_during_normal_lab_run() -> None:
    source = next(
        cell
        for cell in code_cells("week3day3.ipynb")
        if "RESET_ENDPOINT_OWNERSHIP" in cell
    )
    state = {"created": ["model", "endpoint_config", "endpoint"]}
    calls = []
    namespace = {
        "memory_state": state,
        "lab_memory": SimpleNamespace(save_state=calls.append),
    }
    exec(compile(source, "week3day3.ipynb", "exec"), namespace)  # noqa: S102
    assert state["created"] == ["model", "endpoint_config", "endpoint"]
    assert calls == []


@pytest.mark.parametrize(
    "name",
    ["week3day3.ipynb", "week3day5_lab1.ipynb", "week3day5_lab2.ipynb"],
)
def test_notebooks_preflight_and_import_contributed_memory_helper(name: str) -> None:
    source = next(cell for cell in code_cells(name) if "require_files(REPO" in cell)
    tree = ast.parse(source)
    preflight = next(
        node
        for node in tree.body
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "require_files"
    )
    required = [ast.literal_eval(arg) for arg in preflight.value.args[1:]]
    assert "community_contributions/anton_kovachev/week3day3_memory.py" in required
    assert "labs/week3day3_memory.py" not in required
    memory_import = next(
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "community_contributions.anton_kovachev"
        and any(alias.name == "week3day3_memory" for alias in node.names)
    )
    guard = next(
        node
        for node in tree.body
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "check_memory_state"
    )
    assert preflight.lineno < guard.lineno < memory_import.lineno


def test_contributed_memory_helper_uses_root_state_after_reload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contribution = tmp_path / "community_contributions" / "anton_kovachev"
    contribution.mkdir(parents=True)
    labs = tmp_path / "labs"
    labs.mkdir()
    helper = contribution / "week3day3_memory.py"
    shutil.copyfile(HERE / "week3day3_memory.py", helper)
    fake_memory = ModuleType("agent.memory")
    fake_memory.SETTINGS = {}
    fake_memory.CustomerMemory = type("CustomerMemory", (), {})
    fake_memory.MemoryConfig = type("MemoryConfig", (), {})
    monkeypatch.setitem(sys.modules, "agent.memory", fake_memory)
    spec = importlib.util.spec_from_file_location("test_contributed_memory", helper)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    assert labs / ".week3day3_memory.json" == module.CUSTOMER_STATE_FILE
    assert labs / ".week3day5_copilot_memory.json" == module.COPILOT_STATE_FILE
    customer = {"created": ["customer"], "env": {}}
    copilot = {"created": ["copilot"], "env": {}}
    module.save_state(customer)
    module.STATE_FILE = module.COPILOT_STATE_FILE
    module.save_state(copilot)

    spec.loader.exec_module(module)

    assert module.load_state() == customer
    module.STATE_FILE = module.COPILOT_STATE_FILE
    assert module.load_state() == copilot
    assert not (contribution / ".week3day3_memory.json").exists()
    assert not (contribution / ".week3day5_copilot_memory.json").exists()


def test_day3_agent_uses_session_region(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AWS_REGION", "eu-north-1")
    calls = []
    namespace = {
        "os": os,
        "region": "us-west-2",
        "app_url": "https://example.invalid",
        "REPO": tmp_path,
        "subprocess": SimpleNamespace(
            run=lambda *args, **kwargs: (
                calls.append((args, kwargs)) or SimpleNamespace(stdout="", stderr="")
            )
        ),
    }
    source = next(
        cell for cell in code_cells("week3day3.ipynb") if "def work(claim_id)" in cell
    )
    exec(compile(source, "week3day3.ipynb", "exec"), namespace)  # noqa: S102
    assert calls[0][1]["cwd"] == tmp_path
    assert calls[0][1]["env"]["AWS_REGION"] == "us-west-2"
    assert os.environ["AWS_REGION"] == "eu-north-1"


@pytest.mark.parametrize(
    ("canonical", "alternative", "error"),
    [
        (None, None, None),
        ('{"created": []}', None, None),
        (None, '{"created": []}', "but not at"),
        ('{"created": []}', '{ "created": [] }', None),
        ('{"created": []}', '{"created": ["model"]}', "Conflicting"),
        ("bad json", None, "Cannot read"),
        ('{"created": []}', "bad json", "Cannot compare"),
    ],
)
def test_memory_state_conflicts_are_read_only(
    tmp_path: Path, canonical: str | None, alternative: str | None, error: str | None
) -> None:
    lab_dir = tmp_path / "labs"
    other_dir = tmp_path / "community_contributions" / "anton_kovachev"
    lab_dir.mkdir()
    other_dir.mkdir(parents=True)
    paths = [lab_dir / ".memory.json", other_dir / ".memory.json"]
    for path, content in zip(paths, (canonical, alternative), strict=True):
        if content is not None:
            path.write_text(content, encoding="utf-8")
    if error:
        with pytest.raises(RuntimeError, match=error):
            check_memory_state(tmp_path, ".memory.json")
    else:
        check_memory_state(tmp_path, ".memory.json")
    assert [path.read_text() if path.exists() else None for path in paths] == [
        canonical,
        alternative,
    ]


@pytest.mark.parametrize(
    "name",
    [
        "week3day2_lab2.ipynb",
        "week3day3.ipynb",
        "week3day4_lab2.ipynb",
        "week3day5_lab1.ipynb",
    ],
)
def test_npm_commands_use_the_repository_root(name: str, tmp_path: Path) -> None:
    commands = [
        cell
        for cell in code_cells(name)
        if cell.startswith('subprocess.run(["npm.cmd"')
    ]
    assert commands
    calls = []
    namespace = {
        "REPO": tmp_path,
        "os": os,
        "subprocess": SimpleNamespace(
            run=lambda *args, **kwargs: calls.append((args, kwargs))
        ),
    }
    for command in commands:
        exec(compile(command, name, "exec"), namespace)  # noqa: S102
    assert all(call[1] == {"cwd": tmp_path, "check": True} for call in calls)
    assert all(call[0][0][1] == "run" for call in calls)
