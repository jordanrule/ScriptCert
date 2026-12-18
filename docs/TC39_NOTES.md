# TC39 process notes reflected in this pearl

Source: [TC39 proposals](https://github.com/tc39/proposals/)

## Why TC39 matters here

A verified JavaScript compiler should track the way JavaScript evolves. TC39's proposal process gives a public, staged route for language changes.

## How this prototype aligns

1. **Explicit scope**
   - This pearl verifies arithmetic, a small object model, and small optional-chaining, object-spread, `throw`-expression and pattern-matching subsets.
   - A narrow scope keeps proofs maintainable as the language grows.

2. **Traceable evolution**
   - New language fragments should cite the motivating TC39 proposal (when applicable), then introduce corresponding semantics and proof obligations.

3. **Stage-aware integration strategy**
   - Experimental features can live in separate modules while proposals mature.
   - Stable features can be promoted into the main verified pipeline.

4. **Spec-to-proof discipline**
   - For each feature: model spec behavior, implement translation, prove preservation.
   - This keeps verification work synchronized with standards work.

## TC39 feature-trace matrix

This table tracks how language features map into ScriptCert artifacts and proof obligations.

| Feature | TC39 link | Stage snapshot | ScriptCert status | Spec/code refs | Proof status | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Arithmetic expressions (`Number`, `+`, `-`, `*`, unary `-`) | Baseline ECMAScript (no active proposal link) | Included in standard | Implemented | `coq/JsPearl.v`, `src/scriptcert.py` | `compile_correct` proved | Current verified core |
| Objects and member access (`null`, `undefined`, `{}`, `e.a`) | Baseline ECMAScript (no active proposal link) | Included in standard | Implemented (immutable own data properties; no heap identity, prototypes or accessors) | `ENull`, `EUndef`, `EObjEmpty`, `EGet` in `coq/JsPearl.v`; `src/scriptcert.py` | `compile_correct`, `get_nullish_throws` proved | Member access on `null`/`undefined` throws a `TypeError`; on other primitives it yields `undefined` (no prototypes) |
| Object spread (`{...base, a: e}`) | https://github.com/tc39/proposal-object-rest-spread | Finished (ES2018) | Implemented (one base, then one property; no rest patterns) | `EObjExtend`/`IObjExtend` in `coq/JsPearl.v`; `ObjExtend` in `src/scriptcert.py` | `compile_correct` proved | Object literals are chains from `{}`; spreading a primitive, `null` or `undefined` copies nothing |
| Optional chaining (`?.`) | https://github.com/tc39/proposal-optional-chaining | Finished (ES2020) | Implemented (property access `e?.a.b...`; no optional calls `f?.()` or computed keys `e?.[k]`) | `EOptGet`/`IOptBlock`, plus the abstract `ESome`/`EOptChain` encoding, in `coq/JsPearl.v`; `src/scriptcert.py` | `compile_correct`, `opt_get_short_circuits`, `opt_get_agrees_with_get` proved | A `null`/`undefined` base short-circuits the whole chain, not just the first access; `(e?.a).b` ends the chain. Differentially tested against Node.js |
| `throw` expressions | https://github.com/tc39/proposal-throw-expressions | Stage 2 | Implemented (throw in expression position; no `catch`) | `EThrow`/`IThrow` in `coq/JsPearl.v`; `Throw`/`IThrow` in `src/scriptcert.py` | `compile_correct`, `compile_correct_throw_free`, `throws_expr_false_implies_eval_normal` proved | Completion records (`CNormal`/`CThrow`) and thrown machine states (`MThrow`); abrupt completion propagates left to right |
| Pattern matching | https://github.com/tc39/proposal-pattern-matching | Stage 1 | Implemented (constant-result subset) | `EMatchConst` in `coq/JsPearl.v`; `src/scriptcert.py` | `compile_correct` proved | Models first-match selection over already evaluated values; syntax churn outside this subset does not force a proof change here |

Stage snapshot: `tc39/proposals` commit `442c38c` (2026-12-02). Stages change over time; this matrix treats the TC39 repository as the source of truth, and `docs/tc39_manifest.json` records the exact expected stage for each row.

## Local audit result

Audited against `tc39/proposals` `442c38c` (2026-12-02):

- **Gap found and closed:** `coq/JsPearl.v` had gained `EThrow` with completion records, which models the Stage 2 `throw` expressions proposal. That proposal was missing from the manifest, this matrix and the README, and the Python mirror had no throw. It is now traced in all of them, and `src/scriptcert.py` mirrors the completion semantics.
- **Auditor fixed:** the old auditor indexed none of the 45 Stage 2, 2.7 and 3 proposals in the upstream `README.md`. Their reference-link definitions sit under the "Contributing" heading, so no stage was assigned to them. The auditor also mapped "Stage 2.7" to "stage 2" and accepted the catch-all status `"proposal"`, so a stage change would not be reported. All three problems are fixed and covered by tests.
- **No proof delta:** `compile_correct` already covers every modelled feature (arithmetic, the `some`/`opt_chain` encoding of optional chaining, `throw` expressions, constant-result pattern matching). The only change to `coq/JsPearl.v` is a traceability comment; the file compiles and its main theorems are closed under the global context (no axioms).
- **Ongoing guard:** the audit now fails if any `Inductive expr` constructor is not traced by exactly one manifest row. Adopting new TC39 semantics in the proof therefore requires a matching manifest and matrix update.
- A proof update becomes necessary when this repo adopts additional TC39 semantics, not merely when an upstream proposal changes stage labels or surface syntax outside the modeled subset. When the audit reports a stage change, update `expected_status` and this matrix after checking that the modelled subset still matches.

## Object model and optional chaining (added after the audit)

`EOptGet e a [b; c]` is `e?.a.b.c` and follows ECMA-262's *OptionalExpression*: evaluate `e` once; if it is `null` or `undefined`, the whole chain is `undefined`; otherwise each member access runs in turn and can throw a `TypeError` as usual. The compiler emits `compile e` followed by an `IOptBlock` that holds the chain's `IGet` instructions. Besides `compile_correct`, the proof shows that a nullish base short-circuits (`opt_get_short_circuits`), that plain access on a nullish base throws (`get_nullish_throws`), and that on any other base `e?.a.b.c` equals `e.a.b.c` (`opt_get_agrees_with_get`).

The fragment (number literals, `null`, `undefined`, object literals with spread, member access and optional chains) is also checked against Node.js. `tests/test_js_differential.py` evaluates 1,500 seeded random expressions in both and requires identical results. Arithmetic is left out on purpose: the pearl yields `undefined` where JavaScript would produce `NaN` or a string.

## Direct verification workflow

Machine-readable source of truth for the checked rows: `docs/tc39_manifest.json`

The verifier (`src/tc39_audit.py`, also run weekly by `.github/workflows/tc39-check.yml`) checks that:

- every proposal-backed manifest row is at its **exact** expected stage upstream (`stage 0`, `stage 1`, `stage 2`, `stage 2.7`, `stage 3`, `finished` or `inactive`), so a proposal changing stage is reported;
- baseline ECMAScript rows have no proposal URL;
- every `Inductive expr` constructor in `coq/JsPearl.v` is traced by exactly one manifest row, so a new language form cannot enter the proof without a TC39 trace;
- every upstream index file yields proposals, so a change in the upstream format fails the audit instead of being skipped.

Verifier:

```bash
python3 -m src.tc39_audit
```

The verifier prefers a local checkout at `vendor/tc39-proposals` when present; otherwise it fetches the canonical TC39 proposal index from GitHub. Only proposals hosted under `github.com/tc39/` are indexed. Several Stage 0 and 1 proposals live in personal repositories, so a manifest row must use the `tc39/` repository URL.

### Using a submodule

A submodule is useful if you want each upstream TC39 snapshot pinned in this repository's history:

```bash
git submodule add https://github.com/tc39/proposals.git vendor/tc39-proposals
python3 -m src.tc39_audit --proposals-dir vendor/tc39-proposals
```

To refresh the pinned snapshot later:

```bash
git submodule update --remote --merge vendor/tc39-proposals
```

This is intentionally optional because submodules give reproducibility, not automatic live tracking.

