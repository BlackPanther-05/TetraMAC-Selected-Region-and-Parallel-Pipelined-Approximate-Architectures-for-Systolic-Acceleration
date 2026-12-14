module floating_point_mul(
 input [31:0] A,B, output [31:0] R
);
 four_region_float_mul #(.EB(8),.FB(23),.CW(24),.CF(2),.BIAS(127),.FINITE_ONLY(0))
 core(A,B,R);
endmodule
