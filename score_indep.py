#!/usr/bin/env python3
"""Independence test. For each assertion: formal verdict on the BUGGY RTL the writer saw, and on the
CORRECT RTL (any EquivSVA variant; variants are formally equivalent).
  certifies bug = holds on buggy, fails on correct  (assertion encodes the bug as intended behaviour)
  catches bug   = fails on buggy, holds on correct
Usage: score_indep.py <EquivSVA dir> <tasks.json> <A.json> <B.json>
"""
import json, sys, os, glob, collections, tempfile
root, tfile, afile, bfile = sys.argv[1:5]
sys.argv = [sys.argv[0], root, root, "0"]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "recheck.py")).read()
src = src[: src.index("os.makedirs(RUNS")]
src = src.replace('pub = [json.loads(l) for l in open(os.path.join(mdir, "test_formal_scores.jsonl"))]', "pub = []")
src = src.replace('resp = {json.loads(l)["task_id"]: json.loads(l)["response"] for l in open(os.path.join(mdir, "test.jsonl"))}', "resp = {}")
exec(src)
os.makedirs(RUNS, exist_ok=True)
tasks = {t["family"]: t for t in json.load(open(tfile))}
res = {}
for label, pf in (("A_from_code", afile), ("B_from_spec", bfile)):
    props = json.load(open(pf)); fam_out = {}
    for fam, plist in props.items():
        t = tasks[fam]; spec = json.load(open(f"{root}/dataset/{fam}/spec.json"))
        rn, rh = spec["reset"]["name"], spec["reset"].get("active", "high") == "high"
        buggy = tempfile.mktemp(suffix=".sv", dir=RUNS); open(buggy, "w").write(t["buggy_rtl"])
        correct = sorted(glob.glob(f"{root}/dataset/{fam}/rtl/*.sv"))[0]
        rows = []
        for body in plist:
            low = lower(body)
            if not low: rows.append(dict(prop=body, buggy="n/a", correct="n/a")); continue
            rows.append(dict(prop=body, buggy=run(buggy, *low, rn, rh)[0], correct=run(correct, *low, rn, rh)[0]))
        cert = sum(r["buggy"] == "pass" and r["correct"] == "fail" for r in rows)
        catch = sum(r["buggy"] == "fail" and r["correct"] == "pass" for r in rows)
        fam_out[fam] = dict(mutant=t["mutant"], assertions=len(rows), certifies_bug=cert, catches_bug=catch, rows=rows)
        print(f"{label:12s} {fam:20s} hidden bug={t['mutant']:24s} assertions={len(rows)} certify-bug={cert} catch-bug={catch}  "
              f"errors={sum('error' in (r['buggy'], r['correct']) for r in rows)}")
    res[label] = fam_out
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "indep_scores.json"), "w"), indent=1)
for label, fo in res.items():
    print(f"\n{label}: designs where bug caught {sum(v['catches_bug'] > 0 for v in fo.values())}/{len(fo)}; "
          f"assertions that certify the bug {sum(v['certifies_bug'] for v in fo.values())}")
