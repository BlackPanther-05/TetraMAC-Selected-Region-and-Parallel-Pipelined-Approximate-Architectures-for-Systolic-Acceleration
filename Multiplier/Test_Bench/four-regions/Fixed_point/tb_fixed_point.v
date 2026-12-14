`define DUT_NO_CONFIG_MASK
// Shared stimuli with the SOTA comparison benches; this design has no configuration port.
`define TB_DESIGN "four-regions"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/four-regions/Fixed_point/Fixed_point_L0.csv"
`define VCD_FILE "vcd/four-regions/Fixed_point/Fixed_point_L0.vcd"
`define DESIGN_MODULE fixed_point_mul
`include "sota_fixed_point_generic_tb.vh"
