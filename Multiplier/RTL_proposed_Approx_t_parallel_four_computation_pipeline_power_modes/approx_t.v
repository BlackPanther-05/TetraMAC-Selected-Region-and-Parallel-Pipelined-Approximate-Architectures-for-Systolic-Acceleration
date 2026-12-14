// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module approx_t #(parameter WIDTH=8)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-2:0] x0,y0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] f0,
 input in_valid1,
 input [WIDTH-2:0] x1,y1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] f1,
 input in_valid2,
 input [WIDTH-2:0] x2,y2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] f2,
 input in_valid3,
 input [WIDTH-2:0] x3,y3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] f3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(x0),.B(y0),.out_valid(out_valid0),.R(f0));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(x1),.B(y1),.out_valid(out_valid1),.R(f1));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(x2),.B(y2),.out_valid(out_valid2),.R(f2));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(x3),.B(y3),.out_valid(out_valid3),.R(f3));
endmodule
