`define DUT_NO_CONFIG_MASK
// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "proposed"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/Comparison/proposed/Fixed_point/Fixed_point_L0.csv"
`define VCD_FILE "vcd/Comparison/proposed/Fixed_point/Fixed_point_L0.vcd"
`define DESIGN_MODULE fixed_point_mul
`include "sota_fixed_point_generic_tb.vh"
