// Slice of hw/ip/sysrst_ctrl/rtl/sysrst_ctrl.sv at 560bc94240^ (lowRISC OpenTitan, Apache-2.0).
// p_intr_req_hold_reg verbatim. aon_intr_event_pulse and aon_intr_ack (from prim_sync_reqack) are free inputs.
module intr_ack_slice (
  input  logic clk_aon_i, rst_aon_ni,
  input  logic aon_intr_event_pulse, aon_intr_ack,
  output logic aon_intr_req
);
  always_ff @(posedge clk_aon_i or negedge rst_aon_ni) begin : p_intr_req_hold_reg
    if(~rst_aon_ni) begin
      aon_intr_req <= 1'b0;
    end else begin
      if (aon_intr_ack) begin
        aon_intr_req <= 1'b0;
      end else begin
        aon_intr_req <= aon_intr_req || aon_intr_event_pulse;
      end
    end
  end
endmodule
