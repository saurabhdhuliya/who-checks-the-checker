#!/usr/bin/env python3
"""Run the blind-spot finder on Qwen2.5-Coder-7B's own assertions (EquivSVA results_v2, dev+test).
For every planted bug: is it on an input the checker never constrains (INPUT NEVER CHECKED)?
Compare with whether Qwen's sound assertions actually caught it (author's mutant scores).
Usage: qwen_blindspots.py <EquivSVA dir>
"""
import json, re, glob, sys, collections, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blindspot import audit, ports
root = sys.argv[1]
m = f"{root}/experiments/results_v2/mlx-community__Qwen2.5-Coder-7B-Instruct-4bit/"
caught = {}
for f in glob.glob(m + "*_mutant_scores.jsonl"):
    for l in open(f):
        r = json.loads(l)
        for p in r.get("properties", []):
            for mm in p.get("mutants", []):
                k = (r["task_id"], mm["mutant"]); caught[k] = caught.get(k, False) or mm.get("detection") == "detected"
def bodies(resp):
    out = [" ".join(b.split()) for b in re.findall(r"property\s+\w+\s*;(.*?)endproperty", resp, re.S)]
    out += [" ".join(b.split()) for b in re.findall(r"assert property\s*\(\s*(@\(posedge.*?)\)\s*;", resp, re.S)]
    return [b.rstrip(";") for b in out]
stats = collections.Counter(); qkinds = collections.Counter(); examples = []
for f in (m + "dev.jsonl", m + "test.jsonl"):
    for l in open(f):
        t = json.loads(l)
        rtl = open(f"{root}/dataset/{t['design_id']}/rtl/{t['rtl_file']}").read()
        spec = json.load(open(f"{root}/dataset/{t['design_id']}/spec.json"))
        props = bodies(t["response"])
        if not props: stats["tasks with no parsable checks"] += 1; continue
        stats["tasks"] += 1
        qs = audit(rtl, props)
        for k, txt, _ in qs: qkinds[k] += 1
        unchecked = {re.search(r"'(\w+)'", txt).group(1) for k, txt, _ in qs if k == "INPUT NEVER CHECKED"}
        ins = set(ports(rtl)[0])
        for mut in spec.get("mutants", []):
            expr = " ".join(str(mut.get(x, "")) for x in ("old", "new", "when"))
            involved = set(re.findall(r"\b[A-Za-z_]\w*\b", expr)) & ins
            blind = bool(involved & unchecked)
            hit = caught.get((t["task_id"], mut["name"]))
            stats["bugs"] += 1
            stats["bugs in flagged blind spot"] += blind
            if hit is True: stats["caught"] += 1; stats["caught & in blind spot"] += blind
            else:
                stats["missed"] += 1; stats["missed & in blind spot"] += blind
                if blind and len(examples) < 6:
                    examples.append(f"{t['task_id']} bug={mut['name']} unchecked inputs={sorted(involved & unchecked)}")
print(dict(stats)); print(dict(qkinds))
print("examples:"); [print("  ", e) for e in examples]
json.dump(dict(stats=stats, questions=qkinds, examples=examples), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "qwen_blindspots.json"), "w"), indent=1)
