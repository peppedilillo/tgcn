"""Tests for dependencies between command tools."""

import ast
from pathlib import Path


def test_parser_does_not_depend_on_tools():
    """The parser remains independent of the tools package."""
    root = Path(__file__).parents[1] / "src"
    forbidden = {
        root / "gcn_circular_parser": {"gcn_circular_tools"},
    }
    violations = []
    for directory, modules in forbidden.items():
        python_files = list(directory.rglob("*.py"))
        assert python_files, f"No Python files found under {directory}"
        for path in python_files:
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports = [node.module]
                else:
                    continue
                for name in imports:
                    if name.split(".")[0] in modules:
                        violations.append(f"{path.relative_to(root)}:{node.lineno} imports {name}")
    assert not violations, "\n".join(violations)
