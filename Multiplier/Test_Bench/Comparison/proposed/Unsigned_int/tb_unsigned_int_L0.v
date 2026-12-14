`define DUT_NO_CONFIG_MASK
// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "proposed"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/Comparison/proposed/Unsigned_int/Unsigned_int_L0.csv"
`define VCD_FILE "vcd/Comparison/proposed/Unsigned_int/Unsigned_int_L0.vcd"
`define DESIGN_MODULE unsigned_int_mul
`include "sota_unsigned_int_generic_tb.vh"
