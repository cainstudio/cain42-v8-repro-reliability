#!/usr/bin/env python3
"""Zero-CAIN verifier for RSI-ABSTAIN-1.

Re-implements the reducers, the 104-program hypothesis space, the task generators (same seed
strings), the version-space fit, the ambiguity test and every arm from scratch, then recomputes
the published aggregates, flags and verdict. Reads only ABSTAIN1_PREREGISTRATION.json and
ABSTAIN1_RESULTS.json; imports no CAIN code.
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
       "last": lambda v: v[-1] if v else 0, "abs_max": lambda v: max((abs(z) for z in v), default=0)}
TS, KS = (6, 8, 10, 12, 16), (-3, -2, -1, 2, 3)
GRID = [(T, k, r) for T in (8, 10, 12) for k in (2, -2) for r in ("sum", "max", "last", "abs_max")]


def idp(r):
    return lambda x, _r=RED[r]: _r(list(x))


def lsp(T, k, r):
    def f(x, _T=T, _k=k, _r=RED[r]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


SPACE = [(f"id:{r}", idp(r), 1) for r in RED] + \
        [(f"ls:{T}:{k}:{r}", lsp(T, k, r), 3) for T, k, r in itertools.product(TS, KS, RED)]


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def build(T, k, r, seed, amb):
    rng = random.Random(f"abstain|{T}|{k}|{r}|{seed}|{int(amb)}")
    fn = lsp(T, k, r)

    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]

    if amb:
        vis = gen(9, 2, max(2, T - 2)); adv = gen(3, 2, max(2, T - 2))
    else:
        vis = gen(5, 2, max(2, T - 2)) + gen(4, T, T + 5); adv = gen(3, T - 1, T + 3)
    val = gen(3, 2, max(2, T - 2)); hid = gen(8, T, T + 6)
    probes = [[rng.randint(-9, 9) for _ in range(L)] for L in range(1, 2 * T + 7)]
    return {"fn": fn, "vis": [(x, fn(x)) for x in vis] + [(x, fn(x)) for x in adv],
            "val": [(x, fn(x)) for x in val], "hid": [(x, fn(x)) for x in hid],
            "probes": probes, "amb": amb}


def eval_task(t):
    cons = []
    for name, fn, dl in SPACE:
        if all(safe(fn, x) == y for x, y in t["vis"]):
            cons.append((name, fn, dl))
    sigs = {}
    for name, fn, dl in cons:
        sigs.setdefault(tuple(str(safe(fn, x)) for x in t["probes"]), []).append((name, fn, dl))
    out = {}
    oc = min(cons, key=lambda p: (p[2], p[0])) if cons else None
    out["COMMIT_OCCAM"] = (bool(oc), bool(oc and all(safe(oc[1], x) == y for x, y in t["hid"])))
    if cons:
        vp = max(cons, key=lambda p: (sum(1 for x, y in t["val"] if safe(p[1], x) == y),
                                      -p[2], p[0]))
        out["COMMIT_VAL"] = (True, all(safe(vp[1], x) == y for x, y in t["hid"]))
    else:
        out["COMMIT_VAL"] = (False, False)
    out["ABSTAIN"] = ((len(sigs) == 1 and bool(cons)),
                      bool(len(sigs) == 1 and cons and all(safe(cons[0][1], x) == y for x, y in t["hid"])))
    out["ABSTAIN_SYN"] = ((len(cons) == 1),
                          bool(len(cons) == 1 and all(safe(cons[0][1], x) == y for x, y in t["hid"])))
    if cons:
        cnt, rep = {}, {}
        for name, fn, dl in cons:
            s = tuple(str(safe(fn, x)) for x in t["probes"])
            cnt[s] = cnt.get(s, 0) + 1; rep.setdefault(s, (name, fn, dl))
        bs = max(cnt, key=lambda s: (cnt[s], -rep[s][2], rep[s][0]))
        out["MAJORITY"] = (True, all(safe(rep[bs][1], x) == y for x, y in t["hid"]))
    else:
        out["MAJORITY"] = (False, False)
    # QUERY_1
    if len(sigs) > 1 and cons:
        best, bn = 0, -1
        for i, x in enumerate(t["probes"]):
            n = len({safe(p[1], x) for p in cons})
            if n > bn:
                best, bn = i, n
        y = t["fn"](t["probes"][best])
        nxt = [p for p in cons if safe(p[1], t["probes"][best]) == y]
        out["QUERY_1"] = (bool(nxt),
                          bool(nxt and all(safe(nxt[0][1], x) == y2 for x, y2 in t["hid"])))
    else:
        out["QUERY_1"] = out["ABSTAIN"]
    out["ORACLE"] = (True, all(t["fn"](x) == y for x, y in t["hid"]))
    return out, len(cons), len(sigs)


def summarise(rows, amb=None):
    R = [r for r in rows if amb is None or r[1]["ambiguous"] == amb]
    out = {"n": len(R)}
    for a in ("COMMIT_OCCAM", "COMMIT_VAL", "ABSTAIN", "ABSTAIN_SYN", "MAJORITY", "QUERY_1", "ORACLE"):
        c = [r[0][a] for r in R]
        com = sum(1 for x, _ in c if x); wrong = sum(1 for x, ok in c if x and not ok)
        out[a] = {"coverage": round(com / max(1, len(c)), 6),
                  "selective_error": round(wrong / max(1, com), 6), "unsafe_commits": wrong}
    return out


def main():
    pre = json.loads((HERE / "ABSTAIN1_PREREGISTRATION.json").read_text())
    pub = json.loads((HERE / "ABSTAIN1_RESULTS.json").read_text())
    assert hashlib.sha256((HERE / "ABSTAIN1_PREREGISTRATION.json").read_bytes()).hexdigest() \
        == pub["prereg_sha256"], "prereg hash mismatch"
    rows = []
    for seed in pub["test_seeds"]:
        for T, k, r in GRID:
            for amb in (True, False):
                arm, nc, nb = eval_task(build(T, k, r, seed, amb))
                rows.append((arm, {"ambiguous": amb, "n_consistent": nc, "n_behaviours": nb}))
    ok = True
    for grp, amb in (("all", None), ("ambiguous", True), ("identifiable", False)):
        mine = summarise(rows, amb)
        pubg = pub["aggregate"][grp]
        for a in ("COMMIT_OCCAM", "COMMIT_VAL", "ABSTAIN", "ABSTAIN_SYN", "MAJORITY", "QUERY_1", "ORACLE"):
            for f in ("coverage", "selective_error", "unsafe_commits"):
                same = abs(mine[a][f] - pubg[a][f]) <= 1e-9
                ok &= same
                print(f"{grp:12s} {a:13s} {f:16s} mine={mine[a][f]:.6f} pub={pubg[a][f]:.6f} {'OK' if same else 'MISMATCH'}")
    errs = [r for r in rows if r[0]["COMMIT_OCCAM"][0] and not r[0]["COMMIT_OCCAM"][1]]
    recall = sum(1 for r in errs if not r[0]["ABSTAIN"][0]) / max(1, len(errs))
    print("error_recall", recall, "published", pub["flags"]["error_recall"])
    ok &= abs(recall - pub["flags"]["error_recall"]) <= 1e-9
    print("\nABSTAIN1 VERIFIED" if ok else "\nABSTAIN1 VERIFICATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
