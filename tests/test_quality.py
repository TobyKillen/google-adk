"""Repository-wide structural quality checks."""

import ast
from pathlib import Path

PRODUCTION_ROOTS = (Path("a2ui_agent"), Path("scripts"))


def production_python_files() -> list[Path]:
    """Return every maintained production Python source file."""

    return sorted(path for root in PRODUCTION_ROOTS for path in root.rglob("*.py"))


def test_all_production_modules_use_shared_logging() -> None:
    """Every production module must obtain logging through the shared helper."""

    missing: list[str] = []
    for path in production_python_files():
        if path.name == "logging_config.py":
            continue
        source = path.read_text(encoding="utf-8")
        if "get_logger" not in source or "logger = get_logger(__name__)" not in source:
            missing.append(str(path))

    assert missing == []


def test_all_python_definitions_have_docstrings() -> None:
    """Every production module, class, and function must be documented."""

    missing: list[str] = []
    for path in production_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if ast.get_docstring(tree) is None:
            missing.append(f"{path}:module")
        for node in ast.walk(tree):
            if (
                isinstance(
                    node,
                    (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
                )
                and ast.get_docstring(node) is None
            ):
                missing.append(f"{path}:{node.lineno}:{node.name}")

    assert missing == []
