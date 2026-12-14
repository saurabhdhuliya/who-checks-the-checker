#!/usr/bin/env python3
"""Audit LLM-generated SVA in EquivSVA (public, formally scored by the dataset author).

Uses the author's own SymbiYosys verdicts (formal_scores, mutant_scores). Adds one thing:
classify each mutant as SAME-CYCLE if the mutant differs from the original ONLY when two or
more 1-bit inputs are active in the same cycle (enumerated exhaustively over inputs+registers).
Then compare detection of same-cycle bugs vs other bugs by the models' sound assertions.
"""
import json, re, glob, itertools, collections, os, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."

def to_py(expr):
    e = expr.replace("&&", " and ").replace("||", " or ")
    e = re.sub(r"!(?!=)", " not ", e)
    e = re.sub(r"\b1'b1\b", "True", e); e = re.sub(r"\b1'b0\b", "False", e)
    e = re.sub(r"\b(\d+)'d(\d+)\b", r"\2", e)
    e = re.sub(r"\btrue\b", "True", e); e = re.sub(r"\bfalse\b", "False", e)
    return e

def classify(spec, mut):
    """SAME-CYCLE if every input/register assignment where old != new has >= 2 one-bit inputs high."""
    widths = dict(spec.get("signal_widths", {}))
    for r in spec.get("registers", []): widths[r["name"]] = r.get("width", 1)
    kind = mut.get("kind", "")
    if kind == "force_transition": return "other"
    if "old" in mut and kind.endswith("guard"):
        old, new = to_py(mut["old"]), to_py(mut["new"])
    elif "when" in mut:   # rule fires (or value changes) only when `when` holds
        old, new = to_py(mut["when"]), "False"
    else:
        return "unknown"
    ids = sorted(set(re.findall(r"[A-Za-z_]\w*", old + " " + new)) - {"and", "or", "not", "True", "False"})
    inputs = set(spec.get("inputs", []))
    dom = []
    for i in ids:
        w = widths.get(i, 1)
        if w > 4: return "unknown"
        dom.append(range(2 ** w))
    if sum(len(d).bit_length() for d in dom) > 18: return "unknown"
    diffs = []
    for vals in itertools.product(*dom):
        env = dict(zip(ids, vals))
        try:
            a, b = bool(eval(old, {}, env)), bool(eval(new, {}, env))
        except Exception:
            return "unknown"
        if a != b:
            diffs.append(sum(1 for i in ids if i in inputs and widths.get(i, 1) == 1 and env[i]))
    if not diffs: return "unknown"
    return "same-cycle" if min(diffs) >= 2 else "other"

specs = {os.path.basename(os.path.dirname(p)): json.load(open(p)) for p in glob.glob(f"{ROOT}/dataset/*/spec.json")}
mclass = {(d, m["name"]): classify(s, m) for d, s in specs.items() for m in s.get("mutants", [])}
cc = collections.Counter(mclass.values())
print(f"families {len(specs)}; mutants {len(mclass)}: {dict(cc)}")

out = {}
for mdir in sorted(glob.glob(f"{ROOT}/experiments/results*/*/")):
    fs = glob.glob(mdir + "*_mutant_scores.jsonl")
    if not fs: continue
    model = mdir.rstrip("/").split("/")[-1] + " [" + mdir.rstrip("/").split("/")[-2] + "]"
    tasks = props = passed = failed = 0; status = collections.Counter()
    for f in glob.glob(mdir + "*_formal_scores.jsonl"):
        for r in map(json.loads, open(f)):
            tasks += 1
            for p in r.get("properties", []):
                props += 1; status[p.get("formal_status")] += 1
    det = collections.Counter(); tot = collections.Counter()
    for f in fs:
        for r in map(json.loads, open(f)):
            per_mut = collections.defaultdict(bool)
            for p in r.get("properties", []):
                for mm in p.get("mutants", []):
                    per_mut[mm["mutant"]] |= (mm.get("detection") == "detected")
            for mname, hit in per_mut.items():
                k = mclass.get((r["design_id"], mname), "unknown")
                tot[k] += 1; det[k] += hit
    out[model] = dict(tasks=tasks, properties=props, formal_status=dict(status),
                      mutant_checks={k: f"{det[k]}/{tot[k]}" for k in tot},
                      detect_rate={k: round(det[k] / tot[k], 3) for k in tot if tot[k]})
    print(f"\n{model}: tasks {tasks}, properties {props}, formal {dict(status)}")
    for k in tot: print(f"   {k:11s} mutants detected {det[k]}/{tot[k]} = {det[k]/tot[k]:.0%}")
json.dump(dict(mutant_class={f"{a}:{b}": v for (a, b), v in mclass.items()}, models=out), open("equivsva_audit.json", "w"), indent=1)
