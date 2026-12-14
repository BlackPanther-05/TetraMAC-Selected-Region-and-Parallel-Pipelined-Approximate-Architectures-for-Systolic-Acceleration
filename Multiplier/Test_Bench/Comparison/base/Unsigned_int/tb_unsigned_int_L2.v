// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "base"
`define TB_LEVEL "L2"
`define RESULT_CSV "Simulation_Results/Comparison/base/Unsigned_int/Unsigned_int_L2.csv"
`define VCD_FILE "vcd/Comparison/base/Unsigned_int/Unsigned_int_L2.vcd"
`define CONF_MASK 6'b000111
`define DESIGN_MODULE unsigned_int_mul
`include "sota_unsigned_int_generic_tb.vh"
