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

## Object Model and Optional Chaining

### Values and expressions

- `VNull`, `VObj : list (string * value) -> value` (own data properties, newest definition first) and `VTypeError` (the TypeError a failed member access throws).
- `ENull`, `EUndef`, `EObjEmpty`, `EObjExtend base key e` (`{...base, key: e}`), `EGet e key` (`e.key`) and `EOptGet e key rest` (`e?.key.rest...`).
- `get_prop` follows ECMA-262 member access plus GetValue: a `null`/`undefined` base throws, an object yields its own property or `undefined`, and other primitives yield `undefined` (no prototypes).

### Target machine

- `IObjExtend key`, `IGet key` and the structured block `IOptBlock body`. If the value on top of the stack is nullish, it becomes `undefined` and `body` is skipped; otherwise `body` runs.
- `run` is `run_with exec_instr`, where `run_with` is parameterised by the single-instruction executor. This lets `exec_instr` run a block body while staying structurally recursive (Coq does not accept a mutual fixpoint between `instr` and `list instr`).

### Theorems

```coq
Theorem opt_get_short_circuits : forall e key rest v,
  eval e = CNormal v -> is_nullish v = true ->
  eval (EOptGet e key rest) = CNormal VUndef.

Theorem get_nullish_throws : forall e key v,
  eval e = CNormal v -> is_nullish v = true ->
  eval (EGet e key) = CThrow VTypeError.

Theorem opt_get_agrees_with_get : forall e key rest v,
  eval e = CNormal v -> is_nullish v = false ->
  eval (EOptGet e key rest) = eval (get_path e (key :: rest)).
```

Together these characterise `e?.a.b.c` as ECMA-262 does: `undefined` when `e` is nullish, and exactly `e.a.b.c` otherwise, with `e` evaluated once. The `Example`s at the end of `JsPearl.v` pin down the difference between `null?.a.b` (undefined) and `(null?.a).b` (TypeError).

`throws_expr` treats `EGet` as possibly throwing and `EOptGet e key []` as throwing only if `e` might, because the guard makes `e?.key` safe; `get_prop_non_nullish` supports that case of `throws_expr_false_implies_eval_normal`.

## Helper Lemmas

- **`run_throw`:** Proves that thrown machine states remain thrown through instruction sequences.
- **`run_app`:** Concatenation associativity for program execution, now handling thrown states.
- **`run_single`, `run_seq1`, `run_seq2`:** Compiled operands followed by one instruction. They factor out the per-constructor cases of `compile_correct_aux`.
- **`run_get_chain`, `exec_opt_block`:** The member-access chain inside an optional block, and the block's guard.

## TC39 Alignment Justification

These extensions follow ECMAScript specification patterns:

1. **Completion Records:** ECMA-262's "The Completion Record Specification Type" defines completions as the core control-flow mechanism.
2. **Abrupt Completion Propagation:** ECMA-262's `ReturnIfAbrupt` / `?` shorthand specifies how throws propagate through expression evaluation. ECMA-262 only allows `throw` as a statement; using it as an *expression* (`EThrow`) follows the Stage 2 `throw` expressions proposal and is traced in `docs/tc39_manifest.json`.
3. **Determinism:** Specifications are deterministic by design; our proof reflects this guarantee.
4. **Progress:** Well-formed programs do not "get stuck" — this is assumed in the spec.

## Compatibility with Python Implementation

`src/scriptcert.py` mirrors the completion semantics and the object model (`ObjV`, `Get`, `OptGet`, `IOptBlock`):
- `evaluate` returns `Normal(v)` / `Thrown(v)` (Coq `eval`), and `execute` returns `MNormal(stack)` / `MThrow(v)` (Coq `run`).
- `Throw` / `IThrow` mirror `EThrow` / `IThrow`, and `throws_expr` mirrors the Coq predicate.
- `check_semantic_preservation` checks the executable form of `compile_correct`: `execute(compile(e)) == continue_with(evaluate(e), ())`.
- `eval_expr` / `run_program` keep their value-returning signatures for the throw-free fragment and raise `ThrowCompletion` on an abrupt completion.

## Future Directions

1. **Object/Reference Model:** Property access is implemented (see above). Still missing: a heap with object identity and mutation, prototypes, accessors, optional calls (`f?.()`) and computed keys (`e?.[k]`).
2. **Coercion Layer:** Introduce `ToBoolean`, `ToNumber` functions to align with ECMAScript algorithms.
3. **Feature Flags:** Parameterize `eval`/`compile` by TC39 stage to model proposal evolution.
4. **Refinement Theorems:** Prove promotion across TC39 stages maintains backward compatibility for unaffected fragments.

## References

- ECMA-262 (ECMAScript Language Specification), latest edition
- [tc39/proposals](https://github.com/tc39/proposals) — TC39 proposal tracking
- CompCert proof patterns for determinism and progress


