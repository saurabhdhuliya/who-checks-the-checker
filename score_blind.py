#!/usr/bin/env python3
"""Score a set of assertions against EquivSVA designs and planted bugs with our own lowering + SymbiYosys.
For each property: prove on the original RTL; if it holds, run on each mutant; a mutant is caught if
any holding property fails on it. Mutants are tagged same-cycle / other from equivsva_audit.json.
Usage: score_blind.py <EquivSVA dir> <props.json> <tasks.json>
"""
import json, sys, os, glob, collections
sys.argv_saved = list(sys.argv)
root, pfile, tfile = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = [sys.argv[0], root, root, "0"]          # reuse lowering + runner from recheck.py without its main loop
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "recheck.py")).read()
src = src[: src.index("os.makedirs(RUNS")]
src = src.replace('pub = [json.loads(l) for l in open(os.path.join(mdir, "test_formal_scores.jsonl"))]', "pub = []")
src = src.replace('resp = {json.loads(l)["task_id"]: json.loads(l)["response"] for l in open(os.path.join(mdir, "test.jsonl"))}', "resp = {}")
exec(src)
os.makedirs(RUNS, exist_ok=True)
props = json.load(open(pfile)); tasks = {t["design_id"]: t for t in json.load(open(tfile))}
mclass = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "equivsva_audit.json")))["mutant_class"]
summary = collections.Counter(); caught = collections.Counter(); total = collections.Counter(); rows = []
for fam, plist in props.items():
    spec = json.load(open(f"{root}/dataset/{fam}/spec.json"))
    rtl = f"{root}/dataset/{fam}/rtl/{tasks[fam]['rtl_file']}"
    rn, rh = spec["reset"]["name"], spec["reset"].get("active", "high") == "high"
    holding = []
    for body in plist:
        low = lower(body)
        if not low: summary["not lowered"] += 1; continue
        st, _ = run(rtl, *low, rn, rh)
        summary[st] += 1
        if st == "pass": holding.append(low)
        rows.append(dict(family=fam, prop=body, original=st))
    for mf in sorted(glob.glob(f"{root}/dataset/{fam}/mutants/*.sv")):
        mname = os.path.basename(mf)[:-3]; k = mclass.get(f"{fam}:{mname}", "unknown")
        hit = any(run(mf, *low, rn, rh)[0] == "fail" for low in holding)
        total[k] += 1; caught[k] += hit
        rows.append(dict(family=fam, mutant=mname, cls=k, caught=hit))
        print(f"{fam:28s} {mname:28s} {k:10s} {'CAUGHT' if hit else 'missed'}")
print("\noriginal-RTL verdicts:", dict(summary))
for k in total: print(f"{k:10s} bugs caught {caught[k]}/{total[k]}")
json.dump(dict(summary=summary, caught=caught, total=total, rows=rows), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "blind_scores.json"), "w"), indent=1)
