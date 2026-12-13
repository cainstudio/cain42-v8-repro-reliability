#!/usr/bin/env python3
"""CAIN-42 V8 reliability reproduction kit — one command, three independent checks.

Each check is a zero-CAIN re-implementation of a sealed study: it rebuilds the task
generators, hypothesis spaces, decision rules and scoring from scratch, uses the frozen
seeds in the published result files, and compares every aggregate with the published value.
The checks do not import the CAIN codebase and need only the Python standard library.

Studies:
  ABSTAIN-1  version-space disagreement turns silent induction failures into abstentions
  QUERY-2    elimination-designed queries identify an underdetermined program
  DECIDE-1   query or invent? a diagnosed meta-decision

Usage:  python3 reproduce.py
Exit 0 iff all three checks print VERIFIED.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
CHECKS = (("ABSTAIN-1", "check_abstain.py"), ("QUERY-2", "check_query.py"),
          ("DECIDE-1", "check_decide.py"))


def main() -> int:
    expected = json.loads((HERE / "expected.json").read_text())
    print("CAIN-42 V8 reliability reproduction kit")
    print("status: AGI NOT ESTABLISHED · RSI EXPERIMENTAL · LEVEL E NOT ESTABLISHED")
    print("external replications: 0\n")
    ok = True
    for name, script in CHECKS:
        print(f"== {name}  (prereg {expected[name]['prereg_sha256'][:16]}…)")
        r = subprocess.run([sys.executable, str(HERE / script)], capture_output=True, text=True)
        tail = [ln for ln in r.stdout.strip().splitlines() if ln][-4:]
        for ln in tail:
            print("   " + ln)
        passed = r.returncode == 0 and "VERIFIED" in r.stdout
        ok &= passed
        print("   ->", "PASS" if passed else "FAIL")
    print("\nREPRODUCED" if ok else "\nREPRODUCTION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
