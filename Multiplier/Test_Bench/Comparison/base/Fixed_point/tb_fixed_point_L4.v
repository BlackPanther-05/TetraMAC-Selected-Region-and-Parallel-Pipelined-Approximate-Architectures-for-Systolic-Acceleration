// Common comparison stimulus/reference shared with SOTA and four-region benches.
`define TB_DESIGN "base"
`define TB_LEVEL "L4"
`define RESULT_CSV "Simulation_Results/Comparison/base/Fixed_point/Fixed_point_L4.csv"
`define VCD_FILE "vcd/Comparison/base/Fixed_point/Fixed_point_L4.vcd"
`define CONF_MASK 6'b011111
`define DESIGN_MODULE fixed_point_mul
`include "sota_fixed_point_generic_tb.vh"
