from __future__ import annotations

import argparse
import json

from scriptcert import (
    check_semantic_preservation,
    compile_expr,
    evaluate,
    execute,
    parse_expr,
    render_completion,
    render_program,
    render_state,
)


EXPRESSION_FORMS = """expression forms (JSON):
  numbers                    7
  literals                   "null", "undef" (or "undefined")
  arithmetic                 ["add" | "sub" | "mul", lhs, rhs], ["neg", e]
  objects                    ["obj", [["a", e], ...]]            {a: e, ...}
  member access              ["get", e, "a"]                     e.a
  optional chaining          ["opt_get", e, "a", "b", ...]       e?.a.b...
  abstract optional chaining ["some", e], ["opt_chain", e]
  throw expressions          ["throw", e]
  pattern matching           ["match", e, [[pattern, value], ...], default]
                             patterns: ["num", n], "some", "undef", "null", "_"
                             values: numbers, "undef", "null", ["some", v], {"a": v}

output: source completion, compiled program, target machine state, and the
semantic-preservation check (compile_correct on this input).
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ScriptCert pearl runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXPRESSION_FORMS,
    )
    parser.add_argument(
        "--expr",
        required=True,
        help=(
            'Expression JSON. Examples: ["opt_chain", ["some", ["add",2,3]]], '
            '["match", ["opt_chain", ["some", 7]], [[["num", 7], 1], ["_", 0]], -1] '
            'or ["add", 1, ["throw", 9]]'
        ),
    )
    args = parser.parse_args()

    node = json.loads(args.expr)
    expr = parse_expr(node)

    source_result = evaluate(expr)
    program = compile_expr(expr)
    target_state = execute(program)
    preserved = check_semantic_preservation(expr)

    print(f"source completion: {render_completion(source_result)}")
    print("compiled program:")
    for line in render_program(program):
        print(f"  {line}")
    print(f"target machine state: {render_state(target_state)}")
    print(f"semantic preservation: {preserved}")


if __name__ == "__main__":
    main()
