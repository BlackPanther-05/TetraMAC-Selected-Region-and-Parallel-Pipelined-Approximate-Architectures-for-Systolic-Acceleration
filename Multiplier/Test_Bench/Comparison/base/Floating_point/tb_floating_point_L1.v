// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "base"
`define TB_LEVEL "L1"
`define RESULT_CSV "Simulation_Results/Comparison/base/Floating_point/Floating_point_L1.csv"
`define VCD_FILE "vcd/Comparison/base/Floating_point/Floating_point_L1.vcd"
`define CONF_MASK 6'b000011
`define DESIGN_MODULE floating_point_mul
`include "sota_floating_point_generic_tb.vh"
