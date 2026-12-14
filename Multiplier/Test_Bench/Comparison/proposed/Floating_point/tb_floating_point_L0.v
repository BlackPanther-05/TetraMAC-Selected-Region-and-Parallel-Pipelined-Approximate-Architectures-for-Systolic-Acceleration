`define DUT_NO_CONFIG_MASK
// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "proposed"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/Comparison/proposed/Floating_point/Floating_point_L0.csv"
`define VCD_FILE "vcd/Comparison/proposed/Floating_point/Floating_point_L0.vcd"
`define DESIGN_MODULE floating_point_mul
`include "sota_floating_point_generic_tb.vh"
