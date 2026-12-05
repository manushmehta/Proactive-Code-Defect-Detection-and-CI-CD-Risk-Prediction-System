"""AST-based code analysis module for Python source files.

Parses Python source files using the standard library `ast` module,
extracting functions, classes, imports, and structural complexity metrics,
while gracefully handling syntax errors and malformed files.
"""

import ast
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)


class ASTFeatureExtractor(ast.NodeVisitor):
    """AST visitor that extracts structural features, functions, classes, and imports."""

    def __init__(self, filename: str = "") -> None:
        self.filename = filename
        self.functions: List[Dict[str, Any]] = []
        self.classes: List[Dict[str, Any]] = []
        self.imports: List[Dict[str, Any]] = []
        self.branch_count: int = 0
        self.statement_count: int = 0
        self.max_nesting_depth: int = 0
        self._current_depth: int = 0
        self._in_class: Optional[str] = None

    def _update_depth(self) -> None:
        if self._current_depth > self.max_nesting_depth:
            self.max_nesting_depth = self._current_depth

    def generic_visit(self, node: ast.AST) -> None:
        is_statement = isinstance(node, ast.stmt)
        if is_statement:
            self.statement_count += 1

        is_nesting_block = isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.Try,
                ast.With,
                ast.AsyncWith,
            ),
        )

        if is_nesting_block:
            self._current_depth += 1
            self._update_depth()

        super().generic_visit(node)

        if is_nesting_block:
            self._current_depth -= 1

    def visit_If(self, node: ast.If) -> None:
        self.branch_count += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.branch_count += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.branch_count += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.branch_count += 1
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        self.branch_count += len(node.handlers)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(
                {
                    "module": alias.name,
                    "alias": alias.asname,
                    "line": node.lineno,
                    "is_from": False,
                }
            )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        for alias in node.names:
            self.imports.append(
                {
                    "module": module,
                    "name": alias.name,
                    "alias": alias.asname,
                    "level": node.level,
                    "line": node.lineno,
                    "is_from": True,
                }
            )
        self.generic_visit(node)

    def _extract_decorator_name(self, dec_node: ast.expr) -> str:
        if isinstance(dec_node, ast.Name):
            return dec_node.id
        elif isinstance(dec_node, ast.Attribute):
            val = self._extract_decorator_name(dec_node.value)
            return f"{val}.{dec_node.attr}" if val else dec_node.attr
        elif isinstance(dec_node, ast.Call):
            return self._extract_decorator_name(dec_node.func)
        return ast.unparse(dec_node) if hasattr(ast, "unparse") else str(dec_node)

    def _extract_arg_info(self, args_node: ast.arguments) -> List[Dict[str, Any]]:
        args_list: List[Dict[str, Any]] = []
        for arg in args_node.args:
            arg_data: Dict[str, Any] = {"name": arg.arg}
            if arg.annotation:
                arg_data["type"] = (
                    ast.unparse(arg.annotation) if hasattr(ast, "unparse") else None
                )
            args_list.append(arg_data)
        if args_node.vararg:
            args_list.append({"name": f"*{args_node.vararg.arg}", "vararg": True})
        for arg in args_node.kwonlyargs:
            arg_data = {"name": arg.arg, "kwonly": True}
            if arg.annotation:
                arg_data["type"] = (
                    ast.unparse(arg.annotation) if hasattr(ast, "unparse") else None
                )
            args_list.append(arg_data)
        if args_node.kwarg:
            args_list.append({"name": f"**{args_node.kwarg.arg}", "kwarg": True})
        return args_list

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._record_function(node, is_async=False)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._record_function(node, is_async=True)
        self.generic_visit(node)

    def _record_function(
        self,
        node: Union[ast.FunctionDef, ast.AsyncFunctionDef],
        is_async: bool = False,
    ) -> None:
        decorators = [self._extract_decorator_name(d) for d in node.decorator_list]
        args = self._extract_arg_info(node.args)
        returns = None
        if node.returns and hasattr(ast, "unparse"):
            returns = ast.unparse(node.returns)

        func_info = {
            "name": node.name,
            "line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno),
            "args": args,
            "decorators": decorators,
            "returns": returns,
            "is_async": is_async,
            "is_method": self._in_class is not None,
            "parent_class": self._in_class,
            "docstring": ast.get_docstring(node),
        }
        self.functions.append(func_info)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        decorators = [self._extract_decorator_name(d) for d in node.decorator_list]
        bases: List[str] = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute) and hasattr(ast, "unparse"):
                bases.append(ast.unparse(base))
            elif hasattr(ast, "unparse"):
                bases.append(ast.unparse(base))

        prev_class = self._in_class
        self._in_class = node.name

        methods: List[str] = []
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.append(item.name)

        class_info = {
            "name": node.name,
            "line": node.lineno,
            "end_line": getattr(node, "end_lineno", node.lineno),
            "bases": bases,
            "decorators": decorators,
            "methods": methods,
            "docstring": ast.get_docstring(node),
        }
        self.classes.append(class_info)

        self.generic_visit(node)
        self._in_class = prev_class


def analyze_file(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Analyze a single Python source file with the AST module.

    Args:
        file_path: Path to the Python file to analyze.

    Returns:
        Structured dictionary containing parsed features or syntax error details.
    """
    path = Path(file_path)
    result: Dict[str, Any] = {
        "file": str(path),
        "status": "success",
        "syntax_error": None,
        "functions": [],
        "classes": [],
        "imports": [],
        "structural_features": {
            "branch_count": 0,
            "statement_count": 0,
            "max_nesting_depth": 0,
            "function_count": 0,
            "class_count": 0,
            "import_count": 0,
        },
    }

    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        logger.error("Failed to read file %s: %s", path, exc)
        result["status"] = "error"
        result["syntax_error"] = {
            "message": f"Read error: {exc}",
            "line": 0,
            "offset": 0,
            "text": "",
        }
        return result

    try:
        tree = ast.parse(content, filename=str(path))
    except SyntaxError as syn_err:
        logger.warning("Syntax error in %s: %s", path, syn_err)
        result["status"] = "error"
        result["syntax_error"] = {
            "message": syn_err.msg,
            "line": syn_err.lineno or 0,
            "offset": syn_err.offset or 0,
            "text": (syn_err.text or "").strip(),
        }
        return result
    except Exception as exc:
        logger.error("Failed to parse %s: %s", path, exc)
        result["status"] = "error"
        result["syntax_error"] = {
            "message": f"Parse error: {exc}",
            "line": 0,
            "offset": 0,
            "text": "",
        }
        return result

    extractor = ASTFeatureExtractor(filename=str(path))
    extractor.visit(tree)

    result["functions"] = extractor.functions
    result["classes"] = extractor.classes
    result["imports"] = extractor.imports
    result["structural_features"] = {
        "branch_count": extractor.branch_count,
        "statement_count": extractor.statement_count,
        "max_nesting_depth": extractor.max_nesting_depth,
        "function_count": len(extractor.functions),
        "class_count": len(extractor.classes),
        "import_count": len(extractor.imports),
    }

    return result


def analyze_directory(directory_path: Union[str, Path]) -> Dict[str, Any]:
    """Analyze all Python files in a directory recursively.

    Args:
        directory_path: Directory path to scan for Python files.

    Returns:
        Structured dictionary matching the analyzer contract.
    """
    root = Path(directory_path)
    if not root.exists():
        return {
            "status": "error",
            "findings": {"files": {}, "summary": {}},
            "errors": [f"Directory does not exist: {root}"],
        }

    py_files = sorted(list(root.rglob("*.py")))
    files_result: Dict[str, Any] = {}
    errors: List[str] = []
    syntax_error_count = 0
    total_functions = 0
    total_classes = 0

    for py_file in py_files:
        rel_key = str(py_file.resolve())
        file_res = analyze_file(py_file)
        files_result[rel_key] = file_res
        if file_res["status"] == "error":
            syntax_error_count += 1
            if file_res["syntax_error"]:
                errors.append(
                    f"{py_file}: line {file_res['syntax_error'].get('line')}: {file_res['syntax_error'].get('message')}"
                )
        total_functions += len(file_res.get("functions", []))
        total_classes += len(file_res.get("classes", []))

    return {
        "status": "success",
        "findings": {
            "files": files_result,
            "summary": {
                "total_files": len(py_files),
                "syntax_errors": syntax_error_count,
                "total_functions": total_functions,
                "total_classes": total_classes,
            },
        },
        "errors": errors,
    }
