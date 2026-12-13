#!/usr/bin/env python3
"""Zero-CAIN verifier for RSI-QUERY-2.

Re-implements the 104-program space, the generator, all five query strategies (including the
elimination criterion), the active loop and every aggregate, then compares with
QUERY2_RESULTS.json. Reads only the prereg and results JSON; imports no CAIN code.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import pathlib
import random
import statistics as st

HERE = pathlib.Path(__file__).resolve().parent
RED = {"sum": lambda v: sum(v), "max": lambda v: max(v) if v else 0,
       "last": lambda v: v[-1] if v else 0,
       "abs_max": lambda v: max((abs(z) for z in v), default=0)}
TS, KS = (6, 8, 10, 12, 16), (-3, -2, -1, 2, 3)
GRID = [(T, k, r) for T in (8, 10, 12) for k in (2, -2) for r in ("sum", "max", "last", "abs_max")]
STRATS = ("random", "max_distinct", "pairwise", "elim", "min_classes")
BUDGETS = (1, 2, 3, 5)


def idp(r):
    return lambda x, _r=RED[r]: _r(list(x))


def lsp(T, k, r):
    def f(x, _T=T, _k=k, _r=RED[r]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


SPACE = [(f"id:{r}", idp(r)) for r in RED] + \
        [(f"ls:{T}:{k}:{r}", lsp(T, k, r)) for T, k, r in itertools.product(TS, KS, RED)]


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def build_q(T, k, r, seed, amb):
    rng = random.Random(f"abstainq|{T}|{k}|{r}|{seed}|{int(amb)}")
    fn = lsp(T, k, r)

    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]

    if amb:
        vis = gen(9, 2, max(2, T - 2)); adv = gen(3, 2, max(2, T - 2))
    else:
        vis = gen(5, 2, max(2, T - 2)) + gen(4, T, T + 5); adv = gen(3, T - 1, T + 3)
    val = gen(3, 2, max(2, T - 2)); hid = gen(8, T, T + 6)
    lengths = list(range(1, 2 * T + 7))
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(3)]
    check = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(4)]
    return {"T": T, "k": k, "r": r, "amb": amb, "fn": fn, "pool": pool, "check": check,
            "vis": [(x, fn(x)) for x in vis] + [(x, fn(x)) for x in adv],
            "hid": [(x, fn(x)) for x in hid]}


def fit(task):
    return [i for i, (_n, f) in enumerate(SPACE)
            if all(safe(f, x) == y for x, y in task["vis"])]


def choose(strategy, members, pred, sig, pool_n, rng):
    if strategy == "random":
        return rng.randrange(pool_n)
    bi, bk = 0, None
    for j in range(pool_n):
        groups = {}
        for m in members:
            groups.setdefault(str(pred[m][j]), []).append(m)
        parts = list(groups.values())
        if strategy == "max_distinct":
            key = (len(parts), -max(len(p) for p in parts))
        elif strategy == "pairwise":
            sz = [len(p) for p in parts]
            key = (sum(sz[a] * sz[b] for a in range(len(sz)) for b in range(a + 1, len(sz))), len(parts))
        elif strategy == "elim":
            n = len(members)
            key = (sum((len(p) / n) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0) for p in parts), -len(parts))
        elif strategy == "min_classes":
            n = len(members)
            key = (-sum((len(p) / n) * len({sig[m] for m in p}) for p in parts), len(parts))
        else:
            key = (0,)
        if bk is None or key > bk:
            bi, bk = j, key
    return bi


def active(task, strategy, budget, seed):
    rng = random.Random(f"active|{strategy}|{seed}|{task['T']}|{task['k']}|{task['r']}")
    members = fit(task)
    pred = {i: [safe(SPACE[i][1], x) for x in task["pool"]] for i in members}
    sig = {i: tuple(str(safe(SPACE[i][1], x)) for x in task["check"]) for i in members}
    ops = 0
    for i in members:
        for x, y in task["vis"]:
            ops += 1
            if safe(SPACE[i][1], x) != y:
                break

    def nc(ms):
        return len({sig[m] for m in ms})

    hist, nq = [], 0
    while nq < budget and nc(members) > 1:
        j = choose(strategy, members, pred, sig, len(task["pool"]), rng)
        t = 0
        while str(j) in hist and t < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); t += 1
        hist.append(str(j))
        y = task["fn"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if pred[m][j] == y]
        nq += 1
        if not members:
            break
    ident = bool(members) and nc(members) == 1
    corr = bool(members and ident and all(safe(SPACE[members[0]][1], x) == y for x, y in task["hid"]))
    return {"identified": ident, "queries": nq, "correct": corr, "ops": ops}


def summary(rows, budget, amb=None):
    R = [r for r in rows if amb is None or r["amb"] == amb]
    out = {"n": len(R)}
    for a in STRATS:
        ident = [r[a]["identified"] and r[a]["queries"] <= budget for r in R]
        q = [min(r[a]["queries"], budget) for r in R]
        ok = [r[a]["correct"] if r[a]["queries"] <= budget else False for r in R]
        ops = [r[a]["ops"] for r in R]
        ni = sum(1 for x in ident if x)
        out[a] = {"ident_rate": round(ni / len(R), 6), "mean_queries": round(st.fmean(q), 3),
                  "post_ident_error": round(sum(1 for x, y in zip(ident, ok) if x and not y) / max(1, ni), 6),
                  "solved_rate": round(sum(1 for x, y in zip(ident, ok) if x and y) / len(R), 6),
                  "mean_ops": round(st.fmean(ops), 1)}
    return out


def main():
    pub = json.loads((HERE / "QUERY2_RESULTS.json").read_text())
    assert hashlib.sha256((HERE / "QUERY2_PREREGISTRATION.json").read_bytes()).hexdigest() == pub["prereg_sha256"]
    rows = []
    for seed in pub["test_seeds"]:
        for T, k, r in GRID:
            for amb in (True, False):
                task = build_q(T, k, r, seed, amb)
                rows.append({"amb": amb, **{s: active(task, s, max(BUDGETS), seed) for s in STRATS}})
    ok = True
    for b in BUDGETS:
        for grp, amb in (("all", None), ("ambiguous", True), ("identifiable", False)):
            mine = summary(rows, b, amb); pg = pub["aggregate"][f"b{b}"][grp]
            for a in STRATS:
                for f in ("ident_rate", "post_ident_error", "solved_rate"):
                    same = abs(mine[a][f] - pg[a][f]) <= 1e-9
                    ok &= same
                    if not same:
                        print(f"MISMATCH b{b} {grp} {a} {f} {mine[a][f]} vs {pg[a][f]}")
                same = abs(mine[a]["mean_ops"] - pg[a]["mean_ops"]) <= 0.11
                ok &= same
                if not same:
                    print(f"MISMATCH ops b{b} {grp} {a} {mine[a]['mean_ops']} vs {pg[a]['mean_ops']}")
    print("QUERY2 VERIFIED" if ok else "QUERY2 VERIFICATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
