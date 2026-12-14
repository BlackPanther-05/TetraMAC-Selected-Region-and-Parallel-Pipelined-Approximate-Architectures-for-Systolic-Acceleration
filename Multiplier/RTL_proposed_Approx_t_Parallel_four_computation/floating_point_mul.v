module floating_point_mul_lane #(parameter REGION=0)(
 input [31:0] A,B, output [31:0] R
);
 four_region_float_mul #(.REGION(REGION),.EB(8),.FB(23),.CW(24),.CF(2),.BIAS(127),.FINITE_ONLY(0))
 core(A,B,R);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module floating_point_mul (
 input [31:0] A0,B0,
 
 output [31:0] R0,
 input [31:0] A1,B1,
 
 output [31:0] R1,
 input [31:0] A2,B2,
 
 output [31:0] R2,
 input [31:0] A3,B3,
 
 output [31:0] R3
);
 floating_point_mul_lane #(.REGION(0)) lane0(.A(A0),.B(B0),.R(R0));
 floating_point_mul_lane #(.REGION(1)) lane1(.A(A1),.B(B1),.R(R1));
 floating_point_mul_lane #(.REGION(2)) lane2(.A(A2),.B(B2),.R(R2));
 floating_point_mul_lane #(.REGION(3)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
