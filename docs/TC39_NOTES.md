# TC39 process notes reflected in this pearl

Source: [TC39 proposals](https://github.com/tc39/proposals/)

## Why TC39 matters here

A verified JavaScript compiler should track the way JavaScript evolves. TC39's proposal process gives a public, staged route for language changes.

## How this prototype aligns

1. **Explicit scope**
   - This pearl verifies arithmetic plus small optional-chaining/pattern-matching subsets.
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
| Optional chaining (`?.`) | https://github.com/tc39/proposal-optional-chaining | Standardized (ES2020) | Implemented (subset) | `coq/JsPearl.v`, `src/scriptcert.py` | `compile_correct` proved | Modeled as `some`/`opt_chain` for short-circuit behavior |
| Pattern matching | https://github.com/tc39/proposal-pattern-matching | Proposal; verify live stage upstream | Implemented (constant-result subset) | `coq/JsPearl.v`, `src/scriptcert.py` | `compile_correct` proved | Models first-match selection over already evaluated values; syntax churn outside this subset does not force a proof change here |

Stages change over time; this matrix treats the TC39 repository as the source of truth.

## Local audit result

- The repository's implemented TC39-linked surface is still internally aligned across `coq/JsPearl.v`, `src/scriptcert.py`, and `tests/test_scriptcert.py`.
- No proof delta was identified for the currently modeled subset: arithmetic, the `some`/`opt_chain` pearl encoding of optional chaining, and constant-result pattern matching.
- A proof update becomes necessary when this repo adopts additional TC39 semantics, not merely when an upstream proposal changes stage labels or surface syntax outside the modeled subset.

## Direct verification workflow

Machine-readable source of truth for the checked rows: `docs/tc39_manifest.json`

Verifier:

```bash
python3 -m src.tc39_audit
```

The verifier prefers a local checkout at `vendor/tc39-proposals` when present; otherwise it fetches the canonical TC39 proposal index from GitHub.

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

