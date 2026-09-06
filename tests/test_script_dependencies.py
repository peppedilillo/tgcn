"""Tests for dependencies between command scripts."""

import ast
from pathlib import Path


def test_scripts_only_import_other_private_script_modules():
    """Command modules depend only on private modules under scripts."""
    scripts_path = Path(__file__).parents[1] / "scripts"
    public_modules = {path.stem for path in scripts_path.glob("*.py") if not path.stem.startswith("_")}
    violations = []

    for path in scripts_path.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name.split(".") for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module == "scripts":
                imported = [["scripts", alias.name] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module.split(".")]
            else:
                continue

            for parts in imported:
                if len(parts) > 1 and parts[0] == "scripts" and parts[1] in public_modules:
                    violations.append(f"{path.name}:{node.lineno} imports scripts.{parts[1]}")

    assert not violations, "\n".join(violations)
