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


Value = Union[NumV, SomeV, UndefV]
UNDEF = UndefV()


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
class PNum:
    value: int


@dataclass(frozen=True)
class PSome:
    pass


@dataclass(frozen=True)
class PUndef:
    pass


@dataclass(frozen=True)
class PWildcard:
    pass


Pattern = Union[PNum, PSome, PUndef, PWildcard]
MatchArm = Tuple[Pattern, Value]


@dataclass(frozen=True)
class MatchConst:
    scrutinee: "Expr"
    arms: List[MatchArm]
    default: Value


Expr = Union[Num, Add, Sub, Mul, Neg, SomeExpr, OptChain, Throw, MatchConst]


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


Instr = Union[Push, IAdd, ISub, IMul, INeg, IMakeSome, IOptChain, IThrow, IMatchConst]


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


def pattern_matches(pattern: Pattern, value: Value) -> bool:
    if isinstance(pattern, PNum):
        return isinstance(value, NumV) and value.value == pattern.value
    if isinstance(pattern, PSome):
        return isinstance(value, SomeV)
    if isinstance(pattern, PUndef):
        return isinstance(value, UndefV)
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
    raise TypeError(f"Unknown expression node: {expr!r}")


def execute(program: Sequence[Instr], initial: Optional[MachineState] = None) -> MachineState:
    """Target semantics; mirrors Coq `run`. A thrown state halts execution."""
    state: MachineState = MNormal(()) if initial is None else initial
    if isinstance(state, MThrow):
        return state
    # Coq stacks grow at the head; keep the Python list top-at-end and convert at the boundary.
    stack: List[Value] = list(reversed(state.stack))
    for instr in program:
        if isinstance(instr, IThrow):
            if not stack:
                raise ValueError("Malformed program: IThrow needs one operand")
            return MThrow(stack.pop())
        _step_normal(instr, stack)
    return MNormal(tuple(reversed(stack)))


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
    if isinstance(node, list) and len(node) == 2 and node[0] == "some":
        return SomeV(parse_value(node[1]))
    raise ValueError(f"Unsupported value encoding: {node!r}")


def parse_pattern(node: object) -> Pattern:
    if isinstance(node, list) and len(node) == 2 and node[0] == "num" and isinstance(node[1], int):
        return PNum(node[1])
    if isinstance(node, str) and node == "some":
        return PSome()
    if isinstance(node, str) and node == "undef":
        return PUndef()
    if isinstance(node, str) and node == "_":
        return PWildcard()
    raise ValueError(f"Unsupported pattern encoding: {node!r}")


def parse_expr(node: object) -> Expr:
    if isinstance(node, int):
        return Num(node)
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
        raise ValueError("Only add/sub/mul/neg/some/opt_chain/throw/match forms are supported")
    raise ValueError(f"Unsupported expression encoding: {node!r}")


def render_program(program: Sequence[Instr]) -> List[str]:
    rendered: List[str] = []
    for instr in program:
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
