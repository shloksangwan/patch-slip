"""Plant one small, realistic bug in a healthy source tree ("Break it").

Each mutation changes a single expression on a single line, so the diff a judge sees is
one line, and the original line is kept for scoring the repair afterwards.
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

COMPARE_SWAP = {ast.Eq: "!=", ast.NotEq: "==", ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">",
                ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is"}
COMPARE_TEXT = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
                ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}
KINDS = {
    "compare": "flips a comparison",
    "boolean": "swaps and/or",
    "negation": "drops a not",
    "constant": "shifts a number by one",
    "return": "returns the opposite boolean",
}


def _functions(tree):
    def walk(nodes, prefix=""):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                yield from walk(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield prefix + node.name, node
    yield from walk(tree.body)


def _single_line(node):
    return node.lineno == node.end_lineno


def candidates(path: Path, rel: str):
    """Yield every single-line mutation in a module as a dict (not yet applied)."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    module = ast.parse(text)
    for qualname, func in _functions(module):
        for node in ast.walk(func):
            if not hasattr(node, "lineno") or not _single_line(node) or node.lineno == func.lineno:
                continue
            line = lines[node.lineno - 1]
            segment = line[node.col_offset:node.end_col_offset]
            replacement = kind = None
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE_SWAP:
                op = type(node.ops[0])
                left = line[node.left.col_offset:node.left.end_col_offset] if _single_line(node.left) else None
                right = node.comparators[0]
                right_text = line[right.col_offset:right.end_col_offset] if _single_line(right) else None
                if left and right_text and segment == f"{left} {COMPARE_TEXT[op]} {right_text}":
                    replacement, kind = f"{left} {COMPARE_SWAP[op]} {right_text}", "compare"
            elif isinstance(node, ast.BoolOp) and len(node.values) == 2:
                old, new = (" and ", " or ") if isinstance(node.op, ast.And) else (" or ", " and ")
                if segment.count(old) == 1:
                    replacement, kind = segment.replace(old, new), "boolean"
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and segment.startswith("not "):
                replacement, kind = segment[4:], "negation"
            elif (isinstance(node, ast.Constant) and type(node.value) is int and 0 <= node.value <= 10
                  and segment == str(node.value)):
                replacement, kind = str(node.value + 1), "constant"
            elif (isinstance(node, ast.Return) and isinstance(node.value, ast.Constant)
                  and type(node.value.value) is bool and segment == f"return {node.value.value}"):
                replacement, kind = f"return {not node.value.value}", "return"
            if not replacement:
                continue
            new_line = line[:node.col_offset] + replacement + line[node.end_col_offset:]
            key = f"{rel}:{node.lineno}:{node.col_offset}:{kind}"
            yield {"id": hashlib.sha1(key.encode()).hexdigest()[:10], "file": rel, "function": qualname,
                   "line": node.lineno, "kind": kind, "description": KINDS[kind],
                   "old": line.rstrip("\n"), "new": new_line.rstrip("\n")}


def apply(tree: Path, mutant: dict) -> None:
    """Rewrite exactly one line; refuse if the source no longer matches the catalog."""
    if not mutant["file"].startswith("src/") or ".." in mutant["file"]:
        raise ValueError("Mutations are limited to src/.")
    path = tree / mutant["file"]
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    index = mutant["line"] - 1
    if lines[index].rstrip("\n") != mutant["old"]:
        raise ValueError("The playground source does not match this mutation.")
    lines[index] = mutant["new"] + "\n"
    new = "".join(lines)
    ast.parse(new)
    path.write_text(new, encoding="utf-8")
