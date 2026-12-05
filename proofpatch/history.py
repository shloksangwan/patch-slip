"""Recover localized expressions from a function's earlier implementation.

A moved branch can make a reverse line diff too coarse. Match identical branch
predicates to recover literals, and find guards that previously protected a flag.
"""
from __future__ import annotations

import ast
import difflib


def _string_literals(node):
    return [x for x in ast.walk(node) if isinstance(x, ast.Constant) and type(x.value) is str]


def _functions(text):
    result = {}
    def visit(nodes, prefix=""):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                visit(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + node.name] = node
    visit(ast.parse(text).body)
    return result


def _replace(source, node, replacement):
    # AST offsets use UTF-8 bytes, including on macOS.
    lines = source.encode("utf-8").splitlines(keepends=True)
    offset = sum(map(len, lines[:node.lineno-1])) + node.col_offset
    end = sum(map(len, lines[:node.end_lineno-1])) + node.end_col_offset
    data = source.encode("utf-8")
    return (data[:offset] + replacement.encode("utf-8") + data[end:]).decode("utf-8")


def expressions(tree, history, ranking):
    modules = {}
    seen = set()
    for hit in ranking:
        rel, sep, symbol = hit["id"].partition("::")
        if not sep or not (history / rel).is_file():
            continue
        if rel not in modules:
            source = (tree / rel).read_text()
            prev = (history / rel).read_text()
            modules[rel] = source, prev, _functions(source), _functions(prev)
        source, prev, current_funcs, old_funcs = modules[rel]
        if symbol not in old_funcs or symbol not in current_funcs:
            continue
        current, old = current_funcs[symbol], old_funcs[symbol]
        if ast.dump(old) == ast.dump(current):
            continue
        current_ifs = [n for n in ast.walk(current) if isinstance(n, ast.If)]
        previous_ifs = [n for n in ast.walk(old) if isinstance(n, ast.If)]
        choices = []
        for cond in previous_ifs:
            for now in current_ifs:
                if ast.dump(cond.test) != ast.dump(now.test):
                    continue
                prior_values = _string_literals(ast.Module(body=cond.body,type_ignores=[]))
                for literal in _string_literals(ast.Module(body=now.body,type_ignores=[])):
                    for prior in prior_values:
                        if prior.value == literal.value or not prior.value or not literal.value:
                            continue
                        similarity = difflib.SequenceMatcher(None,prior.value,literal.value).ratio()
                        if similarity >= .65:
                            choices.append((similarity,literal,ast.get_source_segment(prev,prior),
                                            "Restore a literal under the same historical condition"))
            for assignment in cond.body:
                if not isinstance(assignment, ast.Assign) or not isinstance(assignment.value, ast.Constant) or assignment.value.value is not True:
                    continue
                targets = {ast.dump(t) for t in assignment.targets}
                conditions = cond.test.values if isinstance(cond.test, ast.BoolOp) and isinstance(cond.test.op, ast.And) else [cond.test]
                for now in ast.walk(current):
                    if not isinstance(now,ast.Assign) or not any(ast.dump(t) in targets for t in now.targets):
                        continue
                    if not isinstance(now.value,(ast.Call,ast.Compare,ast.BoolOp)):
                        continue
                    for guard in conditions:
                        if isinstance(guard,(ast.Name,ast.Attribute)):
                            expr = ast.get_source_segment(prev,guard) + " and " + ast.get_source_segment(source,now.value)
                            choices.append((1.0, now.value, expr, "Restore a guard from the previous assignment"))
        for _, node, replacement, reason in sorted(choices,key=lambda p:-p[0]):
            edit = (rel,node.lineno,node.col_offset,replacement)
            if edit not in seen:
                seen.add(edit)
                yield rel,_replace(source,node,replacement),f"{reason} in {symbol}"
