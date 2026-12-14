package lc_ctrl_pkg;
  parameter int TxWidth = 4;
  typedef enum logic [TxWidth-1:0] { On = 4'b1010, Off = 4'b0101 } lc_tx_e;
  typedef lc_tx_e lc_tx_t;
endpackage
