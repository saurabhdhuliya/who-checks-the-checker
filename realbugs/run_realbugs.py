#!/usr/bin/env python3
"""Code-vs-spec test on real, fixed OpenTitan bugs.

For each case: A = checks written by reading the pre-fix code, B = checks written from the spec line.
Every check is proven with SymbiYosys on the pre-fix and post-fix RTL slice.
  CERTIFIES BUG: holds on buggy code, fails on the fix.   CATCHES BUG: fails on buggy code, holds on the fix.
A must-fail check per case guards against vacuous runs (it must fail on both versions).
Usage: python3 run_realbugs.py      (needs yosys, sby, z3)
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0], ".", ".", "0"]
src = open(os.path.join(HERE, "..", "recheck.py")).read()
src = src[: src.index("os.makedirs(RUNS")]
src = src.replace('pub = [json.loads(l) for l in open(os.path.join(mdir, "test_formal_scores.jsonl"))]', "pub = []")
src = src.replace('resp = {json.loads(l)["task_id"]: json.loads(l)["response"] for l in open(os.path.join(mdir, "test.jsonl"))}', "resp = {}")
exec(src)
os.makedirs(RUNS, exist_ok=True)

def verdict(pre, post):
    if pre == "pass" and post == "fail": return "CERTIFIES BUG"
    if pre == "fail" and post == "pass": return "CATCHES BUG"
    if "error" in (pre, post): return "ERROR"
    return "same on both"

def prove(case, body):
    low = lower(body)
    if not low: return "error", "error"
    out = []
    for v in ("pre", "post"):
        out.append(run(os.path.join(HERE, f"{case['id']}.{v}.sv"), *low, case["rst"], False)[0])
    return tuple(out)

cases = json.load(open(os.path.join(HERE, "cases.json")))
rows = []
for c in cases:
    mf = prove(c, c["mustfail"])
    ok = mf == ("fail", "fail")
    print(f"\n{c['id']}  ({c['block']}, {c['commit']}, {c['date']})  harness check: {'ok' if ok else 'BROKEN ' + str(mf)}")
    for side in ("A", "B"):
        for name, body in c[side].items():
            pre, post = prove(c, body)
            v = verdict(pre, post)
            rows.append(dict(case=c["id"], side=side, name=name, pre=pre, post=post, verdict=v, harness_ok=ok))
            print(f"  {side}  {name:62s} pre={pre:5s} post={post:5s} -> {v}")

summary = {}
for c in cases:
    r = [x for x in rows if x["case"] == c["id"]]
    summary[c["id"]] = {s: {"catch": sum(x["verdict"] == "CATCHES BUG" for x in r if x["side"] == s),
                            "certify": sum(x["verdict"] == "CERTIFIES BUG" for x in r if x["side"] == s),
                            "n": sum(x["side"] == s for x in r)} for s in ("A", "B")}
caughtA = sum(v["A"]["catch"] > 0 for v in summary.values()); caughtB = sum(v["B"]["catch"] > 0 for v in summary.values())
certA = sum(v["A"]["certify"] for v in summary.values()); certB = sum(v["B"]["certify"] for v in summary.values())
print(f"\nBugs caught: from code {caughtA}/{len(cases)}, from spec {caughtB}/{len(cases)}")
print(f"Checks that certify the bug: from code {certA}, from spec {certB}")
json.dump(dict(rows=rows, summary=summary), open(os.path.join(HERE, "realbugs_results.json"), "w"), indent=1)
