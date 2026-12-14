// Example: checks an engineer (or an AI) might write by reading intr_ack.sv
module intr_ack_checks (input logic clk_aon_i, rst_aon_ni, aon_intr_event_pulse, aon_intr_ack, aon_intr_req);
  // ack clears the pending request
  property p_ack_clears;
    @(posedge clk_aon_i) disable iff (!rst_aon_ni)
      aon_intr_ack |=> !aon_intr_req;
  endproperty
  AckClears: assert property (p_ack_clears);

  // an event raises the request when there is no ack
  EventRaises: assert property (@(posedge clk_aon_i) disable iff (!rst_aon_ni)
      !aon_intr_ack && aon_intr_event_pulse |=> aon_intr_req);

  `ASSERT(ReqHolds, aon_intr_req && !aon_intr_ack |=> aon_intr_req, clk_aon_i, !rst_aon_ni)
endmodule
