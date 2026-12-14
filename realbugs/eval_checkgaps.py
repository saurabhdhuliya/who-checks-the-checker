#!/usr/bin/env python3
"""Run checkgaps on each real OpenTitan bug: pre-fix RTL + checks from code (A) and from spec (B).
A question is 'on target' if it names a signal involved in the bug (listed below, fixed before running)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, ".."))
from checkgaps import audit
BUG = {"aon_timer_threshold": {"wkup_count_q", "wkup_thold_q", "wdog_count_q", "wdog_bark_thold_q", "wdog_bite_thold_q"},
       "sysrst_keyintr_h2l": {"h2l_met_d"},
       "sysrst_intr_ack": {"aon_intr_ack", "aon_intr_event_pulse"},
       "uart_rx_overflow": {"event_rx_frame_err", "event_rx_parity_err"},
       "rv_timer_mtimecmp": {"mtimecmp_update"},
       "aon_timer_lc_polarity": {"lc_cpu_en_i"}}
cases = json.load(open(os.path.join(HERE, "cases.json")))
# the 2021 polarity case lives in ../opentitan_aon_timer_bug
src = open(os.path.join(HERE, "..", "opentitan_aon_timer_bug", "run_otbug.py")).read()
ns = {}; exec(src[src.index('CLK = '): src.index("rows = []")], ns)
cases.append(dict(id="aon_timer_lc_polarity", A=ns["A"], B=ns["B"], rtl=os.path.join(HERE, "..", "opentitan_aon_timer_bug", "pre_full.sv")))
out = {}
for c in cases:
    rtl = open(c.get("rtl") or os.path.join(HERE, c["id"] + ".pre.sv")).read()
    out[c["id"]] = {}
    for side in ("A", "B"):
        qs = audit(rtl, list(c[side].values()))
        hit = [q for q in qs if set(q["signals"]) & BUG[c["id"]]]
        out[c["id"]][side] = dict(questions=len(qs), on_target=len(hit), rules=[q["rule"] for q in hit], all=[(q["rule"], q["question"]) for q in qs])
        print(f"{c['id']:24s} {side}: {len(qs)} question(s), {len(hit)} on the bug {sorted(set(q['rule'] for q in hit))}")
        for q in qs: print(f"      {'*' if q in hit else ' '} [{q['rule']}] {q['question']}")
found = sum(out[k]["A"]["on_target"] > 0 for k in out)
print(f"\nBugs with at least one on-target question (checks from code): {found}/{len(out)}")
json.dump(out, open(os.path.join(HERE, "checkgaps_realbugs.json"), "w"), indent=1)
