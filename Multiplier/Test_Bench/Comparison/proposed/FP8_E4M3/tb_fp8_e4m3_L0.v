`define DUT_NO_CONFIG_MASK
// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "proposed"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/Comparison/proposed/FP8_E4M3/FP8_E4M3_L0.csv"
`define VCD_FILE "vcd/Comparison/proposed/FP8_E4M3/FP8_E4M3_L0.vcd"
`define DESIGN_MODULE fp8_e4m3_mul
`include "sota_fp8_e4m3_generic_tb.vh"
