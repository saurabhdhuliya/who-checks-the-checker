# Who checks the checker? AI-written chip assertions vs spec-first checks

Offline. Free tools only: Yosys 0.33, SymbiYosys, z3. No AI API at run time.

## Setup
    sudo apt install yosys z3          # Yosys 0.33 used here
    # SymbiYosys: https://github.com/YosysHQ/sby  (make install)
    git clone https://github.com/aditigupta96/EquivSVA   # needed for sections 3-5 only
Run artifacts go to $RUNS_DIR (default: /tmp/wctc_runs).

## 1. Six real OpenTitan bugs (realbugs/, opentitan_aon_timer_bug/)
Each bug was found and fixed by the OpenTitan team. For each, checks were written two ways and proven with SymbiYosys on the code before and after the fix:
- **A, from code:** read the pre-fix RTL and write what it does (what most AI assertion tools do).
- **B, from spec:** read one sentence of the spec at that time and write what it says.

A check that holds on the buggy code and fails on the fix **certifies the bug**. One that fails on the buggy code and holds on the fix **catches it**.

| Bug | Block | Fix | Type | From code | From spec |
|---|---|---|---|---|---|
| Lifecycle counter-run input inverted | aon_timer | b1e4b6d9f0 (2021) | polarity | 2 certify, 0 catch | catches |
| Interrupt only at `count == threshold`, spec says "reaches / exceeds" | aon_timer | b534e70385 (2022) | boundary | 2 certify, 0 catch | catches |
| H2L key interrupt fires on the wrong edge | sysrst_ctrl | 75784ad5ff (2021) | edge | 2 certify, 0 catch | catches |
| New event lost when it arrives with the ack | sysrst_ctrl | 560bc94240 (2022) | same-cycle | 1 certify, 0 catch | catches |
| RX overflow raised for bytes never written (frame/parity error) | uart | 2d4e253502 (2019) | missing condition | 1 certify, 0 catch | catches |
| Writing mtimecmp does not clear the timer interrupt | rv_timer | 048702d7b8 (2020) | missing input | 2 certify, 0 catch | catches |

**From code: 0/6 bugs caught, 10 checks certify a bug. From spec: 6/6 caught, 0 certify.**

Run: `python3 opentitan_aon_timer_bug/run_otbug.py` and `python3 realbugs/run_realbugs.py` (no other downloads needed).

How the designs were cut: aon_timer polarity uses the whole `aon_timer_core`, with one port flattened to bits because Yosys 0.33 mis-indexes packed enum arrays. The other five are **slices**: the changed lines and the registers around them, copied verbatim from the commit, with neighbouring logic left as free inputs. rv_timer models the interrupt-state CSR as a hardware-written flop, with no software write-1-to-clear. Every case has a must-fail check that has to fail on both versions, so a broken harness shows up.

## 2. checkgaps: what your assertions never say
    python3 checkgaps.py design.sv checks.sv        # or just design.sv if the asserts are inside it
Reads `property` blocks, `assert property (...)` and OpenTitan `` `ASSERT(...) `` macros. It needs no spec, no golden model and no AI. It prints questions about behaviour no check pins down:

| Rule | Asks |
|---|---|
| INPUT NEVER CHECKED | an input no check reacts to: is it really meant to have no effect? |
| STATE IGNORES INPUTS | a check fixes the next state from outputs alone: should inputs matter there? |
| NEVER GOES DOWN / UP | a counter the checks only let move one way |
| ONLY EQUALITY | two signals compared only with `==`: what happens above or below? |
| ONE EDGE ONLY | a signal's fall is checked but not its rise (or the reverse) |
| NEVER TOGETHER | two inputs that drive the same signal, never checked in the same cycle |

Example: `python3 checkgaps.py examples/intr_ack.sv examples/intr_ack_checks.sv`

**What it found.** On the code-written checks for the six real bugs, 5 of 6 got a question naming the bug signal. Polarity is the one miss: the checks do mention the input, just backwards, and only the spec can see that. On the 5 hidden-bug designs from EquivSVA, every bug got a question.

**Read these numbers fairly.** The last three rules were written after looking at these bugs, so 5/6 is in-sample. On Qwen2.5-Coder-7B's 192 independent check sets the tool asks about 1.3 questions per design. Those sets cannot show whether the questions predict misses, though: Qwen missed 97.6% of all planted bugs, and bugs in flagged spots were missed at the same rate (97.5%). An earlier version of this README cited "87 of 91 flagged bugs missed" as precision. That number is true but not evidence, for the same reason. A fair test needs stronger independent checkers; that is open.

Run on Qwen: `python3 qwen_checkgaps.py EquivSVA`

## 3. Hidden-bug test, 5 designs (EquivSVA)
Checks from code caught 0/5 hidden bugs, and 6 of them certified a bug. Checks from spec caught 5/5 and certified none.
Run: `python3 score_indep.py EquivSVA indep_tasks.json indep_A_from_code.json indep_B_from_spec.json`

## 4. Audit of public AI assertions (audit_equivsva.py, recheck.py)
Qwen2.5-Coder-7B wrote 771 assertions. 23% were true on the design, 54% were false, and 19% used signals that don't exist. The true ones caught 5% of planted bugs. Published verdicts reproduced: 29/29 checked.

## 5. Old finder (blindspot.py, qwen_blindspots.py)
The first version, with rules 1-3 only. It is kept so the earlier numbers can be rerun.

## Limits
- The A and B check sets were written by one AI (Claude) in-session, and it knew each fix when writing the spec checks. Each B check uses only words from the quoted spec line; judge that yourself in `realbugs/cases.json`.
- Small slices, not full-chip proofs. The bugs were picked from commit history because the spec was clear; bugs with no clear spec line were skipped.
- A signal, not a benchmark.

## Credits
- RTL in opentitan_aon_timer_bug/ and realbugs/ is from lowRISC OpenTitan (Apache-2.0); each file names its commit. Spec quotes are from the OpenTitan docs at the parent commit, and for rv_timer from the RISC-V Privileged spec as cited in the commit.
- Designs, planted bugs and Qwen2.5-Coder-7B outputs come from EquivSVA (github.com/aditigupta96/EquivSVA, CC-BY-4.0 data). indep_tasks.json and blind_tasks.json carry small excerpts of its RTL; everything else is read from your clone.
