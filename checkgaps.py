#!/usr/bin/env python3
"""checkgaps: find what your assertions never say. No spec, no golden model, no AI.

Reads a SystemVerilog design and its assertions, and prints questions for a human about
behaviour the checks never pin down. Each question is a place where a bug can hide and
every check still passes.

Usage:
  python3 checkgaps.py design.sv [checks.sv ...] [--top MODULE] [--json]
  (if no checks file is given, assertions inside design.sv are used)

Understands: property ... endproperty, [label:] assert property (...),
OpenTitan `ASSERT(Name, prop[, clk, rst]) macros. Implications |-> and |=>.

Rules
  INPUT NEVER CHECKED   an input that no check reacts to
  STATE IGNORES INPUTS  a check that fixes the next state from outputs alone
  NEVER GOES DOWN/UP    a multi-bit output that checks only let move one way
  ONLY EQUALITY         two values compared only with ==, never above/below
  ONE EDGE ONLY         checks say what happens when a signal falls but not when it rises (or the reverse)
  NEVER TOGETHER        two 1-bit inputs that drive the same signal, never checked in the same cycle

Limits: questions, not verdicts. Some will be fine by design. It cannot see a check that is
backwards (wrong polarity, wrong threshold meaning): that needs the spec.
"""
import re, json, sys, itertools

KW = {"past", "rose", "fell", "stable", "posedge", "negedge", "disable", "iff", "and", "or", "not"}

# ---------------- design ports ----------------
def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    return re.sub(r"//[^\n]*", " ", s)

def ports(rtl, top=None):
    """Return {name: (dir, width_bits or None)} for the chosen module (ANSI or non-ANSI)."""
    rtl = strip_comments(rtl)
    mods = list(re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule\b", rtl, re.S))
    if not mods: return {}
    m = next((x for x in mods if x.group(1) == top), mods[0]) if top else mods[0]
    body = m.group(2)
    out = {}
    for mm in re.finditer(r"\b(input|output|inout)\b([^;()]*?)(?=[;)]|\b(?:input|output|inout)\b)", body):
        d, rest = mm.group(1), mm.group(2)
        w = None
        r = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", rest)
        if r: w = abs(int(r.group(1)) - int(r.group(2))) + 1
        elif "[" in rest: w = 2                       # parameterised width: treat as multi-bit
        else: w = 1
        rest = re.sub(r"\[[^\]]*\]", " ", rest)
        rest = re.sub(r"\w+\s*::\s*\w+", " ", rest)
        rest = re.sub(r"\b(wire|reg|logic|bit|signed|unsigned|var)\b", " ", rest)
        for name in re.findall(r"\b([A-Za-z_]\w*)\b", rest):
            if re.match(r"^\w+_(t|e)$", name): continue   # a type name, not a port
            out[name] = (d, w)
    # internal signals (logic/reg/wire declarations) so rules can tell signals from parameters
    for mm in re.finditer(r"^\s*(?:logic|reg|wire|bit)\b([^;=]*);", body, re.M):
        rest = mm.group(1)
        r = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", rest)
        w = abs(int(r.group(1)) - int(r.group(2))) + 1 if r else (2 if "[" in rest else 1)
        rest = re.sub(r"\[[^\]]*\]", " ", rest)
        for name in re.findall(r"\b([A-Za-z_]\w*)\b", rest):
            if name not in ("signed", "unsigned"): out.setdefault(name, ("internal", w))
    return out

# ---------------- assertion extraction ----------------
def balanced(s, i):
    """s[i] == '(' -> index of matching ')'."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "(": depth += 1
        elif s[j] == ")":
            depth -= 1
            if depth == 0: return j
    return -1

def split_top_commas(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{": depth += 1
        if ch in ")]}": depth -= 1
        if ch == "," and depth == 0: parts.append(cur); cur = ""
        else: cur += ch
    parts.append(cur)
    return [p.strip() for p in parts]

def extract(text):
    text = strip_comments(text)
    props = {}
    for m in re.finditer(r"\bproperty\s+(\w+)\s*(?:\([^)]*\))?\s*;(.*?)\bendproperty\b", text, re.S):
        props[m.group(1)] = " ".join(m.group(2).split()).rstrip(";")
    found = list(props.values())
    for m in re.finditer(r"\b(?:assert|assume|cover)\s+property\s*\(", text):
        if text[m.start():m.start()+6] != "assert": continue
        i = m.end() - 1; j = balanced(text, i)
        if j < 0: continue
        inner = " ".join(text[i+1:j].split())
        if inner in props: continue                    # assert property (named_prop)
        found.append(inner)
    for m in re.finditer(r"`ASSERT\s*\(", text):
        i = m.end() - 1; j = balanced(text, i)
        if j < 0: continue
        args = split_top_commas(text[i+1:j])
        if len(args) < 2: continue
        clk = args[2] if len(args) > 2 else "clk_i"
        rst = args[3] if len(args) > 3 else "!rst_ni"
        found.append(f"@(posedge {clk}) disable iff ({rst}) " + " ".join(args[1].split()))
    return found

# ---------------- property analysis ----------------
IMPL = re.compile(r"^(?:@\(\s*(?:posedge|negedge)\s+[\w.]+\s*\)\s*)?(?:disable iff\s*\((.*?)\)\s*)?(.*?)\s*(\|->|\|=>)\s*(.*)$")

def split(body):
    m = IMPL.match(body.strip().rstrip(";"))
    return (m.group(2), m.group(3), m.group(4), m.group(1)) if m else (None, None, None, None)

def ids(e):
    return set(re.findall(r"(?<![\$'\w])([A-Za-z_]\w*)\b", e or "")) - KW

def positive_literals(e):
    """Identifiers that appear un-negated in a conjunction-style trigger."""
    e = re.sub(r"\$past\s*\([^()]*\)", " ", e or "")
    neg = set(re.findall(r"[!~]\s*([A-Za-z_]\w*)", e))
    return ids(e) - neg

def edges(e, sig):
    """Which edges of sig an expression describes: 'rise' / 'fall'."""
    out = set(); e = e or ""; s = re.escape(sig)
    if re.search(rf"\$rose\s*\(\s*{s}\s*\)", e): out.add("rise")
    if re.search(rf"\$fell\s*\(\s*{s}\s*\)", e): out.add("fall")
    past_hi = re.search(rf"(?<![!~])\$past\s*\(\s*{s}\s*\)", e); past_lo = re.search(rf"[!~]\s*\$past\s*\(\s*{s}\s*\)", e)
    e_np = re.sub(r"\$past\s*\([^()]*\)", " ", e)
    now_lo = re.search(rf"[!~]\s*{s}\b", e_np); now_hi = re.search(rf"(?<![!~\w]){s}\b", e_np) and not now_lo
    if past_hi and now_lo: out.add("fall")
    if past_lo and now_hi: out.add("rise")
    return out

def audit(rtl, props, top=None):
    P = ports(rtl, top)
    clk_like = set()
    for b in props:
        clk_like |= set(re.findall(r"@\(\s*(?:posedge|negedge)\s+(\w+)", b))
        d = re.search(r"disable iff\s*\((.*?)\)", b)
        if d: clk_like |= ids(d.group(1))
    ins = [p for p, (d, w) in P.items() if d == "input" and p not in clk_like and not re.search(r"(^|_)(clk|rst|reset)", p)]
    outs = [p for p, (d, w) in P.items() if d == "output"]
    width = {p: w for p, (d, w) in P.items()}
    parsed = [(b,) + split(b) for b in props]
    parsed = [x for x in parsed if x[1] is not None]
    q = []

    # 1 + 2
    used = set()
    for b, ant, op, con, dis in parsed:
        if ant.strip() in clk_like: continue
        used |= ids(ant) & set(ins)
        used |= set(re.findall(r"\$past\s*\(\s*(\w+)", con)) & set(ins)
        a_ids, c_ids = ids(ant), ids(con)
        if op == "|=>" and a_ids and a_ids <= set(outs) and "$past" not in con and not (c_ids & set(ins)):
            q.append(dict(rule="STATE IGNORES INPUTS", signals=sorted(a_ids), check=b,
                          question=f"When ({ant.strip()}), the checks say the next value is always ({con.strip()}). Should {', '.join(ins) or 'the inputs'} really have no effect there?"))
    # 3
    for o in sorted(p for p in outs if (width.get(p) or 1) > 1):
        up = down = False
        for b, ant, op, con, dis in parsed:
            if op != "|=>": continue
            if re.search(rf"\b{o}\s*==\s*\$past\(\s*{o}\s*\)\s*\+", con) or re.search(rf"\b{o}\s*==\s*\d+'[dh]0*[1-9]", con): up = True
            is_reset = bool(ids(ant)) and ids(ant) <= (clk_like | {p for p in P if re.search(r"(^|_)(rst|reset)", p)})
            if re.search(rf"\b{o}\s*==\s*\$past\(\s*{o}\s*\)\s*-", con) or (re.search(rf"\b{o}\s*==\s*(?:\d+'[dhb]0+|'0|0)\b", con) and not is_reset): down = True
        if up and not down:
            q.append(dict(rule="NEVER GOES DOWN", signals=[o], check=None, question=f"Checks let '{o}' rise but none says what brings it down. What should make '{o}' decrease or clear?"))
        elif down and not up:
            q.append(dict(rule="NEVER GOES UP", signals=[o], check=None, question=f"Checks let '{o}' fall but none says what makes it rise. What should make '{o}' increase?"))
    # 4 ONLY EQUALITY
    eq, ineq = {}, set()
    for b, ant, op, con, dis in parsed:
        for e in (ant, con):
            for a, c in re.findall(r"([A-Za-z_][\w.]*)\s*==\s*([A-Za-z_][\w.]*)(?!\s*\()", e):
                if a in width and c in width and width[a] > 1 and width[c] > 1: eq.setdefault(frozenset((a, c)), b)
            for a, c in re.findall(r"([A-Za-z_][\w.]*)\s*(?:>=|<=|>|<)\s*=?\s*([A-Za-z_][\w.]*)", e.replace("|->", " ").replace("|=>", " ")):
                ineq.add(frozenset((a, c)))
    for pair, b in eq.items():
        if pair in ineq or len(pair) < 2: continue
        a, c = sorted(pair)
        q.append(dict(rule="ONLY EQUALITY", signals=[a, c], check=b,
                      question=f"Checks only say what happens when {a} == {c}. What should happen when {a} is above or below {c} (for example, if it is written past it)?"))
    # 5 ONE EDGE ONLY
    seen = {}
    for b, ant, op, con, dis in parsed:
        for s in ids(ant) | ids(con):
            for e in edges(ant, s) | edges(con, s): seen.setdefault(s, {}).setdefault(e, b)
    for s, es in sorted(seen.items()):
        if len(es) == 1:
            have = next(iter(es)); miss = "rises" if have == "fall" else "falls"
            q.append(dict(rule="ONE EDGE ONLY", signals=[s], check=es[have],
                          question=f"Checks say what happens when '{s}' {'falls' if have == 'fall' else 'rises'}, but not when it {miss}. Is the right edge checked, and what should happen when '{s}' {miss}?"))
    # 6 NEVER TOGETHER
    one_bit_in = [i for i in ins if width.get(i) == 1]
    drives = {}
    for b, ant, op, con, dis in parsed:
        for i in positive_literals(ant) & set(one_bit_in):
            for t in ids(con) - set(ins): drives.setdefault(i, set()).add(t)
    together = [positive_literals(ant) for b, ant, op, con, dis in parsed]
    for x, y in itertools.combinations(sorted(drives), 2):
        shared = drives[x] & drives[y]
        if not shared or any(x in t and y in t for t in together): continue
        q.append(dict(rule="NEVER TOGETHER", signals=[x, y], check=None,
                      question=f"'{x}' and '{y}' both change {', '.join(sorted(shared))}, but no check has both in the same cycle. What should happen when they arrive together?"))
    # 1 (last, least specific)
    for i in ins:
        if i not in used:
            q.append(dict(rule="INPUT NEVER CHECKED", signals=[i], check=None, question=f"No check says what '{i}' does. Is '{i}' really meant to have no effect?"))
    return q

def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    top = None
    if "--top" in argv: top = argv[argv.index("--top") + 1]; args = [a for a in args if a != top]
    if not args: print(__doc__); return 2
    try:
        rtl = open(args[0]).read()
        text = "\n".join(open(f).read() for f in args[1:]) if len(args) > 1 else rtl
    except OSError as e:
        print(f"checkgaps: cannot read {e.filename}"); return 2
    props = extract(text)
    qs = audit(rtl, props, top)
    if "--json" in argv:
        print(json.dumps(dict(assertions=len(props), questions=qs), indent=1)); return 0
    print(f"{len(props)} assertion(s) read. {len(qs)} question(s):\n")
    for n, x in enumerate(qs, 1):
        print(f"{n}. [{x['rule']}] {x['question']}")
        if x.get("check"): print(f"   from: {x['check']}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
