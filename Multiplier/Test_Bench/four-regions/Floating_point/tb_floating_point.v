`define DUT_NO_CONFIG_MASK
// Shared stimuli with the SOTA comparison benches; this design has no configuration port.
`define TB_DESIGN "four-regions"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/four-regions/Floating_point/Floating_point_L0.csv"
`define VCD_FILE "vcd/four-regions/Floating_point/Floating_point_L0.vcd"
`define DESIGN_MODULE floating_point_mul
`include "sota_floating_point_generic_tb.vh"
