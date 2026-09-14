"""Tests for dependencies between command tools."""

import ast
from pathlib import Path


def test_tools_only_import_other_private_command_modules():
    """Command modules depend only on private modules under tools."""
    tools_path = Path(__file__).parents[1] / "src/gcn_circular_tools"
    tool_files = list(tools_path.rglob("*.py"))
    public_modules = {path.stem for path in tools_path.glob("*.py") if not path.stem.startswith("_")}
    assert tool_files, f"No Python files found under {tools_path}"
    violations = []

    for path in tool_files:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name.split(".") for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module == "gcn_circular_tools":
                imported = [["gcn_circular_tools", alias.name] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module.split(".")]
            else:
                continue

            for parts in imported:
                if len(parts) > 1 and parts[0] == "gcn_circular_tools" and parts[1] in public_modules:
                    violations.append(f"{path.name}:{node.lineno} imports gcn_circular_tools.{parts[1]}")

    assert not violations, "\n".join(violations)


def test_library_and_benchmark_code_do_not_depend_on_tools():
    """Shared calculations remain usable without the interaction layer."""
    root = Path(__file__).parents[1] / "src"
    forbidden = {
        root / "gcn_circular_parser": {"gcn_circular_tools", "gcn_circular_benchmarks"},
        root / "gcn_circular_benchmarks": {"gcn_circular_tools"},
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
