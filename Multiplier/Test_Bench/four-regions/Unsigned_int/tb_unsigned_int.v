`define DUT_NO_CONFIG_MASK
// Shared stimuli with the SOTA comparison benches; this design has no configuration port.
`define TB_DESIGN "four-regions"
`define TB_LEVEL "L0"
`define RESULT_CSV "Simulation_Results/four-regions/Unsigned_int/Unsigned_int_L0.csv"
`define VCD_FILE "vcd/four-regions/Unsigned_int/Unsigned_int_L0.vcd"
`define DESIGN_MODULE unsigned_int_mul
`include "sota_unsigned_int_generic_tb.vh"
