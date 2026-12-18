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


def main() -> None:
    parser = argparse.ArgumentParser(description="ScriptCert pearl runner")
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
