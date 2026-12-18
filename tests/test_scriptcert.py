from __future__ import annotations

import unittest

from src.scriptcert import (
    NULL,
    TYPE_ERROR,
    Get,
    IGet,
    IOptBlock,
    NullLit,
    ObjEmpty,
    ObjExtend,
    ObjV,
    OptGet,
    PNull,
    UndefLit,
    render_value,
    Add,
    MNormal,
    MThrow,
    MatchConst,
    Mul,
    Neg,
    Normal,
    Num,
    NumV,
    OptChain,
    PNum,
    PSome,
    PUndef,
    PWildcard,
    SomeExpr,
    SomeV,
    Sub,
    Throw,
    ThrowCompletion,
    Thrown,
    UNDEF,
    check_semantic_preservation,
    compile_expr,
    eval_expr,
    evaluate,
    execute,
    parse_expr,
    run_program,
    throws_expr,
)


class ScriptCertTests(unittest.TestCase):
    def test_single_number(self) -> None:
        expr = Num(42)
        self.assertEqual(eval_expr(expr), NumV(42))
        self.assertEqual(run_program(compile_expr(expr)), [NumV(42)])
        self.assertTrue(check_semantic_preservation(expr))

    def test_nested_addition(self) -> None:
        expr = Add(Num(2), Add(Num(3), Num(4)))
        self.assertEqual(eval_expr(expr), NumV(9))
        self.assertEqual(run_program(compile_expr(expr)), [NumV(9)])
        self.assertTrue(check_semantic_preservation(expr))

    def test_sub_mul_neg(self) -> None:
        expr = Sub(Mul(Num(3), Num(5)), Neg(Num(2)))
        self.assertEqual(eval_expr(expr), NumV(17))
        self.assertEqual(run_program(compile_expr(expr)), [NumV(17)])
        self.assertTrue(check_semantic_preservation(expr))

    def test_optional_chaining(self) -> None:
        expr = OptChain(SomeExpr(Add(Num(2), Num(5))))
        self.assertEqual(eval_expr(expr), NumV(7))
        self.assertTrue(check_semantic_preservation(expr))

        miss_expr = OptChain(Num(9))
        self.assertEqual(eval_expr(miss_expr), UNDEF)
        self.assertTrue(check_semantic_preservation(miss_expr))

    def test_pattern_matching(self) -> None:
        expr = MatchConst(
            OptChain(SomeExpr(Num(7))),
            [(PNum(7), NumV(1)), (PUndef(), NumV(0)), (PWildcard(), NumV(-1))],
            NumV(99),
        )
        self.assertEqual(eval_expr(expr), NumV(1))
        self.assertTrue(check_semantic_preservation(expr))

        undef_expr = MatchConst(OptChain(Num(3)), [(PNum(1), NumV(100))], NumV(-10))
        self.assertEqual(eval_expr(undef_expr), NumV(-10))
        self.assertTrue(check_semantic_preservation(undef_expr))

        some_expr = MatchConst(SomeExpr(Num(3)), [(PSome(), NumV(77)), (PWildcard(), NumV(-1))], NumV(0))
        self.assertEqual(eval_expr(some_expr), NumV(77))
        self.assertTrue(check_semantic_preservation(some_expr))

    def test_pattern_matching_first_match_wins(self) -> None:
        expr = MatchConst(
            SomeExpr(Num(5)),
            [(PSome(), NumV(1)), (PWildcard(), NumV(2))],
            NumV(0),
        )
        self.assertEqual(eval_expr(expr), NumV(1))
        self.assertEqual(run_program(compile_expr(expr)), [NumV(1)])
        self.assertTrue(check_semantic_preservation(expr))

    def test_parser_for_new_ops(self) -> None:
        expr = parse_expr(["sub", ["mul", 6, ["neg", 2]], ["add", 1, 1]])
        self.assertEqual(eval_expr(expr), NumV(-14))
        self.assertTrue(check_semantic_preservation(expr))

    def test_parser_for_optional_chaining_and_match(self) -> None:
        expr = parse_expr(
            [
                "match",
                ["opt_chain", ["some", ["add", 3, 4]]],
                [[["num", 7], 10], ["undef", 20], ["_", -1]],
                0,
            ]
        )
        self.assertEqual(eval_expr(expr), NumV(10))
        self.assertTrue(check_semantic_preservation(expr))

    def test_grid_of_small_values(self) -> None:
        # Lightweight property-style sweep for many small programs.
        for a in range(-3, 4):
            for b in range(-3, 4):
                for c in range(-3, 4):
                    expr = Add(Add(Num(a), Num(b)), Num(c))
                    self.assertTrue(check_semantic_preservation(expr))

    def test_grid_mixed_ops(self) -> None:
        # Cover compiler stack behavior for mixed binary and unary ops.
        for a in range(-2, 3):
            for b in range(-2, 3):
                expr = Sub(Mul(Num(a), Num(b)), Neg(Num(a)))
                self.assertTrue(check_semantic_preservation(expr))

    def test_grid_optional_chain_match(self) -> None:
        for a in range(-2, 3):
            expr = MatchConst(
                OptChain(SomeExpr(Num(a))),
                [(PNum(a), NumV(a + 1)), (PUndef(), NumV(0))],
                NumV(-99),
            )
            self.assertEqual(eval_expr(expr), NumV(a + 1))
            self.assertTrue(check_semantic_preservation(expr))

    def test_throw_expression(self) -> None:
        expr = Throw(Num(7))
        self.assertEqual(evaluate(expr), Thrown(NumV(7)))
        self.assertEqual(execute(compile_expr(expr)), MThrow(NumV(7)))
        self.assertTrue(check_semantic_preservation(expr))
        with self.assertRaises(ThrowCompletion) as ctx:
            eval_expr(expr)
        self.assertEqual(ctx.exception.value, NumV(7))
        with self.assertRaises(ThrowCompletion):
            run_program(compile_expr(expr))

    def test_throw_propagates_left_to_right(self) -> None:
        # The left operand's throw wins and the right operand is never evaluated (Coq bind2_completion).
        expr = Add(Throw(Num(1)), Throw(Num(2)))
        self.assertEqual(evaluate(expr), Thrown(NumV(1)))
        self.assertEqual(execute(compile_expr(expr)), MThrow(NumV(1)))
        self.assertTrue(check_semantic_preservation(expr))

        right_only = Mul(Num(3), Throw(SomeExpr(Num(4))))
        self.assertEqual(evaluate(right_only), Thrown(SomeV(NumV(4))))
        self.assertTrue(check_semantic_preservation(right_only))

    def test_throw_through_unary_optional_chain_and_match(self) -> None:
        for expr in (
            Neg(Throw(Num(5))),
            SomeExpr(Throw(Num(5))),
            OptChain(Throw(Num(5))),
            MatchConst(Throw(Num(5)), [(PWildcard(), NumV(0))], NumV(1)),
        ):
            self.assertEqual(evaluate(expr), Thrown(NumV(5)))
            self.assertTrue(check_semantic_preservation(expr))

    def test_throw_free_programs_complete_normally(self) -> None:
        # Executable instance of Coq compile_correct_throw_free.
        expr = Sub(Mul(Num(3), Num(5)), Neg(Num(2)))
        self.assertFalse(throws_expr(expr))
        self.assertEqual(evaluate(expr), Normal(NumV(17)))
        self.assertEqual(execute(compile_expr(expr)), MNormal((NumV(17),)))
        self.assertTrue(throws_expr(Add(Num(1), Throw(Num(0)))))

    def test_execute_preserves_initial_stack(self) -> None:
        # Executable instance of Coq compile_correct_aux on a non-empty stack.
        program = compile_expr(Add(Num(2), Num(3)))
        self.assertEqual(execute(program, MNormal((NumV(9),))), MNormal((NumV(5), NumV(9))))
        self.assertEqual(execute(program, MThrow(NumV(1))), MThrow(NumV(1)))

    def test_parser_for_throw(self) -> None:
        expr = parse_expr(["match", ["throw", ["some", 3]], [["_", 1]], 0])
        self.assertEqual(evaluate(expr), Thrown(SomeV(NumV(3))))
        self.assertTrue(check_semantic_preservation(expr))

    def test_grid_with_throws(self) -> None:
        leaves = [Num(1), Num(-2), Throw(Num(3)), Throw(Num(4)), SomeExpr(Num(0))]
        for a in leaves:
            for b in leaves:
                for expr in (Add(a, b), Sub(a, b), Mul(a, b), OptChain(Add(a, b))):
                    self.assertTrue(check_semantic_preservation(expr))


def obj(*entries):
    """Object literal {k1: e1, k2: e2, ...} as an ObjExtend chain."""
    result = ObjEmpty()
    for key, value in entries:
        result = ObjExtend(result, key, value)
    return result


class ObjectModelTests(unittest.TestCase):
    def test_object_literal_and_member_access(self) -> None:
        expr = Get(obj(("a", Num(1)), ("b", Num(2))), "b")
        self.assertEqual(evaluate(expr), Normal(NumV(2)))
        self.assertTrue(check_semantic_preservation(expr))
        self.assertEqual(evaluate(Get(obj(("a", Num(1))), "zz")), Normal(UNDEF))

    def test_later_property_definition_wins(self) -> None:
        literal = obj(("a", Num(1)), ("b", Num(2)), ("a", Num(3)))
        self.assertEqual(evaluate(Get(literal, "a")), Normal(NumV(3)))
        self.assertEqual(render_value(eval_expr(literal)), "{a: 3, b: 2}")
        self.assertTrue(check_semantic_preservation(literal))

    def test_spread_of_non_objects_copies_nothing(self) -> None:
        for base in (NullLit(), UndefLit(), Num(5)):
            expr = ObjExtend(base, "k", Num(1))
            self.assertEqual(evaluate(expr), Normal(ObjV((("k", NumV(1)),))))
            self.assertTrue(check_semantic_preservation(expr))

    def test_member_access_on_nullish_throws_type_error(self) -> None:
        for base in (NullLit(), UndefLit()):
            expr = Get(base, "a")
            self.assertEqual(evaluate(expr), Thrown(TYPE_ERROR))
            self.assertEqual(execute(compile_expr(expr)), MThrow(TYPE_ERROR))
            self.assertTrue(check_semantic_preservation(expr))
        # Primitives other than null/undefined have no properties in the pearl (no prototypes).
        self.assertEqual(evaluate(Get(Num(1), "a")), Normal(UNDEF))

    def test_optional_chain_short_circuits_whole_chain(self) -> None:
        # null?.a.b is undefined: the later plain `.b` is skipped too.
        expr = OptGet(NullLit(), "a", ("b",))
        self.assertEqual(evaluate(expr), Normal(UNDEF))
        self.assertEqual(execute(compile_expr(expr)), MNormal((UNDEF,)))
        self.assertTrue(check_semantic_preservation(expr))

    def test_parenthesized_optional_chain_does_not_short_circuit_outer_access(self) -> None:
        # (null?.a).b throws, because the parentheses end the optional chain.
        expr = Get(OptGet(NullLit(), "a"), "b")
        self.assertEqual(evaluate(expr), Thrown(TYPE_ERROR))
        self.assertTrue(check_semantic_preservation(expr))

    def test_optional_chain_on_object(self) -> None:
        expr = OptGet(obj(("a", obj(("b", Num(7))))), "a", ("b",))
        self.assertEqual(evaluate(expr), Normal(NumV(7)))
        self.assertTrue(check_semantic_preservation(expr))
        # Only the base is guarded: a missing intermediate property still throws on the next `.`.
        missing = OptGet(obj(("a", Num(1))), "x", ("y",))
        self.assertEqual(evaluate(missing), Thrown(TYPE_ERROR))
        self.assertTrue(check_semantic_preservation(missing))

    def test_optional_chain_compiles_to_guarded_block(self) -> None:
        program = compile_expr(OptGet(NullLit(), "a", ("b", "c")))
        self.assertEqual(program[-1], IOptBlock((IGet("a"), IGet("b"), IGet("c"))))

    def test_nested_optional_chains(self) -> None:
        # a?.b?.c with a = {b: null}
        expr = OptGet(OptGet(obj(("b", NullLit())), "b"), "c")
        self.assertEqual(evaluate(expr), Normal(UNDEF))
        self.assertTrue(check_semantic_preservation(expr))

    def test_throw_inside_object_literal_and_chain(self) -> None:
        expr = OptGet(obj(("a", Throw(Num(4)))), "a")
        self.assertEqual(evaluate(expr), Thrown(NumV(4)))
        self.assertTrue(check_semantic_preservation(expr))

    def test_throws_expr_for_member_access(self) -> None:
        self.assertTrue(throws_expr(Get(obj(), "a")))
        self.assertFalse(throws_expr(OptGet(NullLit(), "a")))
        self.assertTrue(throws_expr(OptGet(NullLit(), "a", ("b",))))
        self.assertFalse(throws_expr(obj(("a", Num(1)))))

    def test_null_pattern(self) -> None:
        expr = MatchConst(Get(obj(("a", NullLit())), "a"), [(PNull(), NumV(1)), (PWildcard(), NumV(0))], NumV(-1))
        self.assertEqual(evaluate(expr), Normal(NumV(1)))
        self.assertTrue(check_semantic_preservation(expr))

    def test_parser_for_objects_and_chains(self) -> None:
        expr = parse_expr(["opt_get", ["obj", [["a", ["obj", [["b", 7]]]]]], "a", "b"])
        self.assertEqual(evaluate(expr), Normal(NumV(7)))
        self.assertEqual(evaluate(parse_expr(["opt_get", "null", "a", "b"])), Normal(UNDEF))
        self.assertEqual(evaluate(parse_expr(["get", "undefined", "a"])), Thrown(TYPE_ERROR))
        self.assertEqual(
            evaluate(parse_expr(["match", ["get", ["obj", [["k", "null"]]], "k"], [["null", {"hit": 1}]], 0])),
            Normal(ObjV((("hit", NumV(1)),))),
        )

    def test_grid_of_chains(self) -> None:
        bases = [NullLit(), UndefLit(), Num(3), obj(), obj(("a", NullLit())), obj(("a", obj(("b", Num(1)))))]
        for base in bases:
            for rest in ((), ("b",), ("b", "c")):
                for expr in (OptGet(base, "a", rest), Get(OptGet(base, "a"), "b"), Get(base, "a")):
                    self.assertTrue(check_semantic_preservation(expr), expr)
        self.assertEqual(NULL, eval_expr(NullLit()))


if __name__ == "__main__":
    unittest.main()

