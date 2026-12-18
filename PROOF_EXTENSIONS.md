# JsPearl Proof Extensions

This document outlines the TC39-aligned semantic enhancements added to `coq/JsPearl.v` to improve spec fidelity and proof completeness.

## Overview

The enhanced proof now tracks **abrupt completion** (throw semantics), introducing a layered, TC39-style operational semantics that mirrors how the ECMAScript specification models control flow and error propagation.

## New Semantic Types & Definitions

### 1. Completion Records

**Type:** `completion`

```coq
Inductive completion : Type :=
| CNormal : value -> completion
| CThrow : value -> completion.
```

**Purpose:** Mirrors ECMAScript's completion record model. Every evaluation now produces a completion, either normal or thrown. This aligns semantics with spec text and makes abrupt completion propagation explicit.

### 2. Monadic Bind Operators

**Functions:**
- `bind_completion : completion → (value → completion) → completion`
- `bind2_completion : completion → completion → (value → value → completion) → completion`

**Purpose:** Automate throw-short-circuiting in binary operations, reducing proof clutter and ensuring consistent error propagation.

### 3. Machine State Type

**Type:** `machine_state`

```coq
Inductive machine_state : Type :=
| MNormal : stack -> machine_state
| MThrow : value -> machine_state.
```

**Purpose:** The target machine now explicitly models both normal execution and thrown states, tracking where throws originate and propagating them through the instruction stream.

## New Expression Constructors & Instructions

- **`EThrow : expr → expr`** — throw an exception in expression position
  ([TC39 `throw` expressions proposal](https://github.com/tc39/proposal-throw-expressions), Stage 2 at `tc39/proposals` `442c38c`, 2026-12-02)
- **`IThrow : instr`** — throw instruction for the target machine

## Updated Core Theorems

### `compile_correct` (Modified)

```coq
Theorem compile_correct : forall e,
  run (compile e) (MNormal []) = Some (continue_with (eval e) []).
```

**Change:** Now handles both normal and thrown completions uniformly via `continue_with`, maintaining proof structure while supporting new completion semantics.

## New Meta-Theorems

### 1. `compile_correct_throw_free`

```coq
Theorem compile_correct_throw_free : forall e,
  throws_expr e = false →
  ∃ v, run (compile e) (MNormal []) = Some (MNormal [v]) ∧ eval e = CNormal v.
```

**Purpose:** Specializes correctness to throw-free programs, guaranteeing normal (non-exceptional) evaluation. Useful for reasoning about safe subsets of the language.

### 2. `throws_expr_false_implies_eval_normal`

```coq
Lemma throws_expr_false_implies_eval_normal : forall e,
  throws_expr e = false →
  ∃ v, eval e = CNormal v.
```

**Purpose:** Structural lemma showing that the static `throws_expr` predicate is sound — programs without `EThrow` always evaluate to normal completions.

### 3. `eval_deterministic`

```coq
Lemma eval_deterministic : forall e c1 c2,
  eval e = c1 → eval e = c2 → c1 = c2.
```

**Purpose:** Proves evaluation is a function (single-valued). Supports reasoning about expression semantics.

### 4. `run_deterministic`

```coq
Lemma run_deterministic : forall p ms r1 r2,
  run p ms = Some r1 → run p ms = Some r2 → r1 = r2.
```

**Purpose:** Proves machine execution is deterministic. Machine states always lead to unique successor states.

### 5. `compile_never_stuck`

```coq
Lemma compile_never_stuck : forall e st,
  ∃ ms, run (compile e) (MNormal st) = Some ms.
```

**Purpose:** **Progress lemma** — compiled code never gets stuck (always terminates or throws). Guarantees each instruction can execute on any well-formed machine state.

## Helper Lemmas

- **`run_throw`:** Proves that thrown machine states remain thrown through instruction sequences.
- **`run_app`:** Concatenation associativity for program execution, now handling thrown states.

## TC39 Alignment Justification

These extensions follow ECMAScript specification patterns:

1. **Completion Records:** ECMA-262's "The Completion Record Specification Type" defines completions as the core control-flow mechanism.
2. **Abrupt Completion Propagation:** ECMA-262's `ReturnIfAbrupt` / `?` shorthand specifies how throws propagate through expression evaluation. ECMA-262 only allows `throw` as a statement; using it as an *expression* (`EThrow`) follows the Stage 2 `throw` expressions proposal and is traced in `docs/tc39_manifest.json`.
3. **Determinism:** Specifications are deterministic by design; our proof reflects this guarantee.
4. **Progress:** Well-formed programs do not "get stuck" — this is assumed in the spec.

## Compatibility with Python Implementation

`src/scriptcert.py` mirrors the completion semantics:
- `evaluate` returns `Normal(v)` / `Thrown(v)` (Coq `eval`), and `execute` returns `MNormal(stack)` / `MThrow(v)` (Coq `run`).
- `Throw` / `IThrow` mirror `EThrow` / `IThrow`, and `throws_expr` mirrors the Coq predicate.
- `check_semantic_preservation` checks the executable form of `compile_correct`: `execute(compile(e)) == continue_with(evaluate(e), ())`.
- `eval_expr` / `run_program` keep their value-returning signatures for the throw-free fragment and raise `ThrowCompletion` on an abrupt completion.

## Future Directions

1. **Object/Reference Model:** Add property access and object identity for optional-chaining spec alignment.
2. **Coercion Layer:** Introduce `ToBoolean`, `ToNumber` functions to align with ECMAScript algorithms.
3. **Feature Flags:** Parameterize `eval`/`compile` by TC39 stage to model proposal evolution.
4. **Refinement Theorems:** Prove promotion across TC39 stages maintains backward compatibility for unaffected fragments.

## References

- ECMA-262 (ECMAScript Language Specification), latest edition
- [tc39/proposals](https://github.com/tc39/proposals) — TC39 proposal tracking
- CompCert proof patterns for determinism and progress


