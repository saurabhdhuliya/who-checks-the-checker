// Slice of hw/ip/uart/rtl/uart_core.sv at 2d4e253502 (lowRISC OpenTitan, Apache-2.0).
// rx_fifo_wvalid and event_rx_overflow assigns verbatim; rx_valid, error flags and FIFO ready are free inputs.
module uart_ovf_slice (
  input  logic clk_i, rst_ni,
  input  logic rx_valid, event_rx_frame_err, event_rx_parity_err, rx_fifo_wready,
  output logic rx_fifo_wvalid, event_rx_overflow
);
  assign rx_fifo_wvalid = rx_valid & ~event_rx_frame_err & ~event_rx_parity_err;
  assign event_rx_overflow  = rx_fifo_wvalid & ~rx_fifo_wready;
endmodule
