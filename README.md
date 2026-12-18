This is my nod to the excellent technical work being done at TC39 ([link](https://github.com/tc39/proposals/)). I am not aware of anything else like this being done stateside, so if you would like to set this repo up as a community hub, please reach out.

# ScriptCert

A small, formally verified compiler for a fragment of JavaScript, kept in step with TC39.

## Intent

> The distinguishing feature of CompCert is that it has been formally verified using the Coq proof assistant: the generated assembly code is formally guaranteed to behave as prescribed by the semantics of the source C code.
> — [CompCert](https://github.com/AbsInt/CompCert)

> Ecma International's TC39 is a group of JavaScript developers, implementers, academics, and more, collaborating with the community to maintain and evolve the definition of JavaScript.
> — [TC39](https://tc39.es/)

ScriptCert brings CompCert's guarantee to a fragment of JavaScript. Compiled stack-machine code is proved in Coq to behave as the semantics of the source program prescribes (`compile_correct` in `coq/JsPearl.v`). As TC39 evolves the language, every feature in the proof is traced to its proposal and stage, and a weekly check fails if the two drift apart.

## Coverage

| Feature | TC39 status | Modelled | Not modelled |
| --- | --- | --- | --- |
| Arithmetic (`+`, `-`, `*`, unary `-`) | Baseline | Integer arithmetic | IEEE-754 numbers, `NaN`, coercions |
| Objects and member access | Baseline | `null`, `undefined`, `{a: e}`, `e.a`, `TypeError` on `null`/`undefined` | Mutation, object identity, prototypes, getters |
| [Object spread](https://github.com/tc39/proposal-object-rest-spread) | Finished (ES2018) | `{...base, a: e}` | Rest patterns |
| [Optional chaining](https://github.com/tc39/proposal-optional-chaining) | Finished (ES2020) | `e?.a.b.c`, with the whole chain short-circuited | Optional calls `f?.()`, computed keys `e?.[k]` |
| [`throw` expressions](https://github.com/tc39/proposal-throw-expressions) | Stage 2 | `throw` in expression position, with completion records | `try` / `catch` / `finally` |
| [Pattern matching](https://github.com/tc39/proposal-pattern-matching) | Stage 1 | Constant patterns with constant results | Bindings, destructuring, guards, proposal syntax |

Every row is covered by `compile_correct`, and the object-model behaviour is pinned down by its own theorems. Everything else in JavaScript is out of scope, including variables, functions, strings, control flow, classes, modules and async. Stages are checked against [tc39/proposals](https://github.com/tc39/proposals) by `make tc39-check`, which runs weekly in GitHub Actions.

## Usage

```bash
make test                                              # unit, audit and Node.js differential tests
make tc39-check                                        # manifest vs. tc39/proposals and the Coq proof
coqc coq/JsPearl.v                                     # Rocq 9.x
python3 src/main.py --expr '["opt_get", "null", "a", "b"]'   # null?.a.b -> undefined
```

On Coq 8.x, which lacks the `Stdlib` prefix, check a copy with `From Coq Require` instead.

## Further reading

- `PROOF_EXTENSIONS.md`: theorems, completion records and the object model.
- `docs/TC39_NOTES.md`: feature-trace matrix, audit workflow and pinned upstream snapshots.
- `docs/COMPCERT_NOTES.md`: the CompCert practices this project follows.

## License

BSD 2-Clause. See `LICENSE`.
