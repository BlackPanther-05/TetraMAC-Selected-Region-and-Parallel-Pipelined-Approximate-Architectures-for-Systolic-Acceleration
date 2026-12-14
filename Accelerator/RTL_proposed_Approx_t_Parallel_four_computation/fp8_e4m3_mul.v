module fp8_e4m3_mul_lane #(parameter REGION=0)(
 input [7:0] A,B, output [7:0] R
);
 four_region_float_mul #(.REGION(REGION),.EB(4),.FB(3),.CW(8),.CF(0),.BIAS(7),.FINITE_ONLY(1))
 core(A,B,R);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module fp8_e4m3_mul (
 input [7:0] A0,B0,
 
 output [7:0] R0,
 input [7:0] A1,B1,
 
 output [7:0] R1,
 input [7:0] A2,B2,
 
 output [7:0] R2,
 input [7:0] A3,B3,
 
 output [7:0] R3
);
 fp8_e4m3_mul_lane #(.REGION(0)) lane0(.A(A0),.B(B0),.R(R0));
 fp8_e4m3_mul_lane #(.REGION(1)) lane1(.A(A1),.B(B1),.R(R1));
 fp8_e4m3_mul_lane #(.REGION(2)) lane2(.A(A2),.B(B2),.R(R2));
 fp8_e4m3_mul_lane #(.REGION(3)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
