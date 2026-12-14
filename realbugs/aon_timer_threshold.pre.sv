// Slice of hw/ip/aon_timer/rtl/aon_timer_core.sv at b534e70385^ (lowRISC OpenTitan, Apache-2.0).
// The three interrupt/reset assigns are verbatim; struct fields are flattened to ports, wkup_incr/wdog_incr are free inputs.
module aon_timer_thold (
  input  logic        clk_i, rst_ni,
  input  logic        wkup_incr, wdog_incr,
  input  logic [31:0] wkup_count_q, wkup_thold_q, wdog_count_q, wdog_bark_thold_q, wdog_bite_thold_q,
  output logic        wkup_intr_o, wdog_intr_o, wdog_reset_req_o
);
  assign wkup_intr_o = wkup_incr & (wkup_count_q == wkup_thold_q);
  assign wdog_intr_o = wdog_incr & (wdog_count_q == wdog_bark_thold_q);
  assign wdog_reset_req_o = wdog_incr & (wdog_count_q == wdog_bite_thold_q);
endmodule
