// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "base"
`define TB_LEVEL "L5"
`define RESULT_CSV "Simulation_Results/Comparison/base/Signed_int/Signed_int_L5.csv"
`define VCD_FILE "vcd/Comparison/base/Signed_int/Signed_int_L5.vcd"
`define CONF_MASK 6'b111111
`define DESIGN_MODULE signed_int_mul
`include "sota_signed_int_generic_tb.vh"
