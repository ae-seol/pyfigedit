"""Conservative dead-branch removal for portable artist helper source.

This operates only on our own Python helper AST.  User strings remain literal
data.  A branch is removed only when the saved edits cannot contain its key.
"""

from __future__ import annotations

import ast
import copy


class _Substitute(ast.NodeTransformer):
    def __init__(self, values):
        self.values = values

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id in self.values:
            return ast.copy_location(copy.deepcopy(self.values[node.id]), node)
        return node


class _Prune(ast.NodeTransformer):
    def __init__(self, keys):
        self.keys = set(keys)

    def visit_BinOp(self, node):
        node = self.generic_visit(node)
        if (
            isinstance(node.op, ast.Add)
            and isinstance(node.left, ast.Constant)
            and isinstance(node.right, ast.Constant)
        ):
            if isinstance(node.left.value, str) and isinstance(node.right.value, str):
                return ast.copy_location(ast.Constant(node.left.value + node.right.value), node)
        return node

    def visit_Compare(self, node):
        node = self.generic_visit(node)
        if (
            len(node.ops) == 1
            and isinstance(node.left, ast.Constant)
            and isinstance(node.comparators[0], ast.Name)
            and node.comparators[0].id == "p"
        ):
            if node.left.value not in self.keys:
                if isinstance(node.ops[0], ast.In):
                    return ast.copy_location(ast.Constant(False), node)
                if isinstance(node.ops[0], ast.NotIn):
                    return ast.copy_location(ast.Constant(True), node)
        return node

    def visit_BoolOp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.op, ast.And):
            if any(isinstance(item, ast.Constant) and item.value is False for item in node.values):
                return ast.copy_location(ast.Constant(False), node)
            node.values = [
                item
                for item in node.values
                if not (isinstance(item, ast.Constant) and item.value is True)
            ]
        elif isinstance(node.op, ast.Or):
            if any(isinstance(item, ast.Constant) and item.value is True for item in node.values):
                return ast.copy_location(ast.Constant(True), node)
            node.values = [
                item
                for item in node.values
                if not (isinstance(item, ast.Constant) and item.value is False)
            ]
        if not node.values:
            return ast.copy_location(ast.Constant(isinstance(node.op, ast.And)), node)
        return node.values[0] if len(node.values) == 1 else node

    def visit_If(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and type(node.test.value) is bool:
            return node.body if node.test.value else node.orelse
        if not node.body:
            return []
        return node

    def visit_Call(self, node):
        node = self.generic_visit(node)
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "any"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.GeneratorExp)
        ):
            gen = node.args[0]
            if len(gen.generators) == 1:
                clause = gen.generators[0]
                test = gen.elt
                if (
                    isinstance(clause.target, ast.Name)
                    and isinstance(clause.iter, (ast.Tuple, ast.List))
                    and isinstance(test, ast.Compare)
                ):
                    if (
                        isinstance(test.left, ast.Name)
                        and test.left.id == clause.target.id
                        and len(test.ops) == 1
                        and isinstance(test.ops[0], ast.In)
                        and isinstance(test.comparators[0], ast.Name)
                        and test.comparators[0].id == "p"
                    ):
                        clause.iter.elts = [
                            item
                            for item in clause.iter.elts
                            if not isinstance(item, ast.Constant) or item.value in self.keys
                        ]
                        if not clause.iter.elts:
                            return ast.copy_location(ast.Constant(False), node)
        return node

    def visit_Expr(self, node):
        node = self.generic_visit(node)
        call = node.value
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
            return node
        optional = {
            "_position": {"x", "y", "w", "h"},
            "_mapped": {"cmap", "vmin", "vmax"},
            "_offset_text": {"dx", "dy"},
        }
        if call.func.id in optional and not self.keys.intersection(optional[call.func.id]):
            return []
        if (
            call.func.id == "_common"
            and len(call.args) == 3
            and isinstance(call.args[2], (ast.Tuple, ast.List))
        ):
            call.args[2].elts = [
                item
                for item in call.args[2].elts
                if not isinstance(item, ast.Constant) or item.value in self.keys
            ]
            if not call.args[2].elts:
                return []
        return node

    def visit_For(self, node):
        # Fixed axes/attribute loops can be simplified without changing their
        # order.  Never unroll dynamic artist or data loops.
        if (
            isinstance(node.iter, (ast.Tuple, ast.List))
            and len(node.iter.elts) <= 12
            and not node.orelse
        ):
            names = (
                [node.target.id]
                if isinstance(node.target, ast.Name)
                else [x.id for x in node.target.elts]
                if isinstance(node.target, ast.Tuple)
                and all(isinstance(x, ast.Name) for x in node.target.elts)
                else []
            )
            rows = []
            for item in node.iter.elts:
                values = (
                    [item]
                    if len(names) == 1
                    else item.elts
                    if isinstance(item, (ast.Tuple, ast.List))
                    else []
                )
                if len(values) != len(names) or not all(
                    isinstance(value, ast.Constant) for value in values
                ):
                    break
                rows.append(dict(zip(names, values)))
            else:
                if names:
                    result = []
                    for substitutions in rows:
                        for statement in node.body:
                            statement = _Substitute(substitutions).visit(copy.deepcopy(statement))
                            transformed = self.visit(statement)
                            if transformed:
                                result.extend(
                                    transformed if isinstance(transformed, list) else [transformed]
                                )
                    return result
        return self.generic_visit(node)


class _OverlayBranches(ast.NodeTransformer):
    """Specialize only our kind-dispatch blocks, never the user's source."""

    def __init__(self, allowed):
        self.allowed = allowed

    def visit_If(self, node):
        test = node.test
        if (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and ast.unparse(test.left) in {"kind", "p.get('kind')"}
        ):
            op, arg = test.ops[0], test.comparators[0]
            options = set()
            if isinstance(op, ast.Eq) and isinstance(arg, ast.Constant):
                options = {arg.value}
            elif (
                isinstance(op, ast.In)
                and isinstance(arg, ast.Tuple)
                and all(isinstance(item, ast.Constant) for item in arg.elts)
            ):
                options = {item.value for item in arg.elts}
            if options:
                if self.allowed.issubset(options):
                    node.test = ast.Constant(True)
                elif self.allowed.isdisjoint(options):
                    node.test = ast.Constant(False)
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
            return node.body if node.test.value else node.orelse
        return node

    def visit_FunctionDef(self, node):
        node = self.generic_visit(node)
        for i, item in enumerate(node.body):
            if isinstance(item, (ast.Return, ast.Raise)):
                node.body = node.body[: i + 1]
                break
        return node


def overlay_source(source, allowed):
    return ast.unparse(_OverlayBranches(allowed).visit(ast.parse(source)))


def prune_source(source, keys):
    keys = set(keys)
    # Colorbar setters translate these public names to ordinary tick keys.
    keys.update(
        alias
        for key, alias in (("ticksize", "size"), ("tickcolor", "color"), ("tickpad", "pad"))
        if key in keys
    )
    tree = _Prune(keys).visit(ast.parse(source))
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.FunctionDef, ast.For, ast.While, ast.If, ast.With, ast.Try))
            and not node.body
        ):
            node.body = [ast.Pass()]
    return ast.unparse(ast.fix_missing_locations(tree))
