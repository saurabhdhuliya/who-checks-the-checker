// Slice of hw/ip/sysrst_ctrl/rtl/sysrst_ctrl_keyintr.sv at 75784ad5ff^ (lowRISC OpenTitan, Apache-2.0).
// One key channel. The pulse register and pulse assigns are verbatim. The debounce FSM output
// (sysrst_ctrl_keyfsm timer_*_cond_met_o: high while the debounced condition holds) is a free input.
module keyintr_slice (
  input  logic clk_i, rst_ni,
  input  logic l2h_met_d, h2l_met_d,
  output logic l2h_status_de, h2l_status_de
);
  logic l2h_met_q, h2l_met_q;
  always_ff @(posedge clk_i or negedge rst_ni) begin : p_pulse_reg
    if (!rst_ni) begin
      l2h_met_q <= '0;
      h2l_met_q <= '0;
    end else begin
      l2h_met_q <= l2h_met_d;
      h2l_met_q <= h2l_met_d;
    end
  end
  assign l2h_status_de = l2h_met_d & ~l2h_met_q;
  assign h2l_status_de = ~h2l_met_d & h2l_met_q;
endmodule
