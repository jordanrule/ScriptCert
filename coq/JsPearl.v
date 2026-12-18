From Stdlib Require Import ZArith List.
Import ListNotations.
Open Scope Z_scope.

Inductive value : Type :=
| VNum : Z -> value
| VSome : value -> value
| VUndef : value.

Inductive completion : Type :=
| CNormal : value -> completion
| CThrow : value -> completion.

Inductive pattern : Type :=
| PMNum : Z -> pattern
| PMSome : pattern
| PMUndef : pattern
| PMWild : pattern.

Definition pattern_matches (p : pattern) (v : value) : bool :=
  match p, v with
  | PMNum n1, VNum n2 => Z.eqb n1 n2
  | PMSome, VSome _ => true
  | PMUndef, VUndef => true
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

(* Tiny JavaScript-like expression language.

   TC39 traceability (machine-checked by src/tc39_audit.py against docs/tc39_manifest.json;
   every constructor below must be claimed by exactly one manifest row):
   - ENum, EAdd, ESub, EMul, ENeg: baseline ECMAScript arithmetic.
   - ESome, EOptChain: optional chaining, tc39/proposal-optional-chaining (finished, ES2020).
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
| EMatchConst : expr -> list (pattern * value) -> value -> expr.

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
  end.

(* Tiny stack machine target language. *)
Inductive instr : Type :=
| IPush : value -> instr
| IAdd : instr
| ISub : instr
| IMul : instr
| INeg : instr
| IMakeSome : instr
| IOptChain : instr
| IThrow : instr
| IMatchConst : list (pattern * value) -> value -> instr.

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

Definition step (i : instr) (ms : machine_state) : option machine_state :=
  match i, ms with
  | _, MThrow v => Some (MThrow v)
  | IPush v, MNormal st => Some (MNormal (v :: st))
  | IAdd, MNormal (x :: y :: st') => Some (MNormal (lift_binop Z.add y x :: st'))
  | ISub, MNormal (x :: y :: st') => Some (MNormal (lift_binop Z.sub y x :: st'))
  | IMul, MNormal (x :: y :: st') => Some (MNormal (lift_binop Z.mul y x :: st'))
  | INeg, MNormal (x :: st') => Some (MNormal (lift_unop Z.opp x :: st'))
  | IMakeSome, MNormal (x :: st') => Some (MNormal (VSome x :: st'))
  | IOptChain, MNormal (x :: st') => Some (MNormal (opt_chain_value x :: st'))
  | IThrow, MNormal (x :: _) => Some (MThrow x)
  | IMatchConst branches dflt, MNormal (x :: st') =>
      Some (MNormal (select_branch_value x branches dflt :: st'))
  | _, _ => None
  end.

Fixpoint run (p : program) (ms : machine_state) : option machine_state :=
  match ms with
  | MThrow v => Some (MThrow v)
  | MNormal st =>
      match p with
      | [] => Some (MNormal st)
      | i :: p' =>
          match step i (MNormal st) with
          | Some ms' => run p' ms'
          | None => None
          end
      end
  end.

Lemma run_throw : forall p v,
  run p (MThrow v) = Some (MThrow v).
Proof.
  intros p v.
  destruct p; reflexivity.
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
  end.

Lemma run_app : forall p q ms ms',
  run p ms = Some ms' ->
  run (p ++ q) ms = run q ms'.
Proof.
  induction p as [|i p IHp]; intros q ms ms' Hrun.
  - simpl in Hrun.
    destruct ms as [st|v]; inversion Hrun; subst; reflexivity.
  - destruct ms as [st|v].
    + simpl in Hrun.
      destruct (step i (MNormal st)) as [ms1|] eqn:Hstep; try discriminate.
      specialize (IHp q ms1 ms' Hrun).
      simpl. rewrite Hstep. exact IHp.
    + simpl in Hrun. inversion Hrun; subst. simpl. destruct q; reflexivity.
Qed.

Theorem compile_correct_aux : forall e st,
  run (compile e) (MNormal st) = Some (continue_with (eval e) st).
Proof.
  induction e as
      [n
      |a IHa b IHb
      |a IHa b IHb
      |a IHa b IHb
      |a IHa
      |a IHa
      |a IHa
      |a IHa
      |scrutinee IHs branches dflt];
    intros st; simpl.
  - reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl.
    + rewrite run_app with (ms' := continue_with (eval b) (va :: st)).
      2: exact (IHb (va :: st)).
      destruct (eval b) as [vb|vb]; simpl; reflexivity.
    + rewrite run_throw. reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl.
    + rewrite run_app with (ms' := continue_with (eval b) (va :: st)).
      2: exact (IHb (va :: st)).
      destruct (eval b) as [vb|vb]; simpl; reflexivity.
    + rewrite run_throw. reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl.
    + rewrite run_app with (ms' := continue_with (eval b) (va :: st)).
      2: exact (IHb (va :: st)).
      destruct (eval b) as [vb|vb]; simpl; reflexivity.
    + rewrite run_throw. reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl; reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl; reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl; reflexivity.
  - rewrite run_app with (ms' := continue_with (eval a) st).
    2: exact (IHa st).
    destruct (eval a) as [va|va]; simpl; reflexivity.
  - rewrite run_app with (ms' := continue_with (eval scrutinee) st).
    2: exact (IHs st).
    destruct (eval scrutinee) as [v|v]; simpl; reflexivity.
Qed.

Theorem compile_correct : forall e,
  run (compile e) (MNormal []) = Some (continue_with (eval e) []).
Proof.
  intros e. exact (compile_correct_aux e []).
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
