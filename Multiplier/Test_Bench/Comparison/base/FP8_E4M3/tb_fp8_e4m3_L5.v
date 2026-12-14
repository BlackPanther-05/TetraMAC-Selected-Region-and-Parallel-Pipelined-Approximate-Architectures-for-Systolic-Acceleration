// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "base"
`define TB_LEVEL "L5"
`define RESULT_CSV "Simulation_Results/Comparison/base/FP8_E4M3/FP8_E4M3_L5.csv"
`define VCD_FILE "vcd/Comparison/base/FP8_E4M3/FP8_E4M3_L5.vcd"
`define CONF_MASK 6'b111111
`define DESIGN_MODULE fp8_e4m3_mul
`include "sota_fp8_e4m3_generic_tb.vh"
