// Four independent fixed-TEP lanes. All outputs are live; no result selector.
// x/y encode the fraction of a normalized operand 1+x/2^(WIDTH-1).
module approx_t_lane #(parameter WIDTH=8, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 approx_t_guarded #(.WIDTH(WIDTH),.REGION(REGION),.OUTPUT_FRAC(0)) core(x,y,f);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module approx_t #(parameter WIDTH=8)(
 input [WIDTH-2:0] x0,y0,
 
 output [2*WIDTH-1:0] f0,
 input [WIDTH-2:0] x1,y1,
 
 output [2*WIDTH-1:0] f1,
 input [WIDTH-2:0] x2,y2,
 
 output [2*WIDTH-1:0] f2,
 input [WIDTH-2:0] x3,y3,
 
 output [2*WIDTH-1:0] f3
);
 approx_t_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.x(x0),.y(y0),.f(f0));
 approx_t_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.x(x1),.y(y1),.f(f1));
 approx_t_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.x(x2),.y(y2),.f(f2));
 approx_t_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.x(x3),.y(y3),.f(f3));
endmodule
