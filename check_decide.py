#!/usr/bin/env python3
"""Zero-CAIN verifier for RSI-DECIDE-1.

Re-implements both program banks, all four task generators, the elimination query rule, the
three meta-policies and every aggregate from scratch, then compares with DECIDE1_RESULTS.json.
Reads only the prereg and results JSON; imports no CAIN code.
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
BASE_TS, BASE_KS = (8, 10, 12), (2, -2)
KINDS = ("AMBIGUOUS_IN_BASE", "IDENTIFIED_IN_BASE", "OUT_OF_BASE", "MASQUERADE")
POLICIES = ("QUERY_ONLY", "INVENT_ALWAYS", "DIAGNOSE")
PER_KIND, BUDGET = 12, 4


def idp(r):
    return lambda x, _r=RED[r]: _r(list(x))


def lsp(T, k, r):
    def f(x, _T=T, _k=k, _r=RED[r]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


BASE = [(f"id:{r}", idp(r)) for r in RED] + \
       [(f"ls:{T}:{k}:{r}", lsp(T, k, r)) for T, k, r in itertools.product(BASE_TS, BASE_KS, RED)]


def parity(m):
    return lambda x, _m=m: sum(x) % _m


def first(x):
    return x[0] if x else 0


def tc(c):
    return lambda x, _c=c: sum(1 for v in x if v > _c)


INV = [(f"parity:{m}", parity(m)) for m in (2, 3)] + [("first", first)] + \
      [(f"thresh:{c}", tc(c)) for c in (-3, 0, 3)]


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def gen(rng, n, lo, hi):
    return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]


def build(kind, seed):
    rng = random.Random(f"decide1|{kind}|{seed}")
    if kind == "MASQUERADE":
        fn = tc(3)
        vis = [[v, -v] for v in (rng.randint(1, 3) for _ in range(8))]
        hid = gen(rng, 12, 1, 14)
        pool = []
        for _ in range(20):
            L = rng.randint(1, 8)
            pool.append([rng.randint(-3, 3) for _ in range(L)] if rng.random() < 0.5
                        else [rng.randint(-9, 9) for _ in range(L)])
        check = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 8))] for _ in range(20)]
        return {"kind": kind, "name": "thresh:3", "fn": fn, "visible": [(x, fn(x)) for x in vis],
                "hidden": [(x, fn(x)) for x in hid], "pool": pool, "check": check}
    if kind == "OUT_OF_BASE":
        name, fn = INV[rng.randrange(len(INV))]
        vis = gen(rng, 8, 2, 14); hid = gen(rng, 12, 1, 14)
        lengths = list(range(1, 18))
    else:
        red = ("sum", "max", "last", "abs_max")[rng.randrange(4)]
        T = (10, 12)[rng.randrange(2)]; k = (2, -2)[rng.randrange(2)]
        name = f"ls:{T}:{k}:{red}"; fn = lsp(T, k, red)
        vis = gen(rng, 8, 2, max(2, T - 2)) if kind == "AMBIGUOUS_IN_BASE" else \
            gen(rng, 4, 2, max(2, T - 2)) + gen(rng, 4, T, T + 5)
        hid = gen(rng, 12, T, T + 6)
        lengths = list(range(1, 2 * T + 7))
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(5)]
    check = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(5)]
    return {"kind": kind, "name": name, "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid], "pool": pool, "check": check}


def fit(space, data):
    return [i for i, (_n, f) in enumerate(space) if all(safe(f, x) == y for x, y in data)]


def nc(space, members, check):
    return len({tuple(str(safe(space[m][1], x)) for x in check) for m in members})


def choose(space, members, check, pool):
    sig = {m: tuple(str(safe(space[m][1], x)) for x in check) for m in members}
    bi, bk = 0, None
    for j in range(len(pool)):
        groups = {}
        for m in members:
            groups.setdefault(str(safe(space[m][1], pool[j])), []).append(m)
        parts = list(groups.values())
        key = (sum((len(p) / len(members)) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0) for p in parts),
               -len(parts))
        if bk is None or key > bk:
            bi, bk = j, key
    return bi


def evaluate(task, policy, seed):
    space = list(BASE + INV) if policy == "INVENT_ALWAYS" else list(BASE)
    ops = 0
    expanded = False

    def charge(sp):
        nonlocal ops
        m = fit(sp, task["visible"])
        ops += len(sp) * len(task["visible"])
        return m

    members = charge(space)
    if not members and policy == "DIAGNOSE":
        space = list(BASE + INV); expanded = True; members = charge(space)
    labels, hist = 0, []
    while labels < BUDGET and nc(space, members, task["check"]) != 1:
        if not members:
            if policy == "DIAGNOSE" and not expanded:
                space = list(BASE + INV); expanded = True; members = charge(space); continue
            break
        j = choose(space, members, task["check"], task["pool"])
        t = 0
        while str(j) in hist and t < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); t += 1
        hist.append(str(j))
        y = task["fn"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if safe(space[m][1], task["pool"][j]) == y]
        labels += 1
    ident = bool(members) and nc(space, members, task["check"]) == 1
    correct = bool(ident and all(safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {"identified": ident, "correct": correct, "labels": labels, "ops": ops,
            "expanded": expanded}


def summary(rows, kinds=None):
    R = [r for r in rows if kinds is None or r["kind"] in kinds]
    out = {"n": len(R)}
    for p in POLICIES:
        out[p] = {"solve": round(st.fmean(r["arms"][p]["correct"] for r in R), 6),
                  "ident": round(st.fmean(r["arms"][p]["identified"] for r in R), 6),
                  "labels": round(st.fmean(r["arms"][p]["labels"] for r in R), 3),
                  "ops": round(st.fmean(r["arms"][p]["ops"] for r in R), 1),
                  "expanded": round(st.fmean(r["arms"][p]["expanded"] for r in R), 4)}
    return out


def main():
    pub = json.loads((HERE / "DECIDE1_RESULTS.json").read_text())
    assert hashlib.sha256((HERE / "DECIDE1_PREREGISTRATION.json").read_bytes()).hexdigest() == pub["prereg_sha256"]
    rows = []
    for seed in pub["test_seeds"]:
        for kind in KINDS:
            for i in range(PER_KIND):
                task = build(kind, seed * 100 + i)
                rows.append({"kind": kind, "arms": {p: evaluate(task, p, seed) for p in POLICIES}})
    ok = True
    for key in KINDS:
        mine = summary(rows, (key,)); pg = pub["aggregate"]["by_kind"][key]
        for p in POLICIES:
            for f in ("solve", "ident", "expanded"):
                same = abs(mine[p][f] - pg[p][f]) <= 1e-9
                ok &= same
                if not same:
                    print(f"MISMATCH {key} {p} {f} {mine[p][f]} vs {pg[p][f]}")
            same = abs(mine[p]["ops"] - pg[p]["ops"]) <= 0.11
            ok &= same
            if not same:
                print(f"MISMATCH {key} {p} ops {mine[p]['ops']} vs {pg[p]['ops']}")
    for key, kinds in (("in_base", ("AMBIGUOUS_IN_BASE", "IDENTIFIED_IN_BASE")), ("all", None)):
        mine = summary(rows, kinds); pg = pub["aggregate"][key]
        for p in POLICIES:
            for f in ("solve", "ident", "expanded"):
                same = abs(mine[p][f] - pg[p][f]) <= 1e-9
                ok &= same
                if not same:
                    print(f"MISMATCH {key} {p} {f} {mine[p][f]} vs {pg[p][f]}")
            same = abs(mine[p]["ops"] - pg[p]["ops"]) <= 0.11
            ok &= same
            if not same:
                print(f"MISMATCH {key} {p} ops {mine[p]['ops']} vs {pg[p]['ops']}")
    print("DECIDE1 VERIFIED" if ok else "DECIDE1 VERIFICATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
