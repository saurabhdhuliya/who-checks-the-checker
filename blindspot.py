#!/usr/bin/env python3
"""Checker blind-spot finder (no spec, no golden design needed).

Reads a design's port list and an assertion set. Reports, as questions for a human:
  1. INPUT NEVER CHECKED  - an input that appears in no assertion trigger.
     "Is <input> really meant to have no effect?"
  2. STATE IGNORES INPUTS - an assertion whose trigger is only outputs (a state) and whose result is a
     fixed next state: the checker claims no input can change what happens in that state.
     "In state <S>, should <inputs> really have no effect?"
A checker copied from buggy code inherits the code's blind spots; these questions expose them.
Usage: blindspot.py <rtl.sv> <assertions.json key> ... (see main)
"""
import re, json, sys

def ports(rtl):
    ins, outs = [], []
    for d, name in re.findall(r"\b(input|output)\s+(?:wire|reg)?\s*(?:\[[^\]]*\])?\s*(\w+)", rtl):
        (ins if d == "input" else outs).append(name)
    return [i for i in ins if i not in ("clk", "rst", "rst_n", "reset")], outs

def split(body):
    m = re.match(r"^@\(posedge \w+\)\s*(?:disable iff\s*\((.*?)\)\s*)?(.*?)\s*(\|->|\|=>)\s*(.*)$", body.strip())
    return (m.group(2), m.group(3), m.group(4)) if m else (None, None, None)

def ids(e):
    return set(re.findall(r"\b[A-Za-z_]\w*\b", e or "")) - {"past", "rst"}

def audit(rtl, props):
    ins, outs = ports(rtl)
    q, used = [], set()
    for body in props:
        ant, op, con = split(body)
        if ant is None or ant.strip() in ("rst",): continue
        used |= ids(ant) & set(ins)
        used |= set(re.findall(r"\$past\((\w+)\)", con or "")) & set(ins)   # data input checked via $past in the result
        a_ids, c_ids = ids(ant), ids(con)
        if op == "|=>" and a_ids and a_ids <= set(outs) and "$past" not in con and not (c_ids & set(ins)):
            q.append(("STATE IGNORES INPUTS", f"In state ({ant.strip()}), the checker says the next state is always ({con.strip()}). "
                      f"Should {', '.join(ins)} really have no effect there?", body))
    # 3. NEVER GOES DOWN / UP: a multi-bit output that checks only ever let rise (or only fall)
    multibit = set(re.findall(r"\boutput\s+(?:wire|reg)?\s*\[[^\]]*\]\s*(\w+)", rtl))
    for o in sorted(multibit):
        up = down = False
        for body in props:
            ant, op, con = split(body)
            if not con or op != "|=>": continue
            if re.search(rf"\b{o}\s*==\s*\$past\({o}\)\s*\+", con) or re.search(rf"\b{o}\s*==\s*\d+'d[1-9]", con or ""): up = True
            if re.search(rf"\b{o}\s*==\s*\$past\({o}\)\s*-", con) or re.search(rf"\b{o}\s*==\s*\d+'d0\b", con or ""): down = down or "rst" != (ant or "").strip()
        if up and not down:
            q.append(("NEVER GOES DOWN", f"Checks let '{o}' rise but no check says what makes it go down. What should make '{o}' decrease?", None))
        elif down and not up:
            q.append(("NEVER GOES UP", f"Checks let '{o}' fall but no check says what makes it rise. What should make '{o}' increase?", None))
    for i in ins:
        if i not in used:
            q.append(("INPUT NEVER CHECKED", f"No check says what '{i}' does. Is '{i}' really meant to have no effect?", None))
    return q

if __name__ == "__main__":
    tasks = {t["family"]: t for t in json.load(open(sys.argv[1]))}
    for label in sys.argv[2:]:
        props = json.load(open(label)); total = 0
        print(f"\n### {label}")
        for fam, plist in props.items():
            qs = audit(tasks[fam]["buggy_rtl"], plist); total += len(qs)
            print(f"  {fam} (hidden bug: {tasks[fam]['mutant']}): {len(qs)} question(s)")
            for kind, text, _ in qs: print(f"     - [{kind}] {text}")
        print(f"  total questions: {total}")
