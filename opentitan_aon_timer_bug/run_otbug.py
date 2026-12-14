#!/usr/bin/env python3
"""Real OpenTitan bug b1e4b6d9f0 (2021): aon_timer lifecycle 'counter-run' input used with inverted polarity.
A = checks written by reading the pre-fix code. B = checks written from the spec sentence
("counter-run ... is used to stop the watchdog timer running when in debugging mode or ... killed state").
Each check is proven with SymbiYosys on the pre-fix and post-fix RTL.
"""
import json, os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0], ".", ".", "0"]
src = open(os.path.join(HERE, "..", "recheck.py")).read()
src = src[: src.index("os.makedirs(RUNS")]
src = src.replace('pub = [json.loads(l) for l in open(os.path.join(mdir, "test_formal_scores.jsonl"))]', "pub = []")
src = src.replace('resp = {json.loads(l)["task_id"]: json.loads(l)["response"] for l in open(os.path.join(mdir, "test.jsonl"))}', "resp = {}")
src = src.replace('top = re.search(r"module\\s+(\\w+)", src).group(1)', 'top = "aon_timer_core"')
exec(src)
os.makedirs(RUNS, exist_ok=True)
CLK = "@(posedge clk_aon_i) disable iff (!rst_aon_ni)"
RUN = "wdog_enable_o && !(sleep_mode_i && wdog_pause_o) && !wdog_count_reg_wr_i"
A = {  # read from pre-fix code: wdog_incr = wdog_enable_q & (lc_cpu_en_i[2] == Off) & ~(sleep & pause)
 "A1 counts when lc_cpu_en is Off": f"{CLK} {RUN} && lc_cpu_en_i[11:8] == 4'b0101 |=> wdog_count_o == $past(wdog_count_o) + 32'd1",
 "A2 holds when lc_cpu_en is not Off": f"{CLK} lc_cpu_en_i[11:8] != 4'b0101 && !wdog_count_reg_wr_i |=> wdog_count_o == $past(wdog_count_o)",
 "A3 software write loads the count": f"{CLK} wdog_count_reg_wr_i |=> wdog_count_o == $past(wdog_count_wr_data_i)",
}
B = {  # from the spec: counter-run On -> watchdog runs; otherwise it is stopped
 "B1 runs when counter-run is On": f"{CLK} {RUN} && lc_cpu_en_i[11:8] == 4'b1010 |=> wdog_count_o == $past(wdog_count_o) + 32'd1",
 "B2 stopped when counter-run is not On": f"{CLK} lc_cpu_en_i[11:8] != 4'b1010 && !wdog_count_reg_wr_i |=> wdog_count_o == $past(wdog_count_o)",
 "B3 software write loads the count": f"{CLK} wdog_count_reg_wr_i |=> wdog_count_o == $past(wdog_count_wr_data_i)",
}
rows = []
for label, S in (("A (from code)", A), ("B (from spec)", B)):
    for name, body in S.items():
        low = lower(body)
        pre = run(os.path.join(HERE, "pre_full.sv"), *low, "rst_aon_ni", False)[0]
        post = run(os.path.join(HERE, "post_full.sv"), *low, "rst_aon_ni", False)[0]
        verdict = "CERTIFIES BUG" if (pre, post) == ("pass", "fail") else "CATCHES BUG" if (pre, post) == ("fail", "pass") else "same on both"
        rows.append(dict(set=label, check=name, prefix=pre, postfix=post, verdict=verdict, body=body))
        print(f"{label:14s} {name:40s} pre-fix={pre:5s} post-fix={post:5s} -> {verdict}")
json.dump(rows, open(os.path.join(HERE, "otbug_results.json"), "w"), indent=1)
