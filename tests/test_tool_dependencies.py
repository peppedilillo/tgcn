"""Tests for dependencies between command tools."""

import ast
from pathlib import Path
from importlib.util import resolve_name


def test_tools_only_import_other_private_command_modules():
    """Command modules depend only on private modules under tools."""
    tools_path = Path(__file__).parents[1] / "src/gcn_circular_tools"
    tool_files = list(tools_path.rglob("*.py"))
    public_modules = {
        "gcn_circular_tools." + ".".join(path.relative_to(tools_path).with_suffix("").parts)
        for path in tools_path.glob("*.py")
        if not path.stem.startswith("_")
    }
    assert tool_files, f"No Python files found under {tools_path}"
    assert public_modules, f"No command modules found under {tools_path}"
    violations = []

    for path in tool_files:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    package = "gcn_circular_tools." + ".".join(path.relative_to(tools_path).parent.parts)
                    module = resolve_name("." * node.level + module, package.rstrip("."))
                imported = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            else:
                continue
            for module in imported:
                if module in public_modules:
                    violations.append(f"{path.relative_to(tools_path)}:{node.lineno} imports {module}")

    assert not violations, "\n".join(violations)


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
