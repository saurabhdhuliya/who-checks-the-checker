// Slice of hw/ip/rv_timer/rtl/rv_timer.sv at 048702d7b8 + hw/ip/prim/rtl/prim_intr_hw.sv (lowRISC OpenTitan, Apache-2.0).
// intr_state de/d assigns and prim_intr_hw logic verbatim (one hart, one timer, intr_test tied off).
// The intr_state CSR is modelled as a hardware-written flop (q <= d when de); software W1C is not modelled.
// timer expiry (intr_timer_set) and the mtimecmp write strobe are free inputs.
module rv_timer_slice (
  input  logic clk_i, rst_ni,
  input  logic intr_timer_set,      // timer_core: mtime >= mtimecmp
  input  logic mtimecmp_update,     // compare_upper0_0.qe | compare_lower0_0.qe (unused before the fix)
  input  logic intr_timer_en,
  output logic intr_timer_expired_0_0_o
);
  logic intr_timer_state_q, intr_timer_state_de, intr_timer_state_d, de, d;
  // prim_intr_hw
  logic new_event;
  assign new_event = intr_timer_set;
  assign intr_timer_state_de = |new_event;
  assign intr_timer_state_d  = new_event | intr_timer_state_q;
  assign intr_timer_expired_0_0_o = intr_timer_state_q & intr_timer_en;
  // rv_timer.sv
  assign de = intr_timer_state_de | mtimecmp_update;
  assign d  = intr_timer_state_d & ~mtimecmp_update;
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) intr_timer_state_q <= 1'b0; else if (de) intr_timer_state_q <= d;
endmodule
