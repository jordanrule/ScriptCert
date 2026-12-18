from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple, Union


@dataclass(frozen=True)
class NumV:
    value: int


@dataclass(frozen=True)
class SomeV:
    value: "Value"


@dataclass(frozen=True)
class UndefV:
    pass


@dataclass(frozen=True)
class NullV:
    pass


@dataclass(frozen=True)
class ObjV:
    """Immutable record of own data properties, newest definition first (Coq `VObj`)."""

    fields: Tuple[Tuple[str, "Value"], ...] = ()


@dataclass(frozen=True)
class TypeErrorV:
    """The TypeError thrown by a member access on null or undefined (Coq `VTypeError`)."""


Value = Union[NumV, SomeV, UndefV, NullV, ObjV, TypeErrorV]
UNDEF = UndefV()
NULL = NullV()
TYPE_ERROR = TypeErrorV()


@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Add:
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Sub:
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Mul:
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Neg:
    value: "Expr"


@dataclass(frozen=True)
class SomeExpr:
    value: "Expr"


@dataclass(frozen=True)
class OptChain:
    receiver: "Expr"


@dataclass(frozen=True)
class Throw:
    """`throw` in expression position (TC39 proposal-throw-expressions); mirrors Coq `EThrow`."""

    value: "Expr"


@dataclass(frozen=True)
class NullLit:
    pass


@dataclass(frozen=True)
class UndefLit:
    pass


@dataclass(frozen=True)
class ObjEmpty:
    pass


@dataclass(frozen=True)
class ObjExtend:
    """`{...base, key: value}`; object literals are chains of these from `ObjEmpty`."""

    base: "Expr"
    key: str
    value: "Expr"


@dataclass(frozen=True)
class Get:
    """Plain member access `receiver.key`."""

    receiver: "Expr"
    key: str


@dataclass(frozen=True)
class OptGet:
    """Optional chain `receiver?.key.rest[0].rest[1]...`, short-circuiting as a whole."""

    receiver: "Expr"
    key: str
    rest: Tuple[str, ...] = ()


@dataclass(frozen=True)
class PNum:
    value: int


@dataclass(frozen=True)
class PSome:
    pass


@dataclass(frozen=True)
class PUndef:
    pass


@dataclass(frozen=True)
class PNull:
    pass


@dataclass(frozen=True)
class PWildcard:
    pass


Pattern = Union[PNum, PSome, PUndef, PNull, PWildcard]
MatchArm = Tuple[Pattern, Value]


@dataclass(frozen=True)
class MatchConst:
    scrutinee: "Expr"
    arms: List[MatchArm]
    default: Value


Expr = Union[
    Num, Add, Sub, Mul, Neg, SomeExpr, OptChain, Throw, MatchConst, NullLit, UndefLit, ObjEmpty, ObjExtend, Get, OptGet
]


@dataclass(frozen=True)
class Push:
    value: Value


@dataclass(frozen=True)
class IAdd:
    pass


@dataclass(frozen=True)
class ISub:
    pass


@dataclass(frozen=True)
class IMul:
    pass


@dataclass(frozen=True)
class INeg:
    pass


@dataclass(frozen=True)
class IMakeSome:
    pass


@dataclass(frozen=True)
class IOptChain:
    pass


@dataclass(frozen=True)
class IThrow:
    pass


@dataclass(frozen=True)
class IMatchConst:
    arms: List[MatchArm]
    default: Value


@dataclass(frozen=True)
class IObjExtend:
    key: str


@dataclass(frozen=True)
class IGet:
    key: str


@dataclass(frozen=True)
class IOptBlock:
    """Structured short-circuit block: a null/undefined top becomes undefined and the body is skipped."""

    body: Tuple["Instr", ...]


Instr = Union[Push, IAdd, ISub, IMul, INeg, IMakeSome, IOptChain, IThrow, IMatchConst, IObjExtend, IGet, IOptBlock]


# Completion records (Coq `completion`): every evaluation ends normally or abruptly.
@dataclass(frozen=True)
class Normal:
    value: Value


@dataclass(frozen=True)
class Thrown:
    value: Value


Completion = Union[Normal, Thrown]


# Machine states (Coq `machine_state`).
@dataclass(frozen=True)
class MNormal:
    stack: Tuple[Value, ...]


@dataclass(frozen=True)
class MThrow:
    value: Value


MachineState = Union[MNormal, MThrow]


class ThrowCompletion(Exception):
    """Raised by the value-returning helpers when evaluation completes abruptly."""

    def __init__(self, value: Value) -> None:
        super().__init__(f"uncaught throw: {render_value(value)}")
        self.value = value


def continue_with(completion: Completion, stack: Sequence[Value]) -> MachineState:
    """Coq `continue_with`: the machine state a completion should leave on top of `stack`."""
    if isinstance(completion, Normal):
        return MNormal((completion.value,) + tuple(stack))
    return MThrow(completion.value)


def render_value(value: Value) -> str:
    if isinstance(value, NumV):
        return str(value.value)
    if isinstance(value, SomeV):
        return f"some({render_value(value.value)})"
    if isinstance(value, UndefV):
        return "undef"
    if isinstance(value, NullV):
        return "null"
    if isinstance(value, TypeErrorV):
        return "TypeError"
    if isinstance(value, ObjV):
        # Show each own property once, in definition order, with its current value.
        current: dict = {}
        for key, item in reversed(value.fields):
            current[key] = item
        return "{" + ", ".join(f"{key}: {render_value(item)}" for key, item in current.items()) + "}"
    raise TypeError(f"Unknown value node: {value!r}")


def _lift_binop(left: Value, right: Value, op: str) -> Value:
    if isinstance(left, NumV) and isinstance(right, NumV):
        if op == "add":
            return NumV(left.value + right.value)
        if op == "sub":
            return NumV(left.value - right.value)
        if op == "mul":
            return NumV(left.value * right.value)
    return UNDEF


def _lift_neg(value: Value) -> Value:
    if isinstance(value, NumV):
        return NumV(-value.value)
    return UNDEF


def _opt_chain_value(value: Value) -> Value:
    if isinstance(value, SomeV):
        return value.value
    return UNDEF


def is_nullish(value: Value) -> bool:
    return isinstance(value, (UndefV, NullV))


def lookup_prop(fields: Sequence[Tuple[str, Value]], key: str) -> Optional[Value]:
    for name, item in fields:
        if name == key:
            return item
    return None


def get_prop(value: Value, key: str) -> Completion:
    """Mirrors Coq `get_prop`: `value.key`, throwing a TypeError on null or undefined."""
    if is_nullish(value):
        return Thrown(TYPE_ERROR)
    if isinstance(value, ObjV):
        found = lookup_prop(value.fields, key)
        return Normal(UNDEF if found is None else found)
    return Normal(UNDEF)


def obj_extend(base: Value, key: str, value: Value) -> Value:
    """Mirrors Coq `obj_extend`: `{...base, key: value}`."""
    fields = base.fields if isinstance(base, ObjV) else ()
    return ObjV(((key, value),) + fields)


def get_chain(value: Value, keys: Sequence[str]) -> Completion:
    """Mirrors Coq `get_chain`: `value.k1.k2...kn`."""
    for key in keys:
        step = get_prop(value, key)
        if isinstance(step, Thrown):
            return step
        value = step.value
    return Normal(value)


def pattern_matches(pattern: Pattern, value: Value) -> bool:
    if isinstance(pattern, PNum):
        return isinstance(value, NumV) and value.value == pattern.value
    if isinstance(pattern, PSome):
        return isinstance(value, SomeV)
    if isinstance(pattern, PUndef):
        return isinstance(value, UndefV)
    if isinstance(pattern, PNull):
        return isinstance(value, NullV)
    if isinstance(pattern, PWildcard):
        return True
    raise TypeError(f"Unknown pattern node: {pattern!r}")


def select_branch_value(value: Value, arms: Sequence[MatchArm], default: Value) -> Value:
    for pattern, rhs in arms:
        if pattern_matches(pattern, value):
            return rhs
    return default


def evaluate(expr: Expr) -> Completion:
    """Source semantics; mirrors Coq `eval` (left-to-right, abrupt completions short-circuit)."""
    if isinstance(expr, Num):
        return Normal(NumV(expr.value))
    if isinstance(expr, (Add, Sub, Mul)):
        left = evaluate(expr.left)
        if isinstance(left, Thrown):
            return left
        right = evaluate(expr.right)
        if isinstance(right, Thrown):
            return right
        op = "add" if isinstance(expr, Add) else "sub" if isinstance(expr, Sub) else "mul"
        return Normal(_lift_binop(left.value, right.value, op))
    if isinstance(expr, (Neg, SomeExpr, OptChain, Throw, MatchConst)):
        inner_expr = (
            expr.receiver if isinstance(expr, OptChain)
            else expr.scrutinee if isinstance(expr, MatchConst)
            else expr.value
        )
        inner = evaluate(inner_expr)
        if isinstance(inner, Thrown):
            return inner
        value = inner.value
        if isinstance(expr, Neg):
            return Normal(_lift_neg(value))
        if isinstance(expr, SomeExpr):
            return Normal(SomeV(value))
        if isinstance(expr, OptChain):
            return Normal(_opt_chain_value(value))
        if isinstance(expr, Throw):
            return Thrown(value)
        return Normal(select_branch_value(value, expr.arms, expr.default))
    if isinstance(expr, NullLit):
        return Normal(NULL)
    if isinstance(expr, UndefLit):
        return Normal(UNDEF)
    if isinstance(expr, ObjEmpty):
        return Normal(ObjV())
    if isinstance(expr, ObjExtend):
        base = evaluate(expr.base)
        if isinstance(base, Thrown):
            return base
        item = evaluate(expr.value)
        if isinstance(item, Thrown):
            return item
        return Normal(obj_extend(base.value, expr.key, item.value))
    if isinstance(expr, (Get, OptGet)):
        receiver = evaluate(expr.receiver)
        if isinstance(receiver, Thrown):
            return receiver
        if isinstance(expr, Get):
            return get_prop(receiver.value, expr.key)
        if is_nullish(receiver.value):
            return Normal(UNDEF)
        return get_chain(receiver.value, (expr.key,) + tuple(expr.rest))
    raise TypeError(f"Unknown expression node: {expr!r}")


def eval_expr(expr: Expr) -> Value:
    """Value of a normally completing expression; raises `ThrowCompletion` on an abrupt one."""
    completion = evaluate(expr)
    if isinstance(completion, Thrown):
        raise ThrowCompletion(completion.value)
    return completion.value


def throws_expr(expr: Expr) -> bool:
    """Mirrors Coq `throws_expr`: a static over-approximation of possible abrupt completion."""
    if isinstance(expr, Num):
        return False
    if isinstance(expr, (Add, Sub, Mul)):
        return throws_expr(expr.left) or throws_expr(expr.right)
    if isinstance(expr, Throw):
        return True
    if isinstance(expr, OptChain):
        return throws_expr(expr.receiver)
    if isinstance(expr, MatchConst):
        return throws_expr(expr.scrutinee)
    if isinstance(expr, (Neg, SomeExpr)):
        return throws_expr(expr.value)
    if isinstance(expr, (NullLit, UndefLit, ObjEmpty)):
        return False
    if isinstance(expr, ObjExtend):
        return throws_expr(expr.base) or throws_expr(expr.value)
    if isinstance(expr, Get):
        return True
    if isinstance(expr, OptGet):
        return bool(expr.rest) or throws_expr(expr.receiver)
    raise TypeError(f"Unknown expression node: {expr!r}")


def compile_expr(expr: Expr) -> List[Instr]:
    if isinstance(expr, Num):
        return [Push(NumV(expr.value))]
    if isinstance(expr, Add):
        return compile_expr(expr.left) + compile_expr(expr.right) + [IAdd()]
    if isinstance(expr, Sub):
        return compile_expr(expr.left) + compile_expr(expr.right) + [ISub()]
    if isinstance(expr, Mul):
        return compile_expr(expr.left) + compile_expr(expr.right) + [IMul()]
    if isinstance(expr, Neg):
        return compile_expr(expr.value) + [INeg()]
    if isinstance(expr, SomeExpr):
        return compile_expr(expr.value) + [IMakeSome()]
    if isinstance(expr, OptChain):
        return compile_expr(expr.receiver) + [IOptChain()]
    if isinstance(expr, Throw):
        return compile_expr(expr.value) + [IThrow()]
    if isinstance(expr, MatchConst):
        return compile_expr(expr.scrutinee) + [IMatchConst(expr.arms, expr.default)]
    if isinstance(expr, NullLit):
        return [Push(NULL)]
    if isinstance(expr, UndefLit):
        return [Push(UNDEF)]
    if isinstance(expr, ObjEmpty):
        return [Push(ObjV())]
    if isinstance(expr, ObjExtend):
        return compile_expr(expr.base) + compile_expr(expr.value) + [IObjExtend(expr.key)]
    if isinstance(expr, Get):
        return compile_expr(expr.receiver) + [IGet(expr.key)]
    if isinstance(expr, OptGet):
        body = tuple(IGet(key) for key in (expr.key,) + tuple(expr.rest))
        return compile_expr(expr.receiver) + [IOptBlock(body)]
    raise TypeError(f"Unknown expression node: {expr!r}")


def execute(program: Sequence[Instr], initial: Optional[MachineState] = None) -> MachineState:
    """Target semantics; mirrors Coq `run`. A thrown state halts execution."""
    state: MachineState = MNormal(()) if initial is None else initial
    if isinstance(state, MThrow):
        return state
    # Coq stacks grow at the head; keep the Python list top-at-end and convert at the boundary.
    stack: List[Value] = list(reversed(state.stack))
    thrown = _run(program, stack)
    if thrown is not None:
        return MThrow(thrown.value)
    return MNormal(tuple(reversed(stack)))


def _run(program: Sequence[Instr], stack: List[Value]) -> Optional[Thrown]:
    """Run `program` on `stack` in place; return the thrown completion, if any (Coq `run_with`)."""
    for instr in program:
        if isinstance(instr, IThrow):
            if not stack:
                raise ValueError("Malformed program: IThrow needs one operand")
            return Thrown(stack.pop())
        if isinstance(instr, IGet):
            if not stack:
                raise ValueError("Malformed program: IGet needs one operand")
            result = get_prop(stack.pop(), instr.key)
            if isinstance(result, Thrown):
                return result
            stack.append(result.value)
        elif isinstance(instr, IOptBlock):
            if not stack:
                raise ValueError("Malformed program: IOptBlock needs one operand")
            if is_nullish(stack[-1]):
                stack[-1] = UNDEF
            else:
                thrown = _run(instr.body, stack)
                if thrown is not None:
                    return thrown
        else:
            _step_normal(instr, stack)
    return None


def run_program(program: Sequence[Instr]) -> List[Value]:
    """Final stack (bottom first) of a normally completing program; raises `ThrowCompletion` otherwise."""
    state = execute(program)
    if isinstance(state, MThrow):
        raise ThrowCompletion(state.value)
    return list(reversed(state.stack))


def _step_normal(instr: Instr, stack: List[Value]) -> None:
    """One non-throwing machine step on a normal stack (top at the end of the list)."""
    if isinstance(instr, Push):
        stack.append(instr.value)
    elif isinstance(instr, IAdd):
        if len(stack) < 2:
            raise ValueError("Malformed program: IAdd needs two operands")
        right = stack.pop()
        left = stack.pop()
        stack.append(_lift_binop(left, right, "add"))
    elif isinstance(instr, ISub):
        if len(stack) < 2:
            raise ValueError("Malformed program: ISub needs two operands")
        right = stack.pop()
        left = stack.pop()
        stack.append(_lift_binop(left, right, "sub"))
    elif isinstance(instr, IMul):
        if len(stack) < 2:
            raise ValueError("Malformed program: IMul needs two operands")
        right = stack.pop()
        left = stack.pop()
        stack.append(_lift_binop(left, right, "mul"))
    elif isinstance(instr, INeg):
        if not stack:
            raise ValueError("Malformed program: INeg needs one operand")
        value = stack.pop()
        stack.append(_lift_neg(value))
    elif isinstance(instr, IMakeSome):
        if not stack:
            raise ValueError("Malformed program: IMakeSome needs one operand")
        value = stack.pop()
        stack.append(SomeV(value))
    elif isinstance(instr, IOptChain):
        if not stack:
            raise ValueError("Malformed program: IOptChain needs one operand")
        value = stack.pop()
        stack.append(_opt_chain_value(value))
    elif isinstance(instr, IMatchConst):
        if not stack:
            raise ValueError("Malformed program: IMatchConst needs one operand")
        value = stack.pop()
        stack.append(select_branch_value(value, instr.arms, instr.default))
    elif isinstance(instr, IObjExtend):
        if len(stack) < 2:
            raise ValueError("Malformed program: IObjExtend needs two operands")
        value = stack.pop()
        base = stack.pop()
        stack.append(obj_extend(base, instr.key, value))
    else:
        raise TypeError(f"Unknown instruction: {instr!r}")


def check_semantic_preservation(expr: Expr) -> bool:
    """Executable instance of Coq `compile_correct`:
    run (compile e) (MNormal []) = Some (continue_with (eval e) [])."""
    return execute(compile_expr(expr)) == continue_with(evaluate(expr), ())


def parse_value(node: object) -> Value:
    if isinstance(node, int):
        return NumV(node)
    if isinstance(node, str) and node == "undef":
        return UNDEF
    if isinstance(node, str) and node == "null":
        return NULL
    if isinstance(node, list) and len(node) == 2 and node[0] == "some":
        return SomeV(parse_value(node[1]))
    if isinstance(node, dict):
        value: Value = ObjV()
        for key, item in node.items():
            value = obj_extend(value, key, parse_value(item))
        return value
    raise ValueError(f"Unsupported value encoding: {node!r}")


def parse_pattern(node: object) -> Pattern:
    if isinstance(node, list) and len(node) == 2 and node[0] == "num" and isinstance(node[1], int):
        return PNum(node[1])
    if isinstance(node, str) and node == "some":
        return PSome()
    if isinstance(node, str) and node == "undef":
        return PUndef()
    if isinstance(node, str) and node == "null":
        return PNull()
    if isinstance(node, str) and node == "_":
        return PWildcard()
    raise ValueError(f"Unsupported pattern encoding: {node!r}")


def _parse_key(node: object, form: str) -> str:
    if not isinstance(node, str):
        raise ValueError(f"{form} property names must be strings, got {node!r}")
    return node


def parse_expr(node: object) -> Expr:
    if isinstance(node, bool):
        raise ValueError(f"Unsupported expression encoding: {node!r}")
    if isinstance(node, int):
        return Num(node)
    if node == "null":
        return NullLit()
    if node in ("undef", "undefined"):
        return UndefLit()
    if isinstance(node, list):
        if not node:
            raise ValueError("Expression list cannot be empty")
        op = node[0]
        if op in {"add", "sub", "mul"}:
            if len(node) != 3:
                raise ValueError(f"{op} expects [\"{op}\", lhs, rhs]")
            left = parse_expr(node[1])
            right = parse_expr(node[2])
            if op == "add":
                return Add(left, right)
            if op == "sub":
                return Sub(left, right)
            return Mul(left, right)
        if op == "neg":
            if len(node) != 2:
                raise ValueError("neg expects [\"neg\", value]")
            return Neg(parse_expr(node[1]))
        if op == "some":
            if len(node) != 2:
                raise ValueError("some expects [\"some\", value]")
            return SomeExpr(parse_expr(node[1]))
        if op == "opt_chain":
            if len(node) != 2:
                raise ValueError("opt_chain expects [\"opt_chain\", receiver]")
            return OptChain(parse_expr(node[1]))
        if op == "throw":
            if len(node) != 2:
                raise ValueError("throw expects [\"throw\", value]")
            return Throw(parse_expr(node[1]))
        if op == "match":
            if len(node) != 4 or not isinstance(node[2], list):
                raise ValueError("match expects [\"match\", scrutinee, arms, default]")
            scrutinee = parse_expr(node[1])
            arms: List[MatchArm] = []
            for arm in node[2]:
                if not isinstance(arm, list) or len(arm) != 2:
                    raise ValueError("Each match arm must be [pattern, value]")
                arms.append((parse_pattern(arm[0]), parse_value(arm[1])))
            return MatchConst(scrutinee, arms, parse_value(node[3]))
        if op == "obj":
            # ["obj", [[key, expr], ...]] is the object literal {key: expr, ...}.
            if len(node) != 2 or not isinstance(node[1], list):
                raise ValueError("obj expects [\"obj\", [[key, value], ...]]")
            obj: Expr = ObjEmpty()
            for entry in node[1]:
                if not isinstance(entry, list) or len(entry) != 2:
                    raise ValueError("Each obj entry must be [key, value]")
                obj = ObjExtend(obj, _parse_key(entry[0], "obj"), parse_expr(entry[1]))
            return obj
        if op == "get":
            if len(node) != 3:
                raise ValueError("get expects [\"get\", receiver, key]")
            return Get(parse_expr(node[1]), _parse_key(node[2], "get"))
        if op == "opt_get":
            # ["opt_get", receiver, k1, k2, ...] is receiver?.k1.k2...
            if len(node) < 3:
                raise ValueError("opt_get expects [\"opt_get\", receiver, key, ...more keys]")
            keys = [_parse_key(key, "opt_get") for key in node[2:]]
            return OptGet(parse_expr(node[1]), keys[0], tuple(keys[1:]))
        raise ValueError("Only add/sub/mul/neg/some/opt_chain/throw/match/obj/get/opt_get forms are supported")
    raise ValueError(f"Unsupported expression encoding: {node!r}")


def render_program(program: Sequence[Instr]) -> List[str]:
    rendered: List[str] = []
    for instr in program:
        if isinstance(instr, IOptBlock):
            rendered.append("IOPT_BLOCK {")
            rendered.extend(f"  {line}" for line in render_program(instr.body))
            rendered.append("}")
            continue
        if isinstance(instr, Push):
            rendered.append(f"PUSH {render_value(instr.value)}")
        elif isinstance(instr, IAdd):
            rendered.append("IADD")
        elif isinstance(instr, ISub):
            rendered.append("ISUB")
        elif isinstance(instr, IMul):
            rendered.append("IMUL")
        elif isinstance(instr, INeg):
            rendered.append("INEG")
        elif isinstance(instr, IMakeSome):
            rendered.append("IMAKE_SOME")
        elif isinstance(instr, IOptChain):
            rendered.append("IOPT_CHAIN")
        elif isinstance(instr, IThrow):
            rendered.append("ITHROW")
        elif isinstance(instr, IMatchConst):
            rendered.append(f"IMATCH_CONST arms={len(instr.arms)} default={render_value(instr.default)}")
        elif isinstance(instr, IObjExtend):
            rendered.append(f"IOBJ_EXTEND {instr.key}")
        elif isinstance(instr, IGet):
            rendered.append(f"IGET {instr.key}")
        else:
            raise TypeError(f"Unknown instruction: {instr!r}")
    return rendered



def render_completion(completion: Completion) -> str:
    if isinstance(completion, Normal):
        return f"normal({render_value(completion.value)})"
    return f"throw({render_value(completion.value)})"


def render_state(state: MachineState) -> str:
    if isinstance(state, MNormal):
        return "normal[" + ", ".join(render_value(v) for v in state.stack) + "]"
    return f"throw({render_value(state.value)})"
