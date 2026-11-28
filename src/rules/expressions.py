"""A very small, safe evaluator for rule conditions. No function calls, no attributes."""

from __future__ import annotations

import ast
import operator

OPERATORS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


class RuleError(ValueError):
    pass


def evaluate(condition: str, context: dict) -> bool:
    """True when the condition holds. Any comparison with a missing value is False.

    An unknown variable name raises, so a typo in the configuration cannot silently disable
    a safety rule.
    """

    def walk(node):
        if isinstance(node, ast.BoolOp):
            results = [walk(v) for v in node.values]  # evaluate all, so typos always surface
            return all(results) if isinstance(node.op, ast.And) else any(results)
        if isinstance(node, ast.Compare):
            left = walk(node.left)
            outcome = True
            for op, right_node in zip(node.ops, node.comparators, strict=True):
                function = OPERATORS.get(type(op))
                if function is None:
                    raise RuleError(f"Unsupported operator in {condition!r}")
                right = walk(right_node)
                if left is None or right is None:
                    outcome = False
                else:
                    outcome = outcome and bool(function(left, right))
                left = right
            return outcome
        if isinstance(node, ast.Name):
            if node.id not in context:
                raise RuleError(f"Unknown variable {node.id!r} in {condition!r}")
            return context[node.id]
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.List | ast.Tuple):
            return [walk(e) for e in node.elts]
        raise RuleError(f"Unsupported expression in {condition!r}")

    return bool(walk(ast.parse(condition, mode="eval").body))
