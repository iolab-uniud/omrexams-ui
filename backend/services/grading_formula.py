import ast
import math
import operator

import numpy as np


PARAMETERS = ("correct", "marked", "missing", "wrong", "size")
ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
              ast.Div: operator.truediv, ast.Mod: operator.mod}
COMPARISONS = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
               ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
               ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b}
FUNCTIONS = {"len": len, "min": min, "max": max, "abs": abs}
ALLOWED = {
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Assign, ast.If,
    ast.Return, ast.Tuple, ast.List, ast.Name, ast.Load, ast.Store, ast.Constant,
    ast.BinOp, ast.UnaryOp, ast.UAdd, ast.USub, ast.Not, ast.Compare, ast.IfExp,
    ast.BoolOp, ast.And, ast.Or, ast.Call, *ARITHMETIC, *COMPARISONS,
}


def _error(node, message):
    line = getattr(node, "lineno", None)
    return ValueError(f"Riga {line}: {message}" if line else message)


def compile_grading_formula(source):
    if not source.strip() or len(source) > 4096:
        raise ValueError("Inserisci una funzione Python di massimo 4096 caratteri.")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"Riga {exc.lineno}: sintassi Python non valida ({exc.msg}).") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 256:
        raise ValueError("La funzione Python è troppo complessa.")
    returned_pairs = {node.value for node in nodes if isinstance(node, ast.Return)}
    for node in nodes:
        if type(node) not in ALLOWED:
            raise _error(node, f"Costrutto non supportato: {type(node).__name__}.")
        if isinstance(node, ast.Call) and (
            not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords
        ):
            raise _error(node, "Sono ammesse solo le funzioni len, min, max e abs.")
        if isinstance(node, ast.Assign) and (
            len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name)
        ):
            raise _error(node, "Assegna il valore a una singola variabile.")
        if isinstance(node, (ast.List, ast.Tuple)) and (node not in returned_pairs or len(node.elts) != 2):
            raise _error(node, "La coppia (punti, massimo) va scritta direttamente dopo return.")
        if isinstance(node, ast.Return) and not isinstance(node.value, (ast.List, ast.Tuple)):
            raise _error(node, "Restituisci la coppia (punti, massimo).")
        if isinstance(node, ast.Constant):
            value = node.value
            if not (type(value) in (bool, float, int) or
                    isinstance(value, str) and len(value) == 1 and "A" <= value <= "Z"):
                raise _error(node, "Usa solo numeri, booleani o singole lettere di risposta.")

    signature = "def assegna_punti(correct, marked, missing, wrong, size):"
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError(f"Definisci una sola funzione: {signature}")
    function = tree.body[0]
    args = function.args
    if (function.name != "assegna_punti" or function.decorator_list or function.returns
            or args.posonlyargs or args.vararg or args.kwonlyargs or args.kwarg or args.defaults
            or tuple(arg.arg for arg in args.args) != PARAMETERS
            or any(arg.annotation for arg in args.args)):
        raise ValueError(f"Usa la firma: {signature}")
    if sum(isinstance(node, ast.FunctionDef) for node in nodes) != 1:
        raise ValueError("Non sono ammesse funzioni annidate.")
    if not any(isinstance(node, ast.Return) for node in nodes):
        raise ValueError("La funzione deve restituire (punti, massimo).")

    def score(correct, marked, missing, wrong, size):
        values = dict(zip(PARAMETERS, (correct, marked, missing, wrong, size)))
        result = _block(function.body, values)
        if not isinstance(result, tuple) or len(result) != 2:
            raise ValueError("La funzione deve restituire (punti, massimo).")
        if not all(type(value) in (int, float) and math.isfinite(value) for value in result) or result[1] <= 0:
            raise ValueError("Restituisci due numeri finiti, con un massimo maggiore di zero.")
        return np.array(result, dtype=float)

    return score


def _block(body, values):
    for node in body:
        if isinstance(node, ast.Return):
            return _expression(node.value, values)
        if isinstance(node, ast.If):
            branch = node.body if _expression(node.test, values) else node.orelse
            result = _block(branch, values)
            if result is not None:
                return result
        elif isinstance(node, ast.Assign):
            values[node.targets[0].id] = _expression(node.value, values)


def _expression(node, values):
    try:
        if isinstance(node, ast.Constant):
            return float(node.value) if type(node.value) is int else node.value
        if isinstance(node, ast.Name):
            return values[node.id]
        if isinstance(node, (ast.Tuple, ast.List)):
            return tuple(_expression(item, values) for item in node.elts)
        if isinstance(node, ast.Call):
            return FUNCTIONS[node.func.id](*(_expression(arg, values) for arg in node.args))
        if isinstance(node, ast.BinOp):
            return ARITHMETIC[type(node.op)](float(_expression(node.left, values)), float(_expression(node.right, values)))
        if isinstance(node, ast.UnaryOp):
            value = _expression(node.operand, values)
            if isinstance(node.op, ast.Not):
                return not value
            return -float(value) if isinstance(node.op, ast.USub) else float(value)
        if isinstance(node, ast.Compare):
            left = _expression(node.left, values)
            for op, comparator in zip(node.ops, node.comparators):
                right = _expression(comparator, values)
                if not COMPARISONS[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return _expression(node.body if _expression(node.test, values) else node.orelse, values)
        if isinstance(node, ast.BoolOp):
            value = _expression(node.values[0], values)
            for item in node.values[1:]:
                if bool(value) != isinstance(node.op, ast.And):
                    break
                value = _expression(item, values)
            return value
    except (ArithmeticError, KeyError, TypeError) as exc:
        raise _error(node, f"Espressione non valida ({exc}).") from exc
    raise _error(node, "Espressione non supportata.")
