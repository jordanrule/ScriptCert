"""Differential check of the object/optional-chaining fragment against a real JavaScript engine.

Random expressions built from number literals, `null`, `undefined`, object literals with spread,
member access and optional chains are evaluated by the pearl and by Node.js; the results (a
value or a TypeError) must agree. Skipped when `node` is not installed. Arithmetic, `throw`
expressions, pattern matching and the `some`/`opt_chain` encoding are excluded: they are not
JavaScript syntax or deliberately differ (the pearl has no NaN or string concatenation).
"""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import unittest

from src.scriptcert import Get, NullLit, Num, ObjEmpty, ObjExtend, OptGet, Thrown, UndefLit, evaluate, render_value

# Plain identifiers only: integer-like keys are ordered first by JS engines, and these names
# exist on no built-in prototype.
KEYS = ("a", "b", "c")
CASES = 1500
SEED = 20261218

NODE = shutil.which("node")

JS_RENDER = r"""
const render = (v) => {
  if (v === null) return "null";
  if (v === undefined) return "undef";
  if (typeof v === "number") return String(v);
  if (typeof v === "object") return "{" + Object.keys(v).map((k) => k + ": " + render(v[k])).join(", ") + "}";
  return "unsupported:" + typeof v;
};
const out = [];
for (const src of JSON.parse(require("fs").readFileSync(0, "utf8"))) {
  try { out.push(render(eval(src))); }
  catch (e) { out.push(e instanceof TypeError ? "TypeError" : "error:" + e); }
}
process.stdout.write(JSON.stringify(out));
"""


def random_expr(rng: random.Random, depth: int):
    choice = rng.randrange(7 if depth > 0 else 3)
    if choice == 0:
        return Num(rng.randrange(-3, 4))
    if choice == 1:
        return NullLit()
    if choice == 2:
        return UndefLit() if rng.random() < 0.5 else ObjEmpty()
    if choice == 3:
        return ObjExtend(random_expr(rng, depth - 1), rng.choice(KEYS), random_expr(rng, depth - 1))
    if choice == 4:
        return Get(random_expr(rng, depth - 1), rng.choice(KEYS))
    rest = tuple(rng.choice(KEYS) for _ in range(rng.randrange(3)))
    return OptGet(random_expr(rng, depth - 1), rng.choice(KEYS), rest)


def to_js(expr) -> str:
    if isinstance(expr, Num):
        return f"({expr.value})"
    if isinstance(expr, NullLit):
        return "null"
    if isinstance(expr, UndefLit):
        return "undefined"
    if isinstance(expr, ObjEmpty):
        return "({})"
    if isinstance(expr, ObjExtend):
        return f"({{...{to_js(expr.base)}, {expr.key}: {to_js(expr.value)}}})"
    if isinstance(expr, Get):
        return f"({to_js(expr.receiver)}).{expr.key}"
    if isinstance(expr, OptGet):
        # Parentheses end any enclosing chain, so the receiver's chain cannot absorb this one.
        return f"({to_js(expr.receiver)})?." + ".".join((expr.key,) + expr.rest)
    raise TypeError(expr)


def pearl_result(expr) -> str:
    # Normal values render like the JS side; in this fragment the only thrown value is the TypeError.
    return render_value(evaluate(expr).value)


@unittest.skipIf(NODE is None, "node is not installed")
class JavaScriptDifferentialTests(unittest.TestCase):
    def test_object_fragment_agrees_with_node(self) -> None:
        rng = random.Random(SEED)
        exprs = [random_expr(rng, rng.randrange(1, 5)) for _ in range(CASES)]
        sources = [to_js(expr) for expr in exprs]
        completed = subprocess.run(
            [NODE, "-e", JS_RENDER], input=json.dumps(sources), capture_output=True, text=True, check=True, timeout=60
        )
        js_results = json.loads(completed.stdout)
        self.assertEqual(len(js_results), len(exprs))
        thrown = 0
        for expr, source, js_result in zip(exprs, sources, js_results):
            thrown += isinstance(evaluate(expr), Thrown)
            self.assertEqual(pearl_result(expr), js_result, f"JS source: {source}")
        # Guard against a degenerate generator: both outcomes must be well exercised.
        self.assertGreater(thrown, CASES // 10)
        self.assertGreater(CASES - thrown, CASES // 10)


if __name__ == "__main__":
    unittest.main()
