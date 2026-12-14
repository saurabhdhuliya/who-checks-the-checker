# Who checks the checker? AI-written chip assertions vs spec-first checks

Offline. Free tools only: Yosys 0.33, SymbiYosys, z3. No AI API at run time.

## Setup
    sudo apt install yosys z3          # Yosys 0.33 used here
    # SymbiYosys: https://github.com/YosysHQ/sby  (make install)
    git clone https://github.com/aditigupta96/EquivSVA   # needed for sections 2-4 only
Run artifacts go to $RUNS_DIR (default: /tmp/wctc_runs).

## 1. Real OpenTitan bug (opentitan_aon_timer_bug/)
Commit b1e4b6d9f0 (2021): aon_timer used the lifecycle counter-run input with inverted polarity.
- Checks written from the pre-fix code: pass on buggy code, fail on fixed code (certify the bug).
- Checks written from the spec sentence: fail on buggy code, pass on fixed code (catch the bug).
Run: python3 opentitan_aon_timer_bug/run_otbug.py   (no other downloads needed)

## 2. Hidden-bug test, 5 designs (EquivSVA)
Checks from code caught 0/5 hidden bugs (6 checks certified a bug); checks from spec caught 5/5 (0 certified).
Run: python3 score_indep.py EquivSVA indep_tasks.json indep_A_from_code.json indep_B_from_spec.json

## 3. Blind-spot finder (blindspot.py)
Run on Qwen: python3 qwen_blindspots.py EquivSVA
No spec or golden design needed. Asks: which inputs are never checked, which states claim inputs don't matter, which counters can never go down.
- On code-derived checks: every hidden bug got a question (7 questions, 6 on target).
- On Qwen2.5-Coder-7B's checks (192 tasks): bugs on inputs flagged "never checked" were missed 87/91 times (96%). Blind spots explain ~15% of misses; most misses come from false checks.
- Does not catch inverted-meaning bugs (case 1): those need the spec.

## 4. Audit of public AI assertions (audit_equivsva.py, recheck.py)
Qwen2.5-Coder-7B, 771 assertions: 23% true on the design, 54% false, 19% use signals that don't exist; true ones caught 5% of planted bugs.
Published verdicts reproduced: 29/29 checked.

## Limits
Small designs; check sets A/B written by one AI (Claude) in-session; one real bug. A signal, not a benchmark.

## Credits
- aon_timer RTL in opentitan_aon_timer_bug/ is from lowRISC OpenTitan (Apache-2.0), before/after commit b1e4b6d9f0. pre_full.sv/post_full.sv only flatten the lc_cpu_en_i port to plain bits because Yosys 0.33 mis-indexes packed arrays of enums.
- Designs, planted bugs and Qwen2.5-Coder-7B outputs: EquivSVA (github.com/aditigupta96/EquivSVA). indep_tasks.json and blind_tasks.json carry small excerpts of its RTL; everything else is read from your clone.
