From Stdlib Require Import ZArith List String.
Import ListNotations.
Open Scope Z_scope.

(* Values.

   Objects are immutable records of own data properties, stored newest
   definition first, so the first entry for a key is its current value.
   There is no heap, object identity, prototype chain or accessor property:
   nothing in the language can mutate an object or observe its identity, so
   these omissions cannot change any result the pearl computes.
   VTypeError stands for the TypeError object that a failed property access
   throws. *)
Inductive value : Type :=
| VNum : Z -> value
| VSome : value -> value
| VUndef : value
| VNull : value
| VObj : list (string * value) -> value
| VTypeError : value.

Inductive completion : Type :=
| CNormal : value -> completion
| CThrow : value -> completion.

Inductive pattern : Type :=
| PMNum : Z -> pattern
| PMSome : pattern
| PMUndef : pattern
| PMNull : pattern
| PMWild : pattern.

Definition pattern_matches (p : pattern) (v : value) : bool :=
  match p, v with
  | PMNum n1, VNum n2 => Z.eqb n1 n2
  | PMSome, VSome _ => true
  | PMUndef, VUndef => true
  | PMNull, VNull => true
  | PMWild, _ => true
  | _, _ => false
  end.

Fixpoint select_branch_value (v : value) (branches : list (pattern * value)) (dflt : value) : value :=
  match branches with
  | [] => dflt
  | (p, rhs) :: tl => if pattern_matches p v then rhs else select_branch_value v tl dflt
  end.

Definition lift_binop (op : Z -> Z -> Z) (a b : value) : value :=
  match a, b with
  | VNum x, VNum y => VNum (op x y)
  | _, _ => VUndef
  end.

Definition lift_unop (op : Z -> Z) (a : value) : value :=
  match a with
  | VNum x => VNum (op x)
  | _ => VUndef
  end.

Definition opt_chain_value (a : value) : value :=
  match a with
  | VSome inner => inner
  | _ => VUndef
  end.

Definition bind_completion (c : completion) (k : value -> completion) : completion :=
  match c with
  | CNormal v => k v
  | CThrow v => CThrow v
  end.

Definition bind2_completion
  (ca cb : completion)
  (k : value -> value -> completion) : completion :=
  bind_completion ca (fun va => bind_completion cb (fun vb => k va vb)).

(* Object model. *)

Definition is_nullish (v : value) : bool :=
  match v with
  | VUndef | VNull => true
  | _ => false
  end.

Fixpoint lookup_prop (fields : list (string * value)) (key : string) : option value :=
  match fields with
  | [] => None
  | (k, v) :: tl => if String.eqb k key then Some v else lookup_prop tl key
  end.

(* `v.key`: ECMA-262 member access followed by GetValue. A null or undefined
   base throws a TypeError (RequireObjectCoercible / ToObject). An object
   yields its own property, or undefined when it is absent. Other primitives
   have no properties here (no prototypes), so they also yield undefined. *)
Definition get_prop (v : value) (key : string) : completion :=
  match v with
  | VUndef | VNull => CThrow VTypeError
  | VObj fields =>
      match lookup_prop fields key with
      | Some w => CNormal w
      | None => CNormal VUndef
      end
  | _ => CNormal VUndef
  end.

(* `{...base, key: v}` (ES2018 object spread): copy the base's own
   properties, then define key. Spreading a primitive, null or undefined
   copies nothing. With base = {} this is an ordinary object literal entry. *)
Definition obj_extend (base : value) (key : string) (v : value) : value :=
  match base with
  | VObj fields => VObj ((key, v) :: fields)
  | _ => VObj [(key, v)]
  end.

(* `v.k1.k2...kn`: successive plain member accesses. *)
Fixpoint get_chain (v : value) (keys : list string) : completion :=
  match keys with
  | [] => CNormal v
  | k :: ks => bind_completion (get_prop v k) (fun w => get_chain w ks)
  end.

(* Tiny JavaScript-like expression language.

   TC39 traceability (machine-checked by src/tc39_audit.py against docs/tc39_manifest.json;
   every constructor below must be claimed by exactly one manifest row):
   - ENum, EAdd, ESub, EMul, ENeg: baseline ECMAScript arithmetic.
   - ENull, EUndef, EObjEmpty, EGet: baseline ECMAScript literals, `{}` and member access `e.key`.
   - EObjExtend: `{...base, key: e}`, tc39/proposal-object-rest-spread (finished, ES2018);
     object literals `{k1: e1, k2: e2}` are EObjExtend chains starting from EObjEmpty.
   - ESome, EOptChain, EOptGet: optional chaining, tc39/proposal-optional-chaining
     (finished, ES2020). EOptGet e k [k2; ...; kn] is `e?.k.k2...kn`: when e is
     null or undefined the whole chain short-circuits to undefined.
     ESome/EOptChain are the earlier abstract encoding over `some` wrappers.
   - EThrow: throw in expression position, tc39/proposal-throw-expressions (Stage 2).
     Abrupt completion propagates left to right through every enclosing form.
   - EMatchConst: constant-result subset of tc39/proposal-pattern-matching (Stage 1). *)
Inductive expr : Type :=
| ENum : Z -> expr
| EAdd : expr -> expr -> expr
| ESub : expr -> expr -> expr
| EMul : expr -> expr -> expr
| ENeg : expr -> expr
| ESome : expr -> expr
| EOptChain : expr -> expr
| EThrow : expr -> expr
| EMatchConst : expr -> list (pattern * value) -> value -> expr
| ENull : expr
| EUndef : expr
| EObjEmpty : expr
| EObjExtend : expr -> string -> expr -> expr
| EGet : expr -> string -> expr
| EOptGet : expr -> string -> list string -> expr.

Fixpoint eval (e : expr) : completion :=
  match e with
  | ENum n => CNormal (VNum n)
  | EAdd a b =>
      bind2_completion (eval a) (eval b)
        (fun va vb => CNormal (lift_binop Z.add va vb))
  | ESub a b =>
      bind2_completion (eval a) (eval b)
        (fun va vb => CNormal (lift_binop Z.sub va vb))
  | EMul a b =>
      bind2_completion (eval a) (eval b)
        (fun va vb => CNormal (lift_binop Z.mul va vb))
  | ENeg a =>
      bind_completion (eval a)
        (fun va => CNormal (lift_unop Z.opp va))
  | ESome a =>
      bind_completion (eval a)
        (fun va => CNormal (VSome va))
  | EOptChain a =>
      bind_completion (eval a)
        (fun va => CNormal (opt_chain_value va))
  | EThrow a =>
      bind_completion (eval a)
        (fun va => CThrow va)
  | EMatchConst scrutinee branches dflt =>
      bind_completion (eval scrutinee)
        (fun v => CNormal (select_branch_value v branches dflt))
  | ENull => CNormal VNull
  | EUndef => CNormal VUndef
  | EObjEmpty => CNormal (VObj [])
  | EObjExtend base key a =>
      bind2_completion (eval base) (eval a)
        (fun vb va => CNormal (obj_extend vb key va))
  | EGet a key =>
      bind_completion (eval a) (fun va => get_prop va key)
  | EOptGet a key rest =>
      bind_completion (eval a)
        (fun va => if is_nullish va then CNormal VUndef else get_chain va (key :: rest))
  end.

(* Tiny stack machine target language. IOptBlock is a structured
   short-circuit block (in the style of WebAssembly's structured control
   flow): if the value on top of the stack is null or undefined it is
   replaced by undefined and the body is skipped; otherwise the body runs. *)
Inductive instr : Type :=
| IPush : value -> instr
| IAdd : instr
| ISub : instr
| IMul : instr
| INeg : instr
| IMakeSome : instr
| IOptChain : instr
| IThrow : instr
| IMatchConst : list (pattern * value) -> value -> instr
| IObjExtend : string -> instr
| IGet : string -> instr
| IOptBlock : list instr -> instr.

Definition stack := list value.
Definition program := list instr.

Inductive machine_state : Type :=
| MNormal : stack -> machine_state
| MThrow : value -> machine_state.

Definition continue_with (c : completion) (st : stack) : machine_state :=
  match c with
  | CNormal v => MNormal (v :: st)
  | CThrow v => MThrow v
  end.

(* One flat (non-block) instruction on a normal stack. *)
Definition step (i : instr) (st : stack) : option machine_state :=
  match i, st with
  | IPush v, _ => Some (MNormal (v :: st))
  | IAdd, x :: y :: st' => Some (MNormal (lift_binop Z.add y x :: st'))
  | ISub, x :: y :: st' => Some (MNormal (lift_binop Z.sub y x :: st'))
  | IMul, x :: y :: st' => Some (MNormal (lift_binop Z.mul y x :: st'))
  | INeg, x :: st' => Some (MNormal (lift_unop Z.opp x :: st'))
  | IMakeSome, x :: st' => Some (MNormal (VSome x :: st'))
  | IOptChain, x :: st' => Some (MNormal (opt_chain_value x :: st'))
  | IThrow, x :: _ => Some (MThrow x)
  | IMatchConst branches dflt, x :: st' =>
      Some (MNormal (select_branch_value x branches dflt :: st'))
  | IObjExtend key, x :: y :: st' => Some (MNormal (obj_extend y key x :: st'))
  | IGet key, x :: st' => Some (continue_with (get_prop x key) st')
  | _, _ => None
  end.

(* Running a program, given how to execute one instruction. Parameterising
   over the instruction executor (like `map` over its function) lets
   exec_instr call it on a block body while remaining structurally recursive. *)
Section RunWith.
  Variable exec : instr -> stack -> option machine_state.

  Fixpoint run_with (p : program) (ms : machine_state) : option machine_state :=
    match ms with
    | MThrow v => Some (MThrow v)
    | MNormal st =>
        match p with
        | [] => Some (MNormal st)
        | i :: p' =>
            match exec i st with
            | Some ms' => run_with p' ms'
            | None => None
            end
        end
    end.
End RunWith.

Fixpoint exec_instr (i : instr) (st : stack) {struct i} : option machine_state :=
  match i with
  | IOptBlock body =>
      match st with
      | x :: st' =>
          if is_nullish x then Some (MNormal (VUndef :: st'))
          else run_with exec_instr body (MNormal st)
      | [] => None
      end
  | _ => step i st
  end.

Definition run : program -> machine_state -> option machine_state := run_with exec_instr.

Lemma run_throw : forall p v,
  run p (MThrow v) = Some (MThrow v).
Proof.
  intros p v.
  destruct p; reflexivity.
Qed.

Lemma run_nil : forall ms, run [] ms = Some ms.
Proof.
  intros [st|v]; reflexivity.
Qed.

Lemma run_single : forall i st, run [i] (MNormal st) = exec_instr i st.
Proof.
  intros i st. unfold run. simpl.
  destruct (exec_instr i st) as [ms|]; [apply run_nil|reflexivity].
Qed.

Fixpoint throws_expr (e : expr) : bool :=
  match e with
  | ENum _ => false
  | EAdd a b => orb (throws_expr a) (throws_expr b)
  | ESub a b => orb (throws_expr a) (throws_expr b)
  | EMul a b => orb (throws_expr a) (throws_expr b)
  | ENeg a => throws_expr a
  | ESome a => throws_expr a
  | EOptChain a => throws_expr a
  | EThrow _ => true
  | EMatchConst s _ _ => throws_expr s
  | ENull => false
  | EUndef => false
  | EObjEmpty => false
  | EObjExtend base _ a => orb (throws_expr base) (throws_expr a)
  (* A plain member access may throw a TypeError on a null or undefined base. *)
  | EGet _ _ => true
  (* `a?.k` never throws after the guard; a longer chain `a?.k.k2` may. *)
  | EOptGet a _ [] => throws_expr a
  | EOptGet _ _ (_ :: _) => true
  end.

Fixpoint compile (e : expr) : program :=
  match e with
  | ENum n => [IPush (VNum n)]
  | EAdd a b => compile a ++ compile b ++ [IAdd]
  | ESub a b => compile a ++ compile b ++ [ISub]
  | EMul a b => compile a ++ compile b ++ [IMul]
  | ENeg a => compile a ++ [INeg]
  | ESome a => compile a ++ [IMakeSome]
  | EOptChain a => compile a ++ [IOptChain]
  | EThrow a => compile a ++ [IThrow]
  | EMatchConst scrutinee branches dflt =>
      compile scrutinee ++ [IMatchConst branches dflt]
  | ENull => [IPush VNull]
  | EUndef => [IPush VUndef]
  | EObjEmpty => [IPush (VObj [])]
  | EObjExtend base key a => compile base ++ compile a ++ [IObjExtend key]
  | EGet a key => compile a ++ [IGet key]
  | EOptGet a key rest => compile a ++ [IOptBlock (map IGet (key :: rest))]
  end.

Lemma run_app : forall p q ms ms',
  run p ms = Some ms' ->
  run (p ++ q) ms = run q ms'.
Proof.
  induction p as [|i p IHp]; intros q ms ms' Hrun.
  - rewrite run_nil in Hrun. inversion Hrun; subst. reflexivity.
  - destruct ms as [st|v].
    + unfold run in *. simpl in Hrun |- *.
      destruct (exec_instr i st) as [ms1|]; [|discriminate].
      exact (IHp q ms1 ms' Hrun).
    + simpl in Hrun. inversion Hrun; subst. rewrite run_throw. symmetry. apply run_throw.
Qed.

(* Compiled code for one operand followed by one instruction. *)
Lemma run_seq1 : forall pa ca i k st st_out,
  run pa (MNormal st) = Some (continue_with ca st) ->
  (forall v, exec_instr i (v :: st) = Some (continue_with (k v) st_out)) ->
  run (pa ++ [i]) (MNormal st) = Some (continue_with (bind_completion ca k) st_out).
Proof.
  intros pa ca i k st st_out Ha Hi.
  rewrite (run_app _ _ _ _ Ha).
  destruct ca as [va|va]; cbn [continue_with bind_completion].
  - rewrite run_single. apply Hi.
  - apply run_throw.
Qed.

(* Compiled code for two operands, left to right, followed by one instruction. *)
Lemma run_seq2 : forall pa pb ca cb i k st,
  run pa (MNormal st) = Some (continue_with ca st) ->
  (forall st', run pb (MNormal st') = Some (continue_with cb st')) ->
  (forall va vb, exec_instr i (vb :: va :: st) = Some (continue_with (k va vb) st)) ->
  run (pa ++ pb ++ [i]) (MNormal st) = Some (continue_with (bind2_completion ca cb k) st).
Proof.
  intros pa pb ca cb i k st Ha Hb Hi.
  rewrite (run_app _ _ _ _ Ha).
  destruct ca as [va|va]; cbn [continue_with bind2_completion bind_completion].
  - apply run_seq1 with (st := va :: st).
    + apply Hb.
    + intros vb. apply Hi.
  - apply run_throw.
Qed.

Lemma run_get_chain : forall keys v st,
  run (map IGet keys) (MNormal (v :: st)) = Some (continue_with (get_chain v keys) st).
Proof.
  induction keys as [|k ks IH]; intros v st.
  - reflexivity.
  - change (map IGet (k :: ks)) with ([IGet k] ++ map IGet ks).
    rewrite (run_app [IGet k] (map IGet ks) (MNormal (v :: st))
               (continue_with (get_prop v k) st)) by (rewrite run_single; reflexivity).
    cbn [get_chain].
    destruct (get_prop v k) as [w|w]; cbn [continue_with bind_completion].
    + apply IH.
    + apply run_throw.
Qed.

Lemma exec_opt_block : forall body v st,
  exec_instr (IOptBlock body) (v :: st) =
    if is_nullish v then Some (MNormal (VUndef :: st)) else run body (MNormal (v :: st)).
Proof.
  reflexivity.
Qed.

Theorem compile_correct_aux : forall e st,
  run (compile e) (MNormal st) = Some (continue_with (eval e) st).
Proof.
  induction e; intros st; cbn [compile eval].
  - (* ENum *) reflexivity.
  - (* EAdd *) apply run_seq2; [apply IHe1 | apply IHe2 | intros; reflexivity].
  - (* ESub *) apply run_seq2; [apply IHe1 | apply IHe2 | intros; reflexivity].
  - (* EMul *) apply run_seq2; [apply IHe1 | apply IHe2 | intros; reflexivity].
  - (* ENeg *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* ESome *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* EOptChain *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* EThrow *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* EMatchConst *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* ENull *) reflexivity.
  - (* EUndef *) reflexivity.
  - (* EObjEmpty *) reflexivity.
  - (* EObjExtend *) apply run_seq2; [apply IHe1 | apply IHe2 | intros; reflexivity].
  - (* EGet *) apply run_seq1; [apply IHe | intros; reflexivity].
  - (* EOptGet *)
    apply run_seq1; [apply IHe|].
    intros v. rewrite exec_opt_block.
    destruct (is_nullish v); [reflexivity|].
    apply run_get_chain.
Qed.

Theorem compile_correct : forall e,
  run (compile e) (MNormal []) = Some (continue_with (eval e) []).
Proof.
  intros e. exact (compile_correct_aux e []).
Qed.

Lemma get_prop_non_nullish : forall v key,
  is_nullish v = false ->
  exists w, get_prop v key = CNormal w.
Proof.
  intros v key Hv.
  destruct v; simpl in Hv; try discriminate; simpl; eauto.
  destruct (lookup_prop l key); eauto.
Qed.

Lemma throws_expr_false_implies_eval_normal : forall e,
  throws_expr e = false ->
  exists v, eval e = CNormal v.
Proof.
  intro e; induction e; intro Hfree; simpl in Hfree.
  - exists (VNum z). reflexivity.
  - apply Bool.orb_false_iff in Hfree as [Ha Hb].
    destruct (IHe1 Ha) as [va Hva].
    destruct (IHe2 Hb) as [vb Hvb].
    exists (lift_binop Z.add va vb).
    simpl. rewrite Hva, Hvb. reflexivity.
  - apply Bool.orb_false_iff in Hfree as [Ha Hb].
    destruct (IHe1 Ha) as [va Hva].
    destruct (IHe2 Hb) as [vb Hvb].
    exists (lift_binop Z.sub va vb).
    simpl. rewrite Hva, Hvb. reflexivity.
  - apply Bool.orb_false_iff in Hfree as [Ha Hb].
    destruct (IHe1 Ha) as [va Hva].
    destruct (IHe2 Hb) as [vb Hvb].
    exists (lift_binop Z.mul va vb).
    simpl. rewrite Hva, Hvb. reflexivity.
  - destruct (IHe Hfree) as [va Hva].
    exists (lift_unop Z.opp va).
    simpl. rewrite Hva. reflexivity.
  - destruct (IHe Hfree) as [va Hva].
    exists (VSome va).
    simpl. rewrite Hva. reflexivity.
  - destruct (IHe Hfree) as [va Hva].
    exists (opt_chain_value va).
    simpl. rewrite Hva. reflexivity.
  - discriminate.
  - destruct (IHe Hfree) as [vs Hvs].
    exists (select_branch_value vs l v).
    simpl. rewrite Hvs. reflexivity.
  - exists VNull. reflexivity.
  - exists VUndef. reflexivity.
  - exists (VObj []). reflexivity.
  - apply Bool.orb_false_iff in Hfree as [Hb Ha].
    destruct (IHe1 Hb) as [vb Hvb].
    destruct (IHe2 Ha) as [va Hva].
    exists (obj_extend vb s va).
    simpl. rewrite Hvb, Hva. reflexivity.
  - discriminate.
  - destruct l as [|k ks]; [|discriminate].
    destruct (IHe Hfree) as [v Hv].
    simpl. rewrite Hv. cbn [bind_completion].
    destruct (is_nullish v) eqn:Hn.
    + exists VUndef. reflexivity.
    + destruct (get_prop_non_nullish v s Hn) as [w Hw].
      exists w. cbn [get_chain]. rewrite Hw. reflexivity.
Qed.

Theorem compile_correct_throw_free : forall e,
  throws_expr e = false ->
  exists v,
    run (compile e) (MNormal []) = Some (MNormal [v]) /\ eval e = CNormal v.
Proof.
  intros e Hfree.
  destruct (throws_expr_false_implies_eval_normal e Hfree) as [v Heval].
  exists v. split.
  - rewrite compile_correct. rewrite Heval. reflexivity.
  - exact Heval.
Qed.

Lemma eval_deterministic : forall e c1 c2,
  eval e = c1 -> eval e = c2 -> c1 = c2.
Proof.
  intros e c1 c2 H1 H2. congruence.
Qed.

Lemma run_deterministic : forall p ms r1 r2,
  run p ms = Some r1 -> run p ms = Some r2 -> r1 = r2.
Proof.
  intros p ms r1 r2 H1 H2. congruence.
Qed.

Lemma compile_never_stuck : forall e st,
  exists ms, run (compile e) (MNormal st) = Some ms.
Proof.
  intros e st.
  exists (continue_with (eval e) st).
  apply compile_correct_aux.
Qed.

(* Optional chaining meta-theory, matching ECMA-262 OptionalExpression. *)

(* `e.k1.k2...kn` as plain member accesses. *)
Fixpoint get_path (e : expr) (keys : list string) : expr :=
  match keys with
  | [] => e
  | k :: ks => get_path (EGet e k) ks
  end.

Lemma eval_get_path : forall keys e,
  eval (get_path e keys) = bind_completion (eval e) (fun v => get_chain v keys).
Proof.
  induction keys as [|k ks IH]; intros e; simpl.
  - destruct (eval e); reflexivity.
  - rewrite IH. simpl. destruct (eval e) as [v|v]; reflexivity.
Qed.

(* A null or undefined base short-circuits the entire chain `e?.k.k2...kn`. *)
Theorem opt_get_short_circuits : forall e key rest v,
  eval e = CNormal v -> is_nullish v = true ->
  eval (EOptGet e key rest) = CNormal VUndef.
Proof.
  intros e key rest v He Hn. simpl. rewrite He. simpl. rewrite Hn. reflexivity.
Qed.

(* A plain member access on a null or undefined base throws a TypeError. *)
Theorem get_nullish_throws : forall e key v,
  eval e = CNormal v -> is_nullish v = true ->
  eval (EGet e key) = CThrow VTypeError.
Proof.
  intros e key v He Hn. simpl. rewrite He. simpl.
  destruct v; simpl in Hn; try discriminate; reflexivity.
Qed.

(* Otherwise `e?.k.k2...kn` behaves exactly like `e.k.k2...kn`. *)
Theorem opt_get_agrees_with_get : forall e key rest v,
  eval e = CNormal v -> is_nullish v = false ->
  eval (EOptGet e key rest) = eval (get_path e (key :: rest)).
Proof.
  intros e key rest v He Hn.
  rewrite eval_get_path. simpl. rewrite He. simpl. rewrite Hn. reflexivity.
Qed.

(* Short-circuiting covers the whole chain, not just the first access:
   `null?.a.b` is undefined, but `(null?.a).b` throws. *)
Example opt_chain_whole_chain :
  eval (EOptGet ENull "a"%string ["b"%string]) = CNormal VUndef.
Proof. reflexivity. Qed.

Example opt_chain_parenthesized_throws :
  eval (EGet (EOptGet ENull "a"%string []) "b"%string) = CThrow VTypeError.
Proof. reflexivity. Qed.

Example opt_chain_object_hit :
  eval (EOptGet (EObjExtend EObjEmpty "a"%string
                   (EObjExtend EObjEmpty "b"%string (ENum 7)))
                "a"%string ["b"%string])
  = CNormal (VNum 7).
Proof. reflexivity. Qed.

Example opt_chain_inner_missing_throws :
  eval (EOptGet (EObjExtend EObjEmpty "a"%string (ENum 1))
                "x"%string ["y"%string])
  = CThrow VTypeError.
Proof. reflexivity. Qed.
