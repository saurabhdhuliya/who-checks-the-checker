#!/usr/bin/env python3
"""checkgaps on Qwen2.5-Coder-7B's own assertions (EquivSVA results_v2, dev+test, 192 tasks).
Per rule: how many questions, how many planted bugs fall on a flagged signal, and whether flagged bugs
were missed more often than unflagged ones (lift). Usage: qwen_checkgaps.py <EquivSVA dir>"""
import json, re, glob, sys, collections, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from checkgaps import audit, extract
root = sys.argv[1]
m = f"{root}/experiments/results_v2/mlx-community__Qwen2.5-Coder-7B-Instruct-4bit/"
caught = {}
for f in glob.glob(m + "*_mutant_scores.jsonl"):
    for l in open(f):
        r = json.loads(l)
        for p in r.get("properties", []):
            for mm in p.get("mutants", []):
                k = (r["task_id"], mm["mutant"]); caught[k] = caught.get(k, False) or mm.get("detection") == "detected"
rules = collections.Counter(); flag = collections.defaultdict(lambda: collections.Counter()); tasks = 0; base = collections.Counter()
for f in (m + "dev.jsonl", m + "test.jsonl"):
    for l in open(f):
        t = json.loads(l)
        rtl = open(f"{root}/dataset/{t['design_id']}/rtl/{t['rtl_file']}").read()
        spec = json.load(open(f"{root}/dataset/{t['design_id']}/spec.json"))
        props = extract(t["response"])
        if not props: continue
        tasks += 1
        qs = audit(rtl, props)
        for q in qs: rules[q["rule"]] += 1
        for mut in spec.get("mutants", []):
            expr = " ".join(str(mut.get(x, "")) for x in ("old", "new", "when", "target", "signal"))
            involved = set(re.findall(r"\b[A-Za-z_]\w*\b", expr))
            missed = caught.get((t["task_id"], mut["name"])) is not True
            base["bugs"] += 1; base["missed"] += missed
            hit_rules = {q["rule"] for q in qs if set(q["signals"]) & involved}
            for r in hit_rules | {"ANY"}:
                if r == "ANY" and not hit_rules: continue
                flag[r]["flagged"] += 1; flag[r]["missed"] += missed
            if not hit_rules: flag["NONE"]["flagged"] += 1; flag["NONE"]["missed"] += missed
res = dict(tasks=tasks, bugs=base["bugs"], missed=base["missed"], questions=dict(rules),
           per_rule={r: dict(bugs_flagged=c["flagged"], missed=c["missed"]) for r, c in flag.items()})
print(json.dumps(res, indent=1))
json.dump(res, open(os.path.join(HERE, "qwen_checkgaps.json"), "w"), indent=1)
