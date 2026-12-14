// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module fixed_point_mul #(parameter WIDTH=8, DEC_POINT_POS=4)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(0),.DEC_POINT_POS(DEC_POINT_POS)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(1),.DEC_POINT_POS(DEC_POINT_POS)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(2),.DEC_POINT_POS(DEC_POINT_POS)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(3),.DEC_POINT_POS(DEC_POINT_POS)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
