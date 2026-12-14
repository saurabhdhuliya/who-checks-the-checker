#!/usr/bin/env python3
"""Independent re-check of published EquivSVA verdicts with our own lowering + SymbiYosys.

Reads the dataset files as data only. For simple properties
  @(posedge clk) disable iff (rst) A |-> C     and     ... A |=> C
inserts immediate assertions into a copy of the RTL, assumes reset in cycle 0, runs sby prove
(k-induction, depth 20), and compares pass/fail with the published formal_status.
Usage: recheck.py <EquivSVA dir> <results model dir> <n>
"""
import json, re, os, sys, subprocess, tempfile, shutil
RUNS = os.environ.get("RUNS_DIR", os.path.join(tempfile.gettempdir(), "wctc_runs"))
root, mdir, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
pub = [json.loads(l) for l in open(os.path.join(mdir, "test_formal_scores.jsonl"))]
resp = {json.loads(l)["task_id"]: json.loads(l)["response"] for l in open(os.path.join(mdir, "test.jsonl"))}

def props_from(text):
    out = {}
    for m in re.finditer(r"property\s+(\w+)\s*;(.*?)endproperty", text, re.S):
        out[m.group(1)] = " ".join(m.group(2).split())
    return out

PAT = re.compile(r"^@\(posedge (\w+)\)\s*(?:disable iff\s*\((.*?)\)\s*)?(.*?)\s*(\|->|\|=>)\s*(.*?);?$")

def lower(body):
    m = PAT.match(body.strip().rstrip(";"))
    if not m or "##" in body or "$rose" in body or "$fell" in body or "throughout" in body: return None
    return m.groups()  # clk, disable, A, op, C

def run(rtl_path, clk, dis, A, op, C, rst_name, rst_high):
    src = open(rtl_path).read()
    top = re.search(r"module\s+(\w+)", src).group(1)
    dis_expr = f"({dis})" if dis else "1'b0"
    rst_act = rst_name if rst_high else f"!{rst_name}"
    chk = f"""
`ifdef FORMAL
    reg f_init = 1'b1;
    always @(posedge {clk}) f_init <= 1'b0;
    always @* if (f_init) assume({rst_act});
    reg f_a = 1'b0;
    always @(posedge {clk}) f_a <= !{dis_expr} && ({A});
    always @(posedge {clk}) if (!f_init) begin
"""
    if op == "|->":
        chk += f"        if (!{dis_expr} && ({A})) assert({C});\n    end\n`endif\n"
    else:
        chk += f"        if (f_a && !{dis_expr}) assert({C});\n    end\n`endif\n"
    body = src[: src.rfind("endmodule")] + chk + "endmodule\n"
    d = tempfile.mkdtemp(dir=RUNS)
    open(f"{d}/dut.sv", "w").write(body)
    open(f"{d}/t.sby", "w").write(f"""[options]
mode prove
depth 20
[engines]
smtbmc z3
[script]
read -formal dut.sv
prep -top {top}
[files]
dut.sv
""")
    r = subprocess.run(["sby", "-f", "t.sby"], cwd=d, capture_output=True, text=True, timeout=300)
    st = "pass" if "DONE (PASS" in r.stdout else ("fail" if "DONE (FAIL" in r.stdout else "error")
    return st, d

os.makedirs(RUNS, exist_ok=True)
rows, done = [], 0
for t in pub:
    if done >= n: break
    spec = json.load(open(f"{root}/dataset/{t['design_id']}/spec.json"))
    rtl = f"{root}/dataset/{t['design_id']}/rtl/{t['rtl_variant']}.sv"
    if not os.path.exists(rtl): continue
    P = props_from(resp.get(t["task_id"], ""))
    for p in t.get("properties", []):
        if p.get("formal_status") not in ("pass", "fail") or p["name"] not in P: continue
        low = lower(P[p["name"]])
        if not low: continue
        mine, d = run(rtl, *low, spec["reset"]["name"], spec["reset"].get("active", "high") == "high")
        rows.append(dict(task=t["task_id"], prop=p["name"], published=p["formal_status"], ours=mine, body=P[p["name"]], dir=d))
        print(f"{t['task_id']:40s} {p['name']:28s} published={p['formal_status']:5s} ours={mine}")
        done += 1
        if done >= n: break
json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "recheck.json"), "w"), indent=1)
agree = sum(r["published"] == r["ours"] for r in rows); err = sum(r["ours"] == "error" for r in rows)
print(f"\nchecked {len(rows)}: agree {agree}, disagree {len(rows) - agree - err}, our tool error {err}")
