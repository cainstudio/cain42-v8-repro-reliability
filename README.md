# CAIN-42 V8 reliability reproduction kit — ABSTAIN-1, QUERY-2, DECIDE-1

**Status: AGI NOT ESTABLISHED · RSI EXPERIMENTAL · LEVEL E NOT ESTABLISHED**
**This is a reproduction kit, not an external replication. External replications: 0.**

A self-contained, standard-library-only reproduction of the three V8 studies that make the
synthesis stack able to say **"unknown"** and **"ask this"**:

- **ABSTAIN-1** — version-space disagreement turns silent induction failures into abstentions.
  Prereg `71f16be5f42e6eeb…`; commit `cccfdf386`.
- **QUERY-2** — an elimination-designed query identifies an underdetermined program.
  Prereg `2196cd8d99c17a31…`; commit `2f2a5af60`.
- **DECIDE-1** — a diagnosed meta-decision chooses between querying and inventing.
  Prereg `bc29630d59ebe3e5…`; commit `8c76101bd`.

## Run

```bash
python3 reproduce.py
```

Expected final line: **`REPRODUCED`** (exit 0). No network, no packages, no CAIN imports.
Each study has its own zero-CAIN checker that rebuilds the task generators, hypothesis spaces,
decision rules and scoring from scratch, uses the **frozen seeds** in the published result
files, and compares every aggregate with the published value.

## What is checked

| study | mechanism | guaranteed endpoints |
|---|---|---|
| ABSTAIN-1 | keep the whole consistent-program set; abstain iff two programs disagree on unlabelled probes | `COMMIT_OCCAM` selective error **0.510** vs `ABSTAIN` **0.000** at 0.346 coverage; error recall **1.000** |
| QUERY-2 | pick the input maximising P(one behaviour class remains) | `elim` identification **0.615** at one query (vs `pairwise` 0.000), **0.948** at two; post-identification error 0 |
| DECIDE-1 | extend the hypothesis space only when the consistent set is empty | `DIAGNOSE` solves all task types (**0.977** overall) with **no** in-base invention tax; `INVENT_ALWAYS` pays 21 % more in-base |

## Why the checks are independent

The published studies used `cain/meta_evo_v10/{abstain_version_space,query2_elimination,
query_or_invent}.py`. The checkers share **no code** with those modules or with each other's
study code; they re-derive the reducers, the 104-program and 16+6-program spaces, the task
seeds, the elimination and diagnosis rules, and the scoring. They verify the preregistration
hash against the results file before recomputing.

## What it does **not** reproduce

- The full CAIN harness, RFC-3161 timestamping, Merkle manifests or the engine baselines.
- Any external claim. A result is counted as an external replication only after an unaffiliated
  person executes it and the maintainers verify the report. Stars and downloads do not count.

## Provenance

Sealed study directories in the CAIN repository:
`CAIN42_RSI_ABSTAIN1_VERSION_SPACE_2026-12-13/`,
`CAIN42_RSI_QUERY2_ELIMINATION_2026-12-13/`,
`CAIN42_RSI_DECIDE1_QUERY_OR_INVENT_2026-12-13/`.
Each contains the RFC-3161 preregistration, raw per-task rows and an RFC-6962 Merkle seal.

## To submit a result

Provide the exact commit, your Python/OS, the full stdout, and the exit code. Unaffiliated
execution only; internal reruns are not external replications.
