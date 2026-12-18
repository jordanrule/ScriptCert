This is my nod to the excellent technical work being done at TC39 ([link](https://github.com/tc39/proposals/)). I am not aware of anything else like this being done stateside, so if you would like to set this repo up as a community hub, please reach out.

# ScriptCert Pearl

`ScriptCert` is a small, readable "pearl" that demonstrates the core idea behind a formally verified compiler for a JavaScript fragment.

It borrows its engineering shape from [CompCert](https://github.com/absint/compcert):
- define source and target semantics explicitly,
- implement a simple compiler pass,
- prove semantic preservation for that pass,
- keep the trusted base small and obvious.

It also mirrors the spirit of [TC39 proposals](https://github.com/tc39/proposals/):
- language behavior should be specified clearly,
- changes should be staged and reviewable,
- implementation artifacts should stay aligned with the specification.

## What this prototype verifies

The current pearl models a tiny JavaScript-like expression language:
- numbers (`42`)
- addition (`a + b`)
- subtraction (`a - b`)
- multiplication (`a * b`)
- unary negation (`-a`)
- `null`, `undefined`, and object literals with spread (`{a: e}`, `{...base, a: e}`)
- member access (`e.a`), which throws a `TypeError` on `null` or `undefined`
- optional chaining on property access (`e?.a.b.c`): a `null` or `undefined` base
  short-circuits the *whole* chain to `undefined`, while `(e?.a).b` still throws
- the earlier abstract optional-chaining encoding over `some(...)` wrappers (`opt_chain`)
- `throw` in expression position (`throw`), with ECMAScript-style completion records
  so an abrupt completion propagates left to right through every enclosing expression
- pattern matching with constant branch results (`match`)

The compiler translates expressions into a stack-machine program whose machine state is either a normal stack or a thrown value. An optional chain compiles to a structured short-circuit block (`IOptBlock`, in the style of WebAssembly's structured control flow). If the value on top of the stack is `null` or `undefined`, it becomes `undefined` and the block's member accesses are skipped.

Objects are immutable records of own data properties. There is no heap, object identity, prototype chain or getter. Nothing in the language can mutate an object or observe its identity, so these omissions don't change any result. Member access on other primitives (numbers) yields `undefined`, because there are no prototypes.

In `coq/JsPearl.v`, we prove that running compiled code produces the same completion as directly evaluating the source expression:

`run (compile e) (MNormal []) = Some (continue_with (eval e) [])`

Here `eval e` is a completion (`CNormal v` or `CThrow v`), and `continue_with` maps it to the matching machine state (`MNormal [v]` or `MThrow v`). This is the central semantic-preservation theorem for this miniature compiler. The proof also covers `compile_correct_throw_free` (throw-free programs end with exactly `MNormal [v]`), determinism, and progress (`compile_never_stuck`). For optional chaining it proves `opt_get_short_circuits`, `get_nullish_throws` and `opt_get_agrees_with_get` (on a non-nullish base, `e?.a.b` behaves exactly like `e.a.b`); see `PROOF_EXTENSIONS.md`.

An audit against `tc39/proposals` (snapshot `442c38c`, 2026-12-02) found that the proof was ahead of its documentation: `EThrow` models the Stage 2 `throw` expressions proposal but was not listed. The manifest and docs now trace it. `compile_correct` needed no change; it already covers all four modelled features. The audit now fails if any `expr` constructor in the proof is not traced by the manifest.

## Repository layout

- `coq/JsPearl.v`: AST, source semantics, target machine, compiler, and correctness proof.
- `src/scriptcert.py`: executable mirror of the same definitions, including completions and thrown machine states.
- `src/tc39_audit.py`: checks `docs/tc39_manifest.json` against `tc39/proposals` and against the proof's `expr` constructors.
- `src/main.py`: small CLI for compiling and running sample expressions.
- `tests/test_scriptcert.py`: regression and property-style checks over sample trees.
- `tests/test_tc39_audit.py`: auditor tests, using fixtures in the real upstream layout.
- `tests/test_js_differential.py`: compares the object and optional-chaining fragment with Node.js on 1,500 random expressions; skipped when `node` is not installed.
- `docs/COMPCERT_NOTES.md`: CompCert best-practice notes used in this pearl.
- `docs/TC39_NOTES.md`: TC39 process notes plus the feature-trace matrix.
- `THIRD_PARTY_NOTICES.md`: third-party standards/process attributions.
- `LICENSE`: canonical BSD 2-Clause licensing for this repository.

## TC39 feature-trace matrix

Canonical matrix: `docs/TC39_NOTES.md`

| Feature | ScriptCert status | Proof status |
| --- | --- | --- |
| Arithmetic expressions (`Number`, `+`, `-`, `*`, unary `-`) | Implemented | `compile_correct` proved |
| Objects and member access (`null`, `undefined`, `{}`, `e.a`) | Implemented (immutable own data properties) | `compile_correct`, `get_nullish_throws` proved |
| Object spread in literals (`{...base, a: e}`) | Implemented (one base, then one property) | `compile_correct` proved |
| Optional chaining (`?.`) | Implemented (property access with whole-chain short-circuiting; no optional calls or computed keys) | `compile_correct`, `opt_get_short_circuits`, `opt_get_agrees_with_get` proved |
| `throw` expressions | Implemented (throw in expression position; no `catch`) | `compile_correct`, `compile_correct_throw_free` proved |
| Pattern matching | Implemented (constant-result pearl subset) | `compile_correct` proved |

## Quick start

Run the executable tests:

```bash
python3 -m unittest discover -s tests -v
```

Try the CLI:

```bash
python3 src/main.py --expr '["match", ["opt_chain", ["some", ["add", 3, 4]]], [[["num", 7], 10], ["undef", 20], ["_", -1]], 0]'
python3 src/main.py --expr '["opt_get", "null", "a", "b"]'          # null?.a.b    -> undefined
python3 src/main.py --expr '["get", ["opt_get", "null", "a"], "b"]'   # (null?.a).b  -> TypeError
```

Expression forms currently supported:
- arithmetic: `add`, `sub`, `mul`, `neg`
- literals: `"null"`, `"undef"` (or `"undefined"`)
- objects: `["obj", [["a", expr], ...]]` for `{a: expr, ...}`
- member access: `["get", receiver, "a"]` for `receiver.a`
- optional chaining: `["opt_get", receiver, "a", "b", ...]` for `receiver?.a.b...`; also the abstract `some` / `opt_chain` encoding
- throw expressions: `throw` (for example `["add", 1, ["throw", 9]]`)
- pattern matching subset: `match` with arms `[[pattern, constantValue], ...]`; patterns include `"null"`, and constant values can be objects written as JSON (`{"a": 1}`)

Expected output includes:
- source completion (`normal(...)` or `throw(...)`),
- emitted stack instructions,
- target machine state,
- a semantic-preservation check.

## Coq proof check (optional)

With Rocq 9.x installed (it provides the `Stdlib` library prefix):

```bash
coqc coq/JsPearl.v
```

Older Coq releases that lack the `Stdlib` prefix (for example 8.18) reject `From Stdlib Require`. Check a copy that uses `From Coq Require` instead; the proof is otherwise unchanged and has been checked with Coq 8.18.

## Verify against TC39 directly

This repo includes a machine-readable TC39 manifest in `docs/tc39_manifest.json` and a verifier in `src/tc39_audit.py`. The verifier checks that:

- every proposal-backed manifest row is at its **exact** expected stage upstream (`stage 0`, `stage 1`, `stage 2`, `stage 2.7`, `stage 3`, `finished` or `inactive`), so a proposal changing stage is reported;
- baseline ECMAScript rows have no proposal URL;
- every `Inductive expr` constructor in `coq/JsPearl.v` is traced by exactly one manifest row, so a new language form cannot enter the proof without a TC39 trace;
- every upstream index file actually yields proposals, so a change in upstream format fails the audit instead of being skipped.

Run a direct check against the live `tc39/proposals` repository:

```bash
python3 -m src.tc39_audit
```

Or use the `Makefile` target:

```bash
make tc39-check
```

The same check runs in GitHub Actions (`.github/workflows/tc39-check.yml`) every Monday, on demand from the Actions tab, and on pushes to `main` that touch the proof, manifest or auditor.

### Optional local checkout or submodule

You *can* use a git submodule for reproducible, pinned snapshots of `tc39/proposals`, but note the trade-off: a submodule is not automatically "live" tracking. You must periodically update it.

Add the submodule:

```bash
git submodule add https://github.com/tc39/proposals.git vendor/tc39-proposals
```

Verify against that local snapshot:

```bash
python3 -m src.tc39_audit --proposals-dir vendor/tc39-proposals
```

Refresh the snapshot later:

```bash
git submodule update --remote --merge vendor/tc39-proposals
python3 -m src.tc39_audit --proposals-dir vendor/tc39-proposals
```

Recommended workflow:
- use the live check when you want the freshest TC39 status,
- use a submodule when you want reviewable, reproducible upstream snapshots in this repo.

## Approach in plain language

This project starts from the behavior we want to preserve, not from optimization tricks.

1. We define exactly what source programs mean.
2. We define exactly what target code means.
3. We write a compiler that is simple enough to reason about structurally.
4. We prove, by induction on syntax, that the meanings agree.

That is the same high-level discipline used by CompCert, scaled down to a JavaScript-focused pearl that can evolve with TC39-driven language design.

## License

This project is licensed under the BSD 2-Clause License. See `LICENSE`.
