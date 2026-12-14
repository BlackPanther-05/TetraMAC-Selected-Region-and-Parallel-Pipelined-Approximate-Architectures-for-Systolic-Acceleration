`define DUT_NO_CONFIG_MASK
// Shared stimuli with the SOTA comparison benches; this design has no configuration port.
`define TB_DESIGN "four-regions"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/four-regions/FP8_E4M3/FP8_E4M3_L0.csv"
`define VCD_FILE "vcd/four-regions/FP8_E4M3/FP8_E4M3_L0.vcd"
`define DESIGN_MODULE fp8_e4m3_mul
`include "sota_fp8_e4m3_generic_tb.vh"
